"""Execute perfis offline e preserve evidências sem alterar modelos ou referências."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import ipaddress
import json
import os
from pathlib import Path
import platform
import runpy
import signal
import socket
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCIENCE = ["Solvers/Testes/unit/test_scientific_physics.py",
           "Solvers/Testes/unit/test_scientific_contracts.py",
           "Solvers/Testes/unit/test_verification_routine.py"]
REUSED = ["test_components_platform.py", "test_numerical_audit_fixes.py",
          "test_external_atmospheric_profile.py", "test_scenarios_and_pairing.py",
          "test_postprocess.py", "test_metrics_provenance.py", "test_vibration.py", "test_design_import.py",
          "test_batch.py", "test_launcher_selection.py", "test_desktop_commands.py"]


def local_host(host):
    """Autorize apenas loopback literal/localhost, sem resolver DNS externo."""
    if isinstance(host, bytes):
        host = host.decode("ascii", errors="replace")
    if host in {None, "", "localhost"}:
        return True
    try:
        return ipaddress.ip_address(str(host).strip("[]")).is_loopback
    except ValueError:
        return False


def block_remote_network():
    """Bloqueie DNS e sockets Python remotos; mantenha IPC local para os workers.

    Esta guarda não é um firewall do sistema operacional. É herdada por novos
    intérpretes desta rotina via sitecustomize e ANTARES_TEST_OFFLINE.
    """
    if getattr(socket, "_antares_offline", False):
        return
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex
    sendto, getaddrinfo = socket.socket.sendto, socket.getaddrinfo

    def check(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6) and not local_host(address[0]):
            raise OSError("OFFLINE_VERIFICATION: conexão remota bloqueada: " + str(address[0]))

    def guarded_connect(sock, address):
        check(sock, address)
        return connect(sock, address)

    def guarded_connect_ex(sock, address):
        check(sock, address)
        return connect_ex(sock, address)

    def guarded_sendto(sock, data, *args):
        check(sock, args[-1])
        return sendto(sock, data, *args)

    def guarded_dns(host, *args, **kwargs):
        if not local_host(host):
            raise OSError("OFFLINE_VERIFICATION: DNS remoto bloqueado: " + str(host))
        return getaddrinfo(host, *args, **kwargs)

    socket.socket.connect = guarded_connect
    socket.socket.connect_ex = guarded_connect_ex
    socket.socket.sendto = guarded_sendto
    socket.getaddrinfo = guarded_dns
    socket._antares_offline = True


def sha256(path):
    """Identifique bytes de código/entrada em blocos, sem modificá-los."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    return digest.hexdigest()


def run_unittest_script(script, destination=None):
    """Execute testes portáteis e rejeite coleção vazia, skips e falhas esperadas.

    Importação e parsing usam dados locais. Um cliente não é considerado
    verificado apenas porque um arquivo de teste terminou sem lançar exceção.
    """
    import types
    import unittest

    namespace = runpy.run_path(str(script), run_name="__offline_checks__")
    module = types.ModuleType("__offline_checks__")
    module.__dict__.update(namespace)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    valid = result.wasSuccessful() and result.testsRun > 0 and not result.skipped and not result.expectedFailures
    evidence = {"status": "PASSED" if valid else "FAILED", "source": str(script),
                "tests_run": result.testsRun, "skipped": [str(x) for x in result.skipped],
                "failures": len(result.failures), "errors": len(result.errors),
                "expected_failures": len(result.expectedFailures),
                "kind": "native_fixture" if script.name.startswith("check_real_") else "analytical_or_contract"}
    if destination:
        Path(destination).write_text(json.dumps(evidence, indent=2) + "\n")
    return 0 if valid else 1


def manifest():
    """Registre código e fixtures locais; exclua ambientes e dados de credenciais."""
    result = {}
    excluded = {".venv", "__pycache__", "Resultados", "results", "cache",
                "dados_cache", "Dados_auxiliares", "Dados", ".git"}
    for directory in (ROOT / "Solvers", ROOT / "Projetos"):
        for base, directories, files in os.walk(directory):
            directories[:] = sorted(set(directories) - excluded)
            for name in sorted(files):
                path = Path(base) / name
                if path.suffix in {".py", ".yaml", ".json", ".xml", ".csv", ".eng", ".grib2", ".nc", ".lock"}:
                    if not path.is_symlink():
                        result[path.relative_to(ROOT).as_posix()] = sha256(path)
    for name in ("requirements.lock", "pyproject.toml", ".github/workflows/ci.yml"):
        result[name] = sha256(ROOT / name)
    return result


