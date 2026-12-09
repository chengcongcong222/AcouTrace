#pragma once

#include <algorithm>
#include <complex>
#include <limits>

#include "channel_equalizer.hpp"
#include "channel_processor.hpp"
#include "modulation.hpp"
#include "noise_generator.hpp"
#include "osdm_receiver.hpp"
#include "osdm_tracked_receiver.hpp"
#include "osdm_joint_receiver.hpp"

namespace ns3_factory::phy::internal {

struct WaveformDecodeDiagnostics final {
  double pre_decode_residual;
  double post_processing_residual;
};

struct WaveformInputPowers final {
  double signal_power_upa2;
  double noise_power_upa2;
  std::size_t sample_count;
};

// Fraction of observation energy orthogonal to the reference after one
// best-fit complex gain. Diagnostic only, evaluated after bit decisions.
[[nodiscard]] inline auto UnexplainedWaveformEnergy(
    const WaveformBuffer& observation, const WaveformBuffer& reference) -> double {
  if(observation.sample_count() < reference.sample_count()) return std::numeric_limits<double>::quiet_NaN();
  std::complex<double> inner{};
  double observed_power = 0.0;
  double reference_power = 0.0;
  for(std::size_t i = 0; i < reference.sample_count(); ++i) {
    const auto value = observation.samples()[i];
    const auto truth = reference.samples()[i];
    inner += std::conj(truth) * value;
    observed_power += std::norm(value);
    reference_power += std::norm(truth);
  }
  if(observed_power <= 0.0 || reference_power <= 0.0)
    return std::numeric_limits<double>::quiet_NaN();
  return std::clamp(1.0 - std::norm(inner) / observed_power / reference_power, 0.0, 1.0);
}

struct WaveformReceiverOutput final {
  WaveformBuffer channel_output;
  WaveformBuffer received;
  BitFrame recovered;
};

// Pure receive-side operation. X is already generated and is never modulated
// again here. Receive length is framing metadata, not a source-bit oracle.
[[nodiscard]] inline auto DecodePropagatedWaveform(
    WaveformBuffer channel_output,
    const WaveformBuffer& noise,
    std::size_t transmitted_sample_count,
    std::size_t frame_bit_count,
    const ModulationConfig& modulation,
    std::span<const MultipathTap> taps,
    const ChannelEqualizationConfig& equalization,
    bool ideal_phase_synchronization,
    OsdmReceptionFailure* failure = nullptr,
    const WaveformBuffer* diagnostic_reference = nullptr,
    WaveformDecodeDiagnostics* diagnostics = nullptr) -> Result<WaveformReceiverOutput> {
  if(failure) *failure = OsdmReceptionFailure::kNone;
  // Ambient noise is added at the receiver, AFTER propagation.
  auto received = AddWaveforms(channel_output, noise);
  if(!received) return std::unexpected(received.error());
  auto decoder_input = *received;
  if(equalization.mode == ChannelEqualizationMode::kTrainingSequenceMmse) {
    if(modulation.scheme != ModulationScheme::kOsdm ||
       !modulation.osdm.training_preamble_enabled) {
      return std::unexpected(
          Error{ErrorCode::kFailedPrecondition,
                "Training-sequence equalization requires framed OSDM"});
    }
    const auto noise_power = channel_equalizer_detail::MeanPower(noise);
    auto equalized = (modulation.osdm.receiver_version == 4U ? EqualizeOsdmJointV4 : modulation.osdm.receiver_version == 3U ? EqualizeOsdmTrackedV3 : modulation.osdm.receiver_version == 2U
        ? EqualizeOsdmTrackedV2 : EqualizeOsdmWithTraining)(
        decoder_input, frame_bit_count, modulation.symbol_amplitude_upa,
        noise_power, modulation.osdm, failure);
    if(!equalized) return std::unexpected(equalized.error());
    decoder_input = std::move(*equalized);
  } else if(equalization.mode ==
            ChannelEqualizationMode::kIdealFrequencyDomainMmse) {
    const auto transmitted_power =
        modulation.symbol_amplitude_upa * modulation.symbol_amplitude_upa;
    const auto noise_power = channel_equalizer_detail::MeanPower(noise);
    auto equalized = EqualizeKnownChannel(
        decoder_input, taps, transmitted_sample_count, transmitted_power,
        noise_power, equalization);
    if(!equalized) return std::unexpected(equalized.error());
    decoder_input = std::move(*equalized);
  } else if(equalization.mode != ChannelEqualizationMode::kDisabled) {
    return std::unexpected(
        Error{ErrorCode::kInvalidArgument,
              "Unknown channel equalization mode"});
  } else if(ideal_phase_synchronization) {
    auto phase = IdealReferencePhase(taps);
    if(!phase) return std::unexpected(phase.error());
    auto synchronized = RotatePhase(decoder_input, -*phase);
    if(!synchronized) return std::unexpected(synchronized.error());
    decoder_input = std::move(*synchronized);
  }
  auto demodulator = CreateDemodulator(modulation.scheme);
  if(!demodulator) return std::unexpected(demodulator.error());
  auto recovered = (*demodulator)->Demodulate(
      decoder_input, frame_bit_count, modulation);
  if(!recovered) return std::unexpected(recovered.error());
  if(diagnostics && diagnostic_reference) {
    diagnostics->pre_decode_residual = UnexplainedWaveformEnergy(*received, *diagnostic_reference);
    diagnostics->post_processing_residual = UnexplainedWaveformEnergy(decoder_input, *diagnostic_reference);
  }
  return WaveformReceiverOutput{std::move(channel_output),
                                std::move(*received), std::move(*recovered)};
}

[[nodiscard]] inline auto ReceiveWaveform(
    const WaveformBuffer& transmitted, std::size_t frame_bit_count,
    const ModulationConfig& modulation, std::span<const MultipathTap> taps,
    const NoiseProfile& noise_profile, const ChannelEqualizationConfig& equalization,
    bool ideal_phase_synchronization, OsdmReceptionFailure* failure = nullptr,
    WaveformDecodeDiagnostics* diagnostics = nullptr,
    WaveformInputPowers* powers = nullptr)
    -> Result<WaveformReceiverOutput> {
  if(failure) *failure = OsdmReceptionFailure::kNone;
  auto channel = ApplyMultipath(transmitted, taps);
  if(!channel) return std::unexpected(channel.error());
  auto noise = GenerateNoise(noise_profile, channel->sample_count(),
                             channel->sample_rate_hz(), modulation.acoustic_carrier_hz);
  if(!noise) return std::unexpected(noise.error());
  if(powers) {
    powers->signal_power_upa2 = channel_equalizer_detail::MeanPower(*channel);
    powers->noise_power_upa2 = channel_equalizer_detail::MeanPower(*noise);
    powers->sample_count = channel->sample_count();
  }
  return DecodePropagatedWaveform(std::move(*channel),*noise,transmitted.sample_count(),
      frame_bit_count, modulation, taps, equalization, ideal_phase_synchronization, failure,
      diagnostics && modulation.scheme != ModulationScheme::kOsdm ? &transmitted : nullptr, diagnostics);
}

}  // namespace ns3_factory::phy::internal
