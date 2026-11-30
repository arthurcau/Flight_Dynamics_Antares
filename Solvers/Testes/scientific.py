"""Plugin pytest: critérios científicos, erros medidos e evidência por caso."""
from __future__ import annotations

import json
import csv
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
CATALOG = json.loads((HERE / "catalogo.json").read_text())


def compare(actual, expected, atol, rtol):
    """Compare com |erro| <= atol+rtol*|referência|, sem aceitar NaN/Inf ou broadcasting."""
    actual, expected = np.asarray(actual, dtype=float), np.asarray(expected, dtype=float)
    if actual.shape != expected.shape:
        raise AssertionError(f"Formas incompatíveis: {actual.shape} != {expected.shape}")
    if not np.isfinite(actual).all() or not np.isfinite(expected).all() or actual.size == 0:
        raise AssertionError("Comparação científica exige valores finitos e não vazios")
    error = np.abs(actual - expected)
    limit = atol + rtol * np.abs(expected)
    if not np.isfinite(error).all() or not np.isfinite(limit).all():
        raise AssertionError("Erro ou limite numérico não finito")
    evidence = {"max_absolute_error": float(error.max()), "atol": atol, "rtol": rtol,
                "samples": int(actual.size), "reference_min": float(expected.min()),
                "actual_min": float(actual.min()), "actual_max": float(actual.max()),
                "reference_max": float(expected.max()), "passed": bool(np.all(error <= limit))}
    return evidence


@pytest.fixture
def verify(request):
    """Aplique a tolerância fixa do catálogo e registre o erro antes de afirmar aprovação."""
    marker = request.node.get_closest_marker("scientific")
    if marker is None:
        raise pytest.UsageError("verify exige um TEST-ID científico registrado")
    spec = CATALOG["cases"][marker.args[0]]
    request.node._science_checks = []

    def check(quantity, actual, expected, unit, *, coordinate=None):
        result = compare(actual, expected, spec["atol"], spec["rtol"])
        destination = request.config.getoption("--science-report")
        actual, expected = np.asarray(actual), np.asarray(expected)
        if destination and actual.ndim == 1 and actual.size > 4:
            series = Path(destination).parent / "series"
            series.mkdir(parents=True, exist_ok=True)
            identity = request.node.nodeid + quantity + str(len(request.node._science_checks))
            target = series / (hashlib.sha256(identity.encode()).hexdigest()[:16] + ".csv")
            x = np.arange(actual.size) if coordinate is None else np.asarray(coordinate)
            assert x.shape == actual.shape
            with target.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["sample" if coordinate is None else "time_s", "actual", "reference", "residual", "limit"])
                writer.writerows(zip(x, actual, expected, actual - expected, spec["atol"] + spec["rtol"] * np.abs(expected)))
            result["series"] = "series/" + target.name
        request.node._science_checks.append({"quantity": quantity, "unit": unit, **result})
        assert result["passed"], f"{quantity}: erro {result['max_absolute_error']}; atol={spec['atol']}, rtol={spec['rtol']}"
        return result

    return check


def pytest_addoption(parser):
    """Exponha opções explícitas; a rotina padrão pytest continua disponível."""
    parser.addoption("--offline-verification", action="store_true")
    parser.addoption("--science-report", default=None)
    parser.addoption("--require-science-catalog", action="store_true")
    parser.addoption("--science-profile", default="completo")


def pytest_configure(config):
    """Registre a marca e inicialize o coletor; ative a guarda offline quando solicitada."""
    config.addinivalue_line("markers", "scientific(test_id): verificação com referência e tolerância no catálogo")
    config._science_results = {}
    config._science_collected = set()
    if config.getoption("--offline-verification"):
        from verificar import block_remote_network

        os.environ["ANTARES_TEST_OFFLINE"] = "1"
        os.environ["PYTHONPATH"] = str(HERE) + os.pathsep + os.environ.get("PYTHONPATH", "")
        block_remote_network()


def pytest_collection_modifyitems(config, items):
    """Rejeite IDs desconhecidos para não deixar ensaios fora da rastreabilidade."""
    for item in items:
        marker = item.get_closest_marker("scientific")
        if marker:
            if len(marker.args) != 1 or marker.args[0] not in CATALOG["cases"]:
                raise pytest.UsageError("TEST-ID não registrado: " + item.nodeid)
            config._science_collected.add(marker.args[0])


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Consolide setup/call/teardown sem perder falhas de preparação ou limpeza."""
    result = yield
    outcome = result.get_result()
    marker = item.get_closest_marker("scientific")
    record = item.config._science_results.setdefault(item.nodeid, {
        "nodeid": item.nodeid, "id": marker.args[0] if marker else None,
        "status": "NOT_RUN", "checks": [], "seconds": 0.0,
        "kind": "analytical_or_metamorphic" if marker else "regression_or_integration"})
    record["seconds"] += outcome.duration
    record["checks"] = getattr(item, "_science_checks", [])
    if outcome.failed:
        record.update(status="FAILED", reason=str(outcome.longrepr))
    elif outcome.skipped and record["status"] != "FAILED":
        record.update(status="SKIPPED", reason=str(outcome.longrepr))
    elif outcome.when == "call" and record["status"] == "NOT_RUN":
        record["status"] = "PASSED"


def pytest_sessionfinish(session, exitstatus):
    """Grave evidências e reprove catálogo obrigatório ausente, pulado ou sem verificações."""
    records = list(session.config._science_results.values())
    passed = {r["id"] for r in records if r["id"] and r["status"] == "PASSED" and r["checks"]}
    profile = session.config.getoption("--science-profile")
    required = {key for key, spec in CATALOG["cases"].items()
                if profile in spec.get("profiles", ["rapido", "cientifico", "completo"])}
    missing = sorted(required - passed)
    unverified = [r["nodeid"] for r in records if r["id"] in required and
                  (r["status"] != "PASSED" or not r["checks"])]
    if session.config.getoption("--require-science-catalog") and (missing or unverified):
        session.exitstatus = 1
    destination = session.config.getoption("--science-report")
    if destination:
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"schema_version": 1, "scope": CATALOG["scope"],
            "catalog": CATALOG["cases"], "tests": records, "missing_or_unverified_ids": missing,
            "unverified_variants": unverified,
            "pending_experimental_validation": CATALOG["pending"],
            "exit_code": int(session.exitstatus)}, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
