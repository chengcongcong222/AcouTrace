import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from pair_lf import locate
import numpy as np
from scipy.signal import resample_poly


class Intake(unittest.TestCase):
    def test_synthetic_offset_not_a_measured_arrival(self):
        x=np.random.default_rng(77).normal(size=1800)
        rx=np.pad(-resample_poly(x,16,15),(123,210))
        r=locate(x,90000,rx,96000)
        self.assertEqual((r['peak_start'],r['peak_end']),(123,2043))
        self.assertAlmostEqual(r['signed_corr'],-1)
        self.assertEqual(r['absolute_arrival'],'UNKNOWN')
        self.assertEqual(r['decision'],'CANDIDATE_REVIEW_REQUIRED')

    def test_silent_or_incompatible(self):
        for rate,s in [(8000,1),(96000,0)]:
            with self.assertRaises(ValueError):
                locate(np.ones(32),90000,np.ones(65)*s,rate)
