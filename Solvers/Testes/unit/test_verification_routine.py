"""A rotina deve preservar evidências de falha e impedir falsa aprovação/offline aparente."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

import verificar


def test_offline_guard_is_inherited_by_python_workers(tmp_path):
    """Teste a guarda antes de qualquer tentativa: mesmo uma falha não acessa a rede."""
    script = """import socket
from types import SimpleNamespace
assert getattr(socket, '_antares_offline', False)
for check in (lambda: socket.getaddrinfo('example.com',443),
              lambda: socket.socket.connect(SimpleNamespace(family=socket.AF_INET),('203.0.113.1',443))):
    try:
        check()
    except OSError as exc:
        assert 'OFFLINE_VERIFICATION' in str(exc)
    else:
        raise AssertionError('A guarda permitiu tráfego remoto')
"""
    env = {**os.environ, "ANTARES_TEST_OFFLINE": "1", "PYTHONPATH": str(verificar.HERE)}
    subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=env, check=True, timeout=15)


@pytest.mark.parametrize("exit_code", [0, 7])
def test_runner_publishes_success_and_failure(monkeypatch, tmp_path, exit_code):
    """Subprocessos mínimos verificam a rotina; não são casos científicos."""
    monkeypatch.setattr(verificar, "manifest", lambda: {"fixture": "unchanged"})
    monkeypatch.setattr(verificar, "commands", lambda *args: [[sys.executable, "-c", f"raise SystemExit({exit_code})"]])
    output = tmp_path / "evidence"
    code = verificar.main(["--perfil", "atmosferas", "--output", str(output)])
    report = json.loads((output / "report.json").read_text())
    assert code == bool(exit_code)
    assert report["status"] == ("FAILED" if exit_code else "PASSED")
    assert report["experimental_validation"].startswith("PENDING")
    assert (output / "report.html").is_file()
    assert (output / "step_01.log").is_file()
    with pytest.raises(SystemExit):
        verificar.main(["--output", str(output)])


def test_input_change_cannot_be_published_as_passed(monkeypatch, tmp_path):
    state = iter(({"fixture": "before"}, {"fixture": "after"}))
    monkeypatch.setattr(verificar, "manifest", lambda: next(state))
    monkeypatch.setattr(verificar, "commands", lambda *args: [])
    output = tmp_path / "evidence"
    assert verificar.main(["--perfil", "atmosferas", "--output", str(output)]) == 1
    assert json.loads((output / "report.json").read_text())["inputs_changed"]


def test_missing_scientific_evidence_is_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(verificar, "manifest", lambda: {})
    monkeypatch.setattr(verificar, "commands", lambda *args: [])
    assert verificar.main(["--perfil", "rapido", "--output", str(tmp_path / "evidence")]) == 1


def test_timeout_is_failure_with_report(monkeypatch, tmp_path):
    monkeypatch.setattr(verificar, "manifest", lambda: {})
    monkeypatch.setattr(verificar, "commands", lambda *args: [[sys.executable, "-c", "import time; time.sleep(10)"]])
    output = tmp_path / "evidence"
    assert verificar.main(["--perfil", "atmosferas", "--timeout", ".05", "--output", str(output)]) == 1
    assert json.loads((output / "report.json").read_text())["steps"][0]["status"] == "TIMEOUT"


def test_all_portable_atmospheric_checks_are_in_offline_profile():
    expected = sorted((verificar.ROOT / "Solvers/Modelos").glob("*/tests/check_*.py"))
    selected = [Path(command[-1]) for command in verificar.commands("atmosferas", Path("unused"))]
    assert selected == expected
    assert expected


@pytest.mark.parametrize("definition", ["", "import unittest\nclass Checks(unittest.TestCase):\n @unittest.skip('dados ausentes')\n def test_case(self): pass\n"])
def test_empty_or_skipped_portable_script_is_not_approved(tmp_path, definition):
    script = tmp_path / "check_empty.py"
    script.write_text(definition)
    destination = tmp_path / "result.json"
    assert verificar.run_unittest_script(script, destination) == 1
    assert json.loads(destination.read_text())["status"] == "FAILED"


def test_renderer_failure_cannot_leave_passed_json(monkeypatch, tmp_path):
    monkeypatch.setattr(verificar, "manifest", lambda: {})
    monkeypatch.setattr(verificar, "commands", lambda *args: [[sys.executable, "-c", "pass"]])
    def broken(*args):
        raise OSError("renderer unavailable")
    monkeypatch.setattr(verificar, "save_reports", broken)
    output = tmp_path / "evidence"
    assert verificar.main(["--perfil", "atmosferas", "--output", str(output)]) == 1
    assert json.loads((output / "report.json").read_text())["status"] == "FAILED"
