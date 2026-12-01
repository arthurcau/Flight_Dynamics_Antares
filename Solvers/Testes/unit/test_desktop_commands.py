"""Paridade CLI/GUI e controle de processos; não simula dados científicos."""

from pathlib import Path
import json
import sys
from threading import Event

import pytest

from antares_fd.desktop_commands import (
    CommandSession,
    command_arguments,
    command_catalog,
    display_command,
    list_results,
    related_projects,
    validate_arguments,
)


EXAMPLES = {
    ("complete-ork",): dict(project="reference",simulation="Nominal_experimental",launch_project="reference",jar="Dados/OpenRocket-24.12.jar",sampling_rate="100"),
    ("mc",): dict(
        project="reference",
        samples="2",
        workers="1",
        profile="debug",
        resume="previous",
    ),
    ("run",): dict(
        project="reference",
        scenario="ballistic",
        no_report=True,
        reference_atmosphere=True,
    ),
    ("batch",): dict(
        projects=["reference", "another"],
        scenarios="nominal,ballistic",
        atmospheres="MAGI,ISA",
        analysis="both",
        jobs="2",
        workers="1",
        samples="2",
        profile="debug",
        offline=True,
    ),
    ("report",): dict(run_id="previous", project="reference"),
    ("archive",): dict(campaign_id="previous", project="reference"),
    ("check",): dict(project="reference"),
    ("telemetry", "audit"): dict(
        project="reference",
        source="Dados/voo real.txt",
        metadata="config/metadata.yaml",
        output="Projetos/reference/Resultados/audit",
    ),
    ("telemetry", "process"): dict(
        project="reference",
        audit="Projetos/reference/Resultados/audit",
        section="DADOS DE VOO",
        output="Projetos/reference/Resultados/processed",
    ),
    ("import-ork",): dict(
        file="Dados/projeto real.ork",
        output="Projetos/reference/Resultados/import.yaml",
    ),
    ("import-rocket",): dict(
        file="Dados/projeto real.ork",
        project="new_rocket",
        configuration="config/complemento real.yaml",
    ),
    ("reference",): dict(
        project="reference",
        variant="CURRENT_MODEL",
        output="Projetos/reference/Resultados/ref",
    ),
    ("replay",): dict(
        archive="Projetos/reference/Resultados/ref",
        output="Projetos/reference/Resultados/replay",
    ),
    ("postprocess",): dict(
        source="Projetos/reference/Resultados/flight",
        output="Projetos/reference/Resultados/plots",
    ),
}


@pytest.mark.parametrize("path", list(EXAMPLES))
def test_every_cli_command_roundtrips_all_supplied_values(tmp_path, path):
    spec = next(s for s in command_catalog() if s.path == path)
    values = EXAMPLES[path]
    argv = command_arguments(tmp_path, spec, values)
    parsed = validate_arguments(tmp_path, argv)
    assert parsed.command == path[0]
    for key, value in values.items():
        actual = getattr(parsed, key)
        if isinstance(actual, Path):
            assert actual == Path(value)
        elif isinstance(actual, (int,float)) and not isinstance(actual, bool):
            assert actual == float(value)
        else:
            assert actual == value


def test_catalog_has_every_leaf_and_telemetry_subcommands():
    paths = {s.path for s in command_catalog()}
    assert paths == set(EXAMPLES), (
        "Novo comando da CLI precisa de exemplo de paridade e cobertura gráfica."
    )
    assert (
        validate_arguments(Path.cwd(), ["validate", "reference"]).command == "validate"
    )


def test_invalid_or_missing_field_fails_before_a_child_process(tmp_path):
    spec = next(s for s in command_catalog() if s.path == ("mc",))
    with pytest.raises(ValueError, match="obrigatório"):
        command_arguments(tmp_path, spec, {})
    with pytest.raises(ValueError, match="invalid int value"):
        command_arguments(tmp_path, spec, dict(project="reference", samples="abc"))


def test_command_preserves_spaces_and_does_not_execute_shell(tmp_path):
    spec = next(s for s in command_catalog() if s.path == ("import-ork",))
    file = "Dados/a b; literal $(not_a_command).ork"
    argv = command_arguments(tmp_path, spec, dict(file=file, output="out file.yaml"))
    assert argv[1] == file
    assert "simular.py" in display_command(tmp_path, argv)
    assert validate_arguments(tmp_path, argv).file == Path(file)


def test_context_finds_project_from_artifact_paths(tmp_path):
    assert related_projects(
        tmp_path,
        [
            "postprocess",
            str(tmp_path / "Projetos/reference/Resultados/run"),
            "--output",
            str(tmp_path / "Projetos/reference/Resultados/new"),
        ],
    ) == ["reference"]
    with pytest.raises(ValueError):
        related_projects(tmp_path, ["check", "../escape"])


