"""Abra a interface desktop; o terminal/HPC continua em simular.py.

A GUI usa Tkinter, biblioteca opcional do Python instalada pelo sistema
operacional. Nenhum pacote gráfico é necessário para usar a CLI por SSH.
"""

from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "Solvers"), str(ROOT / "Solvers/Modelos")]


def main(argv=None):
    """Selecione o workspace e abra a GUI com diagnóstico de Tk/display ausente."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=ROOT,
        help="repositório com Projetos/; os mesmos comandos estão na aba Ferramentas",
    )
    args = parser.parse_args(argv)
    try:
        from antares_fd.desktop import launch
    except ImportError as exc:
        if exc.name not in {"tkinter", "_tkinter"}:
            raise
        print(
            "Tkinter não está instalado neste Python. No Ubuntu, instale python3-tk "
            "(ou o pacote Tk da versão usada). Para HPC/SSH, use Projetos/simular.py.",
            file=sys.stderr,
        )
        return 2
    return launch(args.repo_root.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
