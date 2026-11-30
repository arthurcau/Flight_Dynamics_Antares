"""Contrato externo: integridade, cobertura, identidade e cópia das entradas."""

import json
from types import SimpleNamespace

import pytest
import yaml

from antares_fd.builders.environment import build_environment
from antares_fd.config.exceptions import ConfigurationError, AtmosphereUnavailableError
from antares_fd.config.project import snapshot_inputs, sha256
from antares_fd.config import load_project_config
from antares_fd.config.input_files import collect_project_model_inputs
from antares_fd.environment.external import load_external_profile
from antares_fd.builders.environment import _base_environment


def sample(tmp_path):
    directory = tmp_path / "Atmosferas/analytical"
    directory.mkdir(parents=True)
    # Construção analítica para teste unitário; não representa meteorologia real.
    (directory / "atmosphere.csv").write_text(
        "altitude_m,pressure_pa,temperature_k,wind_u_ms,wind_v_ms,specific_humidity_kgkg\n0,100000,280,1,2,.01\n1000,90000,274,3,4,.008\n20000,5000,210,4,5,.0001\n"
    )
    info = {
        "method_name": "Analytical unit test",
        "requested_latitude": -22.82,
        "requested_longitude": -47.07,
        "actual_valid_datetime_utc": "2026-11-10T15:00:00Z",
        "altitude_reference": "geometric_MSL",
        "profile_sha256": sha256(directory / "atmosphere.csv"),
    }
    (directory / "metadata.json").write_text(json.dumps(info))
    launch = {
        "site": {"latitude": -22.82, "longitude": -47.07, "elevation": 100},
        "datetime": {"date": "2026-11-10", "time": "15:00:00", "timezone": "UTC"},
    }
    return directory, launch


def test_external_import_has_no_magi_dependency(tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "MAGI", None)
    directory, launch = sample(tmp_path)
    env = build_environment(
        {"type": "external_profile", "profile_directory": str(directory)}, launch
    )
    assert env.wind_velocity_x(1000) == pytest.approx(3)
    assert env.pressure(1000) == pytest.approx(90000)
    assert env.density(1000) == pytest.approx(
        90000 / (287.05 * 274 * (1 + (1 / 0.622 - 1) * 0.008))
    )
    assert env.antares_atmosphere["vertical_air_velocity_used_in_flight"] is False
    with pytest.raises(AtmosphereUnavailableError):
        env.pressure(21000)


def test_external_corruption_and_wrong_time_are_rejected(tmp_path):
    directory, launch = sample(tmp_path)
    launch["datetime"]["time"] = "16:00:00"
    with pytest.raises(ConfigurationError, match="Validade"):
        build_environment(
            {"type": "external_profile", "profile_directory": str(directory)}, launch
        )
    (directory / "atmosphere.csv").write_text("alterado")
    with pytest.raises(ConfigurationError, match="SHA-256"):
        build_environment(
            {"type": "external_profile", "profile_directory": str(directory)}, launch
        )


def test_snapshot_preserves_atmosphere_and_excludes_raw_cache(tmp_path):
    directory, _ = sample(tmp_path / "project")
    (directory / "large.grib2").write_bytes(b"unit test raw")
    snapshot_inputs(tmp_path / "project", tmp_path / "snapshot")
    assert sha256(tmp_path / "snapshot/Atmosferas/analytical/atmosphere.csv") == sha256(
        directory / "atmosphere.csv"
    )
    assert not (tmp_path / "snapshot/Atmosferas/analytical/large.grib2").exists()


@pytest.mark.parametrize("validity", [None, "missing"])
def test_weather_requires_known_validity(tmp_path, validity):
    directory, launch = sample(tmp_path)
    path = directory / "metadata.json"
    info = json.loads(path.read_text())
    info.update(method_name="GFS", forecast_initialization_utc="2020-01-01T00:00:00Z")
    if validity == "missing":
        info.pop("actual_valid_datetime_utc")
    else:
        info["actual_valid_datetime_utc"] = validity
    path.write_text(json.dumps(info))
    with pytest.raises(ConfigurationError, match="actual_valid_datetime_utc"):
        build_environment({"type": "external_profile", "profile_directory": str(directory)}, launch)


