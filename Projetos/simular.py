"""Selecione foguetes, cenários e atmosferas, ou acione a CLI diretamente.

Exemplo: simular.py run neblina_1 --scenarios nominal,ballistic
                   --atmospheres ISA --jobs 2 --offline
Use batch para combinar vários foguetes e --help para listar os comandos.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "Solvers"), str(ROOT / "Solvers/Modelos")]

from antares_fd.cli import main
from antares_fd.config.exceptions import ConfigurationError
from antares_fd.launcher import interactive

if __name__ == "__main__":
    try:
        raise SystemExit(main() if len(sys.argv) > 1 else interactive(ROOT))
    except (ConfigurationError, ValueError, OSError, EOFError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        raise SystemExit(2)
    except KeyboardInterrupt:
        print("\nOperação cancelada.", file=sys.stderr)
        raise SystemExit(130)
3
