"""Analytical spatial/time interpolation and unit tests, using constructed arrays."""

from pathlib import Path
from datetime import datetime, timezone
import sys, unittest
import numpy as np
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grids import point, _convert
from profile_io import Request


class InterpolationTests(unittest.TestCase):
    def test_bilinear_and_linear_time(self):
        values = np.array([[[0.0, 2.0], [4.0, 6.0]], [[10.0, 12.0], [14.0, 16.0]]])
        ds = xr.Dataset(
            {"t": (("time", "latitude", "longitude"), values)},
            coords={
                "time": np.array(
                    ["2026-01-01T00", "2026-01-01T02"], dtype="datetime64[h]"
                ),
                "latitude": [0.0, 1.0],
                "longitude": [359.0, 360.0],
            },
        )
        request = Request(
            0.5, -0.5, datetime(2026, 1, 1, 1, tzinfo=timezone.utc), 0, 1000, 50
        )
        column, notes = point(ds, request)
        self.assertAlmostEqual(float(column.t), 8.0)
        self.assertEqual(
            notes["interpolation_methods"]["horizontal"], "bilinear_latitude_longitude"
        )

    def test_native_cells_are_not_bilinear(self):
        ds = xr.Dataset(
            {"t": (("cell",), [280.0, 290.0])},
            coords={
                "latitude": ("cell", [0.0, 1.0]),
                "longitude": ("cell", [0.0, 1.0]),
                "time": np.datetime64("2026-01-01T00"),
            },
        )
        column, notes = point(
            ds,
            Request(0.1, 0.1, datetime(2026, 1, 1, tzinfo=timezone.utc), 0, 1000, 50),
        )
        self.assertEqual(float(column.t), 280.0)
        self.assertIn("nearest_native", notes["interpolation_methods"]["horizontal"])

    def test_units_and_grid_relative_wind(self):
        t = xr.DataArray([20.0], attrs={"units": "degC"})
        self.assertAlmostEqual(float(_convert(t, "temperature_k")), 293.15)
        u = xr.DataArray([1.0], attrs={"units": "m/s", "GRIB_uvRelativeToGrid": 1})
        with self.assertRaises(ValueError):
            _convert(u, "wind_u_ms")


if __name__ == "__main__":
    unittest.main()
