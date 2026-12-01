"""Contratos da interface desktop, independentes do Tk e dos solvers físicos.

Os formulários são derivados do parser real da CLI. Execuções usam simular.py
em outro processo; a interface nunca integra trajetórias nem altera modelos.
"""

from __future__ import annotations

import argparse
import codecs
from contextlib import redirect_stderr
from dataclasses import dataclass
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import shlex
import shutil
import sys
import tempfile
from threading import Thread
import traceback
import uuid

from antares_fd.cli import build_parser
from antares_fd.config.project import contained, identifier
from antares_fd.storage import write_json_atomic


@dataclass(frozen=True)
class CommandSpec:
    """Comando folha e argumentos da CLI que originam seus controles gráficos."""

    path: tuple[str, ...]
    actions: tuple[argparse.Action, ...]
    help: str


def command_catalog() -> list[CommandSpec]:
    """Leia a árvore argparse, incluindo subcomandos e deduplicando aliases.

    A inspeção de _actions é somente leitura e fica concentrada aqui. O teste de
    paridade exige que cada comando declarado continue acessível pelo formulário.
    """
    result = []

    def visit(parser, path, inherited=()):
        sub = next(
            (a for a in parser._actions if isinstance(a, argparse._SubParsersAction)),
            None,
        )
        actions = inherited + tuple(
            a
            for a in parser._actions
            if a.dest not in {"help", "repo_root"} and a is not sub
        )
        if sub is None:
            result.append(
                CommandSpec(
                    path, actions, parser.description or parser.format_usage().strip()
                )
            )
            return
        seen = set()
        for name, child in sub.choices.items():
            if id(child) in seen:
                continue
            seen.add(id(child))
            visit(child, path + (name,), actions)

    visit(build_parser(), ())
    return result


def validate_arguments(root: Path, argv: list[str]):
    """Valide sintaxe/tipos pela CLI e converta erros argparse em ValueError."""
    errors = io.StringIO()
    try:
        with redirect_stderr(errors):
            return build_parser().parse_args(["--repo-root", str(root), *argv])
    except SystemExit as exc:
        raise ValueError(errors.getvalue().strip() or "Argumentos inválidos") from exc


def command_arguments(root: Path, spec: CommandSpec, values: dict) -> list[str]:
    """Converta campos em argv sem shell; preserve caminhos contendo espaços."""
    argv = list(spec.path)
    for action in spec.actions:
        value = values.get(action.dest, "")
        if isinstance(action, argparse._StoreTrueAction):
            if value:
                argv.append(action.option_strings[0])
            continue
        if value is None or value == "" or value == []:
            if not action.option_strings or action.required:
                raise ValueError("Preencha o campo obrigatório: " + action.dest)
            continue
        parts = (
            list(value)
            if isinstance(value, (tuple, list))
            else shlex.split(str(value))
            if action.nargs in ("+", "*")
            else [str(value)]
        )
        if action.option_strings:
            argv.append(action.option_strings[0])
        argv.extend(parts)
    validate_arguments(root, argv)
    return argv


def project_names(root: Path) -> list[str]:
    """Descubra foguetes por config/, sem consultar atmosfera ou construir modelos."""
    directory = root / "Projetos"
    if not directory.is_dir():
        return []
    return sorted(
        p.name
        for p in directory.iterdir()
        if p.is_dir()
        and not p.is_symlink()
        and (p / "config").is_dir()
        and p.name != "Modelo"
    )


def related_projects(root: Path, argv: list[str]) -> list[str]:
    """Identifique destinos dos logs, inclusive comandos baseados em arquivos."""
    args = validate_arguments(root, argv)
    names = list(getattr(args, "projects", []) or [])
    if getattr(args, "project", None):
        names.append(args.project)
    for key in ("source", "archive", "output"):
        value = getattr(args, key, None)
        if not isinstance(value, Path):
            continue
        value = value if value.is_absolute() else root / value
        try:
            parts = value.resolve().relative_to((root / "Projetos").resolve()).parts
            if parts:
                names.append(parts[0])
        except ValueError:
            continue
    return list(dict.fromkeys(identifier(n) for n in names))


def list_results(root: Path, project: str) -> list[dict]:
    """Liste execuções sem reprocessar ou modificar artefatos científicos."""
    folder = contained(root, "Projetos/" + identifier(project) + "/Resultados")
    if not folder.is_dir():
        return []
    result = []
    for path in sorted(folder.iterdir(), reverse=True):
        if not path.is_dir() or path.is_symlink():
            continue
        row = {"name": path.name, "path": path, "status": "PASTA", "kind": "Resultados"}
        for filename, kind in [
            ("run.json", "Voo"),
            ("batch.json", "Lote"),
            ("manifest.json", "Campanha"),
            ("session.json", "Interface"),
            ("report.json", "Verificação"),
        ]:
            source = path / filename
            if not source.is_file():
                continue
            try:
                if source.stat().st_size > 4 * 1024 * 1024:
                    raise ValueError("Metadados maiores que 4 MiB")
                document = json.loads(source.read_text(encoding="utf-8"))
                if not isinstance(document, dict):
                    raise ValueError("Metadados devem conter um objeto JSON")
                row.update(status=document.get("status", "REGISTRADO"), kind=kind)
            except (ValueError, OSError) as exc:
                row.update(status="METADADOS ILEGÍVEIS", error=str(exc))
            break
        result.append(row)
    return result