def test_new_import_is_not_created_by_gui_constructor(
    engineering_workspace, monkeypatch
):
    root = engineering_workspace
    new = root / "Projetos/new_rocket"
    session = CommandSession(
        root, ["import-rocket", "design.ork", "--project", "new_rocket"]
    )
    assert not new.exists()

    def importer(command, cwd, log, timeout):
        assert command[:2] == [sys.executable, "-u"]
        assert command[2].endswith("Projetos/simular.py")
        (new / "config").mkdir(parents=True)
        log.write_text("Importação parcial da CLI.\n")
        return 2

    monkeypatch.setattr(session, "runner", importer)
    session.start()
    session.thread.join(timeout=10)
    assert not session.running
    assert session.returncode == 2
    assert len(session.saved_logs) == 1
    record = json.loads((session.saved_logs[0].parent / "session.json").read_text())
    assert record["status"] == "FAILED"
    assert session.read_output() == "Importação parcial da CLI.\n"
    assert list_results(root, "new_rocket")[0]["kind"] == "Interface"
    session.close()


def test_session_log_reads_utf8_across_blocks_and_saves_complete_output(
    engineering_workspace, monkeypatch
):
    root = engineering_workspace
    session = CommandSession(root, ["check", "reference"])
    text = "á" * 40000 + "\nfinished\n"

    def fake(command, cwd, log, timeout):
        log.write_text(text, encoding="utf-8")
        return 0

    monkeypatch.setattr(session, "runner", fake)
    session.start()
    session.thread.join(timeout=10)
    output = ""
    while piece := session.read_output():
        output += piece
    assert output == text
    assert session.saved_logs[0].read_text() == text
    assert (
        json.loads((session.saved_logs[0].parent / "session.json").read_text())[
            "exit_code"
        ]
        == 0
    )
    session.close()


def test_session_cancel_is_asynchronous_and_cannot_close_active(
    engineering_workspace, monkeypatch
):
    session = CommandSession(engineering_workspace, ["check", "reference"])
    started, stopped = Event(), Event()

    class Runner:
        def __call__(self, command, cwd, log, timeout):
            log.write_text("calculando\n")
            started.set()
            assert stopped.wait(timeout=10)
            return 130

        def cancel(self):
            stopped.set()

    monkeypatch.setattr(session, "runner", Runner())
    session.start()
    assert started.wait(timeout=10)
    with pytest.raises(RuntimeError, match="Aguarde"):
        session.close()
    session.cancel()
    session.thread.join(timeout=10)
    assert not session.running
    assert (
        json.loads((session.saved_logs[0].parent / "session.json").read_text())[
            "status"
        ]
        == "CANCELLED"
    )
    session.close()


def test_results_keep_corrupt_metadata_visible(engineering_workspace):
    root = engineering_workspace
    folder = root / "Projetos/reference/Resultados/broken"
    folder.mkdir(parents=True)
    (folder / "run.json").write_text("{broken")
    rows = list_results(root, "reference")
    assert rows[0]["status"] == "METADADOS ILEGÍVEIS"
    assert rows[0]["error"]


def test_portable_command_uses_repo_relative_paths_for_hpc(tmp_path):
    import shlex

    argv = [
        "postprocess",
        str(tmp_path / "Projetos/reference/Resultados/flight"),
        "--output",
        str(tmp_path / "Projetos/reference/Resultados/new"),
    ]
    text = display_command(tmp_path, argv, portable=True)
    command = shlex.split(text)
    assert command[:2] == [".venv/bin/python", "Projetos/simular.py"]
    assert command[3] == "Projetos/reference/Resultados/flight"
    assert "--repo-root" not in command
    assert str(tmp_path) not in text


def test_cli_help_needs_no_tkinter(monkeypatch):
    from antares_fd.cli import main

    monkeypatch.setitem(sys.modules, "tkinter", None)
    with pytest.raises(SystemExit) as result:
        main(["--help"])
    assert result.value.code == 0


def test_gui_help_and_display_error_work_without_desktop():
    import os
    import subprocess
    script = Path(__file__).resolve().parents[3]/'Projetos/simular_gui.py'
    result = subprocess.run([sys.executable,str(script),'--help'],capture_output=True,text=True,timeout=30)
    assert result.returncode == 0
    assert '--repo-root' in result.stdout
    environment = dict(os.environ,DISPLAY='',WAYLAND_DISPLAY='')
    result = subprocess.run([sys.executable,str(script)],env=environment,capture_output=True,text=True,timeout=30)
    assert result.returncode == 2
    assert 'simular.py' in result.stderr
