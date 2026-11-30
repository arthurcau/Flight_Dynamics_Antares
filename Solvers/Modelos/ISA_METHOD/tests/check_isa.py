"""Analytical regression against published COESA layer boundary values."""

from pathlib import Path
import sys, unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import isa
from profile_io import geometric_height


class ISATests(unittest.TestCase):
    def test_published_geopotential_boundaries(self):
        h = np.array([0.0, 11000.0, 20000.0, 32000.0, 47000.0])
        p, t = isa(geometric_height(h))
        np.testing.assert_allclose(
            t, [288.15, 216.65, 216.65, 228.65, 270.65], atol=0.001
        )
        np.testing.assert_allclose(
            p, [101325.0, 22632.06, 5474.889, 868.019, 110.906], rtol=2e-5
        )

    def test_layer_continuity(self):
        for h in [11000.0, 20000.0, 32000.0, 47000.0, 51000.0, 71000.0]:
            p, t = isa(geometric_height(np.array([h - 1e-5, h + 1e-5])))
            self.assertLess(abs(p[1] - p[0]), 0.01)
            self.assertLess(abs(t[1] - t[0]), 1e-5)


if __name__ == "__main__":
    unittest.main()
