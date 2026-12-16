#pragma once

#include <bit>
#include <cmath>
#include <memory>
#include <stdexcept>

#include <nlohmann/json.hpp>

#include "internal/directed_static_overlay.hpp"
#include "internal/simulation_worker.hpp"

namespace ns3_factory::worker::adapter {

// Authored v7 admits only the two published propagation-plane assets. The
// application owns the base field, and the closure owns the frozen impulse.
inline auto StaticRunChannel(const nlohmann::json& doc, const internal::RunExecutionRequest& cmd)
    -> application::internal::DirectedChannelBinding {
  using namespace contracts;
  using namespace adapters::internal;
  const auto& e = doc.at("experiment");
  const auto& b = doc.at("static_channel");
  const auto check = [](bool ok) {
    if (!ok) throw std::invalid_argument("Invalid stationary CIR asset, coverage, geometry or waveform");
  };
  check(cmd.physical_layer == PhysicalLayerImplementation::kChannel2Waveform &&
        cmd.waveform_modulation == WaveformModulation::kBfsk &&
        e.at("physical_layer") == "Channel2Waveform" && e.at("waveform_modulation") == "Bfsk" &&
        e.at("mac_mode") == "AdaptiveTdma" && e.at("routing_mode") == "Direct" &&
        e.at("bit_rate_bps") == 80 && e.at("center_frequency_hz") == 25000 &&
        e.at("occupied_bandwidth_hz") == 4000 && !e.contains("mac_algorithm") &&
        doc.at("environment").at("checksum") == "4b5c62785eed1508" &&
        !doc.contains("detection_task_v2") && !doc.contains("bearing_inputs") &&
        !doc.contains("bfsk_receiver") && !doc.contains("bearing_evidence_worker_sha256"));
  if (e.at("workload") == "BearingFusion") {
    check(e.at("fusion_receiver_node_id") == 0);
  } else {
    const auto& flows = e.at("flows");
    check(std::any_of(flows.begin(), flows.end(), [](const auto& f) {
      return f.at("source_node_id") == 1 && f.at("destination_node_id") == 0;
    }));
  }
  const auto period = e.at("planning_cycle_duration_ns").get<std::uint64_t>();
  check(period > 0 && cmd.simulation_cycle_count > 0 &&
        cmd.simulation_cycle_count <= 60'000'000'000ULL / period);
  const bool ref = b.at("asset_id") == "ci-5m-60m-reference";
  check(b.is_object() && b.size() == 7 && (ref || b.at("asset_id") == "ci-5m-60m-estimate") &&
        b.at("version").is_number_unsigned() && b.at("version") == 1 &&
        b.at("sender") == 1 && b.at("receiver") == 0 &&
        b.at("provenance_sha256") == (ref ?
          "61bf2d4edc0fb20c46105b635af04805377c1d40d1bfb99a9d93e0774fcf9187" :
          "c9b8ffc0492937455b91428014b4820e1cb08fd4c8a02b92fec5d0dc05a51628"));
  for (unsigned id : {0U, 1U}) {
    const auto position = [id](const auto& n) {
      return n.at("x_m") == 60 * id && n.at("y_m") == 0 && n.at("z_m") == -2;
    };
    unsigned nodes = 0, tracks = 0;
    for (const auto& n : doc.at("nodes")) if (n.at("node_id") == id) {
      check(position(n) && n.at(id ? "can_transmit" : "can_receive") == true);
      ++nodes;
    }
    for (const auto& link : doc.at("trajectory_bindings")) if (link.at("node_id") == id) {
      for (const auto& a : doc.at("trajectory_assets")) {
        if (a.at("asset_id") != link.at("asset_id") || a.at("version") != link.at("version")) continue;
        for (const auto& t : a.at("tracks")) if (t.at("track_id") == link.at("track_id")) {
          check(!t.at("points").empty());
          for (const auto& p : t.at("points")) check(position(p));
          ++tracks;
        }
      }
    }
    check(nodes == 1 && tracks == 1);
  }
  const auto loss = b.at("extra_loss_db").get<double>();
  const auto& values = b.at("iq");
  check(b.at("extra_loss_db").is_number() && loss >= 0 && loss <= 60 &&
        values.is_array() && values.size() == 256);
  const auto factor = std::pow(10., -loss / 20.);
  // Extra independent byte check following the backend SHA-256 validation.
  std::uint64_t hash = 14695981039346656037ULL;
  auto scalar = [&](const nlohmann::json& item) {
    const auto value = item.get<double>();
    check(item.is_number() && std::isfinite(value));
    const auto bits = std::bit_cast<std::uint64_t>(value);
    for (int i = 0; i < 64; i += 8) hash = (hash ^ ((bits >> i) & 255)) * 1099511628211ULL;
    return value * factor;
  };
  std::vector<std::complex<double>> samples;
  for (std::size_t i = 0; i < values.size(); i += 2) {
    const auto real = scalar(values.at(i));
    samples.emplace_back(real, scalar(values.at(i + 1)));
  }
  check(hash == (ref ? 10897948411539035413ULL : 13947129190400098104ULL));
  auto loaded = ExternalCirChannelProvider::FromStaticSamples(
      {1, "frozen.c128le", ExternalCirScalarEncoding::kFloat64, ExternalCirByteOrder::kLittleEndian,
       128, 1, 1, 8000, 1, 25000, 4000, 0, SimDuration::FromNanoseconds(39059162),
       SimTime::Zero(), 0, NodeId{1}, {{NodeId{0}, 0}}}, std::move(samples));
  check(loaded.has_value());
  return {0x4b5c62785eed1508ULL, SimDuration::FromNanoseconds(39059162 + (ref ? 8000000 : 15875000)),
          [cir = std::make_shared<const ExternalCirChannelProvider>(std::move(*loaded))]
          (const IChannelFieldProvider& base) {
            return std::make_unique<DirectedStaticOverlay>(base, *cir, Position3d{60,0,-2},
                Position3d{0,0,-2}, SimTime::FromNanoseconds(60'000'000'000));
          }};
}
}  // namespace ns3_factory::worker::adapter
