"""G2. Replay the original regression and evaluate a separate frozen BELLHOP experiment."""
import argparse
import csv
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from scipy.linalg import convolution_matrix, qr, solve_triangular, svd
from scipy.signal.windows import tukey

from inventory import ROOT, table, digest

C = json.loads((ROOT / 'configs/known.json').read_text())
OUT = ROOT / 'results/known'
F = C['fs_hz']
L = C['length']
FC = C['fc_hz']


def regression():
    src = ROOT/'reference/pretest'
    dst = ROOT/'results/pretest'
    dst.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        program = shutil.copy(src/'run_pretest.py', tmp)
        subprocess.run([sys.executable, program], check=True, stdout=subprocess.DEVNULL)
        for name in ('metrics.csv','summary.json'):
            shutil.copy(Path(tmp)/name, dst/name)
    def read(p):
        with (p/'metrics.csv').open() as fp:
            rows = list(csv.DictReader(fp))
        return {(r['snr_db'],r['seed'],r['method']):
                np.array([float(r[k]) for k in ('inband_nmse_db','holdout_nmse_db')])
                for r in rows}
    ref, actual = read(src), read(dst)
    assert ref.keys() == actual.keys() and len(actual) == 50
    delta = max(float(np.max(abs(ref[k]-actual[k]))) for k in ref)
    assert delta < 1e-8
    print('Pretest 50 rows, max absolute difference (dB)', delta)
    (dst/'check.json').write_text(json.dumps(dict(rows=50, max_delta_db=delta,
        script_sha256=digest(src/'run_pretest.py')),indent=2)+'\n')


def calculate(bh):
    src = ROOT/'reference/baseline_environment'
    lines = (src/'bellhop_5m_environment.env').read_text().splitlines()
    assert lines[9:13:2] == ['7','7']
    lines[9:13] = ['1','2 /','1','2 /']
    for fc in [FC, *C['subband_checks_hz']]:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/str(fc)
            lines[1] = str(fc)
            p.with_suffix('.env').write_text('\n'.join(lines)+'\n')
            p.with_suffix('.bty').write_text("'L'\n2\n0 5\n0.3 5\n")
            subprocess.run([bh,'-1','-mem=512MiB',str(fc)],cwd=tmp,check=True)
            for ext in ('.env','.bty','.arr','.prt'):
                file = p.with_suffix(ext)
                if ext == '.arr':
                    (OUT/(file.name+'.gz')).write_bytes(gzip.compress(file.read_bytes(),mtime=0))
                else:
                    shutil.copy(file,OUT)
    (OUT/'engine.json').write_text(json.dumps(dict(binary='bellhopcxx2d',
        sha256=digest(Path(bh)), options=['-1','-mem=512MiB'],
        template_sha256=digest(src/'bellhop_5m_environment.env')),indent=2)+'\n')


def read_arr(fc):
    with gzip.open(OUT/f'{fc}.arr.gz','rt') as f:
        assert next(f).strip() == "'2D'" and float(next(f)) == fc
        assert list(map(float,next(f).split())) == [1,C['tx_depth_m']]
        assert list(map(float,next(f).split())) == [1,C['rx_depth_m']]
        count,*ranges = list(map(float,next(f).split()))
        assert count == len(ranges) and int(next(f)) > 0
        for r in ranges:
            paths = np.array([list(map(float,next(f).split())) for _ in range(int(next(f)))])
            if abs(r-C['range_m']) < 1e-8:
                assert len(paths)>0 and paths.shape[1]==8 and np.all(np.isfinite(paths))
                return paths
    raise ValueError('Selected range absent')


def truth(fc):
    p = read_arr(fc)
    ns = np.floor(p[:,2]*1e9+0.5).astype(np.int64)
    rel = (ns-ns.min())/1e9
    gain = p[:,0]*np.exp(2*np.pi*fc*p[:,3]+1j*(np.deg2rad(p[:,1])-2*np.pi*fc*rel))
    q = rel*F
    assert q.max() < L-1
    h = np.zeros(L,complex)
    i = q.astype(int)
    np.add.at(h,i,(1-(q-i))*gain)
    np.add.at(h,i+1,(q-i)*gain)
    return h, int(ns.min()), rel, gain


def chirp(n, sweep):
    t = np.arange(n)/F
    return tukey(n,0.1)*np.exp(1j*np.pi*sweep*(t*t*F/n-t))


def holdouts():
    n = F//C['bfsk_baud']
    bits = np.random.default_rng(C['bfsk_seed']).choice([-1,1],size=152)
    tone = np.exp(2j*np.pi*C['bfsk_hz']*np.outer(bits,np.arange(n)/F))
    return {'down':chirp(C['holdout_samples'],-C['holdout_sweep_hz']), 'bfsk':tone.ravel()}


