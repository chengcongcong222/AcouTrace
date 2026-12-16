// Study composition only. All scheduling, modulation, transfer, decoding and fusion
// are executed by the platform. One invocation runs one ns-3 closed cycle.
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <ns3_factory/trajectory/generator.hpp>
#include "internal/directed_static_overlay.hpp"
#include "internal/import/bellhop_ascii_arrival_parser.hpp"
#include "internal/import/bellhop_raw_arrival_normalizer.hpp"
#include "internal/acoustic_field_channel_provider.hpp"
#include "internal/acceptance_feature_application.hpp"
#include "internal/composite_protocol_cycle_planner.hpp"
#include "internal/configured_role_assignment_policy.hpp"
#include "internal/configured_tdma_mac_planner.hpp"
#include "internal/direct_to_sink_routing_planner.hpp"
#include "internal/scenario_runtime.hpp"
#include "internal/single_sink_star_topology_policy.hpp"
#include "internal/waveform_phy.hpp"

namespace {
using namespace ns3_factory;
using namespace contracts;
using namespace environment::internal;
using namespace environment::internal::import;
using namespace assembly::internal;
using namespace structure::internal;
using namespace planning::internal;
using namespace runtime::internal;
using namespace adapters::internal;
namespace ph = phy::internal;
using J = nlohmann::json;

template <class T> auto get(Result<T> r) -> T {
  if (!r) throw std::runtime_error(r.error().message);
  return std::move(*r);
}
void require(bool ok, std::string why) {
  if (!ok) throw std::runtime_error(why);
}
auto geometry(const char* file) {
  std::ifstream f(file);
  auto a = get(BellhopAsciiArrivalParser::Parse(f, BellhopArrivalImportOptions{BellhopReceiverRangeUnit::kMeters}));
  auto b = get(BellhopRawArrivalBundle::Create({std::move(a)}));
  auto frame = get(EnvironmentCoordinateFrame::Create(0, VerticalAxisDirection::kPositiveUp));
  auto field = get(BellhopRawArrivalNormalizer::Normalize(b,1,"BELLHOP 5 m study",frame));
  return get(AcousticFieldChannelProvider::Create(
      std::make_shared<const AcousticFieldAsset>(std::move(field)),
      get(DiscreteFrequencySelectionPolicy::Create(0.0))));
}

struct Star final : ILinkFeasibilityEstimator {
  auto Estimate(const LinkFeasibilityQuery& q) const -> Result<LinkFeasibilityEstimate> override {
    return LinkFeasibilityEstimate::Create(q.source_node_id(),q.target_node_id(),
                                           q.observed_at(),q.target_node_id()==NodeId{0}?1.:0.);
  }
};
struct Noise final : INoiseFieldProvider {
  double psd{};
  auto Query(const NoiseQuery& q) const -> Result<NoiseObservation> override {
    // Required scalar observation. Only WaveformRxPhy adds actual noise.
    return NoiseObservation::Create(q.receiver_node_id(),q.observed_from(),q.observed_until(),
        q.lower_frequency_hz(),q.upper_frequency_hz(),psd+10*std::log10(q.upper_frequency_hz()-q.lower_frequency_hz()));
  }
};
struct Log final : ITraceSink, ph::IWaveformReceptionObserver {
  std::vector<TraceEvent> events;
  std::vector<ph::WaveformReceptionSummary> rx;
  auto Emit(const TraceEvent& e) noexcept -> Status override {events.push_back(e); return {};}
  void Observe(const ph::WaveformReceptionSummary& r) noexcept override {rx.push_back(r);}
};

auto execute(const J& p, const char* arr, const std::string& mode, const std::string& run,
             const char* descriptor) -> J {
  const auto slot=SimDuration::FromNanoseconds(p.at("slot_ns"));
  const auto guard=SimDuration::FromNanoseconds(p.at("guard_ns"));
  const auto stop=SimTime::FromNanoseconds(p.at("valid_until_ns"));
  std::vector<NodeId> ids{NodeId{0}}, sources;
  std::vector<NodeCommittedState> nodes;
  std::vector<RoleBinding> roles;
  for (const auto& v:p.at("scenarios").at(mode)) {
    sources.emplace_back(v.get<std::uint64_t>());
    ids.push_back(sources.back());
  }
  for (auto id:ids) {
    const auto& xyz=p.at("node_xyz_m").at(id.value());
    auto node=acceptance_config_detail::Node(id.value(),{xyz[0],xyz[1],xyz[2]},{},
        id==NodeId{0}?ProtocolRole::kSink:ProtocolRole::kMember);
    nodes.push_back(node.initial_state);
    roles.push_back({id,node.role});
  }
  const auto fc=p.at("fc_hz").get<double>();
  const auto band=p.at("emission_bandwidth_hz").get<double>();
  require(p.at("binding")==J::array({1,0}) && p.at("cycles_per_run")==1 &&
          p.at("modem")=="BFSK" && p.at("equalizer")=="disabled" &&
          p.at("ideal_phase_synchronization")==false && p.at("payload_bytes")==kDetectionFeatureV1PayloadBytes &&
          p.at("crc_bytes")==ph::kWaveformCrcBytes,"unsupported study settings");
  ph::WaveformPhyConfig phy{{ph::ModulationScheme::kBfsk,p.at("fs_hz"),p.at("baud"),
      std::pow(10.,p.at("source_db").get<double>()/20),fc,p.at("deviation_hz")},band,
      ph::AwgnNoiseConfig{p.at("awgn_psd_db"),p.at("seed")},
      {ph::ChannelEqualizationMode::kDisabled},false,
      ph::WaveformFrameFormat::kPayloadWithCrc32,100000};
  auto airtime=get(ph::ComputeWaveformAirtime(kDetectionFeatureV1PayloadBytes,phy));
  auto base=geometry(arr);
  std::optional<ExternalCirChannelProvider> external;
  std::optional<DirectedStaticOverlay> overlay;
  const IChannelFieldProvider* channel=&base;
  if (run!="geometry") {
    require(run=="reference" || run=="estimate","unknown resource");
    external.emplace(get(ExternalCirChannelProvider::Create(descriptor)));
    const auto& d=external->descriptor();
    require(d.delay_sample_rate_hz==phy.modulation.sample_rate_hz && d.sender_node_id==NodeId{1} &&
            d.receiver_bindings.size()==1 && d.receiver_bindings.front().receiver_node_id==NodeId{0},
            "unverified sample rate or binding");
    overlay.emplace(base,*external,Position3d{60,0,-2},Position3d{0,0,-2},stop);
    channel=&*overlay;
    auto rejected=[&](double freq, double x, SimTime start){
      return !channel->Query(get(ChannelQuery::Create(TransmissionId{1},NodeId{1},NodeId{0},
          {x,0,-2},{0,0,-2},start,freq,band,airtime)));
    };
    require(rejected(6000,60,SimTime::Zero()) && rejected(fc,61,SimTime::Zero()) &&
            rejected(fc,60,stop),"bound link silently fell back");
  }
  J data={{"scenario",mode},{"variant",run},{"budget",J::array()},{"transmissions",J::array()},
          {"receivers",J::array()},{"features",J::array()},{"fusion",J::array()}};
  // Preflight every physical receiver, including overhearers. The exact same
  // immutable provider is passed to ScenarioRuntime. No RX samples are queried.
  for (size_t i=1;i<nodes.size();++i) for (const auto& n:nodes) {
    const auto& s=nodes[i];
    if(n.node_id==s.node_id) continue;
    auto outcome=get(channel->Query(get(ChannelQuery::Create(TransmissionId{0},s.node_id,n.node_id,
        s.motion.position,n.motion.position,SimTime::FromNanoseconds((i-1)*slot.nanoseconds()),fc,band,airtime))));
    const auto& resp=std::get<ChannelFieldResponse>(outcome);
    const auto first=resp.first_arrival_delay().nanoseconds();
    const auto tail=resp.paths().back().excess_delay().nanoseconds();
    const auto slack=slot.nanoseconds()-airtime.nanoseconds()-first-tail-guard.nanoseconds();
    require(slack>=0,"TDMA slot cannot cover reception plus guard");
    data["budget"].push_back({{"sender",s.node_id.value()},{"receiver",n.node_id.value()},
        {"provider",overlay && overlay->Covers(s.node_id,n.node_id)?run:"geometry"},
        {"first_ns",first},{"tail_ns",tail},{"paths",resp.paths().size()},{"slack_ns",slack}});
  }

  kernel::internal::Ns3KernelGateway gateway;
  WorldStateStore world{get(WorldSnapshot::Create(SnapshotVersion{0},SimTime::Zero(),nodes))};
  auto queue=get(PacketQueueStore::Create(ids));
  auto deliveries=get(ApplicationDeliveryStore::Create(ids));
  auto decision=get(ConnectivityDecisionPolicy::Create(std::nullopt,.5,.5));
  CommunicationIdAllocator allocator{TransmissionId{1000},ReceptionId{2000}};
  Star star;
  ConfiguredRoleAssignmentPolicy assignment{roles};
  SingleSinkStarTopologyPolicy topology;
  StructureBuilder structure{decision,star,assignment,topology};
  DirectToSinkRoutingPlanner routing;
  ConfiguredTdmaMacPlanner mac{get(ConfiguredTdmaPolicy::Create(slot,guard,sources))};
  CompositeProtocolCyclePlanner planner{routing,mac};
  Log log;
  Noise noise;
  noise.psd=p.at("awgn_psd_db");
  ph::TransmissionWaveformStore store;
  auto tx=get(ph::WaveformTxPhy::Create(phy,store,&log));
  auto rx=get(ph::WaveformRxPhy::Create(phy,store,&log));
  auto composition=PhyExecutionComposition::Waveform(tx,*channel,noise,rx,store);
  auto app=get(AcceptanceFeatureApplication::Create(BearingFeatureConfiguration{sources,NodeId{0},
      p.at("minimum_sources"),SimDuration::FromNanoseconds(180'000'000'000),p.at("target_xy_m")[0],
      p.at("target_xy_m")[1],false},queue,deliveries,SimTime::Zero()));
  ScenarioRuntime runtime{gateway,world,queue,deliveries,allocator,structure,planner,composition,
      PlanningCycleId{0},&log,1,&app};
  auto trajectories=get(trajectory::BindGenerated(world.current_snapshot(),stop));
  auto bound=runtime.BindTrajectories(trajectories);
  if (!bound) throw std::runtime_error(bound.error().message);
  auto complete=runtime.RunCycles(1);
  if (!complete) throw std::runtime_error(complete.error().message);

  std::map<std::pair<TransmissionId,NodeId>,long long> arrivals;
  for (const auto& e:log.events) {
    const auto t=e.occurred_at().nanoseconds();
    if(auto* a=std::get_if<SignalArrivalTrace>(&e.payload()))
      arrivals[{a->transmission_id,a->receiver_node_id}]=t;
    if(auto* a=std::get_if<TransmissionTrace>(&e.payload()))
      data["transmissions"].push_back({{"tx",a->transmission_id.value()},{"sender",a->sender_node_id.value()},
        {"packet",a->packet_id.value()},{"start_ns",a->started_at.nanoseconds()},{"end_ns",a->ended_at.nanoseconds()}});
    if(auto* a=std::get_if<ReceptionTrace>(&e.payload())){
      J r={{"tx",a->transmission_id.value()},{"rx",a->reception_id.value()},{"receiver",a->receiver_node_id.value()},
        {"arrival_ns",arrivals.at({a->transmission_id,a->receiver_node_id})},{"complete_ns",t},
        {"disposition",static_cast<int>(a->disposition)}};
      for(const auto& m:log.rx) if(m.transmission_id==a->transmission_id && m.receiver_node_id==a->receiver_node_id){
        r.update({{"bits",m.payload_bit_count},{"errors",m.bit_error_count},{"crc",m.crc_ok},
          {"samples",m.received_sample_count},{"signal_upa2",m.channel_output_power_upa2},
          {"noise_upa2",m.noise_power_upa2},{"paths",m.path_count}});
      }
      data["receivers"].push_back(r);
    }
    if(std::holds_alternative<CycleCommitTrace>(e.payload())) data["commit_ns"]=t;
  }
  for(const auto& r:app.generated_reports())
    data["features"].push_back({{"sender",r.sender_node_id.value()},{"packet",r.packet_id.value()},
        {"sample_ns",r.sample_time.nanoseconds()},{"sequence",r.report.observation_sequence},
        {"bearing_cdeg",r.report.bearing_centidegrees}});
  for(const auto& f:app.fusion_results()){
    J entries=J::array();
    for(const auto& i:f.observation_identities)
      entries.push_back({i.sender_node_id.value(),i.observation_sequence});
    data["fusion"].push_back({{"start_ns",f.started_at.nanoseconds()},{"output_ns",f.completed_at.nanoseconds()},
       {"observations",entries},{"x_m",f.estimated_target_x_meters},{"y_m",f.estimated_target_y_meters},
       {"rms_m",f.residual_rms_meters}});
  }
  data["deliveries"]=deliveries.size();
  return data;
}
} // namespace

int main(int argc,char** argv) try {
  if (argc!=6) throw std::runtime_error("config arrivals scenario variant descriptor");
  std::cout << execute(J::parse(std::ifstream(argv[1])),argv[2],argv[3],argv[4],argv[5]).dump(2) << '\n';
} catch (const std::exception& ex) {
  std::cerr << ex.what() << '\n';
  return 1;
}
