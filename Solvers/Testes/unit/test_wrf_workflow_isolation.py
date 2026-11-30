"""Filesystem isolation tests with simulated stages; these do not validate WRF physics."""

import importlib.util
import json
from pathlib import Path
import sys

import pytest


@pytest.fixture
def workflow(monkeypatch):
    directory = Path(__file__).resolve().parents[2] / "Modelos/WRF_METHOD"
    for name, filename in (("profile_io", "profile_io.py"), ("tested_wrf_workflow", "workflow.py")):
        spec = importlib.util.spec_from_file_location(name, directory / filename)
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
    return module


@pytest.fixture
def installation(tmp_path):
    """Build external-installation fixtures, including stale outputs and resource symlinks."""
    wps, wrf = tmp_path / "WPS", tmp_path / "WRF/run"
    wps.mkdir()
    wrf.mkdir(parents=True)
    for name in ("geogrid", "ungrib", "metgrid", "real", "wrf"):
        directory = wps if name in ("geogrid", "ungrib", "metgrid") else wrf
        (directory / (name + ".exe")).write_text("fixture executable; not a real solver")
    for component, table in (("geogrid", "GEOGRID.TBL"), ("metgrid", "METGRID.TBL")):
        directory = wps / component
        directory.mkdir()
        source = directory / (table + ".ARW")
        source.write_text("original table")
        (directory / table).symlink_to(source)
    (wps / "geogrid.log").write_text("original external log")
    (wps / "geo_em.d01.nc").write_text("old geography output")
    (wrf / "wrfout_d01_stale").write_text("old forecast output")
    (wrf / "geogrid.stdout.log").write_text("original external stdout")
    resource = tmp_path / "RRTM_DATA"
    resource.write_text("original radiation data")
    (wrf / "RRTM_DATA").symlink_to(resource)
    config = {"wps_directory": str(wps), "wrf_run_directory": str(wrf)}
    for key in ("namelist_wps", "namelist_input", "vtable", "initial"):
        source = tmp_path / key
        source.write_text("original input")
        config[key] = str(source)
    config["initial_boundary_files"] = [config.pop("initial")]
    return config


def test_stage_writes_preserve_external_installations(workflow, installation, tmp_path, monkeypatch):
    config = installation
    external = {
        path: path.read_bytes()
        for directory in (tmp_path / "WPS", tmp_path / "WRF")
        for path in directory.rglob("*") if path.is_file()
    }
    resource = tmp_path / "RRTM_DATA"
    external[resource] = resource.read_bytes()
    external[Path(config["vtable"])] = b"original input"
    stages = []

    def simulate_stage(command, *, cwd, **kwargs):
        """Simulate ordinary solver writes to logs, tables and a native-output filename."""
        stages.append(Path(command[-1]).stem)
        (cwd / "geogrid.log").write_text("new local log")
        (cwd / "RRTM_DATA").write_text("local radiation data")
        (cwd / "geogrid/GEOGRID.TBL").write_text("local table")
        (cwd / "Vtable").write_text("local Vtable")
        assert not (cwd / "geo_em.d01.nc").exists()
        assert not (cwd / "wrfout_d01_stale").exists()
        if stages[-1] == "wrf":
            (cwd / "wrfout_d01_new").write_text("unit-test native-output placeholder")

    monkeypatch.setattr(workflow.subprocess, "run", simulate_stage)
    output, record = workflow.run(config, tmp_path / "cache", 1)
    assert stages == ["geogrid", "ungrib", "metgrid", "real", "wrf"]
    assert record["status"] == "COMPLETED"
    assert output.name == "wrfout_d01_new"
    assert not (output.parent / "RRTM_DATA").is_symlink()
    assert not (output.parent / "geogrid").is_symlink()
    for path, original in external.items():
        assert path.read_bytes() == original, path
    manifest = json.loads((output.parent / "execution.json").read_text())
    assert str(tmp_path / "WPS/geogrid/GEOGRID.TBL") in manifest["input_hashes"]


def test_stale_output_cannot_mark_a_run_complete(workflow, installation, tmp_path, monkeypatch):
    monkeypatch.setattr(workflow.subprocess, "run", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="without a native output"):
        workflow.run(installation, tmp_path / "cache", 1)
    manifest = next((tmp_path / "cache").glob("*/execution.json"))
    assert json.loads(manifest.read_text())["status"] == "FAILED"


def test_cache_cannot_be_inside_external_installation(workflow, installation, tmp_path):
    with pytest.raises(ValueError, match="outside the external"):
        workflow.run(installation, tmp_path / "WPS/cache", 1)


def test_missing_active_table_fails_before_solver_execution(workflow, installation, tmp_path, monkeypatch):
    (tmp_path / "WPS/geogrid/GEOGRID.TBL").unlink()
    def forbidden(*args, **kwargs):
        pytest.fail("A solver stage ran with missing prerequisites")
    monkeypatch.setattr(workflow.subprocess, "run", forbidden)
    with pytest.raises(FileNotFoundError, match="GEOGRID.TBL"):
        workflow.run(installation, tmp_path / "cache", 1)
