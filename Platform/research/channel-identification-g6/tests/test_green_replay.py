import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import *
from scipy.linalg import convolution_matrix


class GreenTests(unittest.TestCase):
    def test_augmented_qr_agrees(self):
        t=np.arange(80)
        x=np.exp(1j*.01*t*t)
        y=np.convolve(x,np.array([1j,.1,0,.3]))
        h,_=fit(x,y,4,.005)
        truth=np.linalg.lstsq(np.vstack([convolution_matrix(x,4),np.sqrt(.005*80)*np.eye(4)]),
                              np.r_[y,np.zeros(4)],rcond=None)[0]
        np.testing.assert_allclose(h,truth,atol=1e-8)
        with self.assertRaises(ValueError):
            fit(x,y[:-1],4,.005)

    def test_windows(self):
        with (OUT/'green/metrics.csv').open() as f:
            r=list(csv.DictReader(f))
        self.assertEqual(len(r),18)
        self.assertEqual({(int(a['trial']),int(a['snapshot']),a['mode']) for a in r},
            {(i,s,m) for i in (0,31,63) for s in (18,108,198) for m in ('snapshot','time_varying')})
        for a in r:
            self.assertLess(int(a['train_end']),int(a['test_start']))
            self.assertLess(int(a['test_end']),462000)
            self.assertEqual(a['source'],'green_cir_replay')
