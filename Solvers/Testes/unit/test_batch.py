"""Controle de lotes: concorrência, isolamento e seleção, sem simular meteorologia.

Workers falsos nestes testes verificam somente a orquestração. A demonstração
integrada e os testes físicos executam RocketPy e a referência ISA de fato.
"""

import json
from pathlib import Path
import shutil
import sys
from threading import Barrier, Lock

import pytest
import yaml

from antares_fd import cli
from antares_fd.config.check import validate_project, format_project_issues
from antares_fd.config.project import input_files, sha256
from antares_fd.environment.selection import (
    canonical_method,
    install_environment,
    resolve_environment,
)
from antares_fd.simulation import batch


@pytest.fixture
def fake_workers(monkeypatch):
    """Registre pedidos de processos, sem representá-los como voos físicos reais."""
    calls = []
    lock = Lock()

    class Runner:
        def __call__(self, command, cwd, log, timeout):
            assert command[:3] == [sys.executable, "-m", "antares_fd.simulation.batch"]
            request = Path(command[-1])
            data = json.loads(request.read_text())
            with lock:
                calls.append(data)
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("Mock de orquestração, não é um voo.\n")
            (request.parent / "result.json").write_text(
                json.dumps({"status": "COMPLETE", "output": None})
            )
            return 0

        def cancel(self):
            pass

    monkeypatch.setattr(batch, "ProcessRunner", Runner)
    return calls


def test_two_scenarios_start_concurrently_and_preserve_source(
    engineering_workspace, fake_workers, monkeypatch
):
    root = engineering_workspace
    project = root / "Projetos/reference"
    before = {
        p.relative_to(project).as_posix(): sha256(p) for p in input_files(project)
    }
    barrier = Barrier(2, timeout=20)
    original = batch.ProcessRunner.__call__

    def synchronized(self, *args, **kwargs):
        barrier.wait()  # Falharia se os dois cálculos fossem sequenciais.
        return original(self, *args, **kwargs)

    monkeypatch.setattr(batch.ProcessRunner, "__call__", synchronized)
    result = batch.execute_batch(
        root, ["reference"], scenarios=["nominal", "ballistic"], jobs=2, offline=True
    )
    assert result["exit_code"] == 0
    assert len(fake_workers) == 2
    assert {tuple(c["scenarios"]) for c in fake_workers} == {
        ("nominal",),
        ("ballistic",),
    }
    assert len({c["snapshot"] for c in fake_workers}) == 1
    assert {
        p.relative_to(project).as_posix(): sha256(p) for p in input_files(project)
    } == before
    assert all(
        Path(c["job_directory"]).is_relative_to(project / "Resultados")
        for c in fake_workers
    )
    document = json.loads(Path(result["manifests"][0]).read_text())
    assert document["status"] == "COMPLETE"
    assert (Path(result["manifests"][0]).parent / "input_hashes.json").is_file()


def test_bad_method_does_not_replace_it_or_stop_good_method(
    engineering_workspace, fake_workers
):
    result = batch.execute_batch(
        engineering_workspace,
        ["reference"],
        atmospheres=["configured", "GFS"],
        jobs=1,
        offline=True,
    )
    assert result["exit_code"] == 1
    assert [c["atmosphere"] for c in fake_workers] == ["configured"]
    document = json.loads(Path(result["manifests"][0]).read_text())
    assert document["status"] == "PARTIAL"
    bad = next(j for j in document["jobs"] if j["atmosphere"] == "GFS")
    assert bad["status"] == "FAILED"
    assert "forecast_init" in bad["error"]


def test_incomplete_rocket_is_blocked_while_other_runs(
    engineering_workspace, fake_workers
):
    root = engineering_workspace
    broken = root / "Projetos/incomplete"
    shutil.copytree(root / "Projetos/reference", broken)
    path = broken / "config/motor.yaml"
    config = yaml.safe_load(path.read_text())
    config["motor"]["thrust_source"] = None
    path.write_text(yaml.safe_dump(config))
    result = batch.execute_batch(
        root, ["reference", "incomplete"], jobs=1, offline=True
    )
    assert result["exit_code"] == 1
    assert [c["project"] for c in fake_workers] == ["reference"]
    blocked = json.loads(Path(result["manifests"][1]).read_text())
    assert blocked["status"] == "BLOCKED"
    assert (
        "motor.thrust_source"
        in (Path(result["manifests"][1]).parent / "DIAGNOSTICO.txt").read_text()
    )


