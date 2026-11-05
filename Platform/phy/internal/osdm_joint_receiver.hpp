#pragma once
#include "osdm_receiver.hpp"

namespace ns3_factory::phy::internal {
// Experimental receiver v4, preserving the v1 transmitted frame. Joint local
// phase / CIR updates with weak-path retention and a training-anchored ridge.
// Not the paper's full protected-pilot/turbo modem and not a zero-BER claim.
// Only received samples, public preamble, and hard receiver decisions enter.
[[nodiscard]] inline auto EqualizeOsdmJointV4(
    const WaveformBuffer& received, std::size_t bit_count, double amplitude,
    double noise_power, const OsdmConfig& config,
    OsdmReceptionFailure* failure = nullptr) -> Result<WaveformBuffer> {
  if(failure) *failure = OsdmReceptionFailure::kNone;
  auto reject = [&](OsdmReceptionFailure why, const char* message) -> Result<WaveformBuffer> {
    if(failure) *failure = why;
    return std::unexpected(Error{ErrorCode::kFailedPrecondition,message});
  };
  auto valid = ValidateOsdmConfig(config);
  if(!valid) return std::unexpected(valid.error());
  if(!std::isfinite(amplitude) || amplitude <= 0 || !std::isfinite(noise_power) || noise_power < 0)
    return std::unexpected(Error{ErrorCode::kInvalidArgument,"Invalid joint receiver power"});
  auto blocks = OsdmDataBlockCount(bit_count,config), total = OsdmModulatedSampleCount(bit_count,config);
  if(!blocks) return std::unexpected(blocks.error());
  if(!total) return std::unexpected(total.error());
  if(received.sample_count() < *total)
    return reject(OsdmReceptionFailure::kTruncatedFrame,"Joint receiver frame is truncated");
  const auto n=config.block_length_symbols, cp=config.cyclic_prefix_samples, stride=n+cp;
  auto detected=SynchronizeAndEstimateOsdmChannel(received,amplitude,config,failure);
  if(!detected) return std::unexpected(detected.error());
  const auto body=std::max(cp,detected->training_body_start_sample>cp/2 ? detected->training_body_start_sample-cp/2 : cp);
  const auto offset=body-cp;
  if(offset>received.sample_count()-*total)
    return reject(OsdmReceptionFailure::kTruncatedFrame,"Joint receiver timing exceeds frame");
  std::vector<double> omega(*blocks+1);
  for(std::size_t b=0;b<omega.size();++b) {
    std::complex<double> cross{};double left=0,right=0;
    for(auto j=5*cp/8;j<cp;++j) {
      const auto a=received.samples()[offset+b*stride+j],z=received.samples()[offset+b*stride+j+n];
      cross+=std::conj(a)*z;left+=std::norm(a);right+=std::norm(z);
    }
    if(left<=0 || right<=0 || std::abs(cross)<.25*std::sqrt(left*right))
      return reject(OsdmReceptionFailure::kSynchronization,"Joint receiver CP did not lock");
    auto angle=std::arg(cross);
    if(b) angle=omega[b-1]*n+std::remainder(angle-omega[b-1]*n,2*std::numbers::pi);
    omega[b]=angle/n;
  }
  std::vector<std::complex<double>> y(received.samples().begin(),received.samples().end());
  double phase=0;
  for(std::size_t i=0;i<y.size();++i) {
    const auto p=std::clamp((static_cast<double>(i)-offset-13.0*cp/16.0-n/2.0)/stride,0.,static_cast<double>(omega.size()-1));
    auto lo=static_cast<std::size_t>(p),hi=std::min(lo+1,omega.size()-1);
    phase+=omega[lo]+(p-lo)*(omega[hi]-omega[lo]);y[i]*=std::polar(1.,-phase);
  }
  auto pilot=BuildOsdmTrainingSequence(config,amplitude);
  if(!pilot) return std::unexpected(pilot.error());
  std::vector<std::complex<double>> H(y.begin()+body,y.begin()+body+n);
  (void)TransformRadix2(H,false);(void)TransformRadix2(*pilot,false);
  double power=0;
  for(std::size_t i=0;i<n;++i){H[i]/=(*pilot)[i];power+=std::norm(H[i])/n;}
  if(!(power>0) || !std::isfinite(power)) return reject(OsdmReceptionFailure::kNoEnergy,"Joint receiver has no energy");
  auto weak=H;(void)TransformRadix2(weak,true);
  double peak=0;for(auto h:weak)peak=std::max(peak,std::abs(h));
  std::vector<std::size_t> taps;
  for(std::size_t i=0;i<std::min(cp+1,n);++i)if(std::abs(weak[i])>=.02*peak)taps.push_back(i);
  std::stable_sort(taps.begin(),taps.end(),[&](auto a,auto b){return std::norm(weak[a])>std::norm(weak[b]);});
  if(taps.size()>80)taps.resize(80);
  std::sort(taps.begin(),taps.end());
  if(taps.empty())return reject(OsdmReceptionFailure::kSynchronization,"Joint receiver delay exceeds CP");
  for(auto t:taps)weak[t]={};auto weakH=weak;(void)TransformRadix2(weakH,false);
  const auto floor=std::max(power*.001,noise_power/(amplitude*amplitude));
  std::vector<std::complex<double>> output(*total);
  for(std::size_t b=0;b<*blocks;++b) {
    const auto start=body+(b+1)*stride;
    std::vector<double> theta(n,0.);
    auto prior=H;(void)TransformRadix2(prior,true);
    std::vector<std::complex<double>> z(n);
    for(unsigned it=0;it<20;++it) {
      std::vector<std::complex<double>> Y(n);
      for(std::size_t i=0;i<n;++i)Y[i]=y[start+i]*std::polar(1.,-theta[i]);
      (void)TransformRadix2(Y,false);
      for(std::size_t i=0;i<n;++i)z[i]=Y[i]*std::conj(H[i])/(std::norm(H[i])+floor);
      (void)TransformRadix2(z,true);
      auto d=OsdmInverseBlock(z,config);if(!d)return std::unexpected(d.error());
      const auto a=amplitude/(config.constellation==OsdmConstellation::kQpsk?std::sqrt(2.):1.);
      for(auto& s:*d)s={s.real()>=0?a:-a,config.constellation==OsdmConstellation::kQpsk?(s.imag()>=0?a:-a):0};
      auto x=OsdmForwardBlock(*d,config);if(!x)return std::unexpected(x.error());
      auto X=*x;(void)TransformRadix2(X,false);
      std::vector<std::complex<double>> autoc(n),cross(n);
      for(std::size_t i=0;i<n;++i){autoc[i]=std::norm(X[i]);cross[i]=std::conj(X[i])*(Y[i]-weakH[i]*X[i]);}
      (void)TransformRadix2(autoc,true);(void)TransformRadix2(cross,true);
      auto k=taps.size();const auto ridge=.02*autoc[0].real();
      std::vector<std::vector<std::complex<double>>> A(k,std::vector<std::complex<double>>(k+1));
      for(std::size_t j=0;j<k;++j){for(std::size_t l=0;l<k;++l)A[j][l]=autoc[(taps[j]+n-taps[l])%n];A[j][j]+=ridge;A[j][k]=cross[taps[j]]+ridge*prior[taps[j]];}
      for(std::size_t j=0;j<k;++j){auto pivot=j;for(auto l=j+1;l<k;++l)if(std::abs(A[l][j])>std::abs(A[pivot][j]))pivot=l;
        std::swap(A[j],A[pivot]);if(std::abs(A[j][j])<std::numeric_limits<double>::min())return reject(OsdmReceptionFailure::kSynchronization,"Singular joint channel fit");
        for(auto l=j+1;l<k;++l){const auto f=A[l][j]/A[j][j];for(auto q=j;q<=k;++q)A[l][q]-=f*A[j][q];}}
      H=weak;
      for(std::size_t j=k;j-- >0;){auto v=A[j][k];for(auto l=j+1;l<k;++l)v-=A[j][l]*H[taps[l]];H[taps[j]]=v/A[j][j];}
      (void)TransformRadix2(H,false);
      auto predicted=X;for(std::size_t i=0;i<n;++i)predicted[i]*=H[i];(void)TransformRadix2(predicted,true);
      std::vector<std::complex<double>> phase_cross(n);
      for(std::size_t i=0;i<n;++i)phase_cross[i]=y[start+i]*std::conj(predicted[i]);
      const auto sigma=12.0*n/256.;const int radius=static_cast<int>(4*sigma+.5);
      double previous=0;
      for(std::size_t i=0;i<n;++i){std::complex<double> smoothed{};
        for(int j=-radius;j<=radius;++j){const auto at=std::clamp(static_cast<long long>(i)+j,0LL,static_cast<long long>(n-1));smoothed+=phase_cross[at]*std::exp(-.5*j*j/(sigma*sigma));}
        auto angle=std::arg(smoothed);if(i)angle=previous+std::remainder(angle-previous,2*std::numbers::pi);previous=angle;
        theta[i]=.5*theta[i]+.5*angle;
      }
    }
    for(std::size_t i=0;i<n;++i)z[i]=y[start+i]*std::polar(1.,-theta[i]);
    (void)TransformRadix2(z,false);for(std::size_t i=0;i<n;++i)z[i]=z[i]*std::conj(H[i])/(std::norm(H[i])+floor);
    (void)TransformRadix2(z,true);
    std::copy(z.begin(),z.end(),output.begin()+(b+1)*stride+cp);
  }
  return WaveformBuffer::Create(received.sample_rate_hz(),std::move(output));
}
} // namespace ns3_factory::phy::internal
