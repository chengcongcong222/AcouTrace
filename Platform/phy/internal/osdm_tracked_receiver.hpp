#pragma once

#include "osdm_receiver.hpp"

namespace ns3_factory::phy::internal {

// Receiver-only v2: CP frequency tracking + sparse decision-directed LS.
// No channel coefficients, payload truth, CRC, or other senders enter this API.
// Bounds/thresholds are part of this version, not an online optimized preset.
// CP frequency estimation is ambiguous outside +/- fs/(2*K); this is not a
// general wideband Doppler-resampling receiver.
template<bool PreserveWeakTrainingTaps>
[[nodiscard]] inline auto EqualizeOsdmTrackedImpl(
    const WaveformBuffer& received, std::size_t bit_count, double amplitude,
    double noise_power, const OsdmConfig& config,
    OsdmReceptionFailure* failure = nullptr) -> Result<WaveformBuffer> {
  if(failure) *failure = OsdmReceptionFailure::kNone;
  auto invalid = [&](OsdmReceptionFailure reason, const char* message)
      -> Result<WaveformBuffer> {
    if(failure) *failure = reason;
    return std::unexpected(Error{ErrorCode::kFailedPrecondition, message});
  };
  auto valid = ValidateOsdmConfig(config);
  if(!valid) return std::unexpected(valid.error());
  const auto blocks = OsdmDataBlockCount(bit_count, config);
  const auto samples = OsdmModulatedSampleCount(bit_count, config);
  if(!blocks) return std::unexpected(blocks.error());
  if(!samples) return std::unexpected(samples.error());
  const auto n = config.block_length_symbols, cp = config.cyclic_prefix_samples;
  const auto stride = n + cp;
  if(!config.training_preamble_enabled || cp < 8 || n > 1024 ||
     !std::isfinite(amplitude) || amplitude <= 0 ||
     !std::isfinite(noise_power) || noise_power < 0)
    return std::unexpected(Error{ErrorCode::kInvalidArgument,
        "Tracked OSDM v2 requires training, 8 <= CP <= K <= 1024 and finite power"});
  if(received.sample_count() < *samples)
    return invalid(OsdmReceptionFailure::kTruncatedFrame, "Tracked OSDM frame is truncated");

  // The receive envelope starts at signal arrival; a bounded causal delay is
  // represented in the estimated FIR, not chosen using transmitted data.
  auto preliminary = SynchronizeAndEstimateOsdmChannel(received, amplitude, config, failure);
  if(!preliminary) return std::unexpected(preliminary.error());
  const auto body = std::max(cp, preliminary->training_body_start_sample > cp / 2
      ? preliminary->training_body_start_sample - cp / 2 : cp);
  const auto offset = body - cp;
  if(offset > received.sample_count() - *samples)
    return invalid(OsdmReceptionFailure::kTruncatedFrame, "Tracked OSDM timing exceeds receive envelope");

  std::vector<double> omega(*blocks + 1);
  for(std::size_t b = 0; b < omega.size(); ++b) {
    std::complex<double> cross{};
    double left = 0, right = 0;
    // Late CP avoids the transient caused by the preceding block's multipath.
    for(std::size_t j = 5 * cp / 8; j < cp; ++j) {
      const auto a = received.samples()[offset + b * stride + j];
      const auto z = received.samples()[offset + b * stride + j + n];
      cross += std::conj(a) * z; left += std::norm(a); right += std::norm(z);
    }
    if(left <= 0 || right <= 0 || std::abs(cross) < .25 * std::sqrt(left * right))
      return invalid(OsdmReceptionFailure::kSynchronization, "OSDM cyclic-prefix tracking did not lock");
    omega[b] = std::arg(cross) / static_cast<double>(n);
  }
  std::vector<std::complex<double>> corrected(received.samples().begin(), received.samples().end());
  double phase = 0;
  const auto center = static_cast<double>(offset) + 13.0 * cp / 16.0 + n / 2.0;
  for(std::size_t i = 0; i < corrected.size(); ++i) {
    const auto position = std::clamp((static_cast<double>(i) - center) / stride,
                                    0.0, static_cast<double>(omega.size() - 1));
    const auto lo = static_cast<std::size_t>(position), hi = std::min(lo + 1, omega.size() - 1);
    phase += omega[lo] + (position - lo) * (omega[hi] - omega[lo]);
    corrected[i] *= std::polar(1.0, -phase);
  }
  auto training = BuildOsdmTrainingSequence(config, amplitude);
  if(!training) return std::unexpected(training.error());
  auto train_spectrum = *training;
  std::vector<std::complex<double>> channel(corrected.begin() + body, corrected.begin() + body + n);
  (void)TransformRadix2(train_spectrum, false);
  (void)TransformRadix2(channel, false);
  for(std::size_t i = 0; i < n; ++i) channel[i] /= train_spectrum[i];
  auto impulse = channel;
  (void)TransformRadix2(impulse, true);
  double peak = 0, power = 0;
  for(const auto h : impulse) peak = std::max(peak, std::abs(h));
  for(const auto h : channel) power += std::norm(h) / n;
  if(!(peak > 0) || !std::isfinite(power))
    return invalid(OsdmReceptionFailure::kNoEnergy, "OSDM training has no finite channel energy");
  std::vector<std::size_t> taps;
  for(std::size_t i = 0; i < std::min(cp + 1, n); ++i)
    if(std::abs(impulse[i]) >= .04 * peak) taps.push_back(i);
  std::stable_sort(taps.begin(), taps.end(), [&](auto a, auto b) {
    return std::norm(impulse[a]) > std::norm(impulse[b]);
  });
  if(taps.size() > 64) taps.resize(64);
  std::sort(taps.begin(), taps.end());
  if(taps.empty()) return invalid(OsdmReceptionFailure::kSynchronization, "OSDM estimated delay exceeds CP");
  // V3 solves only the dominant-tap correction. Weak training-estimated paths
  // remain in the model and are subtracted from the LS target; zeroing them
  // (v2) can create interference even on a static, noiseless channel.
  auto weak_impulse = impulse;
  for(const auto tap : taps) weak_impulse[tap] = {};
  auto weak_spectrum = weak_impulse;
  if constexpr(PreserveWeakTrainingTaps) (void)TransformRadix2(weak_spectrum, false);
  const auto floor = std::max(noise_power / (amplitude * amplitude), power * .001);
  std::vector<std::complex<double>> output(*samples);
  for(std::size_t block = 0; block < *blocks; ++block) {
    const auto start = body + (block + 1) * stride;
    std::vector<std::complex<double>> spectrum(corrected.begin() + start, corrected.begin() + start + n);
    (void)TransformRadix2(spectrum, false);
    std::vector<std::complex<double>> equalized(n);
    for(unsigned iteration = 0; iteration <= 12; ++iteration) {
      for(std::size_t i = 0; i < n; ++i)
        equalized[i] = spectrum[i] * std::conj(channel[i]) / (std::norm(channel[i]) + floor);
      (void)TransformRadix2(equalized, true);
      if(iteration == 12) break;
      auto decisions = OsdmInverseBlock(equalized, config);
      if(!decisions) return std::unexpected(decisions.error());
      for(auto& symbol : *decisions) {
        const auto a = amplitude / (config.constellation == OsdmConstellation::kQpsk ? std::sqrt(2.0) : 1.0);
        symbol = {symbol.real() >= 0 ? a : -a,
            config.constellation == OsdmConstellation::kQpsk ? (symbol.imag() >= 0 ? a : -a) : 0};
      }
      auto decided = OsdmForwardBlock(*decisions, config);
      if(!decided) return std::unexpected(decided.error());
      (void)TransformRadix2(*decided, false);
      std::vector<std::complex<double>> correlation(n), cross(n);
      for(std::size_t i = 0; i < n; ++i) {
        correlation[i] = std::norm((*decided)[i]);
        const auto target = PreserveWeakTrainingTaps
            ? spectrum[i] - weak_spectrum[i] * (*decided)[i] : spectrum[i];
        cross[i] = std::conj((*decided)[i]) * target;
      }
      (void)TransformRadix2(correlation, true); (void)TransformRadix2(cross, true);
      const auto count = taps.size();
      std::vector<std::vector<std::complex<double>>> matrix(count, std::vector<std::complex<double>>(count + 1));
      for(std::size_t j = 0; j < count; ++j) {
        for(std::size_t k = 0; k < count; ++k)
          matrix[j][k] = correlation[(taps[j] + n - taps[k]) % n];
        matrix[j][j] += correlation[0].real() * .0001;
        matrix[j][count] = cross[taps[j]];
      }
      // Bounded pivoted complex solve; no payload/CRC-based candidate selection.
      for(std::size_t j = 0; j < count; ++j) {
        auto pivot = j;
        for(std::size_t k = j + 1; k < count; ++k)
          if(std::abs(matrix[k][j]) > std::abs(matrix[pivot][j])) pivot = k;
        std::swap(matrix[j], matrix[pivot]);
        if(std::abs(matrix[j][j]) <= std::numeric_limits<double>::min())
          return invalid(OsdmReceptionFailure::kSynchronization, "OSDM channel update is singular");
        for(std::size_t k = j + 1; k < count; ++k) {
          const auto factor = matrix[k][j] / matrix[j][j];
          for(std::size_t l = j; l <= count; ++l) matrix[k][l] -= factor * matrix[j][l];
        }
      }
      std::vector<std::complex<double>> solution(count);
      for(std::size_t j = count; j-- > 0;) {
        auto value = matrix[j][count];
        for(std::size_t k = j + 1; k < count; ++k) value -= matrix[j][k] * solution[k];
        solution[j] = value / matrix[j][j];
      }
      if constexpr(PreserveWeakTrainingTaps) channel = weak_impulse;
      else std::fill(channel.begin(), channel.end(), std::complex<double>{});
      for(std::size_t j = 0; j < count; ++j) channel[taps[j]] = solution[j];
      (void)TransformRadix2(channel, false);
    }
    std::copy(equalized.begin(), equalized.end(), output.begin() + (block + 1) * stride + cp);
  }
  return WaveformBuffer::Create(received.sample_rate_hz(), std::move(output));
}

[[nodiscard]] inline auto EqualizeOsdmTrackedV2(
    const WaveformBuffer& received, std::size_t bit_count, double amplitude,
    double noise_power, const OsdmConfig& config, OsdmReceptionFailure* failure = nullptr)
    -> Result<WaveformBuffer> {
  return EqualizeOsdmTrackedImpl<false>(received, bit_count, amplitude, noise_power, config, failure);
}

[[nodiscard]] inline auto EqualizeOsdmTrackedV3(
    const WaveformBuffer& received, std::size_t bit_count, double amplitude,
    double noise_power, const OsdmConfig& config, OsdmReceptionFailure* failure = nullptr)
    -> Result<WaveformBuffer> {
  return EqualizeOsdmTrackedImpl<true>(received, bit_count, amplitude, noise_power, config, failure);
}
} // namespace ns3_factory::phy::internal
