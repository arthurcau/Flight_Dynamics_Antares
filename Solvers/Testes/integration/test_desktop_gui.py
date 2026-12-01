"""Exercícios reais do Tk e da CLI, habilitados em uma sessão gráfica local.

Execute ANTARES_TEST_GUI=1 python -m pytest .../test_desktop_gui.py. Sem essa
opção a coleta HPC não exige Tk nem display. Com a opção, Tk ausente é falha.
"""

import os
import shutil
import time

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("ANTARES_TEST_GUI") != "1",
    reason="Requer sessão desktop e ANTARES_TEST_GUI=1; testes headless ficam em unit/test_desktop_commands.py",
)


@pytest.fixture
def app(engineering_workspace):
    import tkinter as tk
    from antares_fd.desktop import DesktopApp

    window = tk.Tk()
    window.withdraw()
    gui = DesktopApp(window, engineering_workspace)
    yield gui
    gui.cancel()
    deadline = time.monotonic() + 40
    while gui.session and gui.session.running and time.monotonic() < deadline:
        window.update()
        time.sleep(0.01)
    if gui.session and gui.session.running:
        pytest.fail("Worker gráfico não encerrou após cancelamento")
    window.after_cancel(gui._poll_id)
    for session in gui.sessions:
        session.close()
    window.destroy()


def drive_until_idle(app, timeout=40):
    deadline = time.monotonic() + timeout
    ticks = 0
    while time.monotonic() < deadline:
        app.window.update()
        ticks += 1
        if (
            app.session
            and not app.session.running
            and getattr(app.session, "shown", False)
            and not app.pending
        ):
            return ticks
        time.sleep(0.01)
    pytest.fail("Execução da GUI excedeu o tempo limite")


def test_every_command_has_all_fields_and_hpc_copy(app):
    for label, spec in app.spec_by_label.items():
        app.tool_name.set(label)
        app.render_form()
        app.window.update_idletasks()
        assert set(app.fields) == {a.dest for a in spec.actions}
    app.copy_simulation()
    assert "simular.py" in app.window.clipboard_get()
    assert "--atmospheres configured" in app.window.clipboard_get()


def test_gui_executes_real_check_and_keeps_editing_state(app):
    shutil.copytree(app.root / "Projetos/reference", app.root / "Projetos/another")
    app.refresh_projects()
    app.result_project.set("another")
    original_label = app.tool_name.get()
    app.fields["samples"].set("123")
    app.check_projects()
    ticks = drive_until_idle(app)
    assert ticks > 2  # O event loop permanece ativo enquanto a CLI trabalha.
    assert app.session.returncode == 0
    assert "valid" in app.console.get("1.0", "end")
    assert app.tool_name.get() == original_label
    assert app.fields["samples"].get() == "123"
    assert app.session.saved_logs[0].is_file()
    assert app.result_tree.get_children()
    assert app.result_project.get() == "reference"


def test_gui_runs_selected_batch_with_same_arguments(app, monkeypatch):
    captured = []
    monkeypatch.setattr(app, "execute", lambda argv: captured.append(argv))
    app.projects.listbox.selection_set(0)
    app.scenarios.listbox.selection_set(0, "end")
    app.atmospheres.listbox.selection_clear(0, "end")
    index = app.atmospheres.keys.index("ISA")
    app.atmospheres.listbox.selection_set(index)
    app.offline.set(True)
    app.pdf.set(False)
    app.run_simulations()
    argv = captured[0]
    assert argv[:2] == ["batch", "reference"]
    assert argv[argv.index("--atmospheres") + 1] == "ISA"
    assert "--offline" in argv and "--no-report" in argv


def test_gui_verifies_multiple_projects_sequentially(app):
    shutil.copytree(app.root / "Projetos/reference", app.root / "Projetos/another")
    app.refresh_projects()
    app.projects.listbox.selection_set(0, "end")
    app.check_projects()
    drive_until_idle(app)
    assert len(app.sessions) == 2
    assert all(s.returncode == 0 for s in app.sessions)
    assert {s.projects[0] for s in app.sessions} == {"reference", "another"}


def test_gui_shows_real_failure_in_log_without_claiming_success(app):
    import yaml

    path = app.root / "Projetos/reference/config/motor.yaml"
    document = yaml.safe_load(path.read_text())
    document["motor"]["thrust_source"] = None
    path.write_text(yaml.safe_dump(document))
    app.check_projects()
    drive_until_idle(app)
    assert app.session.returncode == 1
    assert "erro" in app.status.get()
    assert "motor.thrust_source" in app.console.get("1.0", "end")


def test_main_actions_remain_visible_in_small_window(app):
    app.window.deiconify()
    app.window.geometry('900x700+30+30')
    app.window.update()
    for widget in (app.run_button,app.check_button,app.cancel_button):
        assert widget.winfo_height() >= 24
        assert widget.winfo_y() >= 0
    app.notebook.select(app.tools)
    app.window.update()
    assert app.tool_run.winfo_height() >= 24
