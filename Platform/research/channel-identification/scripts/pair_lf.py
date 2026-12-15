"""Generate correlation candidates only. Never certifies a Green match or publishes a real asset."""
import argparse
import math
from fractions import Fraction

import numpy as np
from scipy.io import wavfile
from scipy.signal import correlate, resample_poly

from inventory import ROOT, RAW, PROBES, inspect, table


def locate(tx, fs, rx, rate):
    if fs <= 0 or rate != 96000 or min(fs,rate) < 2*8250:
        raise ValueError('Incompatible LF sampling')
    ratio = Fraction(rate,fs)
    x = resample_poly(tx,ratio.numerator,ratio.denominator)
    if not np.isfinite(x).all() or not np.isfinite(rx).all() or len(x)>len(rx):
        raise ValueError('Invalid time coverage')
    e = np.dot(x,x)
    if e <= 0:
        raise ValueError('Silent probe')
    cc = correlate(rx,x,mode='valid',method='fft')
    k = int(np.argmax(abs(cc)))
    w = rx[k:k+len(x)]
    if np.dot(w,w) <= 0:
        raise ValueError('Silent recording')
    # Include signed polarity. Do not align by the held-out prediction residual.
    q = cc[k]/math.sqrt(e*np.dot(w,w))
    return dict(ratio=str(ratio), peak_start=k, peak_end=k+len(x), signed_corr=float(q),
                guard_start=max(0,k-rate//2), guard_end=min(len(rx),k+len(x)+rate//2),
                absolute_arrival='UNKNOWN', decision='CANDIDATE_REVIEW_REQUIRED')


def read(filename):
    meta = inspect(filename)
    if meta['state'] != 'HEADER_OK_UNPAIRED':
        raise ValueError(filename+' '+meta['state'])
    rate,x = wavfile.read(RAW/filename)
    if x.dtype.kind != 'i':
        raise ValueError('Only signed integer PCM supported')
    scale = float(2**(8*x.dtype.itemsize-1))
    y = x.astype(float)/scale
    meta['rail_samples'] = int((abs(y)>=1-2**(1-meta['bits'])).sum())
    meta['rms_digital'] = float(np.sqrt(np.mean(y*y)))
    return rate,y,meta


def main(cycle):
    directory = ROOT/'results/public'
    directory.mkdir(exist_ok=True)
    rx = f'LF_R1_cycle{cycle}.wav'
    missing = [p for p in [rx,*[x+'.wav' for x in PROBES[cycle]]] if not (RAW/p).is_file()]
    if missing:
        print('BLOCKED: missing',', '.join(missing))
        return 2
    rate,y,info = read(rx)
    if len(y) != (193 if cycle=='01' else 151)*rate:
        raise ValueError('Unexpected R1 record duration')
    rows=[]
    for probe in PROBES[cycle]:
        fs,x,m = read(probe+'.wav')
        rows.append(dict(cycle=cycle,receiver='R1',rx=rx,rx_sha256=info['sha256'],
                         tx=m['file'],tx_sha256=m['sha256'],tx_fs=fs,rx_fs=rate,
                         rx_rails=info['rail_samples'],rx_rms=info['rms_digital'],
                         **locate(x,fs,y,rate)))
    table(directory/f'cycle{cycle}_candidates.csv',rows)
    return 0


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('cycle',choices=PROBES)
    raise SystemExit(main(parser.parse_args().cycle))
