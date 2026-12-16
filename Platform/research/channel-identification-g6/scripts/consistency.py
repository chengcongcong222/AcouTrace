"""Controlled delay-grid, trigger, gain and window comparisons. No runtime changes."""
import numpy as np
from scipy.signal import correlate, fftconvolve, firwin, resample_poly
from scipy.signal.windows import tukey
from common import OUT, OLD, P, table, response, nmse
from plot_base import figure,save,green,orange,ink

D=OUT/'consistency'
KNOWN=OLD/'results/known'
FIR=firwin(865,1/9,window=('kaiser',10))


def sweep(fs,sign=-1):
    t=np.arange(fs*3//5)/fs
    return tukey(len(t),.15)*np.exp(sign*2j*np.pi*(-1800*t+3000*t*t))


def change(x,impulse=False):
    # Waveform samples interpolate directly. A discrete spike represents integrated gain.
    return resample_poly(x,8,9,window=FIR)*(9/8 if impulse else 1)


def grid(h):
    fractions=np.zeros_like(h)
    fractions[19]=.71*np.exp(.84j)
    for name,taps in [('fractional',fractions),('green',h)]:
        padded=np.pad(taps,144)
        target=response(padded)
        truth=change(fftconvolve(padded,sweep(9000)))
        for normalize in (False,True):
            mapped=change(padded,normalize)
            y=fftconvolve(mapped,sweep(8000))
            ratio=response(mapped,8000)/target
            freq=np.arange(-2000,2001,2)
            yield dict(case=name,gain_correction=normalize,origin_ms=-16,
                       target_bin=19*8/9 if name=='fractional' else '',
                       inferred_bin=(-8000*np.polyfit(freq,np.unwrap(np.angle(response(mapped,8000))),1)[0]/
                                     (2*np.pi)-128 if name=='fractional' else ''),
                       response_nmse_db=nmse(target,response(mapped,8000)),
                       median_gain_error_db=np.median(20*np.log10(abs(ratio))),
                       max_phase_error_rad=np.max(abs(np.angle(ratio))),
                       convolution_nmse_db=nmse(truth,np.r_[y,0j]))


def synchronize(pilot,record):
    if len(record)<len(pilot) or not np.any(record):
        raise ValueError('missing record')
    return int(np.argmax(abs(correlate(record,pilot,mode='valid',method='fft'))))


def sync(h):
    rng=np.random.default_rng(P['sync_seed'])
    x=sweep(9000,1)
    for name,taps in [('direct',np.array([.32+.47j])),('green',h)]:
        y=fftconvolve(x,taps)
        center=synchronize(x,np.pad(y,(0,900)))
        for delay in P['sync_offsets_samples']:
            z=np.pad(y,(delay,900-delay))
            for snr in P['sync_snr_db']:
                std=np.sqrt(np.mean(abs(y)**2)*10**(-snr/10)/2)
                k=synchronize(x,z+std*(rng.standard_normal(len(z))+1j*rng.standard_normal(len(z))))
                yield dict(case=name,injected=delay,snr_db=snr,measured=k,raw_error_samples=k-delay,
                           clean_peak_samples=center,relative_error_samples=k-center-delay)


def windows():
    _,a,b,c,d=np.loadtxt(KNOWN/'cir.csv',delimiter=',',skiprows=1).T
    ref=a+1j*b
    for name,h in [('reference',ref),('estimate',c+1j*d)]:
        energy=np.cumsum(abs(h)**2)
        for level in P['energy_fractions']:
            end=int(np.searchsorted(energy,level*energy[-1])) if level<1 else int(np.flatnonzero(h)[-1])
            short=h.copy()
            short[end+1:]=0
            budget=1520000000+39059162+end*125000+250000000
            row=dict(asset=name,fraction=level,last_bin=end,tail_ms=end/8,
                     omitted_energy_percent=100*(1-energy[end]/energy[-1]),
                     guarded_budget_ns=budget,slot_slack_ns=2000000000-budget,
                     response_vs_full_db=nmse(response(h,8000),response(short,8000)),
                     response_vs_reference_db=nmse(response(ref,8000),response(short,8000)))
            for wave in ('down','bfsk'):
                _,i,q,r,s,*_=np.loadtxt(KNOWN/f'{wave}.csv',delimiter=',',skiprows=1).T
                x=(i+1j*q)[:-127]
                assert nmse(r+1j*s,fftconvolve(x,ref)) < -200
                y=fftconvolve(x,short)
                row[wave+'_vs_full_db']=nmse(fftconvolve(x,h),y)
                row[wave+'_vs_reference_db']=nmse(r+1j*s,y)
            yield row


def gain():
    x=sweep(8000)
    x/=np.sqrt(np.mean(abs(x)**2))
    for label in ('reference','estimate'):
        h=np.fromfile(OLD/f'assets/ci-5m-60m-{label}/1/taps.c128le',dtype='<c16')
        for normalize in (False,True):
            a=h/np.linalg.norm(h) if normalize else h
            for sl in (100,120):
                pressure=10**(sl/20)
                out=fftconvolve(x*pressure,a)
                ratio=np.vdot(fftconvolve(x,h),out)/np.vdot(fftconvolve(x,h),fftconvolve(x,h))
                yield dict(case=label,unit_norm=normalize,sl_db=sl,tx_rms_microPa=pressure,
                           rx_mean_square_microPa2=np.mean(abs(out)**2),
                           excess_gain_db=20*np.log10(abs(ratio)/pressure),
                           phase_shift_rad=np.angle(ratio))


def plots(sync_rows,w):
    fig,axes=figure(1,2,72)
    for label,color in [('direct',green),('green',orange)]:
        data=[r for r in sync_rows if r['case']==label]
        axes[0].plot(range(1,10),[r['raw_error_samples'] for r in data],'o-',color=color,
                     label='单径' if label=='direct' else 'Green')
    axes[0].set(xlabel='试验序号',ylabel='相对注入时刻的偏差 / 样点',title='相关峰同步')
    axes[0].legend(loc='center right')
    rows=[r for r in w if r['asset']=='estimate']
    ax=axes[1]
    ax.bar(range(4),[r['tail_ms'] for r in rows],width=.5,color=green)
    ax.set(xticks=range(4),xticklabels=['99','99.9','99.99','100'],ylim=(0,18),
           xlabel='累计能量门槛 / %',ylabel='拖尾 / ms',title='反演信道 · 有效时窗')
    other=ax.twinx()
    other.grid(False)
    other.plot(range(4),[r['down_vs_reference_db'] for r in rows],'o-',color=orange)
    other.set_ylabel('下扫频 NMSE / dB',color=orange)
    save(fig,'window-sync')


if __name__=='__main__':
    D.mkdir(exist_ok=True)
    a,b,*_=np.loadtxt(OUT/'green/snapshot_taps.csv',delimiter=',',skiprows=1).T
    h=a+1j*b
    s,w=list(sync(h)),list(windows())
    for path,records in [('grid',list(grid(h))),('sync',s),('window',w),('gain',list(gain()))]:
        table(D/f'{path}.csv',records)
    plots(s,w)