def display_command(root: Path, argv: list[str], *, portable=False) -> str:
    """Mostre uma chamada reproduzível, com quoting apropriado ao sistema local."""
    import os
    import subprocess

    script = Path(__file__).resolve().parents[2] / "Projetos/simular.py"
    if portable:
        arguments = []
        for value in argv:
            path = Path(value)
            try:
                value = (
                    path.relative_to(root).as_posix() if path.is_absolute() else value
                )
            except ValueError:
                pass  # Caminhos externos precisam existir ou ser ajustados no destino.
            arguments.append(value)
        return shlex.join([".venv/bin/python", "Projetos/simular.py", *arguments])
    command = [sys.executable, "-u", str(script), "--repo-root", str(root), *argv]
    return subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)


class CommandSession:
    """Execute uma chamada da CLI sem bloquear a GUI, com log e parada do grupo.

    O log temporário recebe a saída integral. Ao terminar, cada projeto associado
    recebe uma cópia em Resultados/interface_<id>; importações novas só recebem
    esse diretório depois que o próprio importador criou o projeto.
    """

    def __init__(self, root: Path, argv: list[str]):
        from antares_fd.simulation.batch import ProcessRunner

        self.root = root.resolve()
        validate_arguments(self.root, argv)
        self.argv = list(argv)
        self.projects = related_projects(self.root, self.argv)
        self.runner = ProcessRunner(termination_grace_s=25)
        self.temporary = tempfile.TemporaryDirectory(prefix="antares-gui-")
        self.log = Path(self.temporary.name) / "console.log"
        self.offset = 0
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.cancel_requested = False
        self.returncode = None
        self.error = None
        self.saved_logs = []
        self.started = datetime.now(timezone.utc)
        self.thread = Thread(target=self._execute, daemon=True, name="antares-gui-cli")

    @property
    def running(self):
        """Indique trabalho ativo, incluindo a gravação final do log por projeto."""
        return self.thread.is_alive()

    def start(self):
        """Inicie uma vez o processo de cálculo com o mesmo Python da interface."""
        self.thread.start()

    def _execute(self):
        """Aguarde o filho fora do Tk; preserve retorno, traceback e metadados."""
        script = Path(__file__).resolve().parents[2] / "Projetos/simular.py"
        command = [
            sys.executable,
            "-u",
            str(script),
            "--repo-root",
            str(self.root),
            *self.argv,
        ]
        try:
            self.returncode = self.runner(command, self.root, self.log, 86400)
        except Exception as exc:
            self.error = str(exc)
            self.returncode = 130 if self.cancel_requested else 2
            with self.log.open("a", encoding="utf-8") as stream:
                traceback.print_exc(file=stream)
        finally:
            self._save_logs()

    def _save_logs(self):
        """Copie a saída integral para projetos existentes; nunca crie um foguete."""
        key = (
            "interface_"
            + self.started.strftime("%Y%m%dT%H%M%SZ")
            + "_"
            + uuid.uuid4().hex[:6]
        )
        record = {
            "schema_version": 1,
            "status": "COMPLETE"
            if self.returncode == 0
            else "CANCELLED"
            if self.cancel_requested
            else "FAILED",
            "argv": self.argv,
            "command": display_command(self.root, self.argv),
            "exit_code": self.returncode,
            "started_utc": self.started.isoformat(),
            "finished_utc": datetime.now(timezone.utc).isoformat(),
        }
        for name in self.projects:
            try:
                project = contained(self.root, "Projetos/" + name)
                if not (project / "config").is_dir():
                    continue
                folder = contained(project, "Resultados/" + key)
                folder.mkdir(parents=True, exist_ok=False)
                shutil.copy2(self.log, folder / "console.log")
                write_json_atomic(record, folder / "session.json")
                self.saved_logs.append(folder / "console.log")
            except (OSError, ValueError) as exc:
                self.error = (
                    (self.error + "; " if self.error else "")
                    + "Falha ao salvar log: "
                    + str(exc)
                )

    def read_output(self):
        """Leia até 64 KiB adicionais, preservando UTF-8 entre blocos de saída."""
        if not self.log.is_file():
            return ""
        with self.log.open("rb") as stream:
            stream.seek(self.offset)
            block = stream.read(65536)
        self.offset += len(block)
        return self.decoder.decode(block).replace("\r", "\n")

    def cancel(self):
        """Solicite parada assíncrona para manter o event loop da janela responsivo."""
        if self.running and not self.cancel_requested:
            self.cancel_requested = True
            Thread(
                target=self.runner.cancel, daemon=True, name="antares-gui-stop"
            ).start()

    def close(self):
        """Remova apenas temporários próprios, depois de encerrar o subprocesso."""
        if self.running:
            raise RuntimeError("Aguarde o cancelamento antes de fechar a sessão")
        self.temporary.cleanup()
