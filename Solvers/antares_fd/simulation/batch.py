"""Lotes de simulações isoladas, com concorrência limitada e falhas por tarefa.

O processo principal congela cada foguete uma vez e prepara cada perfil externo
uma vez. Cada cálculo usa um intérprete próprio, isolando Matplotlib, variáveis de
campanha e bibliotecas numéricas. Não altera os YAMLs originais dos foguetes.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from threading import Event, Lock
from types import SimpleNamespace
import uuid

from antares_fd.config.check import validate_project, format_project_issues
from antares_fd.config.project import project_path, snapshot_inputs
from antares_fd.environment.selection import (
    canonical_method,
    resolve_environment,
    install_environment,
)
from antares_fd.storage import write_json_atomic

SUCCESS = {"COMPLETE", "COMPLETE_NOT_CONVERGED"}
TERMINAL = SUCCESS | {"FAILED", "BLOCKED", "CANCELLED", "PARTIAL"}


def utc():
    """Retorne o horário de registro UTC, sem representar data de lançamento."""
    return datetime.now(timezone.utc).isoformat()


class ProcessRunner:
    """Controle processos e seus descendentes, inclusive durante Ctrl+C."""

    def __init__(self, *, termination_grace_s=3):
        if not 0 < termination_grace_s <= 60:
            raise ValueError("termination_grace_s deve estar entre 0 e 60 segundos")
        self.termination_grace_s = termination_grace_s
        self.active, self.lock, self.cancelled = set(), Lock(), Event()

    def __call__(self, command, cwd, log, timeout=3600):
        """Execute um comando sem shell, com log próprio e limite de duração."""
        if self.cancelled.is_set():
            raise InterruptedError("Lote cancelado")
        env = os.environ.copy()
        env["MPLBACKEND"] = "Agg"
        for key in list(env):
            if (
                key.startswith(
                    ("ANTARES_CAMPAIGN_", "ANTARES_MC_", "ANTARES_CURRENT_SCENARIO")
                )
                or key == "ANTARES_COMPACT_OUTPUTS"
            ):
                env.pop(key, None)
        for key in (
            "OPENBLAS_NUM_THREADS",
            "OMP_NUM_THREADS",
            "MKL_NUM_THREADS",
            "NUMEXPR_NUM_THREADS",
        ):
            env[key] = "1"
        source = Path(__file__).resolve().parents[2]
        env["PYTHONPATH"] = os.pathsep.join(
            [str(source), str(source / "Modelos"), env.get("PYTHONPATH", "")]
        )
        log.parent.mkdir(parents=True, exist_ok=True)
        env["MPLCONFIGDIR"] = str(log.parent / "matplotlib")
        with log.open("w", encoding="utf-8") as stream:
            process = subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=os.name == "posix",
            )
            with self.lock:
                self.active.add(process)
            try:
                if self.cancelled.is_set():
                    self._terminate(process)
                return process.wait(timeout=timeout)
            except BaseException:
                self._terminate(process)
                raise
            finally:
                with self.lock:
                    self.active.discard(process)

    def _terminate(self, process):
        """Finalize também workers MC no grupo criado para a tarefa Linux/WSL."""
        if process.poll() is not None:
            return
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGINT)
            else:
                process.terminate()
            try:
                process.wait(timeout=self.termination_grace_s)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                process.wait(timeout=3)
        except ProcessLookupError:
            pass

    def cancel(self):
        """Impeça novas tarefas e interrompa processos já ativos."""
        self.cancelled.set()
        with self.lock:
            processes = list(self.active)
        for process in processes:
            self._terminate(process)


def _write_manifest(folder, project, jobs, atmospheres, options):
    """Persista progresso por projeto; sucesso não é convergência estatística."""
    rows = [dict(row) for row in jobs if row["project"] == project]
    states = {row["status"] for row in rows}
    if states and states <= SUCCESS:
        status = (
            "COMPLETE_NOT_CONVERGED"
            if "COMPLETE_NOT_CONVERGED" in states
            else "COMPLETE"
        )
    elif states and states <= TERMINAL:
        status = (
            "CANCELLED"
            if states == {"CANCELLED"}
            else "PARTIAL"
            if states & SUCCESS
            else "BLOCKED"
            if states == {"BLOCKED"}
            else "FAILED"
        )
    else:
        status = "RUNNING"
    document = {
        "schema_version": 1,
        "project": project,
        "batch_id": folder.name,
        "status": status,
        "updated_utc": utc(),
        "options": options,
        "jobs": rows,
        "atmospheres": {
            k: v for k, v in atmospheres.items() if v["project"] == project
        },
    }
    write_json_atomic(document, folder / "batch.json")
    return document


def execute_batch(
    root,
    project_ids,
    *,
    scenarios=("nominal",),
    atmospheres=("configured",),
    analysis="deterministic",
    jobs=2,
    workers=1,
    samples=100,
    profile="debug",
    report=True,
    offline=False,
):
    """Execute projetos × métodos × análises; MC agrupa cenários com população comum.

    jobs limita estudos simultâneos; workers limita os casos de cada campanha.
    Provedores falhos e projetos incompletos são registrados sem impedir tarefas
    independentes. As figuras continuam nos resultados do foguete correspondente.
    """
    from antares_fd.simulation.scenarios import SCENARIOS
    from antares_fd.simulation.uq_campaign import PROFILES

    root = Path(root).resolve()
    limit = min(os.cpu_count() or 1, 6)
    if type(jobs) is not int or not 1 <= jobs <= limit:
        raise ValueError(f"jobs deve estar entre 1 e {limit}")
    if type(workers) is not int or workers < 1 or jobs * workers > limit:
        raise ValueError(f"jobs × workers não pode ultrapassar {limit} CPUs")
    if type(samples) is not int or not 1 <= samples <= 20000:
        raise ValueError("samples deve estar entre 1 e 20000")
    if analysis not in {"deterministic", "mc", "both"}:
        raise ValueError("analysis deve ser deterministic, mc ou both")
    if profile not in PROFILES:
        raise ValueError("Perfil Monte Carlo desconhecido: " + profile)
    scenarios = tuple(dict.fromkeys(scenarios))
    methods = tuple(dict.fromkeys(canonical_method(s) for s in atmospheres))
    if not scenarios or any(s not in SCENARIOS for s in scenarios):
        raise ValueError("Selecione cenários válidos")
    if not methods or not project_ids:
        raise ValueError("Selecione ao menos um foguete e uma atmosfera")
    projects = list(
        {
            project_path(root, name).name: project_path(root, name)
            for name in project_ids
        }.values()
    )
    batch_id = (
        "lote_"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "_"
        + uuid.uuid4().hex[:6]
    )
    folders, plans, preparation = {}, [], {}
    options = dict(
        analysis=analysis,
        jobs=jobs,
        workers=workers,
        samples=samples,
        profile=profile,
        offline=offline,
        scenarios=list(scenarios),
    )
    for project in projects:
        folder = project / "Resultados" / batch_id
        folder.mkdir(parents=True, exist_ok=False)
        folders[project.name] = folder
        check = validate_project(
            root, project.name, environment_override={"type": "standard_atmosphere"}
        )
        if check["valid"]:
            try:
                snapshot = folder / "inputs" / project.name
                hashes = snapshot_inputs(project, snapshot)
                frozen_check = validate_project(
                    snapshot.parent,
                    snapshot.name,
                    direct=True,
                    environment_override={"type": "standard_atmosphere"},
                )
                if not frozen_check["valid"]:
                    raise ValueError("Snapshot do lote inválido: " + project.name)
                write_json_atomic(hashes, folder / "input_hashes.json")
            except (OSError, ValueError) as exc:
                check = {
                    **check,
                    "valid": False,
                    "issues": [
                        *check["issues"],
                        {
                            "path": "project.snapshot",
                            "severity": "error",
                            "message": str(exc),
                        },
                    ],
                }
        write_json_atomic(check, folder / "preflight.json")
        if not check["valid"]:
            message = format_project_issues(check, project)
            (folder / "DIAGNOSTICO.txt").write_text(message + "\n", encoding="utf-8")
            print(message, flush=True)
        for index, method in enumerate(methods):
            key = f"{project.name}:{index}"
            preparation[key] = {
                "project": project.name,
                "selection": method,
                "status": "PENDING" if check["valid"] else "BLOCKED",
            }
            analyses = (
                ["deterministic"]
                if analysis == "deterministic"
                else ["mc"]
                if analysis == "mc"
                else ["deterministic", "mc"]
            )
            for kind in analyses:
                for group in (
                    [list(scenarios)] if kind == "mc" else [[s] for s in scenarios]
                ):
                    job_id = f"job_{len(plans) + 1:03d}"
                    plans.append(
                        {
                            "id": job_id,
                            "project": project.name,
                            "analysis": kind,
                            "scenarios": group,
                            "atmosphere_key": key,
                            "atmosphere": method,
                            "status": "PLANNED" if check["valid"] else "BLOCKED",
                            "output": None,
                            "error": None
                            if check["valid"]
                            else str(folder / "DIAGNOSTICO.txt"),
                        }
                    )

    def publish():
        """O processo principal é o único escritor dos manifestos de lote."""
        return [
            _write_manifest(folders[p.name], p.name, plans, preparation, options)
            for p in projects
        ]

    publish()
    runner = ProcessRunner()
    pool = ThreadPoolExecutor(max_workers=jobs)
    try:

        def prepare(key, item):
            """Prepare uma única atmosfera por projeto/método, fora dos solvers de voo."""
            folder = folders[item["project"]]
            directory = folder / "atmospheres" / ("method_" + key.rsplit(":", 1)[1])
            snapshot = folder / "inputs" / item["project"]
            print(
                f"Preparando atmosfera: {item['project']} / {item['selection']}",
                flush=True,
            )
            override, identity = resolve_environment(
                root,
                snapshot,
                item["selection"],
                directory,
                offline=offline,
                process=runner,
                source_project=project_path(root, item["project"]),
            )
            return override, identity

        pending = {
            pool.submit(prepare, key, item): key
            for key, item in preparation.items()
            if item["status"] == "PENDING"
        }
        for future in as_completed(pending):
            key = pending[future]
            try:
                override, identity = future.result()
                preparation[key].update(
                    status="READY", environment=override, identity=identity
                )
            except Exception as exc:
                preparation[key].update(
                    status="FAILED", error=f"{type(exc).__name__}: {exc}"
                )
                print(
                    f"Atmosfera indisponível: {preparation[key]['project']} / {preparation[key]['selection']}: {exc}",
                    flush=True,
                )
                for row in plans:
                    if row["atmosphere_key"] == key:
                        row.update(status="FAILED", error=preparation[key]["error"])
            publish()

        def calculate(row):
            """Inicie o worker isolado, com entradas congeladas e arquivo de resultado."""
            folder = folders[row["project"]] / "jobs" / row["id"]
            folder.mkdir(parents=True, exist_ok=False)
            request = {
                **row,
                "root": str(root),
                "snapshot": str(folders[row["project"]] / "inputs" / row["project"]),
                "job_directory": str(folder),
                "environment": preparation[row["atmosphere_key"]]["environment"],
                "identity": preparation[row["atmosphere_key"]]["identity"],
                "options": options,
                "report": report,
                "batch_id": batch_id,
            }
            write_json_atomic(request, folder / "request.json")
            code = runner(
                [
                    sys.executable,
                    "-m",
                    "antares_fd.simulation.batch",
                    "--worker",
                    str(folder / "request.json"),
                ],
                root,
                folder / "execution.log",
                86400,
            )
            result_path = folder / "result.json"
            if not result_path.is_file():
                return {
                    "status": "FAILED",
                    "error": f"Worker terminou com código {code}; consulte {folder / 'execution.log'}",
                    "log": str(folder / "execution.log"),
                }
            result = json.loads(result_path.read_text(encoding="utf-8"))
            result["log"] = str(folder / "execution.log")
            if code and result["status"] in SUCCESS:
                result.update(
                    status="FAILED", error=f"Código de saída inesperado: {code}"
                )
            return result

        tasks = {}
        for row in plans:
            if row["status"] != "PLANNED":
                continue
            row["status"] = "QUEUED"
            tasks[pool.submit(calculate, dict(row))] = row
        publish()
        for future in as_completed(tasks):
            row = tasks[future]
            try:
                row.update(future.result())
            except Exception as exc:
                row.update(status="FAILED", error=f"{type(exc).__name__}: {exc}")
            print(
                f"[{row['status']}] {row['project']} / {row['analysis']} / {','.join(row['scenarios'])} / {row['atmosphere']}"
                + (
                    f" → {row['output']}"
                    if row.get("output")
                    else f" — {row.get('error')}"
                ),
                flush=True,
            )
            publish()
    except KeyboardInterrupt:
        runner.cancel()
        for row in plans:
            if row["status"] not in TERMINAL:
                row.update(status="CANCELLED", error="Interrompido pelo usuário")
        publish()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    documents = publish()
    for project in projects:
        print(
            "Manifesto do lote: " + str(folders[project.name] / "batch.json"),
            flush=True,
        )
    return {
        "status": "COMPLETE"
        if all(d["status"] in SUCCESS for d in documents)
        else "PARTIAL_OR_FAILED",
        "manifests": [str(folders[p.name] / "batch.json") for p in projects],
        "jobs": plans,
        "exit_code": 0 if all(d["status"] in SUCCESS for d in documents) else 1,
    }


def worker(request_path):
    """Execute somente uma tarefa; registre erro e traceback no log dessa tarefa."""
    request_path = Path(request_path).resolve()
    data = json.loads(request_path.read_text(encoding="utf-8"))
    directory = Path(data["job_directory"]).resolve()
    if directory != request_path.parent:
        raise ValueError("Diretório de worker incompatível")
    root = Path(data["root"]).resolve()
    project = project_path(root, data["project"])
    if not directory.is_relative_to(project / "Resultados"):
        raise ValueError("Worker deve pertencer aos resultados do foguete")
    result = {
        "status": "FAILED",
        "output": None,
        "started_utc": utc(),
        "pid": os.getpid(),
    }
    print(
        f"Iniciando {data['analysis']}: {data['project']} / {data['atmosphere']} / {','.join(data['scenarios'])}",
        flush=True,
    )
    try:
        if data["analysis"] == "deterministic":
            from antares_fd.simulation.execute import execute_run

            output = execute_run(
                root,
                project.name,
                scenario=data["scenarios"][0],
                report=data["report"],
                model_project_dir=Path(data["snapshot"]),
                environment_override=data["environment"],
                atmosphere_identity=data["identity"],
            )
            result.update(status="COMPLETE", output=str(output))
        elif data["analysis"] == "mc":
            from antares_fd.cli import _run_script
            from antares_fd.simulation.controller import run_campaign
            from antares_fd.simulation.uq_campaign import campaign_path_for

            snapshot = directory / "inputs" / project.name
            snapshot_inputs(Path(data["snapshot"]), snapshot)
            install_environment(snapshot, data["environment"], data["identity"])
            campaign_id = data["batch_id"] + "_" + data["id"] + "_mc"
            args = SimpleNamespace(
                profile=data["options"]["profile"],
                scenario=data["scenarios"][0],
                scenarios=",".join(data["scenarios"]),
                all_scenarios=False,
                resume=None,
                samples=data["options"]["samples"],
                workers=data["options"]["workers"],
                campaign_id=campaign_id,
            )

            class Errors:
                """Erro de opções no worker é propagado sem encerrar o processo principal."""

                def error(self, message):
                    raise ValueError(message)

            run_campaign(
                root, project, args, _run_script, Errors(), model_project_dir=snapshot
            )
            output = campaign_path_for(root, project.name, campaign_id)
            manifest = json.loads(
                (output / "manifest.json").read_text(encoding="utf-8")
            )
            result.update(status=manifest["status"], output=str(output))
        else:
            raise ValueError("Análise de worker desconhecida")
    except BaseException as exc:
        result.update(
            status="CANCELLED" if isinstance(exc, KeyboardInterrupt) else "FAILED",
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    finally:
        result["finished_utc"] = utc()
        write_json_atomic(result, directory / "result.json")
    return 0 if result["status"] in SUCCESS else 1


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Worker interno de um lote Antares")
    parser.add_argument("--worker", type=Path, required=True)
    raise SystemExit(worker(parser.parse_args().worker))
