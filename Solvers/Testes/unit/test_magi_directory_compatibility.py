"""O novo diretório deve preservar a API e os módulos serializados do MAGI."""

import json
from pathlib import Path
import subprocess
import sys


def test_legacy_imports_use_renamed_sources_without_installation(tmp_path):
    """Carregue o checkout fora da raiz, sem depender do mapeamento editable."""
    root = Path(__file__).resolve().parents[3]
    code = """
import importlib
import json
from pathlib import Path
import pickle
import sys

root = Path(sys.argv[1])
sys.path[:0] = [str(root / 'Solvers'), str(root / 'Solvers/Modelos'),
               str(root / 'Solvers/Modelos/MAGI_Method')]
import MAGI
from MAGI.balthasar import Balthasar
from MAGI.casper import CasperPhysics
from MAGI.interface import get_atmospheric_profile
from magi.casper.export.rocketpy import RocketPyEnsembleExporter

assert Path(MAGI.__file__).resolve().parent == root / 'Solvers/Modelos/MAGI_Method'
assert importlib.import_module('MAGI.balthasar').Balthasar is Balthasar
assert pickle.loads(pickle.dumps(Balthasar)) is Balthasar
assert MAGI.get_atmospheric_profile is get_atmospheric_profile
assert CasperPhysics.calc_density(101325, 288.15, 0) > 1
assert RocketPyEnsembleExporter.__name__ == 'RocketPyEnsembleExporter'
print(json.dumps({'directory': Path(MAGI.__file__).parent.name}))
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(root)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert json.loads(result.stdout)["directory"] == "MAGI_Method"
