"""Offline authentic NASA GEOS-FP native subset integration."""

from pathlib import Path
from datetime import datetime, timezone
import json, sys, unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_io import Request, resample, validate, sha256
from grids import process


class GEOSIntegration(unittest.TestCase):
    def test_authentic_native_subset(self):
        root = Path(__file__).parent / "fixtures"
        source = root / "campinas_20261110_15.nc"
        self.assertEqual(
            sha256(source), json.loads((root / "source.json").read_text())["sha256"]
        )
        request = Request(
            -22.82,
            -47.07,
            datetime(2026, 11, 10, 15, tzinfo=timezone.utc),
            1000,
            11000,
            50,
        )
        fields, info = process(source, request, {"height_type": "geopotential"})
        result, _ = resample(fields, request)
        self.assertTrue(validate(result)["valid"])
        self.assertAlmostEqual(result["temperature_k"][0], 293.375902895459, places=6)
        self.assertTrue(90000 < result["pressure_pa"][0] < 93000)
        self.assertIn("minimum_surface_pressure_in_interpolation_cells_pa", info)


if __name__ == "__main__":
    unittest.main()