def test_reference_validity_stays_null_in_environment_and_replay(tmp_path):
    """A date-independent reference must never acquire a fabricated weather date."""
    from antares_fd.reconstruction.reference import _atmosphere_frame, _archived_environment

    directory, launch = sample(tmp_path)
    path = directory / "metadata.json"
    info = json.loads(path.read_text())
    info.update(method_name="ISA", method_category="EMPIRICAL_REFERENCE",
                actual_valid_datetime_utc=None, forecast_initialization_utc=None,
                forecast_lead_hours=None,
                quality_flags=["REFERENCE_ATMOSPHERE_NOT_WEATHER", "NOT_DATE_SPECIFIC"])
    path.write_text(json.dumps(info))
    profile = load_external_profile(directory, _base_environment(launch))
    assert profile.valid_time_utc is None
    env = build_environment({"type": "external_profile", "profile_directory": str(directory)}, launch)
    assert env.antares_atmosphere["valid_time_utc"] is None
    assert env.antares_atmosphere["actual_valid_datetime_utc"] is None
    replay = _archived_environment(SimpleNamespace(launch=launch),
                                   _atmosphere_frame(SimpleNamespace(env=env)), env.antares_atmosphere)
    assert replay.antares_atmosphere["valid_time_utc"] is None
    assert replay.antares_atmosphere["actual_valid_datetime_utc"] is None


@pytest.fixture
def external_project(engineering_workspace):
    project = engineering_workspace / "Projetos/reference"
    directory, launch = sample(project)
    (directory / "large.grib2").write_bytes(b"not a weather source; unit-test cache")
    (project / "config/environment.yaml").write_text(yaml.safe_dump({
        "environment": {"type": "external_profile", "profile_directory": "Atmosferas/analytical"}
    }))
    path = project / "config/launch.yaml"
    config = yaml.safe_load(path.read_text())
    config["launch"].update(launch)
    path.write_text(yaml.safe_dump(config))
    return project


@pytest.mark.parametrize("kind", ["monte_carlo", "reconstruction"])
def test_shared_snapshots_keep_selected_atmosphere(external_project, tmp_path, kind):
    from antares_fd.reconstruction.reference import _snapshot_inputs
    from antares_fd.simulation.uq_campaign import MonteCarloCampaign

    project = external_project
    if kind == "monte_carlo":
        campaign = MonteCarloCampaign(project.name, project.parents[1], campaign_id="external-profile-test")
        hashes = campaign.snapshot_config(project)
        destination = campaign.root_path / "config_snapshot"
    else:
        destination = tmp_path / "reference_snapshot"
        hashes = _snapshot_inputs(project, destination)
    for name in ("atmosphere.csv", "metadata.json"):
        relative = "Atmosferas/analytical/" + name
        assert hashes[relative] == sha256(project / relative) == sha256(destination / relative)
    assert not (destination / "Atmosferas/analytical/large.grib2").exists()
    config = load_project_config(destination)
    environment = build_environment(config.environment, config.launch)
    assert environment.wind_velocity_x(1000) == pytest.approx(3)
    if kind == "monte_carlo":
        (project / "Atmosferas/analytical/atmosphere.csv").write_text("changed input")
        with pytest.raises(ValueError, match="changed after snapshot"):
            campaign.snapshot_config(project)


def test_atmospheric_snapshot_rejects_external_symlinks(external_project, tmp_path):
    import shutil

    directory = external_project / "Atmosferas/analytical"
    outside = tmp_path / "outside"
    shutil.move(directory, outside)
    directory.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="outside project"):
        collect_project_model_inputs(external_project)
