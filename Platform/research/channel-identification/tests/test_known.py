import csv
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import known as k
import numpy as np


class Known(unittest.TestCase):
    def test_fitter_is_training_only(self):
        # Replay from the logged training vector, forbid access to holdouts and reference.
        x = np.genfromtxt(k.OUT/'train.csv',names=True,delimiter=',')
        expected = np.genfromtxt(k.OUT/'cir.csv',names=True,delimiter=',')
        with patch.object(k,'truth',side_effect=AssertionError), patch.object(k,'holdouts',side_effect=AssertionError):
            fit = k.Solver((x['tx_i']+1j*x['tx_q'])[:4096],128,.005)
            g = fit.estimate(x['rx_i']+1j*x['rx_q'])['ridge']
            np.testing.assert_allclose(g,expected['estimate_i']+1j*expected['estimate_q'],atol=1e-13)
            with self.assertRaises(ValueError):
                fit.estimate(x['rx_i'][:-1])

    def test_every_trial(self):
        with (k.OUT/'metrics.csv').open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),75)
        self.assertEqual({(int(r['snr_db']),int(r['seed']),r['method']) for r in rows},
                         {(s,t,m) for s in [0,5,10,20,30] for t in range(20261215,20261220)
                          for m in ['ridge','ls','mf']})

    def test_no_post_alignment(self):
        x=np.array([1.,0.])
        self.assertAlmostEqual(k.nmse(x,x*2),0)
        self.assertAlmostEqual(k.nmse(x,x[::-1]),10*np.log10(2))
        with self.assertRaises(ValueError):
            k.nmse(x*0,x)
