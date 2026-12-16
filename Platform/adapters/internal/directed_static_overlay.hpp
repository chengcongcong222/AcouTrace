#pragma once

#include <functional>
#include "external_cir_channel_provider.hpp"

namespace ns3_factory::adapters::internal {

// One explicit, stationary propagation-plane override. All assets are loaded
// offline. The base provider is consulted only for edges outside this binding.
class DirectedStaticOverlay final : public contracts::IChannelFieldProvider {
 public:
  DirectedStaticOverlay(const contracts::IChannelFieldProvider& base,
                        const ExternalCirChannelProvider& cir,
                        contracts::Position3d tx, contracts::Position3d rx,
                        contracts::SimTime end)
      : base_(base), cir_(cir), tx_(tx), rx_(rx), end_(end) {}

  auto Covers(contracts::NodeId from, contracts::NodeId to) const -> bool {
    const auto& d = cir_.get().descriptor();
    return d.sender_node_id == from && d.receiver_bindings.size() == 1 &&
           d.receiver_bindings.front().receiver_node_id == to;
  }

  auto Query(const contracts::ChannelQuery& q) const
      -> contracts::Result<contracts::ChannelFieldOutcome> override {
    using namespace contracts;
    const auto& d = cir_.get().descriptor();
    if (d.snapshot_count != 1 || d.receiver_bindings.size() != 1 ||
        d.cir_origin_delay <= SimDuration::Zero() ||
        d.center_frequency_tolerance_hz != 0) {
      return std::unexpected(Error{ErrorCode::kInvalidArgument, "Invalid static binding"});
    }
    if (!Covers(q.sender_node_id(), q.receiver_node_id())) return base_.get().Query(q);
    if (q.tx_position() != tx_ || q.rx_position() != rx_ ||
        q.encoded_duration() <= SimDuration::Zero()) {
      return std::unexpected(Error{ErrorCode::kOutOfRange, "Unverified geometry or duration"});
    }
    auto response = cir_.get().Query(q);
    if (!response) return std::unexpected(response.error());
    const auto* path = std::get_if<ChannelFieldResponse>(&*response);
    if (!path || path->paths().empty()) {
      return std::unexpected(Error{ErrorCode::kFailedPrecondition, "Empty static response"});
    }
    auto end = CheckedAdd(q.emitted_at(), q.encoded_duration());
    if (end) end = CheckedAdd(*end, path->first_arrival_delay());
    if (end) end = CheckedAdd(*end, path->paths().back().excess_delay());
    if (!end || *end > end_) {
      return std::unexpected(Error{ErrorCode::kOutOfRange, "Static response exceeds coverage"});
    }
    return response;
  }

 private:
  std::reference_wrapper<const contracts::IChannelFieldProvider> base_;
  std::reference_wrapper<const ExternalCirChannelProvider> cir_;
  contracts::Position3d tx_, rx_;
  contracts::SimTime end_;
};

}  // namespace ns3_factory::adapters::internal
