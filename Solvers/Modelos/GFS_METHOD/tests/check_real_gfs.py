"""Offline integration regression using authentic retained NOAA GRIB bytes."""

from pathlib import Path
from datetime import datetime, timezone
import json, sys, unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_io import Request, resample, validate, sha256
from grids import process


class GFSIntegration(unittest.TestCase):
    def test_real_native_source(self):
        root = Path(__file__).parent / "fixtures"
        source = root / "campinas_20261110_12_f003.grib2"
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
        self.assertEqual(len(result["altitude_m"]), 201)
        self.assertEqual(
            info["interpolation_methods"]["horizontal"], "bilinear_latitude_longitude"
        )
        self.assertTrue(90000 < result["pressure_pa"][0] < 95000)
        self.assertTrue(280 < result["temperature_k"][0] < 310)

    def test_unavailable_time_fails(self):
        request = Request(
            -22.82,
            -47.07,
            datetime(2026, 11, 11, 15, tzinfo=timezone.utc),
            1000,
            11000,
            50,
        )
        with self.assertRaises(ValueError):
            process(
                Path(__file__).parent / "fixtures/campinas_20261110_12_f003.grib2",
                request,
                {},
            )


if __name__ == "__main__":
    unittest.main()
