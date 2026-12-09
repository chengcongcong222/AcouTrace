#pragma once

#include <cstddef>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <span>
#include <string>

#include <nlohmann/json.hpp>

#include "internal/simulation_worker.hpp"

namespace ns3_factory::worker::adapter {

// Best-effort sidecar for opt-in authored bearing experiments. Trace remains
// the authority for actual radio and fusion times. No waveform samples are kept.
class BearingEvidenceArchive final : public phy::internal::IWaveformReceptionObserver,
                                     public assembly::internal::IAcceptedFeatureObserver {
 public:
  explicit BearingEvidenceArchive(bool geometry_diagnostics = false)
      : geometry_diagnostics_(geometry_diagnostics) {}

  void Observe(const phy::internal::WaveformReceptionSummary&) noexcept override {}
  auto WantsGeometryDiagnostics() const noexcept -> bool override { return geometry_diagnostics_; }
  void ObserveGeometryReception(const phy::internal::GeometryReceptionDiagnostic& row) noexcept override {
    if(!Admit(0)) return;
    try {
      using Failure = phy::internal::OsdmReceptionFailure;
      std::string_view failure = "None";
      switch(row.failure) {
        case Failure::kNone: break;
        case Failure::kSynchronization: failure = "Synchronization"; break;
        case Failure::kTruncatedFrame: failure = "TruncatedFrame"; break;
        case Failure::kNoEnergy: failure = "NoEnergy"; break;
      }
      auto taps = nlohmann::json::array();
      for(const auto& tap : row.taps) {
        taps.push_back({{"excess_delay_s", tap.excess_delay_seconds},
                        {"gain_real", tap.pressure_gain.real()}, {"gain_imag", tap.pressure_gain.imag()}});
      }
      geometry_.push_back({{"transmission_id", Id(row.transmission_id)}, {"receiver_node_id", Id(row.receiver_node_id)},
          {"failure", failure}, {"signal_power_upa2", row.signal_power_upa2}, {"noise_power_upa2", row.noise_power_upa2},
          {"input_sample_count", row.input_sample_count}, {"applied_path_count", row.applied_path_count},
          {"pre_decode_residual", row.residual.pre_decode_residual},
          {"post_processing_residual", row.residual.post_processing_residual}, {"taps", std::move(taps)}});
    } catch(...) { incomplete_ = true; }
  }

  void ObserveGeometryTransmission(contracts::TransmissionId id,
      const phy::internal::WaveformBuffer& waveform) noexcept override {
    if(!Admit(0)) return;
    try {
      const auto size = std::bit_ceil(waveform.sample_count());
      std::vector<std::complex<double>> spectrum(size);
      std::copy(waveform.samples().begin(), waveform.samples().end(), spectrum.begin());
      if(!phy::internal::TransformRadix2(spectrum, false)) { incomplete_ = true; return; }
      double spectral_energy = 0.0;
      for(const auto value : spectrum) spectral_energy += std::norm(value);
      if(!(spectral_energy > 0.0) || !std::isfinite(spectral_energy)) { incomplete_ = true; return; }
      std::size_t first = 0;
      std::size_t last = size - 1;
      double left = 0.0;
      double right = 0.0;
      const auto edge_energy = spectral_energy * 0.005;
      const auto bin_energy = [&](std::size_t i) { return std::norm(spectrum[(i + size / 2) % size]); };
      while(first < last && left + bin_energy(first) < edge_energy) left += bin_energy(first++);
      while(last > first && right + bin_energy(last) < edge_energy) right += bin_energy(last--);
      const auto power = phy::internal::channel_equalizer_detail::MeanPower(waveform);
      transmit_geometry_.push_back({{"transmission_id", Id(id)}, {"mean_power_upa2", power},
          {"tx_energy_upa2_s", power * waveform.sample_count() / waveform.sample_rate_hz()},
          {"occupied_bw99_hz", (last + 1 - first) * waveform.sample_rate_hz() / size}});
    } catch(...) { incomplete_ = true; }
  }

  void ObserveTransmit(const contracts::TxEncodeRequest& request,
      const contracts::DigitalPacket& packet, std::span<const std::byte> frame,
      std::size_t samples, double sample_rate) noexcept override {
    if(!Admit(frame.size())) return;
    try {
      tx_.push_back({{"transmission_id", Id(request.transmission_id)},
          {"packet_id", Id(packet.packet_id)}, {"sender_node_id", Id(request.sender_node_id)},
          {"started_at_ns", std::to_string(request.started_at.nanoseconds())},
          {"payload_hex", Hex(packet.payload)}, {"frame_hex", Hex(frame)},
          {"sample_count", samples}, {"sample_rate_hz", sample_rate}});
    } catch(...) { incomplete_ = true; }
  }

  void ObserveReceivedFrame(contracts::TransmissionId id, contracts::NodeId receiver,
      std::span<const std::byte> frame, bool crc_ok) noexcept override {
    if(!Admit(frame.size())) return;
    try {
      rx_.push_back({{"transmission_id", Id(id)}, {"receiver_node_id", Id(receiver)},
                     {"frame_hex", Hex(frame)}, {"crc_ok", crc_ok}});
    } catch(...) { incomplete_ = true; }
  }

  void ObserveAcceptedFeature(const runtime::internal::LocalDeliveryReception& delivery,
      const assembly::internal::DetectionFeatureReportV1& report,
      contracts::SimTime ingested_at) noexcept override {
    if(!Admit(delivery.packet.payload.size())) return;
    try {
      features_.push_back({{"transmission_id", Id(delivery.transmission_id)},
          {"reception_id", Id(delivery.reception_id)}, {"receiver_node_id", Id(delivery.receiver_node_id)},
          {"source_node_id", Id(delivery.packet.source_node_id)},
          {"packet_id", Id(delivery.packet.packet_id)}, {"payload_hex", Hex(delivery.packet.payload)},
          {"observation_sequence", report.observation_sequence},
          {"ingested_at_ns", std::to_string(ingested_at.nanoseconds())}});
    } catch(...) { incomplete_ = true; }
  }

  void ObserveTaskStage(contracts::PlanningCycleId cycle, std::string_view stage,
      contracts::SimTime at, std::string_view status,
      std::optional<std::uint64_t> fusion_id) noexcept override {
    if(!Admit(0)) return;
    try {
      tasks_.push_back({{"task_id", Id(cycle)}, {"stage", stage},
          {"time_ns", std::to_string(at.nanoseconds())}, {"status", status},
          {"fusion_id", fusion_id ? nlohmann::json(std::to_string(*fusion_id)) : nlohmann::json(nullptr)}});
    } catch(...) { incomplete_ = true; }
  }

  void ObserveTaskSchedule(contracts::PlanningCycleId cycle, contracts::SimTime start,
      contracts::SimTime deadline, contracts::SimTime output, contracts::SimTime commit,
      std::span<const assembly::internal::TaskPropagationBound> bounds,
      std::span<const contracts::NodeTrafficDemand> demands,
      std::span<const contracts::TxOpportunity> slots) noexcept override {
    if(!Admit(0)) return;
    try {
      auto local = nlohmann::json::array();
      for(const auto& bound : bounds) {
        local.push_back({{"sender",Id(bound.sender)}, {"first_arrival_ns",bound.first_arrival.nanoseconds()},
            {"excess_delay_ns",bound.excess_delay.nanoseconds()}, {"tail_ns",bound.tail.nanoseconds()},
            {"maximum_range_m",bound.maximum_range_m}, {"fallback_reason",bound.fallback_reason}});
      }
      auto demand_rows = nlohmann::json::array();
      for(const auto& demand : demands) {
        if(demand.ready_packet_count || demand.queued_packet_count)
          demand_rows.push_back({{"sender",Id(demand.node_id)}, {"queued",demand.queued_packet_count},
              {"ready",demand.ready_packet_count}, {"airtime_ns",demand.maximum_packet_airtime.nanoseconds()}});
      }
      auto opportunities = nlohmann::json::array();
      for(const auto& slot : slots)
        opportunities.push_back({{"sender",Id(slot.sender_node_id)}, {"start_ns",slot.eligible_at.nanoseconds()}});
      schedules_.push_back({{"task_id",Id(cycle)}, {"t0_ns",start.nanoseconds()},
          {"guard_start_ns",deadline.nanoseconds()}, {"modeled_output_ns",output.nanoseconds()},
          {"commit_ns",commit.nanoseconds()}, {"bounds",std::move(local)}, {"demands",std::move(demand_rows)},
          {"slots",std::move(opportunities)}});
    } catch(...) { incomplete_ = true; }
  }

  void Write(const std::filesystem::path& directory, const std::string& definition_sha256,
      const worker::internal::WorkerExecutionSnapshot& execution) {
    if(!execution.result || tx_.empty()) return;
    std::map<std::string, std::size_t> indices;
    for(std::size_t i = 0; i < tx_.size(); ++i) {
      if(!indices.emplace(tx_[i]["transmission_id"].get<std::string>(), i).second)
        incomplete_ = true;
    }
    std::size_t transmissions = 0;
    std::uint64_t payload_bits = 0;
    std::uint64_t duration_ns = 0;
    for(const auto& record : execution.events) {
      const auto* tx = std::get_if<contracts::TransmissionTrace>(&record.trace_event.payload());
      if(!tx) continue;
      ++transmissions;
      auto position = indices.find(Id(tx->transmission_id));
      if(position == indices.end()) { incomplete_ = true; continue; }
      auto& item = tx_[position->second];
      if(item["started_at_ns"] != std::to_string(tx->started_at.nanoseconds()))
        incomplete_ = true;
      item["ended_at_ns"] = std::to_string(tx->ended_at.nanoseconds());
      const auto duration = tx->ended_at.nanoseconds() - tx->started_at.nanoseconds();
      if(duration <= 0 || static_cast<std::uint64_t>(duration) >
                            std::numeric_limits<std::uint64_t>::max() - duration_ns) {
        incomplete_ = true;
        continue;
      }
      duration_ns += static_cast<std::uint64_t>(duration);
      payload_bits += item["payload_hex"].get_ref<const std::string&>().size() * 4U;
    }
    if(transmissions != tx_.size()) incomplete_ = true;
    std::filesystem::create_directories(directory);
    const auto path = directory / (execution.run.run_id.value() + ".json");
    const auto temporary = path.string() + ".partial";
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(temporary, std::ios::binary | std::ios::trunc);
    auto document = nlohmann::json{{"schema_version", 1}, {"run_id", execution.run.run_id.value()},
        {"definition_sha256", definition_sha256}, {"capture_incomplete", incomplete_},
        {"tx_frames", std::move(tx_)}, {"rx_decisions", std::move(rx_)},
        {"detection_task_events", std::move(tasks_)},
        {"accepted_features", std::move(features_)}, {"airtime", {
            {"transmission_count", transmissions}, {"payload_bits", std::to_string(payload_bits)},
            {"duration_ns", std::to_string(duration_ns)}}}};
    if(geometry_diagnostics_) {
      document["geometry_reception_diagnostics"] = std::move(geometry_);
      document["geometry_transmission_diagnostics"] = std::move(transmit_geometry_);
    }
    if(!schedules_.empty()) document["detection_task_schedules"] = std::move(schedules_);
    output << document.dump() << '\n';
    output.close();
    std::filesystem::rename(temporary, path);
  }

 private:
  template <typename StrongId>
  static std::string Id(StrongId id) { return std::to_string(id.value()); }

  static std::string Hex(std::span<const std::byte> bytes) {
    constexpr char digits[] = "0123456789abcdef";
    std::string hex;
    hex.reserve(bytes.size() * 2U);
    for(auto byte : bytes) {
      const auto value = std::to_integer<unsigned>(byte);
      hex.push_back(digits[value >> 4U]);
      hex.push_back(digits[value & 15U]);
    }
    return hex;
  }

  bool Admit(std::size_t bytes) noexcept {
    if(++seen_ > 32'768 || bytes > 512) incomplete_ = true;
    return !incomplete_;
  }

  std::size_t seen_ = 0;
  bool incomplete_ = false;
  bool geometry_diagnostics_ = false;
  nlohmann::json tx_ = nlohmann::json::array();
  nlohmann::json rx_ = nlohmann::json::array();
  nlohmann::json features_ = nlohmann::json::array();
  nlohmann::json tasks_ = nlohmann::json::array();
  nlohmann::json schedules_ = nlohmann::json::array();
  nlohmann::json geometry_ = nlohmann::json::array();
  nlohmann::json transmit_geometry_ = nlohmann::json::array();
};

}  // namespace ns3_factory::worker::adapter
