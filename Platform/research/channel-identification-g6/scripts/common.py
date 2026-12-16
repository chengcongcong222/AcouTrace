import csv
import hashlib
import json
import numpy as np
from pathlib import Path
from scipy.signal import fftconvolve, resample_poly
from scipy.sparse.linalg import LinearOperator, lsmr

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT.parent/'channel-identification'
OUT=ROOT/'results'
P=json.loads((ROOT/'configs/design.json').read_text())


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n')


def table(path,rows):
    with path.open('w',newline='') as f:
        c=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        c.writeheader()
        c.writerows(rows)


def nmse(ref,estimate):
    if ref.shape!=estimate.shape or not np.isfinite(estimate).all() or not np.vdot(ref,ref).real>0:
        raise ValueError('Missing support or invalid values')
    return 20*np.log10(max(1e-15,np.linalg.norm(estimate-ref)/np.linalg.norm(ref)))


def fit(x,y,length,alpha):
    if len(y)!=len(x)+length-1:
        raise ValueError('Missing pilot or tail')
    a=LinearOperator((len(y),length),dtype=complex,
                     matvec=lambda v:fftconvolve(x,v),
                     rmatvec=lambda v:fftconvolve(v,x[::-1].conj(),'valid'))
    r=lsmr(a,y,damp=np.sqrt(alpha*np.vdot(x,x).real),atol=1e-10,btol=1e-10,maxiter=500)
    if r[1] not in (1,2):
        raise ArithmeticError(f'LSMR failed {r[1]}')
    return r[0],r[2]


def carrier(n):
    return np.exp(2j*np.pi*P['carrier_hz']*np.arange(n)/P['real_passband_hz'])


def baseband(x):
    return 2*resample_poly(x*carrier(len(x)).conj(),1,4)


def real_wave(x):
    up=resample_poly(x,4,1)
    return np.real(up*carrier(len(up)))


def static_replay(x,h):
    # Same final zero and real passband conversion as recorded::Replay.
    return real_wave(np.r_[fftconvolve(baseband(x),h),0j])


def response(h,rate=9000):
    # Two-Hz bins, common physical frequencies even when rates differ.
    n=rate//2
    if len(h)>n:
        raise ValueError('FFT would truncate the signal')
    return np.fft.fft(h,n)[np.arange(-1000,1001)]
