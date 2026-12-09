#pragma once

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <span>
#include <vector>

#include <ns3_factory/trajectory/asset.hpp>

#include "internal/acoustic_field_channel_provider.hpp"
#include "internal/scenario_cycle_application.hpp"

namespace ns3_factory::application::internal {

struct AcousticDelayBound final {
  contracts::SimDuration first_arrival{contracts::SimDuration::Zero()};
  contracts::SimDuration excess{contracts::SimDuration::Zero()};
};

// Each valid arrival interpolation is a convex combination of grid values.
// With complete coverage its supremum in range is at an interval endpoint
// or a grid knot. Partial stencils can select the nearest raw arrival instead.
// Multipath taps always come from a nearest cell, so bound excess separately.
[[nodiscard]] inline auto BoundLocalAcousticDelay(
    const environment::internal::AcousticFieldAsset& asset, std::size_t frequency,
    const trajectory::PositionEnvelope& transmitter,
    const trajectory::PositionEnvelope& receiver, double near_range, double far_range)
    -> contracts::Result<AcousticDelayBound> {
  using namespace contracts;
  using namespace environment::internal;
  const auto resolve_depths = [&asset](const trajectory::PositionEnvelope& box,
                                      std::span<const double> axis)
      -> Result<std::pair<std::size_t,std::size_t>> {
    const auto a = asset.coordinate_frame().DepthMeters(box.minimum);
    const auto b = asset.coordinate_frame().DepthMeters(box.maximum);
    if(!a) return std::unexpected(a.error());
    if(!b) return std::unexpected(b.error());
    const auto low = ResolveGridAxis(axis, std::min(*a,*b));
    const auto high = ResolveGridAxis(axis, std::max(*a,*b));
    if(!low) return std::unexpected(low.error());
    if(!high) return std::unexpected(high.error());
    return std::pair{low->lower_index, high->upper_index};
  };
  const auto source = resolve_depths(transmitter, asset.source_depth_m());
  const auto receive = resolve_depths(receiver, asset.receiver_depth_m());
  const auto ranges = asset.horizontal_range_m();
  const auto low = ResolveGridAxis(ranges, near_range);
  const auto high = ResolveGridAxis(ranges, far_range);
  if(!source) return std::unexpected(source.error());
  if(!receive) return std::unexpected(receive.error());
  if(!low) return std::unexpected(low.error());
  if(!high) return std::unexpected(high.error());
  AcousticDelayBound bound;
  auto raw_first = SimDuration::Zero();
  long double interpolated_first = 0.0L;
  bool complete_stencils = true;
  for(auto tx = source->first; tx <= source->second; ++tx) {
    for(auto rx = receive->first; rx <= receive->second; ++rx) {
      const auto cell = [&](std::size_t r) {
        return std::get_if<AcousticFieldSignalCell>(&asset.cell(frequency, tx, rx, r));
      };
      for(auto r = low->lower_index; r <= high->upper_index; ++r) {
        const auto* signal = cell(r);
        if(!signal) {
          complete_stencils = false;
          continue;
        }
        raw_first = std::max(raw_first, signal->first_arrival_delay);
        for(const auto& path : signal->paths) bound.excess = std::max(bound.excess, path.excess_delay());
        if(ranges[r] >= near_range && ranges[r] <= far_range)
          interpolated_first = std::max(interpolated_first,
              static_cast<long double>(signal->first_arrival_delay.nanoseconds()));
      }
      for(const auto edge : {*low, *high}) {
        const auto* a = cell(edge.lower_index);
        const auto* b = cell(edge.upper_index);
        if(a && b) {
          const auto delay = std::lerp(static_cast<long double>(a->first_arrival_delay.nanoseconds()),
              static_cast<long double>(b->first_arrival_delay.nanoseconds()), edge.upper_weight);
          interpolated_first = std::max(interpolated_first, delay);
        }
      }
    }
  }
  bound.first_arrival = complete_stencils
      ? SimDuration::FromNanoseconds(static_cast<NanosecondCount>(std::ceil(interpolated_first)))
      : raw_first;
  return bound;
}

[[nodiscard]] inline auto BuildLocalPropagationBudget(
    const environment::internal::AcousticFieldAsset& asset, std::size_t frequency,
    const trajectory::BoundTrajectories* tracks, const contracts::WorldSnapshot& snapshot,
    std::span<const contracts::NodeTrafficDemand> demands, contracts::SimDuration horizon,
    contracts::SimDuration sample_padding, contracts::SimDuration environment_bound)
    -> contracts::Result<std::vector<assembly::internal::TaskPropagationBound>> {
  using namespace contracts;
  const auto end = CheckedAdd(snapshot.committed_at(), horizon);
  if(!end) return std::unexpected(Error{ErrorCode::kOverflow, "Trajectory horizon overflows"});
  std::map<NodeId, trajectory::PositionEnvelope> bounds;
  if(tracks) {
    for(const auto& node : snapshot.nodes()) {
      const auto envelope = tracks->Enclose(node.node_id, snapshot.committed_at(), *end);
      if(envelope) bounds.emplace(node.node_id, *envelope);
    }
  }
  std::vector<assembly::internal::TaskPropagationBound> result;
  for(const auto& demand : demands) {
    if(demand.ready_packet_count == 0 && demand.queued_packet_count == 0) continue;
    assembly::internal::TaskPropagationBound row{demand.node_id, SimDuration::Zero(),
        SimDuration::Zero(), SimDuration::Zero(), 0.0, {}};
    const auto origin = bounds.find(demand.node_id);
    if(!tracks) row.fallback_reason = "UnsupportedTrajectory";
    else if(origin == bounds.end()) row.fallback_reason = "SenderEnvelopeUnavailable";
    if(row.fallback_reason.empty()) {
      for(const auto& node : snapshot.nodes()) {
        if(node.node_id == demand.node_id || !node.capability.can_receive) continue;
        const auto destination = bounds.find(node.node_id);
        if(destination == bounds.end()) {
          row.fallback_reason = "ReceiverEnvelopeUnavailable";
          break;
        }
        const auto& a = origin->second;
        const auto& b = destination->second;
        const auto min_x = a.minimum.x_meters - b.maximum.x_meters;
        const auto max_x = a.maximum.x_meters - b.minimum.x_meters;
        const auto min_y = a.minimum.y_meters - b.maximum.y_meters;
        const auto max_y = a.maximum.y_meters - b.minimum.y_meters;
        const auto near = std::hypot(std::max({min_x,-max_x,0.0}), std::max({min_y,-max_y,0.0}));
        const auto far = std::hypot(std::max(std::abs(min_x),std::abs(max_x)),
                                    std::max(std::abs(min_y),std::abs(max_y)));
        const auto delay = BoundLocalAcousticDelay(asset, frequency, a, b, near, far);
        if(!delay) {
          row.fallback_reason = "EnvelopeOutsideField";
          break;
        }
        row.maximum_range_m = std::max(row.maximum_range_m, far);
        row.first_arrival = std::max(row.first_arrival, delay->first_arrival);
        row.excess_delay = std::max(row.excess_delay, delay->excess);
      }
    }
    if(row.fallback_reason.empty()) {
      auto tail = CheckedAdd(row.first_arrival, row.excess_delay);
      if(tail) tail = CheckedAdd(*tail, sample_padding);
      if(!tail || *tail > environment_bound)
        return std::unexpected(Error{ErrorCode::kFailedPrecondition, "Invalid local propagation bound"});
      row.tail = *tail;
    } else {
      row.tail = environment_bound;
    }
    result.push_back(row);
  }
  return result;
}

}  // namespace ns3_factory::application::internal
