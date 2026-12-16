"""Independent, training-only sensitivity check of the frozen G2 example.

Keep the original prior even if a candidate is better. The one-standard-error
set is descriptive: overlapping training folds are not independent experiments.
"""
import json

import numpy as np
from scipy.linalg import convolution_matrix, svd
from inventory import ROOT, digest, table

D = ROOT/'results/known'


def validate(tx, rx, n_taps, alpha):
    a = convolution_matrix(tx, n_taps, mode='full')
    if rx.shape != (a.shape[0],) or not np.all(np.isfinite(rx)):
        raise ValueError('Incomplete training capture')
    candidates = alpha*np.array([.01,.1,1.,10.,100.])
    folds = 8
    mse = np.zeros((folds,len(candidates)))
    for k in range(folds):
        keep = np.arange(len(rx))%folds != k
        # Reserve every eighth row of the pilot convolution. Never cut out a band of the chirp.
        u,s,v = svd(a[keep],full_matrices=False)
        # Use average column energy on the fitting rows. No receiver truth or reference CIR.
        e = np.sum(s*s)/n_taps
        shrinkage = s[:,None]/(s[:,None]**2+e*candidates)
        estimates = v.conj().T@(shrinkage*(u.conj().T@rx[keep])[:,None])
        mse[k] = np.mean(abs(a[~keep]@estimates-rx[~keep,None])**2,axis=0)
    risk = mse.mean(axis=0)
    se = mse.std(axis=0,ddof=1)/np.sqrt(folds)
    best = int(np.argmin(risk))
    limit = risk[best]+se[best]
    strongest = int(np.flatnonzero(risk<=limit)[-1])
    return [dict(alpha=c, frozen_value=bool(c==alpha), mean_mse=risk[i], fold_se=se[i],
                 within_one_se=bool(risk[i]<=limit), minimum_mse=i==best,
                 strongest_within_one_se=i==strongest,
                 **{f'fold_{k}':mse[k,i] for k in range(folds)})
            for i,c in enumerate(candidates)]


def main():
    cfg = json.loads((ROOT/'configs/known.json').read_text())
    v = np.genfromtxt(D/'train.csv',delimiter=',',names=True)
    x = (v['tx_i']+1j*v['tx_q'])[:cfg['training_samples']]
    y = v['rx_i']+1j*v['rx_q']
    rows = validate(x,y,cfg['length'],cfg['alpha'])
    table(D/'training_cv.csv',rows)
    print('Training only:',digest(D/'train.csv'), 'alpha with lowest validation MSE:',
          next(r['alpha'] for r in rows if r['minimum_mse']))


if __name__ == '__main__':
    main()
