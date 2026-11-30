"""Regressão física e reprodução das entradas pelo fluxo simples de terminal."""
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from antares_fd import cli
from antares_fd.simulation.execute import execute_run, verify_run


def test_deterministic_run_preserves_inputs_metrics_and_integrity(engineering_workspace):
    root = engineering_workspace
    path = execute_run(root, "reference", report=False)
    assert path.parent == root / "Projetos/reference/Resultados"
    record = json.loads((path / "run.json").read_text())
    assert record["status"] == "COMPLETE"
    metrics = json.loads((path / "master_metrics.json").read_text())
    baseline = json.loads((Path(__file__).parents[1] / "fixtures/reference_project/expected.json").read_text())
    for key, specification in baseline["metrics"].items():
        assert metrics[key] == pytest.approx(specification["value"], abs=specification["absolute_tolerance"]), key
    assert (path / "atmosphere_input.parquet").exists()
    assert record["software"]["packages"]["rocketpy"]
    assert verify_run(path)["valid"]
    assert len(pd.read_parquet(path / "timeseries.parquet")) > 100
    snapshot = path / "inputs/reference/config/vehicle.yaml"
    frozen_bytes = snapshot.read_bytes()
    original = root / "Projetos/reference/config/vehicle.yaml"
    document = yaml.safe_load(original.read_text())
    document["vehicle"]["mass_properties"]["mass_without_motor"] += 1
    original.write_text(yaml.safe_dump(document))
    assert snapshot.read_bytes() == frozen_bytes
    assert verify_run(path)["valid"]
    (path / "master_metrics.json").write_text("{}")
    assert not verify_run(path)["valid"]


def test_invalid_project_never_creates_a_run(engineering_workspace):
    root = engineering_workspace
    path = root / "Projetos/reference/config/motor.yaml"
    document = yaml.safe_load(path.read_text())
    document["motor"]["thrust_source"] = None
    path.write_text(yaml.safe_dump(document))
    with pytest.raises(ValueError, match="Projeto inválido"):
        execute_run(root, "reference", report=False)
    assert not (root / "Projetos/reference/Resultados").exists()


def test_canonical_mc_runs_frozen_inputs_in_project_results(engineering_workspace):
    root = engineering_workspace
    assert cli.main(["--repo-root", str(root), "mc", "reference", "--profile", "debug", "--samples", "1", "--workers", "1"]) == 0
    path = next((root / "Projetos/reference/Resultados").iterdir())
    manifest = json.loads((path / "manifest.json").read_text())
    assert manifest["requested_samples"] == 1
    assert manifest["completed_scenario_ids"] == ["nominal"]
    assert (path / "config_snapshot/config/vehicle.yaml").exists()
    assert (path / "scenarios/nominal/atmospheres/nominal/atmosphere_input.parquet").exists()
    outputs = pd.read_parquet(path / "scenarios/nominal/outputs.parquet")
    assert len(outputs) == 1
    assert outputs.iloc[0]["apogee_agl"] == pytest.approx(2530.68665, abs=3)


def test_mc_executes_frozen_external_reference_without_magi(engineering_workspace, monkeypatch):
    """Run one real RocketPy case using an explicit analytical reference profile."""
    from antares_fd.builders.environment import _base_environment
    from antares_fd.config import load_project_config
    from antares_fd.config.project import sha256
    import sys
    import numpy as np

    monkeypatch.setitem(sys.modules, "MAGI", None)
    root = engineering_workspace
    project = root / "Projetos/reference"
    launch = load_project_config(project).launch
    reference = _base_environment(launch)
    directory = project / "Atmosferas/isa_reference"
    directory.mkdir(parents=True)
    grid = np.arange(0.0, 20001.0, 100.0)
    frame = pd.DataFrame({"altitude_m": grid, "pressure_pa": reference.pressure(grid),
                          "temperature_k": reference.temperature(grid),
                          "wind_u_ms": np.zeros(len(grid)), "wind_v_ms": np.zeros(len(grid))})
    frame.to_csv(directory / "atmosphere.csv", index=False)
    metadata = {"method_name": "ISA software-test reference", "method_category": "EMPIRICAL_REFERENCE",
                "requested_latitude": reference.latitude, "requested_longitude": reference.longitude,
                "actual_valid_datetime_utc": None, "forecast_initialization_utc": None,
                "forecast_lead_hours": None, "altitude_reference": "geometric_MSL",
                "quality_flags": ["REFERENCE_ATMOSPHERE_NOT_WEATHER", "NOT_DATE_SPECIFIC", "WIND_ASSUMED_ZERO_EXPLICITLY"],
                "profile_sha256": sha256(directory / "atmosphere.csv")}
    (directory / "metadata.json").write_text(json.dumps(metadata))
    (project / "config/environment.yaml").write_text(yaml.safe_dump({"environment": {
        "type": "external_profile", "profile_directory": "Atmosferas/isa_reference"}}))
    assert cli.main(["--repo-root", str(root), "mc", "reference", "--profile", "debug", "--samples", "1", "--workers", "1"]) == 0
    output = next((project / "Resultados").iterdir())
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["status"] == "COMPLETE"
    relative = "Atmosferas/isa_reference/atmosphere.csv"
    assert manifest["configuration_hashes"][relative] == sha256(output / "config_snapshot" / relative)
    results = pd.read_parquet(output / "scenarios/nominal/outputs.parquet")
    assert len(results) == 1
    assert 2400 < results.iloc[0]["apogee_agl"] < 2700
    archive = output / "scenarios/nominal/atmospheres/nominal/atmosphere_input.json"
    provenance = json.loads(archive.read_text())["provenance"]
    assert provenance["valid_time_utc"] is None
    assert provenance["actual_valid_datetime_utc"] is None


def test_completed_mc_resume_keeps_cases_and_does_not_start_workers(engineering_workspace, monkeypatch):
    """Uma retomada completa não deve sortear ou integrar novamente os casos."""
    root = engineering_workspace
    arguments = ["--repo-root", str(root), "mc", "reference", "--profile", "debug", "--samples", "1", "--workers", "1"]
    assert cli.main(arguments) == 0
    path = next((root / "Projetos/reference/Resultados").iterdir())
    original = pd.read_parquet(path / "scenarios/nominal/outputs.parquet")
    def forbidden(*args, **kwargs):
        """Rejeite a criação de novos casos após a conclusão da campanha."""
        pytest.fail("Uma retomada completa não deve iniciar workers")
    monkeypatch.setattr("antares_fd.simulation.monte_carlo.ConfiguredMonteCarlo.simulate", forbidden)
    assert cli.main(["--repo-root", str(root), "mc", "reference", "--resume", path.name]) == 0
    pd.testing.assert_frame_equal(original, pd.read_parquet(path / "scenarios/nominal/outputs.parquet"))
