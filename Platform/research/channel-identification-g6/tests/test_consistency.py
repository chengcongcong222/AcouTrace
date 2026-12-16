import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from consistency import gain,grid,windows,synchronize,OUT,np


class Consistency(unittest.TestCase):
    def test_delay_and_gain(self):
        a,b,*_=np.loadtxt(OUT/'green/snapshot_taps.csv',delimiter=',',skiprows=1).T
        rows=list(grid(a+1j*b))
        self.assertAlmostEqual(rows[1]['inferred_bin'],19*8/9,places=6)
        for row in rows:
            if row['gain_correction']:
                self.assertLess(row['convolution_nmse_db'],-70)
            else:
                self.assertLess(row['median_gain_error_db'],-1)

    def test_missing_sync(self):
        for n in (1,30):
            with self.assertRaises(ValueError):
                synchronize(np.ones(3),np.zeros(n))

    def test_budget(self):
        rows=list(windows())
        self.assertEqual([r['tail_ms'] for r in rows if r['fraction']==1],[8,15.875])
        self.assertTrue(all(r['slot_slack_ns']>0 for r in rows))

    def test_pressure(self):
        rows=list(gain())
        for lo,hi in zip(rows[::2],rows[1::2]):
            self.assertAlmostEqual(hi['rx_mean_square_microPa2']/lo['rx_mean_square_microPa2'],100)
            self.assertLess(abs(lo['phase_shift_rad']),1e-12)