def commands(profile, output):
    """Escolha conjuntos explícitos; métodos independentes executam em processos separados."""
    if profile == "atmosferas":
        scripts = sorted((ROOT / "Solvers/Modelos").glob("*/tests/check_*.py"))
        return [[sys.executable, str(HERE / "verificar.py"), "--_script", str(p)] for p in scripts]
    targets = SCIENCE + ["Solvers/Testes/unit/" + name for name in REUSED]
    if profile == "cientifico":
        targets.extend(["Solvers/Testes/integration/test_scientific_reproducibility.py",
                        "Solvers/Testes/integration/test_vibration_flight.py",
                        "Solvers/Testes/integration/test_design_import_flight.py",
                        "Solvers/Testes/integration/test_atmosphere_selection.py"])
    elif profile == "completo":
        targets = []  # pytest.ini mantém a coleção existente, incluindo MAGI.
    return [[sys.executable, "-m", "pytest", "-q", "--offline-verification",
             "--require-science-catalog", "--science-profile=" + profile,
             "--science-report=" + str(output / "scientific.json"),
             "--junitxml=" + str(output / "junit.xml"), *targets]]


def save_reports(output, report):
    """Publique JSON e HTML offline com imagens locais, inclusive em falha."""
    import html

    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    rows = "".join("<tr><td>" + html.escape(step["command"]) + "</td><td>" +
                   html.escape(step["status"]) + "</td><td>" + str(round(step["seconds"], 3)) +
                   "</td><td><a href='" + step["log"] + "'>log</a></td></tr>" for step in report["steps"])
    science = output / "scientific.json"
    detail = ""
    if science.exists():
        data = json.loads(science.read_text())
        for case in data["tests"]:
            if case["id"] is None and case["status"] == "PASSED":
                continue
            detail += "<h3>" + html.escape(case["nodeid"]) + " — " + case["status"] + "</h3>"
            if case["id"]:
                detail += "<p>" + html.escape(case["id"] + ": " + data["catalog"][case["id"]]["reference"]) + "</p>"
            detail += "<pre>" + html.escape(json.dumps(case["checks"], indent=2, ensure_ascii=False)) + "</pre>"
            for check in case["checks"]:
                if "series" in check:
                    import csv
                    import matplotlib
                    matplotlib.use("Agg")
                    import matplotlib.pyplot as plt

                    source = output / check["series"]
                    with source.open() as stream:
                        reader = csv.DictReader(stream)
                        coordinate = reader.fieldnames[0]
                        values = list(reader)
                    columns = {key: [float(row[key]) for row in values] for key in values[0]}
                    figure, axes = plt.subplots(2, 1, figsize=(7, 5), sharex=True, layout="constrained")
                    axes[0].plot(columns[coordinate], columns["reference"], label="Referência")
                    axes[0].plot(columns[coordinate], columns["actual"], "--", label="Calculado")
                    axes[0].set_ylabel(check["unit"])
                    axes[0].set_title(check["quantity"])
                    axes[0].legend()
                    axes[1].plot(columns[coordinate], columns["residual"], label="Resíduo")
                    axes[1].plot(columns[coordinate], columns["limit"], ":", label="Limite ±")
                    axes[1].plot(columns[coordinate], [-x for x in columns["limit"]], ":")
                    axes[1].set(xlabel=coordinate, ylabel="Erro / " + check["unit"])
                    axes[1].legend()
                    figure.savefig(source.with_suffix(".png"), dpi=130)
                    plt.close(figure)
                    detail += "<p><a href='" + check["series"] + "'>CSV</a></p><img alt='Referência e resíduo' width='700' src='" + str(Path(check["series"]).with_suffix(".png")) + "'>"
    body = ("<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>Verificação offline</title>"
            "<style>body{font:16px sans-serif;max-width:1100px;margin:2em auto;padding:1em}"
            "td,th{padding:.5em;border:1px solid #aaa}table{border-collapse:collapse}pre{white-space:pre-wrap}</style>"
            "<h1>Verificação offline — " + report["status"] + "</h1>"
            "<p>Perfil: " + report["profile"] + ". Validação experimental: PENDENTE.</p>"
            "<p>A aprovação refere-se aos casos executados e não certifica o foguete ou o voo.</p>"
            "<p><a href='report.json'>Proveniência JSON</a></p><table><tr><th>Comando</th><th>Estado</th>"
            "<th>Segundos</th><th>Evidência</th></tr>" + rows + "</table>" + detail + "</html>")
    (output / "report.html").write_text(body, encoding="utf-8")


