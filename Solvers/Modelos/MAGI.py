"""Compatibilidade de imports MAGI.* após a pasta passar a MAGI_Method.

Carrega o pacote original no novo caminho, preservando nomes de módulos,
classes e dados serializados existentes. O modelo científico não é alterado.
"""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

_directory = Path(__file__).resolve().with_name("MAGI_Method")
_spec = spec_from_file_location(
    __name__,
    _directory / "__init__.py",
    submodule_search_locations=[str(_directory)],
)
if _spec is None or _spec.loader is None:
    raise ImportError(f"Pacote MAGI não encontrado em {_directory}")

_package = module_from_spec(_spec)
sys.modules[__name__] = _package
_spec.loader.exec_module(_package)
