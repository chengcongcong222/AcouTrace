#include <iostream>
#include "internal/modulation.hpp"
#include "internal/channel_processor.hpp"
#include "internal/osdm_tracked_receiver.hpp"
#include "internal/osdm_joint_receiver.hpp"
using namespace ns3_factory::phy::internal;

int main() {
  OsdmConfig config{256,16,128,OsdmConstellation::kQpsk,true,.05,256,2};
  std::vector<std::uint8_t> bits(1504);
  std::uint32_t state = 179;
  for(auto& bit : bits) {state = state * 1664525U + 1013904223U; bit = state >> 31;}
  auto source = BitFrame::Create(bits);
  ModulationConfig modulation{ModulationScheme::kOsdm,3000,3000,1,13000,0,config};
  auto modulator = CreateModulator(ModulationScheme::kOsdm);
  auto demodulator = CreateDemodulator(ModulationScheme::kOsdm);
  auto tx = (*modulator)->Modulate(*source,modulation);
  if(!tx) return 1;
  for(const double frequency : {0., -3., 1.5}) {
    const std::vector<MultipathTap> taps{{0,std::polar(.9,.8)}, {12./3000,std::polar(.15,-.4)}};
    auto channel = ApplyMultipath(*tx,taps);
    if(!channel) return 2;
    std::vector<std::complex<double>> samples(channel->samples().begin(),channel->samples().end());
    for(std::size_t i=0;i<samples.size();++i)
      samples[i] *= std::polar(1., 2*std::numbers::pi*frequency*i/3000);
    auto rx = WaveformBuffer::Create(3000,samples);
    auto equalized = EqualizeOsdmTrackedV2(*rx,bits.size(),1,0,config);
    if(!equalized) {std::cerr<<equalized.error().message;return 3;}
    auto decoded = (*demodulator)->Demodulate(*equalized,bits.size(),modulation);
    if(!decoded || *decoded != *source) {std::cerr<<"roundtrip frequency "<<frequency;return 4;}
    auto repeated = EqualizeOsdmTrackedV2(*rx,bits.size(),1,0,config);
    if(!repeated || *repeated != *equalized) return 5;
    auto retained = EqualizeOsdmTrackedV3(*rx,bits.size(),1,0,config);
    if(!retained) return 9;
    auto decoded_v3 = (*demodulator)->Demodulate(*retained,bits.size(),modulation);
    if(!decoded_v3 || *decoded_v3 != *source) return 10;
    auto joint = EqualizeOsdmJointV4(*rx,bits.size(),1,0,config);
    if(!joint) {std::cerr<<joint.error().message;return 12;}
    auto decoded_v4 = (*demodulator)->Demodulate(*joint,bits.size(),modulation);
    if(!decoded_v4 || *decoded_v4 != *source) return 13;
    auto joint_repeat = EqualizeOsdmJointV4(*rx,bits.size(),1,0,config);
    if(!joint_repeat || *joint_repeat != *joint) return 14;
  }
  OsdmReceptionFailure failure;
  auto zero = WaveformBuffer::Create(3000,std::vector<std::complex<double>>(tx->sample_count()));
  if(EqualizeOsdmTrackedV2(*zero,bits.size(),1,0,config,&failure) ||
      failure != OsdmReceptionFailure::kSynchronization) return 6;
  if(EqualizeOsdmTrackedV3(*zero,bits.size(),1,0,config,&failure)) return 11;
  if(EqualizeOsdmJointV4(*zero,bits.size(),1,0,config,&failure)) return 15;
  auto short_frame = WaveformBuffer::Create(3000,std::vector<std::complex<double>>(32,{1,0}));
  if(EqualizeOsdmTrackedV2(*short_frame,bits.size(),1,0,config,&failure) ||
      failure != OsdmReceptionFailure::kTruncatedFrame) return 7;
  if(EqualizeOsdmJointV4(*short_frame,bits.size(),1,0,config,&failure) ||
      failure != OsdmReceptionFailure::kTruncatedFrame) return 16;
  config.receiver_version = 99;
  if(ValidateOsdmConfig(config)) return 8;
  std::cout<<"Tracked receiver static/multipath/frequency/determinism/negative controls passed\n";
}
