"""ISA real: CLI independente → perfil → snapshot portátil → RocketPy.

Não é uma integração remota nem validação meteorológica observacional.
"""

import json
import sys

import numpy as np

from antares_fd.builders.environment import build_environment
from antares_fd.config import load_project_config
from antares_fd.config.project import snapshot_inputs
from antares_fd.environment.selection import resolve_environment, install_environment


def test_standalone_isa_profile_is_frozen_and_rocketpy_compatible(
    engineering_workspace, tmp_path, monkeypatch
):
    root = engineering_workspace
    project = root / "Projetos/reference"
    monkeypatch.setitem(sys.modules, "MAGI", None)
    override, identity = resolve_environment(
        root, project, "ISA", tmp_path / "method", offline=True
    )
    assert identity["method_name"] == "ISA"
    metadata = json.loads((tmp_path / "method/profile/metadata.json").read_text())
    assert metadata["forecast_initialization_utc"] is None
    assert metadata["forecast_lead_hours"] is None
    assert metadata["actual_valid_datetime_utc"] is None
    assert any("ZERO" in flag for flag in metadata["quality_flags"])
    snapshot = tmp_path / "frozen/reference"
    snapshot_inputs(project, snapshot)
    install_environment(snapshot, override, identity)
    config = load_project_config(snapshot)
    environment = build_environment(config.environment, config.launch)
    heights = np.array([environment.elevation, 1000.0, 10000.0])
    assert np.all(environment.pressure(heights) > 0)
    assert np.all(np.diff(environment.pressure(heights)) < 0)
    assert np.allclose(environment.wind_velocity_x(heights), 0)
    assert np.allclose(environment.wind_velocity_y(heights), 0)
    assert environment.temperature(1000.0) > 0
    assert (snapshot / "sources/requested_environment.yaml").exists()


def test_local_profile_uses_actual_coverage_without_default_extrapolation(
    engineering_workspace, tmp_path
):
    root = engineering_workspace
    project = root / "Projetos/reference"
    settings = project / "config/atmospheres.yaml"
    settings.write_text("schema_version: 1\natmospheres:\n  max_height_agl_m: 2000\n")
    resolve_environment(root, project, "ISA", tmp_path / "source", offline=True)
    import shutil

    shutil.copytree(tmp_path / "source/profile", project / "Atmosferas/short")
    settings.unlink()
    override, identity = resolve_environment(
        root, project, "profile:Atmosferas/short", tmp_path / "selected", offline=True
    )
    assert identity["method_name"] == "ISA"
    # A instalação cria caminho portátil; o leitor original exige caminho relativo.
    install_environment(project, override, identity)
    config = load_project_config(project)
    environment = build_environment(config.environment, config.launch)
    from antares_fd.config.exceptions import AtmosphereUnavailableError
    import pytest

    with pytest.raises(AtmosphereUnavailableError, match="coverage"):
        environment.pressure(environment.elevation + 3000)
