"""Exercise every portable RocketPy adapter with labelled analytical test inputs."""

from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys

import pytest


MODELS = Path(__file__).resolve().parents[2] / "Modelos"
ADAPTERS = sorted(MODELS.glob("*/export_rocketpy.py"))
DATE = datetime(2026, 11, 10, 15, tzinfo=timezone.utc)


def load_module(path, name, monkeypatch):
    """Load a standalone module without retaining its generic import names."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(params=ADAPTERS, ids=lambda path: path.parent.name)
def adapter(request, monkeypatch):
    directory = request.param.parent
    load_module(directory / "profile_io.py", "profile_io", monkeypatch)
    monkeypatch.setitem(sys.modules, "MAGI", None)
    return load_module(request.param, "tested_atmospheric_adapter", monkeypatch)


@pytest.fixture
def profile(tmp_path):
    """Write a complete analytical fixture, never a claimed weather observation."""
    (tmp_path / "atmosphere.csv").write_text(
        "altitude_m,pressure_pa,temperature_k,wind_u_ms,wind_v_ms\n"
        "0,100000,280,1,2\n1000,90000,274,3,4\n20000,5000,210,4,5\n"
    )
    info = {
        "method_name": "Analytical test fixture", "requested_latitude": -22.82,
        "requested_longitude": -47.07, "actual_valid_datetime_utc": DATE.isoformat(),
        "altitude_reference": "geometric_MSL",
    }
    return tmp_path, info


def build(adapter, profile, *, date=DATE):
    directory, info = profile
    (directory / "metadata.json").write_text(json.dumps(info))
    return adapter.build_environment(directory, latitude=-22.82, longitude=-47.07,
                                     elevation=100, date=date)


@pytest.mark.parametrize("datum", [None, "AGL", "geopotential_MSL", "geometric_AGL", "geometric_MSL_AGL"])
def test_adapter_rejects_unconverted_altitude(adapter, profile, datum):
    profile[1]["altitude_reference"] = datum
    with pytest.raises(ValueError, match="altitude_reference"):
        build(adapter, profile)


@pytest.mark.parametrize("datum", ["geometric_MSL", "geometric_MSL_spherical_geopotential_conversion_when_required"])
def test_complete_msl_profile_imports_without_magi(adapter, profile, datum):
    profile[1]["altitude_reference"] = datum
    env = build(adapter, profile)
    assert env.pressure(1000) == pytest.approx(90000)
    assert env.wind_velocity_x(1000) == pytest.approx(3)
    assert env.datetime_date == DATE


@pytest.mark.parametrize("category", [None, "OPERATIONAL_FORECAST", "EMPIRICAL_REFERENCE"])
def test_unknown_validity_requires_explicit_reference(adapter, profile, category):
    profile[1].update(actual_valid_datetime_utc=None, method_category=category)
    with pytest.raises(ValueError, match="actual_valid_datetime_utc"):
        build(adapter, profile)


def test_explicit_reference_preserves_null_validity(adapter, profile):
    profile[1].update(actual_valid_datetime_utc=None, method_category="EMPIRICAL_REFERENCE",
                      quality_flags=["REFERENCE_ATMOSPHERE_NOT_WEATHER", "NOT_DATE_SPECIFIC"])
    env = build(adapter, profile)
    assert env.profile_provenance["actual_valid_datetime_utc"] is None


def test_reference_flags_cannot_hide_forecast_initialization(adapter, profile):
    profile[1].update(actual_valid_datetime_utc=None, method_category="EMPIRICAL_REFERENCE",
                      quality_flags=["REFERENCE_ATMOSPHERE_NOT_WEATHER", "NOT_DATE_SPECIFIC"],
                      forecast_initialization_utc="2020-01-01T00:00:00Z")
    with pytest.raises(ValueError, match="actual_valid_datetime_utc"):
        build(adapter, profile)


def test_wrong_weather_time_is_rejected(adapter, profile):
    profile[1]["actual_valid_datetime_utc"] = "2020-01-01T00:00:00Z"
    with pytest.raises(ValueError, match="valid time"):
        build(adapter, profile)


def test_naive_launch_time_is_rejected(adapter, profile):
    with pytest.raises(ValueError, match="explicit UTC offset"):
        build(adapter, profile, date=DATE.replace(tzinfo=None))
