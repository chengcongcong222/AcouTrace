import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from green_stats import statistics


class ProfileStatistics(unittest.TestCase):
    def test_time_offset_preserves_spread(self):
        p = np.array([1.,0.,0.,1.])
        for i in (0,3):
            row = statistics(np.pad(p,(i,0)),1000)
            self.assertEqual(row['peak_ms_grid'],i)
            self.assertEqual(row['central_90_width_ms'],3)
            self.assertEqual(row['rms_spread_ms'],1.5)

    def test_no_profile_is_not_a_zero_delay(self):
        for p in ([np.nan], [0.,0.], [1.,-1.], [np.inf]):
            with self.assertRaises(ValueError):
                statistics(np.array(p),9000)
