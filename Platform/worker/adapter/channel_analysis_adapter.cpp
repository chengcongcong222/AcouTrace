// Bounded offline observation tool. No ns-3, packet, decoder or Run is created.
#include <bit>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <nlohmann/json.hpp>
#include "internal/recorded_channel_analysis.hpp"

using nlohmann::json;
using namespace ns3_factory::phy::internal::recorded;

static std::vector<double> Read(const std::filesystem::path& file,std::size_t count) {
  if(count>40'000'000 || std::filesystem::is_symlink(file) || std::filesystem::file_size(file)!=count*8)
    throw std::invalid_argument("Invalid analysis binary");
  std::vector<std::uint64_t> raw(count);
  std::ifstream f(file,std::ios::binary);
  if(count && !f.read(reinterpret_cast<char*>(raw.data()),count*8)) throw std::invalid_argument("Short binary");
  std::vector<double> values; values.reserve(count);
  for(auto word:raw) {
    if constexpr(std::endian::native!=std::endian::little)word=std::byteswap(word);
    const auto v=std::bit_cast<double>(word);
    if(!std::isfinite(v)) throw std::invalid_argument("Nonfinite analysis sample");
    values.push_back(v);
  }
  return values;
}

static json Envelope(const std::vector<double>& data,std::size_t fs) {
  json points=json::array();
  const auto bins=std::min<std::size_t>(256,data.size());
  for(std::size_t b=0;b<bins;++b) {
    const auto lo=b*data.size()/bins, hi=(b+1)*data.size()/bins;
    double power=0; for(auto i=lo;i<hi;++i)power+=data[i]*data[i];
    points.push_back({(lo+hi-1)/2.0/fs,std::sqrt(power/(hi-lo))});
  }
  return points;
}

