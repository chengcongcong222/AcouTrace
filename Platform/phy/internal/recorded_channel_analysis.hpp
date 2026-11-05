#pragma once
// Read-only analysis, never a receiver or a Runtime channel query.
#include "recorded_replay.hpp"

namespace ns3_factory::phy::internal::recorded {
// Uniform PCHIP, matching scipy.interpolate.PchipInterpolator (including the
// one-sided endpoint derivative). Only interpolation inside coverage is used.
inline double PhaseAt(std::span<const double> y, double sample) {
  if(y.empty()) return 0;
  if(y.size() < 2 || !std::isfinite(sample) || sample < 0 || sample > y.size()-1)
    throw std::invalid_argument("Analysis phase outside coverage");
  const auto slope = [&](std::size_t i) { return y[i+1]-y[i]; };
  const auto edge = [](double a, double b) {
    auto d = (3*a-b)/2;
    if(d*a <= 0) return 0.0;
    if(a*b < 0 && std::abs(d)>3*std::abs(a)) d=3*a;
    return d;
  };
  const auto derivative = [&](std::size_t i) {
    if(y.size()==2) return slope(0);
    if(i==0) return edge(slope(0),slope(1));
    if(i==y.size()-1) return edge(slope(i-1),slope(i-2));
    const auto a=slope(i-1), b=slope(i);
    return a*b<=0 ? 0.0 : 2*a*b/(a+b);
  };
  const auto i=std::min(static_cast<std::size_t>(sample),y.size()-2);
  const auto t=sample-i, t2=t*t, t3=t2*t;
  return (2*t3-3*t2+1)*y[i]+(t3-2*t2+t)*derivative(i)+
      (-2*t3+3*t2)*y[i+1]+(t3-t2)*derivative(i+1);
}

// At native snapshot times resample_poly(fs_time/fs_time) is the identity.
// This avoids inventing additional temporal resolution. A UI may select rows
// but cannot claim its metrics describe unsampled times.
inline std::vector<Complex> UnpackNativeRow(const Channel& c, std::size_t t) {
  if(t>=c.snapshots || !c.delay_taps || c.coefficients.size()!=c.snapshots*c.delay_taps ||
      !(c.snapshot_rate_hz>0) || !(c.delay_rate_hz>0) || !(c.carrier_hz>0) ||
      !c.resample_up || !c.resample_down)
    throw std::invalid_argument("Invalid analysis channel");
  const auto pad=(c.delay_taps+9)/10;
  std::vector<Complex> row(c.delay_taps+2*pad);
  const auto time=t/c.snapshot_rate_hz;
  const auto tracked=PhaseAt(c.phase,time*c.delay_rate_hz);
  const auto ramp=(static_cast<double>(c.resample_down)/c.resample_up-1)*
      2*std::numbers::pi*c.carrier_hz*time;
  const auto phase=tracked+ramp;
  for(std::size_t k=0;k<c.delay_taps;++k)
    row[pad+k]=c.coefficients[t*c.delay_taps+k]*std::polar(1.0,phase);
  if(c.delay_tracking || c.resample_up!=c.resample_down) {
    const auto drift=((c.delay_tracking?tracked:0)+ramp)/(2*std::numbers::pi*c.carrier_hz);
    const Spline spline(row,1/c.delay_rate_hz);
    for(std::size_t k=0;k<row.size();++k) row[k]=spline.At(k/c.delay_rate_hz+drift);
  }
  return row;
}
} // namespace ns3_factory::phy::internal::recorded
