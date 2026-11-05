// Offline receiver diagnostic. Never used by serving or simulation execution.
#include <fstream>
#include <iostream>
#include <filesystem>
#include <nlohmann/json.hpp>
#include "internal/recorded_replay.hpp"
#include "internal/modulation.hpp"
#include "internal/osdm_receiver.hpp"
#include "internal/osdm_tracked_receiver.hpp"
using namespace ns3_factory::phy::internal;
int main(int argc, char** argv) {
  if(argc < 3 || argc > 4) return 2;
  const std::filesystem::path root{argv[1]}, output{argv[2]};
  std::ifstream mf(root/"manifest.json");
  const auto m=nlohmann::json::parse(mf);
  auto read=[&](const char* name,std::size_t n) {
    std::vector<double> v(n); std::ifstream f(root/name,std::ios::binary);
    if(n && !f.read(reinterpret_cast<char*>(v.data()),n*sizeof(double))) throw std::runtime_error("short binary");
    return v;
  };
  recorded::Channel c{m.at("fc"),m.at("fs_delay"),m.at("fs_time"),m.at("snapshots"),m.at("delay_taps"),{},
      read("phase.f64le",m.at("phase_count")),m.at("tracking")=="phi_hat",m.at("resample_up"),m.at("resample_down")};
  const auto values=read("channel.f64le",2*c.snapshots*c.delay_taps);
  for(std::size_t i=0;i<values.size();i+=2)c.coefficients.emplace_back(values[i],values[i+1]);
  // Offline falsification control only. Never writes an installed resource.
  if(argc == 4 && std::string(argv[3]) == "--static-control") {
    for(std::size_t t=1;t<c.snapshots;++t)
      std::copy_n(c.coefficients.begin(),c.delay_taps,c.coefficients.begin()+t*c.delay_taps);
    c.phase.clear();c.delay_tracking=false;
  } else if(argc == 4) return 2;
  const OsdmConfig config{256,16,128,OsdmConstellation::kQpsk,true,.05,256};
  std::vector<std::uint8_t> bits(1504);
  std::uint32_t state=231;
  for(auto& b:bits) {state=1664525U*state+1013904223U;b=state>>31;}
  const auto source=BitFrame::Create(bits);
  const ModulationConfig modulation{ModulationScheme::kOsdm,3000,3000,1,c.carrier_hz,0,config};
  const auto tx=(*CreateModulator(ModulationScheme::kOsdm))->Modulate(*source,modulation);
  const auto passrate=static_cast<std::size_t>(std::ceil(4*c.carrier_hz));
  const auto up=recorded::Resample(tx->samples(),passrate,3000);
  std::vector<double> pass(up->size());
  for(std::size_t i=0;i<pass.size();++i)pass[i]=std::real((*up)[i]*std::polar(1.,2*std::numbers::pi*c.carrier_hz*i/passrate));
  const auto replay=recorded::Replay(c,pass,passrate,0);
  if(!replay){std::cerr<<replay.error().message;return 3;}
  std::vector<recorded::Complex> mixed(replay->size());
  for(std::size_t i=0;i<mixed.size();++i)mixed[i]=2*(*replay)[i]*std::polar(1.,-2*std::numbers::pi*c.carrier_hz*i/passrate);
  const auto down=recorded::Resample(mixed,3000,passrate);
  const auto rx=WaveformBuffer::Create(3000,*down);
  const auto eq=EqualizeOsdmWithTraining(*rx,bits.size(),1,0,config);
  std::size_t errors=bits.size();
  if(eq) {
    const auto recovered=(*CreateDemodulator(ModulationScheme::kOsdm))->Demodulate(*eq,bits.size(),modulation);
    if(recovered) {errors=0;for(std::size_t i=0;i<bits.size();++i)errors+=recovered->bits()[i]!=bits[i];}
  }
  std::filesystem::create_directories(output);
  auto write=[&](const char* name,auto const& v){std::ofstream f(output/name,std::ios::binary);f.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(v[0]));};
  write("rx.c128",*down);write("tx.c128",tx->samples());write("bits.u8",bits);write("pass.f64",pass);write("replay.f64",*replay);
  std::cout<<m.at("asset_id")<<" baseline_errors="<<errors<<"/"<<bits.size()<<'\n';
  const auto tracked=EqualizeOsdmTrackedV2(*rx,bits.size(),1,0,config);
  if(!tracked) {std::cout<<"tracked failure: "<<tracked.error().message<<'\n';return 0;}
  const auto recovered=(*CreateDemodulator(ModulationScheme::kOsdm))->Demodulate(*tracked,bits.size(),modulation);
  errors=0;for(std::size_t i=0;i<bits.size();++i)errors+=recovered->bits()[i]!=bits[i];
  std::cout<<"tracked_errors="<<errors<<"/"<<bits.size()<<'\n';
  const auto retained=EqualizeOsdmTrackedV3(*rx,bits.size(),1,0,config);
  if(!retained) {std::cout<<"v3 failure: "<<retained.error().message<<'\n';return 0;}
  const auto decoded3=(*CreateDemodulator(ModulationScheme::kOsdm))->Demodulate(*retained,bits.size(),modulation);
  if(!decoded3)return 4;
  errors=0;for(std::size_t i=0;i<bits.size();++i)errors+=decoded3->bits()[i]!=bits[i];
  std::cout<<"retained_v3_errors="<<errors<<"/"<<bits.size()<<'\n';
}
