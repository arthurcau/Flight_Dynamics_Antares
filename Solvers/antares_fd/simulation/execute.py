"""Execução direta de um cenário, com cópia das entradas e resultados locais."""
from __future__ import annotations

import dataclasses
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import platform
import uuid

import numpy as np
import pandas as pd

from antares_fd.analysis.provenance import get_git_provenance
from antares_fd.config.check import validate_project, format_project_issues
from antares_fd.config.project import contained, identifier, project_path, results_path, sha256, snapshot_inputs, input_files
from antares_fd.storage import write_json_atomic, write_parquet_atomic


def plain(value):
    """Converta métricas para JSON; valores não avaliados são null, não números inventados."""
    if dataclasses.is_dataclass(value):
        return {field.name: plain(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [plain(item) for item in value]
    if isinstance(value, np.generic):
        return plain(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def software_provenance(root: Path) -> dict:
    """Registre Python, bibliotecas, código e dependências usados nesta execução."""
    versions = {}
    for name in ("rocketpy", "numpy", "scipy", "pandas", "pyarrow", "PyYAML", "matplotlib", "multiprocess", "netCDF4"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    lock = root / "requirements.lock"
    return {"python": platform.python_version(), "platform": platform.platform(),
            "packages": versions, "git": get_git_provenance(root),
            "requirements_sha256": sha256(lock) if lock.exists() else None}


def _deterministic(project: Path, output: Path, scenario: str, report: bool, *, reference_atmosphere=False):
    """Integre um voo e exporte métricas, séries, atmosfera, trajetória e PDF opcional."""
    from antares_fd.analysis.metrics import extract_flight_metrics
    from antares_fd.config import load_project_config
    from antares_fd.environment.archive import archive_environment
    from antares_fd.simulation.orchestrator import execute_scenario
    from antares_fd.simulation.scenarios import apply_scenario
    from rocketpy.simulation.flight_data_exporter import FlightDataExporter

    config = load_project_config(project, environment_override={"type": "standard_atmosphere"}) if reference_atmosphere else load_project_config(project)
    if reference_atmosphere:
        import yaml
        source = project / "config/environment.yaml"
        requested = yaml.safe_load(source.read_text(encoding="utf-8")) if source.is_file() else None
        write_json_atomic({"requested_environment": plain(requested.get("environment", requested) if isinstance(requested, dict) else requested),
                           "effective_environment": {"type": "standard_atmosphere"},
                           "reason": "Seleção explícita de atmosfera padrão, sem vento, para referência de software; não reproduz meteorologia de um voo real."},
                          output / "environment_override.json")
    flight = execute_scenario(config, project, scenario_id=scenario, print_summary=False)
    metrics = extract_flight_metrics(flight, config=apply_scenario(config, scenario), project_dir=project)
    document = plain(metrics)
    series = document.pop("timeseries")
    document.pop("atmosphere")
    write_json_atomic(document, output / "master_metrics.json")
    frame = pd.DataFrame(series)
    write_parquet_atomic(frame, output / "timeseries.parquet")
    frame.to_csv(output / "timeseries.csv", index=False)
    archive_environment(flight.env, output)
    FlightDataExporter(flight).export_kml(file_name=str(output / "trajectory.kml"), altitude_mode="absolute")
    from antares_fd.reporting.postprocess import postprocess_flight
    from antares_fd.reporting.vibration import export_vibration
    export_vibration(flight, apply_scenario(config, scenario), project, output)
    postprocess_flight(metrics, output, label=f"{project.name} · {scenario} · {output.name}",
                       atmosphere=pd.read_parquet(output / "atmosphere_input.parquet"))
    if report:
        from antares_fd.reporting.pdf_report import FlightDynamicsReport
        FlightDynamicsReport(flight=flight, config=apply_scenario(config, scenario), project_dir=project, run_id=output.name).generate(output / "relatorio.pdf")


def execute_run(root: Path, project_id: str, *, scenario: str = "nominal", report: bool = True, reference_atmosphere: bool = False,
                environment_override: dict | None = None, atmosphere_identity: dict | None = None, model_project_dir: Path | None = None) -> Path:
    """Valide, congele entradas e execute um cenário; retorne a pasta dos resultados.

    Cada execução tem uma pasta própria. Ctrl+C interrompe o cálculo; falhas
    deixam um registro explícito e não são publicadas como simulações completas.
    """
    from antares_fd.simulation.scenarios import SCENARIOS
    if scenario not in SCENARIOS:
        raise ValueError("Cenário desconhecido: " + scenario)
    project = project_path(root, project_id)
    model_project = Path(model_project_dir or project).resolve()
    if reference_atmosphere and environment_override is not None:
        raise ValueError("Selecione uma atmosfera por execução; --reference-atmosphere não pode acompanhar outro modelo.")
    validation = validate_project(model_project.parent, model_project.name, direct=True,
                                  environment_override={"type":"standard_atmosphere"} if reference_atmosphere or environment_override is not None else None)
    if not validation["valid"]:
        raise ValueError("Projeto inválido. " + format_project_issues(validation, project))
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + identifier(scenario) + "_" + uuid.uuid4().hex[:6]
    output = results_path(root, project.name) / run_id
    output.mkdir(parents=True, exist_ok=False)
    record = {"project": project.name, "scenario": scenario, "status": "RUNNING",
              "execution_options": {"reference_atmosphere": reference_atmosphere},
              "created_utc": datetime.now(timezone.utc).isoformat(), "software": software_provenance(root)}
    if atmosphere_identity is not None:
        record["atmosphere_selection"] = atmosphere_identity
    try:
        snapshot = output / "inputs" / project.name
        record["inputs"] = snapshot_inputs(model_project, snapshot)
        if environment_override is not None:
            from antares_fd.environment.selection import install_environment
            record["requested_inputs"] = dict(record["inputs"])
            install_environment(snapshot, environment_override, atmosphere_identity)
            record["inputs"] = {path.relative_to(snapshot).as_posix(): sha256(path) for path in input_files(snapshot)}
        frozen = validate_project(output / "inputs", project.name, direct=True,
                                  environment_override={"type": "standard_atmosphere"} if reference_atmosphere else None)
        if not frozen["valid"]:
            raise ValueError("As entradas copiadas não passaram na validação.")
        write_json_atomic(record, output / "run.json")
        if reference_atmosphere:
            _deterministic(snapshot, output, scenario, report, reference_atmosphere=True)
        else:
            _deterministic(snapshot, output, scenario, report)
        record["artifacts"] = {path.relative_to(output).as_posix(): sha256(path) for path in output.rglob("*")
                               if path.is_file() and path.name != "run.json"}
        record["status"] = "COMPLETE"
    except BaseException as exc:
        record["status"] = "CANCELLED" if isinstance(exc, KeyboardInterrupt) else "FAILED"
        record["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        record["finished_utc"] = datetime.now(timezone.utc).isoformat()
        write_json_atomic(record, output / "run.json")
    return output


def verify_run(path: Path) -> dict:
    """Confira hashes de uma execução sem recalcular a trajetória."""
    record = json.loads((path / "run.json").read_text(encoding="utf-8"))
    invalid = []
    for relative, expected in record.get("artifacts", {}).items():
        try:
            if sha256(contained(path, relative, exists=True)) != expected:
                invalid.append(relative)
        except (OSError, ValueError):
            invalid.append(relative)
    return {"valid": record.get("status") == "COMPLETE" and bool(record.get("artifacts")) and not invalid, "invalid": invalid}
