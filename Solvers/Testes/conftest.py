"""Modelo offline para verificar alterações sem editar foguetes da equipe."""
from pathlib import Path
import shutil

import pytest

pytest_plugins = ["scientific"]


@pytest.fixture
def engineering_workspace(tmp_path):
    """Copie as entradas congeladas de referência com atmosfera padrão explícita."""
    fixture = Path(__file__).parent / "fixtures/reference_project"
    project = tmp_path / "Projetos/reference"
    for name in ("config", "aero", "motors"):
        shutil.copytree(fixture / name, project / name)
    return tmp_path