int main(int argc,char** argv) {
  try {
    if(argc!=2) throw std::invalid_argument("Expected validated asset directory");
    const std::filesystem::path dir(argv[1]);
    std::ifstream file(dir/"manifest.json"); const auto m=json::parse(file);
    std::string line; std::getline(std::cin,line);
    if(line.size()>4096) throw std::invalid_argument("Oversized request");
    const auto request=json::parse(line);
    const double start=request.at("start_time_s"), duration=request.at("duration_s");
    const auto preset=request.at("probe").get<std::string>();
    const auto snapshots=m.at("snapshots").get<std::size_t>(), taps=m.at("delay_taps").get<std::size_t>();
    if(!taps || snapshots<2 || snapshots>20'000'000/taps || !std::isfinite(start) ||
        !std::isfinite(duration) || start<0 || duration<=0 || duration>120 || start+duration>m.at("duration_s").get<double>() ||
        (preset!="None" && preset!="Chirp" && preset!="Tone")) throw std::invalid_argument("Analysis range or preset invalid");
    Channel c{m.at("fc"),m.at("fs_delay"),m.at("fs_time"),snapshots,taps,{},
      Read(dir/"phase.f64le",m.at("phase_count")),m.at("tracking")=="phi_hat",m.at("resample_up"),m.at("resample_down")};
    const auto values=Read(dir/"channel.f64le",2*snapshots*taps);
    for(std::size_t i=0;i<values.size();i+=2)c.coefficients.emplace_back(values[i],values[i+1]);
    const auto first=static_cast<std::size_t>(std::ceil(start*c.snapshot_rate_hz));
    auto last=std::min(snapshots-1,static_cast<std::size_t>(std::floor((start+duration)*c.snapshot_rate_hz)));
    if(!c.phase.empty())last=std::min(last,static_cast<std::size_t>(std::floor((c.phase.size()-1)/c.delay_rate_hz*c.snapshot_rate_hz)));
    if(first>last)throw std::invalid_argument("No complete snapshot in selected interval");
    const auto rows=std::min<std::size_t>(96,last-first+1), pad=(taps+9)/10, width=taps+2*pad;
    const auto columns=std::min<std::size_t>(160,width);
    std::vector<double> pdp(width),times,delays;
    std::vector<std::vector<double>> power_rows;
    for(std::size_t r=0;r<rows;++r) {
      const auto index=first+(rows==1?0:r*(last-first)/(rows-1));
      const auto h=UnpackNativeRow(c,index); times.push_back(index/c.snapshot_rate_hz);
      std::vector<double> bins(columns);
      for(std::size_t k=0;k<width;++k)pdp[k]+=std::norm(h[k])/rows;
      for(std::size_t b=0;b<columns;++b)
        for(auto k=b*width/columns;k<(b+1)*width/columns;++k)bins[b]=std::max(bins[b],std::norm(h[k]));
      power_rows.push_back(std::move(bins));
    }
    double peak=0; for(auto const& row:power_rows)for(auto v:row)peak=std::max(peak,v);
    const auto db=[peak](double p){return peak>0 && p>0?std::max(-60.,10*std::log10(p/peak)):-60.;};
    for(auto& row:power_rows)for(auto& v:row)v=db(v);
    json profile=json::array();
    for(std::size_t b=0;b<columns;++b) {
      const auto lo=b*width/columns,hi=(b+1)*width/columns;
      double p=0; for(auto k=lo;k<hi;++k)p+=pdp[k]/(hi-lo);
      delays.push_back((lo+hi-1)/2.0/c.delay_rate_hz*1000);
      profile.push_back({delays.back(),db(p)});
    }
    const auto total=std::accumulate(pdp.begin(),pdp.end(),0.0);
    double mean=0,variance=0;
    if(total>0) {
      for(std::size_t k=0;k<width;++k)mean+=pdp[k]*(k/c.delay_rate_hz)/total;
      for(std::size_t k=0;k<width;++k)variance+=pdp[k]*std::pow(k/c.delay_rate_hz-mean,2)/total;
    }
    json result{{"schema","recorded-analysis-v1"},{"time_s",times},{"delay_ms",delays},
      {"power_db",power_rows},{"power_delay_profile",profile},{"sampled_snapshots",rows},
      {"native_snapshots",last-first+1},{"delay_buffer_ms",pad/c.delay_rate_hz*1000},
      {"has_energy",total>0},{"rms_delay_spread_ms",total>0?json(std::sqrt(variance)*1000):json(nullptr)},
      {"mean_delay_ms",total>0?json(mean*1000):json(nullptr)},{"probe",nullptr}};
    if(preset!="None") {
      const auto fs=static_cast<std::size_t>(std::ceil(4*c.carrier_hz));
      const double seconds=.2, band=std::min(m.at("usable_bandwidth_hz").get<double>()*.8,c.carrier_hz);
      if(fs>200'000)throw std::invalid_argument("Probe sample budget exceeded");
      std::vector<double> input(static_cast<std::size_t>(std::ceil((seconds+.1)*fs)));
      for(std::size_t i=0;i<static_cast<std::size_t>(seconds*fs);++i) {
        const auto t=i/static_cast<double>(fs);
        const auto frequency=preset=="Chirp"?c.carrier_hz-band/2+band*t/(2*seconds):c.carrier_hz;
        const auto envelope=std::pow(std::sin(std::numbers::pi*t/seconds),2);
        input[static_cast<std::size_t>(.05*fs)+i]=envelope*std::cos(2*std::numbers::pi*frequency*t);
      }
      const auto offset=static_cast<std::size_t>(std::floor(start*c.delay_rate_hz));
      const auto output=Replay(c,input,fs,offset);
      if(!output)throw std::invalid_argument(output.error().message);
      result["probe"]={{"preset",preset},{"sample_rate_hz",fs},{"carrier_hz",c.carrier_hz},
        {"nominal_sweep_bandwidth_hz",preset=="Chirp"?band:0.0},{"duration_s",seconds},
        {"recording_start_s",offset/c.delay_rate_hz},{"input_envelope",Envelope(input,fs)},
        {"output_envelope",Envelope(*output,fs)},{"noise","None"}};
    }
    std::cout<<result.dump()<<'\n'; return 0;
  } catch(std::exception const& error) {std::cerr<<error.what()<<'\n';return 2;}
}