def main(argv=None):
    """Execute a rotina offline com limite por processo e retorno não zero em falhas."""
    if len(sys.argv) == 3 and sys.argv[1] == "--_script":
        block_remote_network()
        script = Path(sys.argv[2]).resolve()
        if not script.is_relative_to(ROOT / "Solvers/Modelos") or not script.name.startswith("check_"):
            raise ValueError("Script fora dos ensaios atmosféricos autorizados")
        sys.argv = [str(script)]
        sys.path.insert(0, str(script.parent))
        return run_unittest_script(script, os.environ.get("ANTARES_CHECK_REPORT"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--perfil", choices=("rapido", "cientifico", "completo", "atmosferas"), default="rapido")
    parser.add_argument("--output", type=Path, help="pasta nova para as evidências")
    parser.add_argument("--timeout", type=float, default=600, help="limite de segundos por processo")
    args = parser.parse_args(argv)
    if args.timeout <= 0 or not args.timeout < float("inf"):
        parser.error("--timeout deve ser finito e positivo")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = args.output or HERE / "Resultados" / (stamp + "_" + uuid.uuid4().hex[:8])
    if output.is_symlink() or output.exists():
        parser.error("Escolha uma pasta de saída nova; evidências anteriores não são substituídas")
    output.mkdir(parents=True)
    output = output.resolve()
    versions = {}
    for name in ("rocketpy", "numpy", "scipy", "pytest", "xarray", "cfgrib", "eccodes", "netCDF4"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    before = manifest()
    report = {"schema_version": 1, "profile": args.perfil, "status": "RUNNING",
              "started_utc": datetime.now(timezone.utc).isoformat(), "python": sys.version,
              "interpreter": sys.executable, "platform": platform.platform(), "packages": versions,
              "input_hashes": before, "offline": "Python DNS/socket guard; loopback IPC allowed",
              "experimental_validation": "PENDING_NOT_ESTABLISHED_BY_SOFTWARE_TESTS",
              "steps": [], "limitations": ["No live provider acquisition or external numerical solver execution.",
                  "Pitot/vented-tailcone flight validation awaits calibrated hardware data."]}
    environment = {**os.environ, "ANTARES_TEST_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1",
                   "MPLBACKEND": "Agg", "MPLCONFIGDIR": str(output / "matplotlib"),
                   "PYTHONPATH": str(HERE) + os.pathsep + os.environ.get("PYTHONPATH", ""),
                   "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    failed = False
    try:
        selected = commands(args.perfil, output)
        if not selected:
            failed = True
            report["error"] = "Nenhum ensaio selecionado"
        for index, command in enumerate(selected):
            log = f"step_{index + 1:02d}.log"
            step = {"command": " ".join(command), "status": "RUNNING", "log": log, "seconds": 0.0}
            report["steps"].append(step)
            start = time.perf_counter()
            print("Executando:", step["command"], flush=True)
            with (output / log).open("w") as stream:
                try:
                    step_environment = {**environment, "ANTARES_CHECK_REPORT": str(output / f"step_{index + 1:02d}.json")}
                    with subprocess.Popen(command, cwd=ROOT, env=step_environment, stdout=stream,
                                          stderr=subprocess.STDOUT, start_new_session=os.name == "posix") as process:
                        try:
                            code = process.wait(timeout=args.timeout)
                        except (subprocess.TimeoutExpired, KeyboardInterrupt):
                            if os.name == "posix":
                                os.killpg(process.pid, signal.SIGKILL)
                            else:
                                process.kill()
                            process.wait()
                            raise
                    step.update(exit_code=code, status="PASSED" if code == 0 else "FAILED")
                except subprocess.TimeoutExpired:
                    step.update(status="TIMEOUT", exit_code=None)
                except KeyboardInterrupt:
                    step.update(status="INTERRUPTED", exit_code=None)
                    raise
                finally:
                    step["seconds"] = time.perf_counter() - start
            failed |= step["status"] != "PASSED"
        report["status"] = "FAILED" if failed else "PASSED"
        if args.perfil != "atmosferas" and not (output / "scientific.json").is_file():
            report.update(status="FAILED", error="Relatório científico obrigatório não foi gerado")
            failed = True
    except KeyboardInterrupt:
        report["status"] = "INTERRUPTED"
        return 130
    except Exception as exc:
        report.update(status="FAILED", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        after = manifest()
        report["inputs_changed"] = before != after
        if before != after:
            report["status"] = "FAILED"
            failed = True
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        try:
            save_reports(output, report)
        except Exception as exc:
            failed = True
            report.update(status="FAILED", report_generation_error=f"{type(exc).__name__}: {exc}")
            (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
            print("Falha ao gerar apresentação; consulte:", output / "report.json", flush=True)
        else:
            print("Relatório:", output / "report.html", flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
