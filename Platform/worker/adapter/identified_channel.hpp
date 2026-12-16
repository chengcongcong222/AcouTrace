#pragma once
#include "identified_samples.hpp"
#include "internal/simulation_worker.hpp"

namespace ns3_factory::worker::adapter {
inline auto IdentifiedChannel(const nlohmann::json& doc, const internal::RunExecutionRequest& cmd)
    -> application::internal::DirectedChannelBinding {
  using namespace contracts;
  using namespace adapters::internal;
  using json = nlohmann::json;
  const auto& e = doc.at("experiment");
  const auto& sealed = doc.at("identified_channel");
  const auto& b = sealed.at("binding");
  const auto& ref = b.at("asset");
  const auto& chk = sealed.at("preflight");
  const auto text = sealed.at("manifest_utf8").get<std::string>();
  CheckCir(ref.at("manifest_sha256") == ContentSha(text));
  const auto m = json::parse(text);
  const auto& u = m.at("usage");
  const auto& r = m.at("response");
  const auto& src = m.at("source_context").at("geometry");
  // The only approved input snapshot has a 128-sample linear response.
  CheckCir(r.at("taps").at("tap_count")==128 &&
      r.at("receiver_noise_convention")=="20 dB \u590d\u9ad8\u65af\u566a\u58f0\u4ec5\u5728\u8bad\u7ec3\u63a5\u6536\u7aef\u52a0\u5165\u3002\u5b9e\u9a8c\u53e6\u914d\u72ec\u7acb\u566a\u58f0\u3002");
  CheckCir(b.size()==6 && b.at("schema")=="acoutrace.channel_binding/v1" &&
      m.at("schema")=="acoutrace.channel_asset/v1" && m.at("state")=="published" &&
      ref.at("id")==m.at("asset_id") && ref.at("version")==m.at("version") &&
      ref.at("version").is_number_unsigned() && ref.at("version")>0 &&
      m.at("source_kind")=="bellhop_simulation" &&
      m.at("dataset").at("manifest_sha256")=="3a3a7c4bf99b7fcae618c0caf819b140b29162afb0444e1f648683448f435ec8" &&
      m.at("approval").at("approved_capability")=="static_propagation" &&
      m.at("approval").at("rules_revision")=="stationary-pressure-1" &&
      u.at("capability")=="static_propagation" && u.at("profile_id")=="static-bfsk-8k" &&
      u.at("profile_revision")=="stationary-pressure-1" && u.at("max_reuse_duration_ns")=="60000000000" &&
      doc.at("environment").at("checksum")=="4b5c62785eed1508" &&
      src.at("environment_identity")==doc.at("environment").at("checksum") &&
      src.at("tx_xyz_m")==json::array({60,0,-2}) && src.at("rx_xyz_m")==json::array({0,0,-2}));
  CheckCir(cmd.physical_layer==PhysicalLayerImplementation::kChannel2Waveform &&
      cmd.waveform_modulation==WaveformModulation::kBfsk &&
      e.at("physical_layer")=="Channel2Waveform" && e.at("waveform_modulation")=="Bfsk" &&
      e.at("mac_mode")=="AdaptiveTdma" && e.at("routing_mode")=="Direct" &&
      e.at("bit_rate_bps")==80 && e.at("center_frequency_hz")==r.at("center_frequency_hz") &&
      e.at("occupied_bandwidth_hz").get<double>()>0 && e.at("occupied_bandwidth_hz").get<double>()<=4000 &&
      !e.contains("mac_algorithm") && !doc.contains("detection_task_v2") &&
      !doc.contains("bearing_inputs") && !doc.contains("bfsk_receiver") &&
      !doc.contains("bearing_evidence_worker_sha256") && !doc.contains("static_channel"));
  const auto period=e.at("planning_cycle_duration_ns").get<std::uint64_t>();
  CheckCir(period && cmd.simulation_cycle_count && cmd.simulation_cycle_count<=60000000000ULL/period);
  auto endpoint = [&](const char* key, int index) {
    const auto& input=b.at(key);
    CheckCir(input.is_number_unsigned() || input.is_string());
    const auto id=input.is_string()?std::stoull(input.get<std::string>()):input.get<std::uint64_t>();
    if(input.is_string()) CheckCir(input==std::to_string(id));
    const auto& xyz=sealed.at("geometry").at(index);
    CheckCir(xyz.size()==3 && xyz.at(2)==-2);
    auto position=[&](const auto& n){
      return n.at("x_m")==xyz.at(0) && n.at("y_m")==xyz.at(1) && n.at("z_m")==xyz.at(2);
    };
    unsigned nodes=0, tracks=0;
    for (const auto& n:doc.at("nodes")) if(n.at("node_id")==id) {
      CheckCir(position(n) && n.at(index?"can_receive":"can_transmit")==true);
      ++nodes;
    }
    for(const auto& link:doc.at("trajectory_bindings")) if(link.at("node_id")==id)
      for(const auto& a:doc.at("trajectory_assets")) {
        if(a.at("asset_id")!=link.at("asset_id") || a.at("version")!=link.at("version")) continue;
        for(const auto& t:a.at("tracks")) if(t.at("track_id")==link.at("track_id")) {
          CheckCir(!t.at("points").empty() && t.at("points").back().at("time_ns")>=period*cmd.simulation_cycle_count);
          for(const auto& p:t.at("points")) CheckCir(position(p));
          ++tracks;
        }
      }
    CheckCir(nodes==1 && tracks==1);
    return id;
  };
  const auto tx=endpoint("sender_node_id",0), rx=endpoint("receiver_node_id",1);
  CheckCir(tx!=rx && b.at("extra_loss_db").is_number());
  const auto& g=sealed.at("geometry");
  const auto distance=std::hypot(g[0][0].get<double>()-g[1][0].get<double>(),
                                 g[0][1].get<double>()-g[1][1].get<double>());
  CheckCir(distance>=1 && distance<=300 &&
      (b.at("policy")=="native_geometry" || b.at("policy")=="counterfactual_static") &&
      chk.at("capability_profile")==u.at("profile_id") && chk.at("rules_revision")==u.at("profile_revision") &&
      chk.at("can_run_after_ack")==true && chk.at("fingerprint").get<std::string>().size()==64);
  const bool mismatch=g.at(0)!=src.at("tx_xyz_m") || g.at(1)!=src.at("rx_xyz_m");
  int warnings=0;
  for(const auto& issue:chk.at("issues")) {
    if(issue.at("severity")=="INFO") continue;
    CheckCir(issue.at("severity")=="WARN" && issue.at("code")=="GEOMETRY_REPLAY" && issue.at("actual")==g);
    ++warnings;
  }
  CheckCir(warnings==int(mismatch) && chk.at("can_run_without_ack")==!mismatch);
  if(mismatch) {
    const auto& ack=sealed.at("ack");
    CheckCir(b.at("policy")=="counterfactual_static" && ack.at("fingerprint")==chk.at("fingerprint") &&
             ack.at("accepted_codes")==json::array({"GEOMETRY_REPLAY"}) &&
             ack.at("purpose").get<std::string>().find_first_not_of(" \t\r\n")!=std::string::npos);
  }
  const bool fusion=e.at("workload")=="BearingFusion";
  std::uint64_t demand=0;
  if(fusion) {
    CheckCir(e.at("fusion_receiver_node_id")==rx);
    for(const auto& n:doc.at("nodes")) if(n.at("node_id")!=rx && n.at("can_transmit")==true) ++demand;
  } else {
    bool used=false;
    for(const auto& f:e.at("flows")) {
      used|=f.at("source_node_id")==tx && f.at("destination_node_id")==rx;
      const auto count=f.at("packets_per_cycle").get<std::uint64_t>();
      CheckCir(count && count<=period/800000000ULL);
      demand+=count;
    }
    CheckCir(used && e.at("workload")=="CommunicationOnly");
  }
  auto cir=LoadIdentified(r,sealed.at("iq"),NodeId{tx},NodeId{rx},b.at("extra_loss_db").get<double>());
  const auto tail=39059162ULL+(cir.descriptor().delay_bin_count-1)*125000ULL;
  const auto margin=e.at("adaptive_tdma").at("safety_margin_ns").get<std::uint64_t>();
  CheckCir(margin<period);
  const auto slot=(fusion?1900000000ULL:800000000ULL)+std::max(213882477ULL,tail)+margin;
  CheckCir(sealed.at("slot_budget_ns")==slot && demand && demand<=period/slot);
  const auto pos=[&](int i){return Position3d{g[i][0].get<double>(),g[i][1].get<double>(),-2};};
  return {0x4b5c62785eed1508ULL, SimDuration::FromNanoseconds(tail),
          [loaded=std::make_shared<const ExternalCirChannelProvider>(std::move(cir)),a=pos(0),b=pos(1)]
          (const IChannelFieldProvider& base){
            return std::make_unique<DirectedStaticOverlay>(base,*loaded,a,b,SimTime::FromNanoseconds(60000000000LL));
          }};
}
}  // namespace ns3_factory::worker::adapter
