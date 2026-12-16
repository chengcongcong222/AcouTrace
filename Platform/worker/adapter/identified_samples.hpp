#pragma once
#include <bit>
#include <complex>
#include <nlohmann/json.hpp>
#include "internal/directed_static_overlay.hpp"

// OpenSSL libcrypto's stable one-shot SHA256 ABI. The offline Ubuntu runtime
// supplies the shared library without the OpenSSL development headers.
extern "C" unsigned char* SHA256(const unsigned char*, std::size_t, unsigned char*);

namespace ns3_factory::worker::adapter {
inline auto ContentSha(std::string_view bytes) -> std::string {
  unsigned char digest[32];
  if (!SHA256(reinterpret_cast<const unsigned char*>(bytes.data()), bytes.size(), digest))
    throw std::invalid_argument("SHA256 unavailable");
  std::string text;
  for (auto b : digest) {
    constexpr std::string_view hex{"0123456789abcdef"};
    text += hex[b >> 4];
    text += hex[b & 15];
  }
  return text;
}
inline void CheckCir(bool ok) {
  if (!ok) throw std::invalid_argument("Invalid identified channel or binding");
}
inline auto LoadIdentified(const nlohmann::json& r, const nlohmann::json& iq,
                           contracts::NodeId tx, contracts::NodeId rx, double loss)
    -> adapters::internal::ExternalCirChannelProvider {
  using namespace contracts;
  using namespace adapters::internal;
  const auto& t = r.at("taps");
  const std::size_t n = iq.size()/2;
  CheckCir(iq.is_array() && n > 0 && n <= 4096 && iq.size() == n*2 &&
           t.at("tap_count") == n && t.at("encoding") == "c128le" && t.at("bytes") == n*16 &&
           loss >= 0 && loss <= 60 && tx != rx && r.at("model") == "static" &&
           r.at("representation") == "complex_baseband" && r.at("delay_grid_hz") == 8000 &&
           r.at("reference_plane") == "propagation" && r.at("equipment_response") == "none" &&
           r.at("gain_reference") == "absolute_simulated_pressure_ratio" &&
           r.at("phase_reference") == "G2 complex gains include carrier phase" &&
           r.at("first_arrival_basis") == "known_simulation" &&
           r.at("full_tail_ns") == std::to_string((n-1)*125000) &&
           r.at("absolute_first_arrival_ns") == "39059162" &&
           r.at("center_frequency_hz") == 25000 &&
           r.at("valid_frequency_interval_hz") == nlohmann::json::array({23000,27000}));
  std::vector<std::complex<double>> samples;
  std::string bytes;
  const auto factor = std::pow(10., -loss/20.);
  auto scalar = [&](const auto& v) {
    CheckCir(v.is_number());
    const double value = v.template get<double>();
    const auto bits = std::bit_cast<std::uint64_t>(value);
    for (int i=0; i<64; i+=8) bytes.push_back(static_cast<char>((bits>>i)&255));
    return value*factor;
  };
  for (std::size_t i=0; i<n; ++i) {
    const auto real = scalar(iq[2*i]);
    samples.emplace_back(real,scalar(iq[2*i+1]));
  }
  CheckCir(ContentSha(bytes) == t.at("sha256").get<std::string>() &&
           std::any_of(samples.begin(),samples.end(),[](auto z){return std::abs(z)>0;}));
  auto loaded = ExternalCirChannelProvider::FromStaticSamples(
      {1, "frozen.c128le", ExternalCirScalarEncoding::kFloat64, ExternalCirByteOrder::kLittleEndian,
       n, 1, 1, 8000, 1, 25000, 4000, 0, SimDuration::FromNanoseconds(39059162),
       SimTime::Zero(), 0, tx, {{rx, 0}}}, std::move(samples));
  CheckCir(loaded.has_value());
  return std::move(*loaded);
}
}  // namespace ns3_factory::worker::adapter
