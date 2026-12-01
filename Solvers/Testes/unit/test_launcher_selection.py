"""A seleção deve propagar os cenários ao mesmo motor de simulação."""

import pytest

from antares_fd import launcher
from antares_fd.simulation.scenarios import SCENARIOS


def test_choice_reprompts_invalid_and_deduplicates(monkeypatch):
    answers = iter(["x", "4", "1,2,1"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert launcher._choice("Escolha: ", ["A", "B"], multiple=True) == [0, 1]


def test_menu_passes_paired_scenarios_to_mc(tmp_path, monkeypatch):
    (tmp_path / "Projetos/rocket/config").mkdir(parents=True)
    monkeypatch.setattr(launcher, "validate_project", lambda *a, **kw: {"valid": True})
    answers = iter(["1", "2", "1,2", "1,3", "1", "3", "1"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    calls = []
    monkeypatch.setattr(launcher, "main", lambda args: calls.append(args) or 0)
    assert launcher.interactive(tmp_path) == 0
    assert calls[0][2:4] == ["batch", "rocket"]
    assert calls[0][calls[0].index("--analysis") + 1] == "mc"
    assert calls[0][calls[0].index("--atmospheres") + 1] == "configured,ISA"
    assert calls[0][calls[0].index("--scenarios") + 1] == ",".join(list(SCENARIOS)[:2])
    assert calls[0][calls[0].index("--samples") + 1] == "3"


def test_menu_reports_incomplete_project_before_simulation(tmp_path, monkeypatch, capsys):
    (tmp_path / "Projetos/rocket/config").mkdir(parents=True)
    monkeypatch.setattr("builtins.input", lambda _: "1")
    monkeypatch.setattr(launcher, "main", lambda _: pytest.fail("Projeto incompleto não deve iniciar cálculo"))
    assert launcher.interactive(tmp_path) == 1
    assert "entradas pendentes" in capsys.readouterr().out
