"""6 kHz reference study. No sea-trial receive waveform or absolute calibration is inferred."""
import gzip
import hashlib
from pathlib import Path
import subprocess
import tempfile

import h5py
import numpy as np
from scipy.signal.windows import tukey
from common import (P,ROOT,OLD,OUT,sha,dump,table,fit,nmse,real_wave,baseband,static_replay,response)

D=OUT/'green'
MAT=OLD/'datasets/raw/green.mat'
FS=P['delay_rate_hz']
L=P['taps']


def probe(n,b):
    t=np.arange(n)/FS
    return real_wave(tukey(n,.08)*np.exp(1j*np.pi*b*(t*t*FS/n-t)))


def vhash(v):
    return hashlib.sha256(v.astype('<f8').tobytes()).hexdigest()


def experiment(exe,idx,h,phase,snap,mode,signals):
    start=snap*2000
    hold=start+P['holdout_offset_samples']
    train,test=signals
    # Static reference freezes the initial phase rotation. Only the moving case
    # also warps time. In that case h0 is a diagnostic proxy, not an LTI truth.
    ref=h[snap]*np.exp(1j*phase[start])
    def replay(x,offset):
        if mode=='snapshot':
            return static_replay(x,ref)
        data=h.astype('<c16').tobytes()+phase.astype('<f8').tobytes()+x.astype('<f8').tobytes()
        y=subprocess.check_output([exe,str(offset),str(len(x))],input=data)
        return np.frombuffer(y,dtype='<f8')
    rx=replay(train,start)
    # The last zero of the replay API is padding, not a further convolution equation.
    est,it=fit(baseband(train),baseband(rx)[:-1],L,P['alpha'])
    predicted=static_replay(test,est)
    observed=replay(test,hold)
    end=hold+len(observed)//4
    if end-1>(len(h)-1)*2000 or start+len(rx)//4>hold:
        raise ValueError('Segment out of bounds or overlapping')
    row=dict(source='green_cir_replay',trial=idx,snapshot=snap,mode=mode,
             train_start=start,train_end=start+len(rx)//4,test_start=hold,test_end=end,
             phi_start_rad=phase[start],phi_last_rad=phase[end-1],iterations=it,
             reference_type='fixed' if mode=='snapshot' else 'initial_snapshot_proxy',
             tap_nmse_db=nmse(ref,est),band_nmse_db=nmse(response(ref),response(est)),
             prediction_nmse_db=nmse(observed,predicted),
             frozen_reference_prediction_db=nmse(observed,static_replay(test,ref)),
             train_rx_sha256=vhash(rx),test_rx_sha256=vhash(observed),
             prediction_sha256=vhash(predicted))
    if idx==0 and snap==18:
        np.savetxt(D/(mode+'_excerpt.csv'),np.c_[np.arange(720,1440),observed[720:1440],
            predicted[720:1440]],delimiter=',',header='passband_sample,rx,prediction',comments='',fmt=['%d','%.17g','%.17g'])
    return row,est,ref


def main():
    if sha(MAT)!=P['green_sha256']:
        raise ValueError('Green version mismatch')
    D.mkdir(exist_ok=True)
    signals=probe(P['train_samples'],P['probe_hz']),probe(P['holdout_samples'],-P['holdout_hz'])
    rows=[]
    recovered=[]
    platform=ROOT.parents[1]
    with tempfile.TemporaryDirectory() as tmp, h5py.File(MAT) as src:
        exe=Path(tmp)/'replay'
        subprocess.run(['g++','-O3','-std=c++23',f'-I{platform}/contracts/include',f'-I{platform}/phy',
            str(ROOT/'scripts/green_replay.cpp'),'-o',exe],check=True)
        info=dict(mat_sha256=P['green_sha256'],native_replay_sha256=sha(platform/'phy/internal/recorded_replay.hpp'),
                  adapter_sha256=sha(ROOT/'scripts/green_replay.cpp'),engine_sha256=sha(exe),
                  train_tx_sha256=vhash(signals[0]),test_tx_sha256=vhash(signals[1]),
                  carrier_hz=6000,band_hz=[4000,8000],representation='real 36 kHz, analytic envelope 9 kHz',
                  gain='library normalized, no post fit',delay='grid 0, absolute unknown',sodac_pair=None)
        # Read each compressed chunk once and keep only the registered trials.
        h=src['h_hat'][:,P['green_records_zero_based'],:]
        phi=src['phi_hat'][:,P['green_records_zero_based']]
        for col,i in enumerate(P['green_records_zero_based']):
            taps=h[:,col]['real']+1j*h[:,col]['imag']
            for snap in P['first_snapshots_zero_based']:
                for mode in ('snapshot','time_varying'):
                    r,est,ref=experiment(exe,i,taps,phi[:,col],snap,mode,signals)
                    rows.append(r)
                    recovered.append(est)
                    print(i,snap,mode,round(r['prediction_nmse_db'],3),flush=True)
                    if i==0 and snap==18:
                        np.savetxt(D/(mode+'_taps.csv'),np.c_[ref.real,ref.imag,est.real,est.imag],
                            fmt='%.17g',delimiter=',',header='reference_i,reference_q,estimate_i,estimate_q',comments='')
        # C-order by metrics.csv row, then delay. Keep original Green file out of Git.
        blob=np.asarray(recovered,dtype='<c16').tobytes()
        (D/'estimates.c128le.gz').write_bytes(gzip.compress(blob,mtime=0))
        table(D/'metrics.csv',rows)
        dump(D/'identity.json',info)


if __name__=='__main__':
    main()
