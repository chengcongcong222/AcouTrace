// Offline round-trip through the native v1 adapter and the actual baseband processor.
#include <iostream>
#include <iomanip>
#include <stdexcept>
#include "internal/external_cir_channel_provider.hpp"
#include "internal/channel_processor.hpp"

using namespace ns3_factory;
using namespace contracts;

int main(int argc, char** argv) try {
  if (argc != 2) throw std::runtime_error("expected one descriptor");
  auto source = adapters::internal::ExternalCirChannelProvider::Create(argv[1]);
  if (!source) throw std::runtime_error(source.error().message);
  auto query = [&](int s, int r, double fc, double bw) {
    auto q = ChannelQuery::Create(TransmissionId{17}, NodeId{static_cast<unsigned>(s)},
        NodeId{static_cast<unsigned>(r)}, {60,0,-2}, {0,0,-2}, SimTime::Zero(), fc, bw);
    if (!q) throw std::runtime_error(q.error().message);
    return source->Query(*q);
  };
  if (query(0,1,25000,4000) || query(1,2,25000,4000) ||
      query(1,0,6000,4000) || query(1,0,25000,4001))
    throw std::runtime_error("incompatible query accepted");
  auto out = query(1,0,25000,4000);
  if (!out) throw std::runtime_error(out.error().message);
  const auto& c = std::get<ChannelFieldResponse>(*out);
  auto taps = phy::internal::BuildBasebandMultipathTaps(c,25000);
  if (!taps) throw std::runtime_error(taps.error().message);
  auto h = phy::internal::BuildSampledImpulseResponse(*taps,8000);
  if (!h) throw std::runtime_error(h.error().message);
  std::cout << c.first_arrival_delay().nanoseconds() << ' '
            << c.paths().back().excess_delay().nanoseconds() << '\n' << std::setprecision(17);
  for (auto value : *h) std::cout << value.real() << ' ' << value.imag() << '\n';
  return 0;
} catch (const std::exception& ex) {
  std::cerr << ex.what() << '\n';
  return 1;
}