def test_mc_keeps_paired_scenarios_in_one_worker(engineering_workspace, fake_workers):
    result = batch.execute_batch(
        engineering_workspace,
        ["reference"],
        scenarios=["nominal", "ballistic"],
        analysis="both",
        jobs=1,
        samples=2,
    )
    assert result["exit_code"] == 0
    assert len(fake_workers) == 3
    mc = next(c for c in fake_workers if c["analysis"] == "mc")
    assert mc["scenarios"] == ["nominal", "ballistic"]
    assert mc["options"]["samples"] == 2


@pytest.mark.parametrize(
    "options",
    [
        {"jobs": 0},
        {"jobs": 6, "workers": 2},
        {"samples": 0},
        {"scenarios": ["missing"]},
        {"atmospheres": ["UNKNOWN"]},
    ],
)
def test_invalid_request_does_not_create_results(engineering_workspace, options):
    with pytest.raises(ValueError):
        batch.execute_batch(engineering_workspace, ["reference"], **options)
    assert not (engineering_workspace / "Projetos/reference/Resultados").exists()


def test_cli_preserves_matrix_options(monkeypatch, tmp_path):
    captured = []
    monkeypatch.setattr(
        batch,
        "execute_batch",
        lambda *a, **kw: captured.append((a, kw)) or {"exit_code": 1},
    )
    result = cli.main(
        [
            "--repo-root",
            str(tmp_path),
            "run",
            "reference",
            "--scenarios",
            "nominal,ballistic",
            "--atmospheres",
            "ISA,MAGI",
            "--jobs",
            "2",
            "--no-report",
        ]
    )
    assert result == 1
    assert captured[0][1]["atmospheres"] == ["ISA", "MAGI"]
    assert captured[0][1]["scenarios"] == ["nominal", "ballistic"]
    assert captured[0][1]["report"] is False


@pytest.mark.parametrize(
    "args",
    [
        ["mc", "reference", "--resume", "old", "--atmospheres", "ISA"],
        ["run", "reference", "--reference-atmosphere", "--atmospheres", "ISA"],
    ],
)
def test_cli_rejects_ambiguous_atmosphere(args):
    with pytest.raises(SystemExit) as error:
        cli.main(args)
    assert error.value.code == 2


def test_explicit_atmosphere_can_replace_missing_old_profile(
    engineering_workspace, monkeypatch
):
    project = engineering_workspace / "Projetos/reference"
    (project / "config/environment.yaml").write_text(
        "schema_version: 1\nenvironment:\n  type: external_profile\n  profile_directory: Atmosferas/missing\n"
    )
    # MAGI é selecionado, mas não consultado neste teste de configuração.
    override, identity = resolve_environment(
        engineering_workspace, project, "MAGI", project / "unused"
    )
    assert override["type"] == "MAGI"
    assert override["fallback"] == {"enabled": False}
    assert identity["selection"] == "MAGI"
    assert validate_project(
        engineering_workspace,
        "reference",
        environment_override={"type": "standard_atmosphere"},
    )["valid"]
    with pytest.raises((ValueError, OSError)):
        resolve_environment(
            engineering_workspace, project, "configured", project / "unused"
        )


def test_offline_magi_never_requests_network(engineering_workspace):
    project = engineering_workspace / "Projetos/reference"
    with pytest.raises(ValueError, match="offline"):
        resolve_environment(
            engineering_workspace, project, "MAGI", project / "unused", offline=True
        )


def test_partial_models_are_not_offered_as_full_weather():
    for name in ("NRLMSIS", "WRF", "ICON"):
        with pytest.raises(ValueError, match="não disponível"):
            canonical_method(name)
    assert canonical_method("MERRA-2") == "MERRA2"
    assert canonical_method("profile:CaseSensitive") == "profile:CaseSensitive"


def test_imported_neblina_diagnostic_preserves_scientific_blockers(tmp_path):
    root = tmp_path
    project = root / "Projetos/neblina_1_ork"
    (project / "config").mkdir(parents=True)
    (project / "sources").mkdir()
    (project / "config/model.yaml").write_text("schema_version: 1\nmodel:\n  pending_import: true\n")
    (project / "sources/conversion.json").write_text(json.dumps({"blockers":["transição curva exige conversão"]}))
    check = validate_project(
        root, "neblina_1_ork", environment_override={"type": "standard_atmosphere"}
    )
    assert not check["valid"]
    text = format_project_issues(check, root / "Projetos/neblina_1_ork")
    assert "model.pending_import" in text
    assert "massa" in text.lower()
    assert "conversion.json" in text


