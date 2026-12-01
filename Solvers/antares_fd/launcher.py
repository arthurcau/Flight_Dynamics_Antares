"""Seleção pelo terminal do foguete e das análises a executar."""

from __future__ import annotations

from pathlib import Path
import os

from antares_fd.cli import main
from antares_fd.config.check import format_project_issues, validate_project
from antares_fd.environment.selection import menu_methods
from antares_fd.simulation.scenarios import SCENARIOS


def _choice(prompt: str, options: list[str], *, multiple: bool = False) -> list[int]:
    """Leia índices válidos; zero cancela e seleção múltipla aceita vírgulas."""
    for index, label in enumerate(options, 1):
        print(f"  {index}. {label}")
    while True:
        text = input(prompt).strip()
        if text == "0":
            raise KeyboardInterrupt
        if multiple and text.lower() in {"todos", "all"}:
            return list(range(len(options)))
        try:
            selected = list(
                dict.fromkeys(int(value.strip()) - 1 for value in text.split(","))
            )
            if (
                selected
                and all(0 <= value < len(options) for value in selected)
                and (multiple or len(selected) == 1)
            ):
                return selected
        except ValueError:
            pass
        print("Escolha os números indicados; use 0 para cancelar.")


def _integer(prompt: str, default: int, maximum: int) -> int:
    """Leia uma quantidade positiva com valor padrão e limite explícito."""
    while True:
        text = input(f"{prompt} [{default}]: ").strip()
        try:
            value = default if not text else int(text)
            if 1 <= value <= maximum:
                return value
        except ValueError:
            pass
        print(f"Informe um inteiro entre 1 e {maximum}.")


def interactive(root: Path) -> int:
    """Monte as chamadas da CLI sem alterar parâmetros físicos dos projetos."""
    projects = sorted(
        path
        for path in (root / "Projetos").iterdir()
        if path.is_dir() and (path / "config").is_dir() and path.name != "Modelo"
    )
    if not projects:
        print(
            "Nenhum foguete configurado. Copie Projetos/Modelo e preencha seus dados."
        )
        return 1
    checks = {path.name: validate_project(root, path.name, environment_override={"type": "standard_atmosphere"}) for path in projects}
    print("\nANTARES — simulações\nUse vírgulas para selecionar vários itens; 0 cancela.\n\nFoguetes:")
    labels = [path.name + (" [entradas pendentes]" if not checks[path.name]["valid"] else "") for path in projects]
    selected_projects = [projects[i] for i in _choice("Foguetes: ", labels, multiple=True)]
    blocked = [path for path in selected_projects if not checks[path.name]["valid"]]
    for path in blocked:
        print("\n" + format_project_issues(checks[path.name], path))
    if len(blocked) == len(selected_projects):
        return 1
    if blocked:
        print("\nOs projetos pendentes serão registrados como bloqueados; os demais continuarão.")
    print("\nAnálises:")
    mode = _choice("Análise: ", ["Determinística", "Monte Carlo", "Ambas"])[0]
    print("\nCenários (números separados por vírgula ou 'todos'):")
    scenario_ids = list(SCENARIOS)
    names = {
        "nominal": "Nominal",
        "main_at_apogee": "Principal no apogeu",
        "only_reefing": "Recuperação em etapas / reefing",
        "ballistic": "Balístico",
        "drogue_only": "Somente drogue",
    }
    selected = _choice(
        "Cenários: ", [names.get(name, name) for name in scenario_ids], multiple=True
    )
    scenarios = [scenario_ids[index] for index in selected]
    print("\nAtmosferas (cada seleção será executada separadamente):")
    methods = menu_methods(selected_projects)
    selected_methods = _choice("Atmosferas: ", [label for _, label in methods], multiple=True)
    atmospheres = [methods[i][0] for i in selected_methods]
    limit = min(os.cpu_count() or 1, 6)
    jobs = _integer("Estudos simultâneos", min(2, limit), limit)
    samples, workers = 100, 1
    if mode in {1, 2}:
        samples = _integer("Casos Monte Carlo", 100, 20000)
        workers = _integer("Workers por campanha Monte Carlo", 1, max(1, limit // jobs))
        print("População Monte Carlo comum entre cenários e mesma semente entre atmosferas.")
    print(f"\nFoguetes: {', '.join(p.name for p in selected_projects)}\nCenários: {', '.join(scenarios)}\nAtmosferas: {', '.join(atmospheres)}")
    return main([
        "--repo-root", str(root), "batch", *(p.name for p in selected_projects),
        "--analysis", ("deterministic", "mc", "both")[mode],
        "--scenarios", ",".join(scenarios), "--atmospheres", ",".join(atmospheres),
        "--jobs", str(jobs), "--workers", str(workers), "--samples", str(samples),
        "--profile", "debug",
    ])
