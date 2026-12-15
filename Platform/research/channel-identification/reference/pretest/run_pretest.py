"""Reproducible synthetic FIR pretest, not a BELLHOP or field measurement run.
Requires Python 3, numpy, scipy, matplotlib (figures optional for the estimator).
All arrays are complex baseband, first arrival removed; noise is added once at RX.
"""
from pathlib import Path
import csv, json, hashlib
import numpy as np
from scipy.linalg import convolution_matrix, qr, solve_triangular
from scipy.signal.windows import tukey
from scipy.signal import fftconvolve

ROOT=Path(__file__).resolve().parent
FS=4000; FC=25000; B=2000; T=.256; L=96; ALPHA=.005
SNR_DB=[0,5,10,20,30]; SEEDS=[20261215+i for i in range(5)]

def fit_ridge(s,r,L,alpha=ALPHA):
    """Linear (full) convolution, aligned first-arrival convention; return complex CIR."""
    A=convolution_matrix(np.asarray(s),L,mode='full')
    if len(r)!=A.shape[0]: raise ValueError('RX length must be len(TX)+L-1; align and retain tail')
    lam=alpha*float(np.vdot(s,s).real)
    aug=np.vstack([A,np.sqrt(lam)*np.eye(L)])
    Q,R=qr(aug,mode='economic')
    h=solve_triangular(R,Q.conj().T@np.r_[r,np.zeros(L,dtype=complex)])
    return h

def main():
    n=np.arange(round(T*FS)); t=n/FS
    s=tukey(len(t),.1)*np.exp(2j*np.pi*((-B/2)*t+(B/T)*t*t/2))
    # Different held-out waveform: down chirp, shortened/shifted sweep, never used in fitting.
    tv=np.arange(800)/FS; Tv=len(tv)/FS; bv=1400
    v=tukey(len(tv),.2)*np.exp(2j*np.pi*((bv/2)*tv-(bv/Tv)*tv*tv/2+.17))
    h=np.zeros(L,complex)
    delays=np.array([0,10,24,52,76]); h[delays]=np.array([1,.53,.35,.22,.13])*np.exp(1j*np.array([0,.8,-1.4,2.3,-.4]))
    y=np.convolve(s,h); v0=np.convolve(v,h); A=convolution_matrix(s,L,mode='full'); en=np.vdot(s,s).real
    Q,R=qr(np.vstack([A,np.sqrt(ALPHA*en)*np.eye(L)]),mode='economic')
    f=np.fft.fftshift(np.fft.fftfreq(4096,1/FS)); use=np.abs(f)<=800
    H=lambda x:np.fft.fftshift(np.fft.fft(x,4096))
    err=lambda a,b:10*np.log10(max(np.vdot(a-b,a-b).real/np.vdot(b,b).real,1e-30))
    H0=H(h); rows=[]; example=None
    for snr in SNR_DB:
      for seed in SEEDS:
        rng=np.random.default_rng(seed); sigma2=np.mean(np.abs(y)**2)*10**(-snr/10)
        w=np.sqrt(sigma2/2)*(rng.standard_normal(y.size)+1j*rng.standard_normal(y.size)); r=y+w
        hh=solve_triangular(R,Q.conj().T@np.r_[r,np.zeros(L,dtype=complex)])
        mf=A.conj().T@r/en
        for method,est in [('matched_filter',mf),('ridge',hh)]:
          rows.append(dict(snr_db=snr,seed=seed,method=method,inband_nmse_db=float(err(H(est)[use],H0[use])),holdout_nmse_db=float(err(np.convolve(v,est),v0))))
        if snr==20 and seed==SEEDS[0]: example=(r,hh,mf,np.convolve(v,hh))
    with (ROOT/'metrics.csv').open('w',newline='') as fp:
      wr=csv.DictWriter(fp,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
    summary=[]
    for snr in SNR_DB:
      for method in ('matched_filter','ridge'):
        rr=[a for a in rows if a['snr_db']==snr and a['method']==method];summary.append({'snr_db':snr,'method':method,**{k:float(np.median([a[k] for a in rr])) for k in ['inband_nmse_db','holdout_nmse_db']}})
    (ROOT/'summary.json').write_text(json.dumps(summary,indent=2))
    r,hh,mf,vhat=example
    assert np.max(np.abs(fit_ridge(s,r,L)-hh))<1e-9
    np.savez_compressed(ROOT/'example_20dB.npz',tx=s,rx=r,rx_clean=y,h_reference=h,h_estimated=hh,h_matched_filter=mf,holdout_tx=v,holdout_reference=v0,holdout_estimated=vhat,fs_hz=FS,fc_hz=FC)
    # Format is a proposed interchange schema, not a claim of native platform importability.
    asset={'schema':'channel-identification-prototype/v1','asset_id':'synthetic-fir-pretest-20dB','source_kind':'synthetic_fir_pretest','measurement_status':'synthetic_only','fc_hz':FC,'sample_rate_hz':FS,'identified_band_hz':[FC-800,FC+800],'probe_band_hz':[FC-B/2,FC+B/2],'representation':'complex_baseband_fir','delay_reference':'relative_to_first_arrival','first_arrival_s':None,'absolute_gain_calibrated':False,'amplitude_unit':'relative_normalized','noise_embedded':False,'support_samples':L,'method':'ridge_augmented_qr','alpha':ALPHA,'training_snr_db':20,'seed':SEEDS[0],'taps_re_im':[[float(z.real),float(z.imag)] for z in hh],'publication_status':'prototype_not_native_import','bound_link':None}
    (ROOT/'example_channel_asset.json').write_text(json.dumps(asset,indent=2))
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.alpha':.22})
    fig,ax=plt.subplots(1,2,figsize=(8,3.1));
    ax[0].plot(f[use]/1000,20*np.log10(np.maximum(abs(H0[use]),1e-6)),label='Reference',color='#334155',lw=1.5)
    ax[0].plot(f[use]/1000,20*np.log10(np.maximum(abs(H(hh)[use]),1e-6)),label='Estimated',color='#288344',lw=1.2,ls='--');ax[0].set(xlabel='Baseband frequency / kHz',ylabel='Magnitude / dB',title='(a) In-band response (20 dB)');ax[0].legend(fontsize=8,frameon=False)
    t2=np.arange(len(v0))/FS*1000; idx=(t2>=15)&(t2<=35)
    ax[1].plot(t2[idx],v0.real[idx],color='#334155',lw=1.5,label='Reference');ax[1].plot(t2[idx],vhat.real[idx],color='#e58619',lw=1.2,ls='--',label='Reconstructed');ax[1].set(xlabel='Relative time / ms',ylabel='Real component',title='(b) Held-out waveform (excerpt)');ax[1].legend(fontsize=8,frameon=False)
    fig.tight_layout();fig.savefig(ROOT/'pretest_response.png',dpi=400,bbox_inches='tight');plt.close(fig)
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
