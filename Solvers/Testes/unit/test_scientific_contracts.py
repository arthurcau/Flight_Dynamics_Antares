"""Contratos analíticos de atmosfera e estatística, independentes de meteorologia real."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

from scientific import compare
from antares_fd.analysis.uq import probability_confidence_interval
from antares_fd.simulation.uncertainty import SamplingPlan, UncertaintyRegistry


def method(name, monkeypatch):
    """Carregue cópias portáteis sem deixar imports genéricos no restante da suíte."""
    root = Path(__file__).resolve().parents[2] / "Modelos" / name
    for filename in ("profile_io", "main"):
        key = "_science_" + name + "_" + filename
        spec = importlib.util.spec_from_file_location(key, root / (filename + ".py"))
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, key, module)
        spec.loader.exec_module(module)
        if filename == "profile_io":
            monkeypatch.setitem(sys.modules, "profile_io", module)
    return module, sys.modules["profile_io"]


@pytest.mark.scientific("ATM-ISA-001")
def test_isa_boundaries_and_hydrostatic_balance(verify, monkeypatch):
    isa, contract = method("ISA_METHOD", monkeypatch)
    z = contract.geometric_height(np.array([0, 11000, 20000, 32000], dtype=float))
    p, t = isa.isa(z)
    verify("temperature", t, [288.15, 216.65, 216.65, 228.65], "K")
    verify("pressure", p, [101325, 22632.06, 5474.889, 868.019], "Pa")
    height = 1000.0
    p, t = isa.isa(np.array([height]))
    sides, _ = isa.isa(np.array([height - 0.1, height + 0.1]))
    derivative = (sides[1] - sides[0]) / 0.2
    gravity = contract.G0 * (contract.EARTH_RADIUS / (contract.EARTH_RADIUS + height))**2
    verify("hydrostatic_derivative", derivative, float(-p[0] * gravity / (contract.RD * t[0])), "Pa/m")


@pytest.mark.scientific("ATM-INT-001")
def test_log_pressure_interpolation(verify, monkeypatch):
    _, contract = method("ISA_METHOD", monkeypatch)
    request = contract.Request(0, 0, datetime(2026, 1, 1, tzinfo=timezone.utc), 0, 1000, 500)
    result, _ = contract.resample({"altitude_m": np.array([0.0, 1000.0]),
                                   "pressure_pa": np.array([100000.0, 25000.0])}, request)
    verify("midpoint_pressure", result["pressure_pa"][1], 50000, "Pa")
    with pytest.raises(ValueError):
        contract.resample({"altitude_m": np.array([100.0, 1000.0]),
                            "pressure_pa": np.array([100000.0, 25000.0])}, request)


@pytest.mark.scientific("STAT-BIN-001")
@pytest.mark.parametrize("count", [10, 100, 1000])
def test_exact_binomial_edges(verify, count):
    expected = 1 - 0.025**(1 / count)
    low, high = probability_confidence_interval(0, count)
    verify("zero_success_lower", low, 0, "probability")
    verify("zero_success_upper", high, expected, "probability")
    low, high = probability_confidence_interval(count, count)
    verify("all_success_lower", low, 1 - expected, "probability")
    verify("all_success_upper", high, 1, "probability")


@pytest.mark.scientific("STAT-RNG-001")
def test_sampling_prefix_and_zero_uncertainty(verify, tmp_path):
    path = tmp_path / "uncertainties.yaml"
    path.write_text(json.dumps({"uncertainties": {
        "fixed": {"enabled": True, "distribution": "normal", "mean": 12, "sigma": 0, "units": "kg"},
        "bounded": {"enabled": True, "distribution": "uniform", "min": -2, "max": 4, "units": "m"}}}))
    registry = UncertaintyRegistry(path)
    first = SamplingPlan(registry, 128, seed=42).samples
    repeat = SamplingPlan(registry, 128, seed=42).samples
    extended = SamplingPlan(registry, 256, seed=42).samples
    pd.testing.assert_frame_equal(first, repeat)
    pd.testing.assert_frame_equal(first, extended.iloc[:128].reset_index(drop=True))
    verify("degenerate_distribution", first["fixed"].to_numpy(), np.full(128, 12), "kg")
    assert first["bounded"].between(-2, 4).all()
    assert not first["bounded"].equals(SamplingPlan(registry, 128, seed=43).samples["bounded"])


@pytest.mark.scientific("TEST-SENS-001")
def test_fault_injection_detects_bad_results(verify):
    """Erros controlados em resultados temporários não tocam implementações produtivas."""
    from casos import G, reference_flight

    state = np.asarray(reference_flight().solution)
    times, altitude = state[:, 0], state[:, 3]
    expected = 1000 + 80 * times - G * times**2 / 2
    verify("ballistic_baseline", altitude, expected, "m")
    for corrupted in (1000 + 80 * times + G * times**2 / 2, 1000 * expected, expected - 1000):
        assert not compare(altitude, corrupted, 1e-8, 1e-8)["passed"]
    for invalid in (np.array([np.nan] * 3), np.ones((3, 1))):
        with pytest.raises(AssertionError):
            compare(invalid, expected, 1e-8, 1e-8)
