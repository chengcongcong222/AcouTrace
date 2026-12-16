// Test adapter only. All channel interpolation, phase and delay tracking run in Platform::phy.
#include "internal/recorded_replay.hpp"
#include <iostream>
#include <stdexcept>

using namespace ns3_factory::phy::internal::recorded;

template<class T> std::vector<T> input(size_t n) {
  std::vector<T> x(n);
  if (!std::cin.read(reinterpret_cast<char*>(x.data()), n * sizeof(T)))
    throw std::runtime_error("Short stream");
  return x;
}
int main(int argc, char** argv) try {
  if (argc!=3) throw std::runtime_error("start sample and length required");
  const size_t start=std::stoul(argv[1]), count=std::stoul(argv[2]);
  if(count>36000) throw std::runtime_error("Unsupported stimulus");
  Channel c{6000,9000,4.5,232,3600,input<Complex>(232*3600),input<double>(464000),true};
  const auto out=Replay(c,input<double>(count),36000,start);
  if(!out) throw std::runtime_error(out.error().message);
  std::cout.write(reinterpret_cast<const char*>(out->data()),out->size()*sizeof(double));
} catch (const std::exception& e) {std::cerr << e.what() << '\n'; return 1;}
