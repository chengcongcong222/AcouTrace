#pragma once

#include <span>
#include <cstdint>
#include <optional>
#include <string_view>

#include <ns3_factory/contracts/errors.hpp>
#include <ns3_factory/contracts/identity.hpp>
#include <ns3_factory/contracts/time.hpp>
#include <ns3_factory/contracts/planning_context.hpp>

#include "internal/cycle_working_state.hpp"

namespace ns3_factory::assembly::internal {

enum class ApplicationInputTiming {
  kLegacyFirstTxOpportunity,
  kCycleStart,
};

struct DetectionTaskTiming final {
  contracts::SimDuration calculation_time;
  contracts::SimDuration state_preparation_time;
  bool dynamic_period;
  contracts::SimDuration cycle_end_guard{contracts::SimDuration::Zero()};
};

struct TaskPropagationBound final {
  contracts::NodeId sender;
  contracts::SimDuration first_arrival;
  contracts::SimDuration excess_delay;
  contracts::SimDuration tail;
  double maximum_range_m{};
  std::string_view fallback_reason;
};

class IScenarioCycleApplication {
 public:
  virtual ~IScenarioCycleApplication() = default;
  virtual auto forecast_flows(contracts::PlanningCycleId) const
      -> contracts::Result<std::vector<contracts::FlowInputForecast>> {
    return std::unexpected(contracts::Error{contracts::ErrorCode::kUnsupported,
        "Application has not provided explicit flow identities"});
  }

  [[nodiscard]] virtual auto input_node_ids() const noexcept
      -> std::span<const contracts::NodeId> = 0;

  [[nodiscard]] virtual auto input_timing() const noexcept
      -> ApplicationInputTiming {
    return ApplicationInputTiming::kLegacyFirstTxOpportunity;
  }

  // Pure forecast of packets to be enqueued at this cycle's INPUT_READY event.
  // It neither generates packets nor advances any application state.
  [[nodiscard]] virtual auto forecast_packet_count(
      contracts::PlanningCycleId, contracts::NodeId) const
      -> contracts::Result<std::uint64_t> { return std::uint64_t{0}; }

  [[nodiscard]] virtual auto OnInputReady(
      contracts::PlanningCycleId cycle_id,
      contracts::NodeId node_id,
      contracts::SimTime now,
      const runtime::internal::CycleWorkingState& working_state)
      -> contracts::Status = 0;

  [[nodiscard]] virtual auto OnRuntimeDecision(
      contracts::PlanningCycleId cycle_id,
      contracts::SimTime now,
      const runtime::internal::CycleWorkingState& working_state)
      -> contracts::Status = 0;

  [[nodiscard]] virtual auto task_timing() const noexcept
      -> std::optional<DetectionTaskTiming> { return std::nullopt; }

  virtual auto OnTaskOutput(contracts::PlanningCycleId, contracts::SimTime)
      -> contracts::Status { return {}; }

  virtual void ObserveTaskSchedule(contracts::PlanningCycleId, contracts::SimTime,
      contracts::SimTime, contracts::SimTime, contracts::SimTime,
      std::span<const TaskPropagationBound>, std::span<const contracts::NodeTrafficDemand>,
      std::span<const contracts::TxOpportunity>) noexcept {}
};

}  // namespace ns3_factory::assembly::internal