class Solver:
    """Training-only full linear convolution, numerical rank with LAPACK-style tolerance."""
    def __init__(self, x, length, alpha):
        self.a = convolution_matrix(x,length,mode='full')
        self.e = np.vdot(x,x).real
        self.lam = alpha*self.e
        u,s,vh = svd(self.a,full_matrices=False)
        use = s > np.finfo(float).eps*max(self.a.shape)*s.max()
        self.rank = int(sum(use))
        self.u = u[:,use]
        self.vs = vh[use].conj().T/s[use]
        q,self.r = qr(np.vstack([self.a,np.sqrt(self.lam)*np.eye(length)]),mode='economic')
        self.qt = q[:len(self.a)].conj().T

    def estimate(self, noisy):
        if noisy.shape != (len(self.a),):
            raise ValueError('Full training window including tail required')
        return {'mf':self.a.conj().T@noisy/self.e,
                'ls':self.vs@(self.u.conj().T@noisy),
                'ridge':solve_triangular(self.r,self.qt@noisy)}


def nmse(a,b):
    den = np.vdot(a,a).real
    if den <= 0 or a.shape != b.shape:
        raise ValueError('Invalid reference or shape')
    return float(10*np.log10(max(np.vdot(a-b,a-b).real/den,1e-30)))


def vec(path, **signals):
    cols = {'sample':np.arange(len(next(iter(signals.values()))))}
    for name,y in signals.items():
        cols[name+'_i'] = y.real
        cols[name+'_q'] = y.imag
    np.savetxt(OUT/path,np.column_stack(list(cols.values())),delimiter=',',
               header=','.join(cols),comments='',fmt=['%d']+['%.17g']*(len(cols)-1))


def evaluate():
    h, t0, delay, gain = truth(FC)
    train = chirp(C['training_samples'],C['probe_hz'])
    clean = np.convolve(train,h)
    solver = Solver(train,L,C['alpha'])
    freq = np.fft.fftfreq(C['nfft'],1/F)
    keep = abs(freq)<=C['occupied_hz']/2
    fft = lambda x: np.fft.fft(x,len(freq))[keep]
    ref = fft(h)
    rows = []
    for snr in C['training_snr_db']:
        for seed in C['seeds']:
            rng = np.random.default_rng(seed)
            var = np.mean(abs(clean)**2)*10**(-snr/10)
            noise = np.sqrt(var/2)*(rng.normal(size=len(clean))+1j*rng.normal(size=len(clean)))
            received = clean+noise
            fits = solver.estimate(received)
            for method,g in fits.items():
                hold = holdouts()
                scores = {key+'_nmse_db':nmse(np.convolve(w,h),np.convolve(w,g))
                          for key,w in hold.items()}
                rows.append(dict(snr_db=snr,seed=seed,method=method,
                    noise_variance=var, realized_snr_db=-nmse(clean,received),
                    h_nmse_db=nmse(h,g), inband_nmse_db=nmse(ref,fft(g)),
                    peak_error_us=(np.argmax(abs(g))-np.argmax(abs(h)))*1e6/F,
                    **scores))
                if dict(snr_db=snr,seed=seed,method=method)==C['example']:
                    vec('cir.csv',reference=h,estimate=g)
                    vec('train.csv',tx=np.pad(train,(0,L-1)),rx=received)
                    for name,w in hold.items():
                        vec(name+'.csv',tx=np.pad(w,(0,L-1)),reference=np.convolve(w,h),
                            prediction=np.convolve(w,g))
    table(OUT/'metrics.csv',rows)
    assert len(rows)==75
    bands=[]
    for fc in sorted([FC,*C['subband_checks_hz']]):
        other, start, rel, gains = truth(fc)
        direct = gains.sum()
        approx = np.sum(gain*np.exp(-2j*np.pi*(fc-FC)*delay))
        sampled = np.sum(h*np.exp(-2j*np.pi*(fc-FC)*np.arange(L)/F))
        bands.append(dict(hz=fc,first_ns=start,paths=len(rel),tail_s=max(rel),
             direct_i=direct.real,direct_q=direct.imag,static_i=approx.real,static_q=approx.imag,
             sampled_i=sampled.real,sampled_q=sampled.imag,absolute_static_delta=abs(direct-approx),
             absolute_grid_delta=abs(direct-sampled)))
    table(OUT/'frequency_checks.csv',bands)
    info=dict(source=C['source_kind'],channel_file_sha256=digest(OUT/f'{FC}.arr.gz'),
        config_sha256=digest(ROOT/'configs/known.json'), solver_sha256=digest(Path(__file__)),
        first_arrival_ns=t0, max_excess_s=max(delay),paths=len(gain),ls_rank=solver.rank,
        ridge_lambda=solver.lam,train_slice=[0,len(train)],train_rx_slice=[0,len(clean)],
        holdouts={k:dict(tx=[0,len(v)],rx=[0,len(v)+L-1]) for k,v in holdouts().items()},
        note='All ranges zero-based, stop excluded. Independent finite input records.')
    (OUT/'run.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info)
    for name in ('mf','ls','ridge'):
        print(name, {k:float(np.median([r[k] for r in rows if r['snr_db']==20 and r['method']==name]))
              for k in ('h_nmse_db','inband_nmse_db','down_nmse_db','bfsk_nmse_db')})


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--bellhop', help='Rebuild the five arrivals with this executable')
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    regression()
    if args.bellhop:
        calculate(os.path.abspath(args.bellhop))
    evaluate()
