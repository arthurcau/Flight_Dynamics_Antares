"""Seleção pelo terminal do foguete e das análises a executar."""

from __future__ import annotations

from pathlib import Path

from antares_fd.cli import main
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
    print("\nANTARES — simulações\nUse 0 em uma seleção para cancelar.\n\nFoguete:")
    project = projects[_choice("Foguete: ", [path.name for path in projects])[0]]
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
    samples = workers = None
    if mode in {1, 2}:
        samples = _integer("Casos Monte Carlo", 100, 20000)
        workers = _integer("Workers", 1, 6)
    print(f"\nFoguete: {project.name}\nCenários: {', '.join(scenarios)}")
    prefix = ["--repo-root", str(root)]
    if mode in {0, 2}:
        for scenario in scenarios:
            print(f"\nDeterminístico: {scenario}", flush=True)
            result = main(prefix + ["run", project.name, "--scenario", scenario])
            if result:
                return result
    if mode in {1, 2}:
        print(
            "\nMonte Carlo com população comum entre os cenários selecionados.",
            flush=True,
        )
        return main(
            prefix
            + [
                "mc",
                project.name,
                "--scenarios",
                ",".join(scenarios),
                "--samples",
                str(samples),
                "--workers",
                str(workers),
                "--profile",
                "debug",
            ]
        )
    return 0
