"""Analytical contract tests; no provider network access occurs here."""

from pathlib import Path
import sys
import unittest
from datetime import datetime, timezone
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import profile_io as contract


class ContractTests(unittest.TestCase):
    def test_explicit_utc(self):
        with self.assertRaises(ValueError):
            contract.utc("2026-11-10T15:00:00")
        self.assertEqual(contract.utc("2026-11-10T12:00:00-03:00").hour, 15)

    def test_no_vertical_extrapolation(self):
        request = contract.Request(0, 0, datetime.now(timezone.utc), 0, 2000, 50)
        fields = {
            "altitude_m": np.array([100.0, 1000.0]),
            "pressure_pa": np.array([100000.0, 90000.0]),
        }
        with self.assertRaises(ValueError):
            contract.resample(fields, request)

    def test_analytical_log_pressure(self):
        request = contract.Request(0, 0, datetime.now(timezone.utc), 0, 1000, 500)
        result, _ = contract.resample(
            {
                "altitude_m": np.array([0.0, 1000.0]),
                "pressure_pa": np.array([100000.0, 25000.0]),
            },
            request,
        )
        self.assertAlmostEqual(result["pressure_pa"][1], 50000.0)

    def test_geopotential_is_not_geometric_height(self):
        h = contract.geometric_height(11000.0)
        self.assertGreater(h, 11000.0)
        self.assertAlmostEqual(
            contract.EARTH_RADIUS * h / (contract.EARTH_RADIUS + h), 11000.0
        )

    def test_omega_sign_and_moist_density(self):
        fields = {
            "altitude_m": np.array([0.0, 1000.0]),
            "pressure_pa": np.array([100000.0, 90000.0]),
            "temperature_k": np.array([300.0, 290.0]),
            "specific_humidity_kgkg": np.array([0.02, 0.01]),
            "pressure_vertical_velocity_pas": np.array([-1.0, 1.0]),
        }
        result = contract.derived(fields, [])
        self.assertGreater(result["vertical_velocity_ms"][0], 0)
        self.assertLess(result["vertical_velocity_ms"][1], 0)
        self.assertLess(result["density_kgm3"][0], 100000 / (contract.RD * 300))

    def test_partial_observations_keep_available_density(self):
        fields = {
            "altitude_m": np.array([0.0, 1000.0]),
            "pressure_pa": np.array([100000.0, np.nan]),
            "temperature_k": np.array([300.0, np.nan]),
        }
        result = contract.derived(fields, [])
        self.assertAlmostEqual(result["density_kgm3"][0], 100000 / (contract.RD * 300))
        self.assertTrue(np.isnan(result["density_kgm3"][1]))

    def test_no_nans_in_required_fields(self):
        fields = {name: np.array([1.0, 2.0]) for name in contract.REQUIRED}
        fields["wind_u_ms"][0] = np.nan
        with self.assertRaises(ValueError):
            contract.validate(fields)

    def test_pressure_increases_are_rejected(self):
        fields = {name: np.array([1.0, 2.0]) for name in contract.REQUIRED}
        with self.assertRaises(ValueError):
            contract.validate(fields)


if __name__ == "__main__":
    unittest.main()