def test_install_override_keeps_requested_config_and_copies_only_profile(
    engineering_workspace,
):
    project = engineering_workspace / "Projetos/reference"
    original = (project / "config/environment.yaml").read_bytes()
    profile = engineering_workspace / "completed_profile"
    profile.mkdir()
    (profile / "atmosphere.csv").write_text("explicit unit-test fixture")
    (profile / "metadata.json").write_text("{}")
    install_environment(
        project,
        {"type": "external_profile", "profile_directory": str(profile)},
        {"selection": "profile:fixture"},
    )
    assert (project / "sources/requested_environment.yaml").read_bytes() == original
    effective = yaml.safe_load((project / "config/environment.yaml").read_text())
    assert effective["environment"]["profile_directory"] == "Atmosferas/selected"
    assert (project / "Atmosferas/selected/atmosphere.csv").read_bytes() == (
        profile / "atmosphere.csv"
    ).read_bytes()


def test_process_runner_isolates_campaign_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTARES_CAMPAIGN_DIR", "parent_campaign")
    monkeypatch.setenv("ANTARES_MC_WORKERS", "6")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "6")
    log = tmp_path / "process.log"
    runner = batch.ProcessRunner()
    code = runner(
        [sys.executable, "-c", "import os,json; print(json.dumps(dict(os.environ)))"],
        tmp_path,
        log,
        30,
    )
    assert code == 0
    environment = json.loads(log.read_text())
    assert "ANTARES_CAMPAIGN_DIR" not in environment
    assert "ANTARES_MC_WORKERS" not in environment
    assert environment["OPENBLAS_NUM_THREADS"] == "1"
    assert environment["MPLCONFIGDIR"] == str(tmp_path / "matplotlib")
    assert not runner.active
    import os

    assert os.environ["ANTARES_CAMPAIGN_DIR"] == "parent_campaign"


def test_process_timeout_stops_child_and_clears_registry(tmp_path):
    import subprocess

    runner = batch.ProcessRunner()
    with pytest.raises(subprocess.TimeoutExpired):
        runner(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            tmp_path,
            tmp_path / "timeout.log",
            0.2,
        )
    assert not runner.active
    runner.cancel()
    with pytest.raises(InterruptedError):
        runner([sys.executable, "-c", "pass"], tmp_path, tmp_path / "cancelled.log", 1)
    assert not (tmp_path / "cancelled.log").exists()


def test_snapshot_failure_is_local_to_one_project(
    engineering_workspace, fake_workers, monkeypatch
):
    root = engineering_workspace
    shutil.copytree(root / "Projetos/reference", root / "Projetos/changing")
    original = batch.snapshot_inputs

    def freeze(source, destination):
        if source.name == "changing":
            raise ValueError("Entrada alterada durante a cópia")
        return original(source, destination)

    monkeypatch.setattr(batch, "snapshot_inputs", freeze)
    result = batch.execute_batch(root, ["changing", "reference"], jobs=1, offline=True)
    assert result["exit_code"] == 1
    assert [call["project"] for call in fake_workers] == ["reference"]
    blocked = json.loads(Path(result["manifests"][0]).read_text())
    assert blocked["status"] == "BLOCKED"
    diagnostic = json.loads(
        (Path(result["manifests"][0]).parent / "preflight.json").read_text()
    )
    assert any(issue["path"] == "project.snapshot" for issue in diagnostic["issues"])


def test_legacy_reference_option_bypasses_missing_external_profile(engineering_workspace, monkeypatch, tmp_path):
    from antares_fd.simulation.execute import _deterministic
    project = engineering_workspace / "Projetos/reference"
    (project / "config/environment.yaml").write_text("schema_version: 1\nenvironment:\n  type: external_profile\n  profile_directory: Atmosferas/missing\n")
    output = tmp_path / "legacy_reference"
    output.mkdir()

    def reached_solver(config, *args, **kwargs):
        assert config.environment["type"] == "standard_atmosphere"
        raise RuntimeError("reference_reached_solver")

    monkeypatch.setattr("antares_fd.simulation.orchestrator.execute_scenario", reached_solver)
    with pytest.raises(RuntimeError, match="reference_reached_solver"):
        _deterministic(project, output, "nominal", False, reference_atmosphere=True)
    record = json.loads((output / "environment_override.json").read_text())
    assert record["requested_environment"]["profile_directory"] == "Atmosferas/missing"
    assert record["effective_environment"]["type"] == "standard_atmosphere"


def test_configured_atmosphere_must_not_implicitly_become_standard(engineering_workspace, tmp_path):
    project = engineering_workspace / "Projetos/reference"
    (project / "config/environment.yaml").unlink()
    with pytest.raises(ValueError, match="environment.type"):
        resolve_environment(engineering_workspace, project, "configured", tmp_path / "unused", offline=True)
