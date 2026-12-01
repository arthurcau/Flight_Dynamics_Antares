"""Integração offline real RocketPy -> flexão, sem meteorologia sintética oculta."""
from copy import deepcopy
from pathlib import Path

import numpy as np
import yaml

from antares_fd.config import load_project_config
from antares_fd.config.models import ConfigDict
from antares_fd.reporting.vibration import coast_response, equivalent_beam, structural_definition
from antares_fd.simulation.orchestrator import execute_scenario


def test_aerodynamic_response_repeats_without_changing_rigid_flight(engineering_workspace):
    project = engineering_workspace/"Projetos/reference"
    config = load_project_config(project)
    flight = execute_scenario(config, project, print_summary=False, export_kml=False)
    settings = yaml.safe_load((Path(__file__).parents[3]/"Projetos/neblina_1/config/vibration.yaml").read_text())["model"]
    definition = structural_definition(settings, config.vehicle)
    model = equivalent_beam(definition, flight.rocket.total_mass(flight.rocket.motor.burn_out_time))
    before, cp_before = np.array(flight.solution).copy(), deepcopy(flight.rocket.cp_position.get_source())
    first = coast_response(flight, config.vehicle, definition, model)
    second = coast_response(flight, config.vehicle, definition, model)
    np.testing.assert_array_equal(first["frame"].to_numpy(), second["frame"].to_numpy())
    np.testing.assert_array_equal(flight.solution, before)
    np.testing.assert_array_equal(flight.rocket.cp_position.get_source(), cp_before)
    assert np.isfinite(first["frame"].to_numpy()).all()
    assert first["frame"]["time_s"].iloc[0] == flight.rocket.motor.burn_out_time
    assert first["frame"]["time_s"].iloc[-1] <= flight.apogee_time
    assert first["dt_s"] <= 1/(24*max(model.frequencies_hz))
    for source, function in zip(first["source_arrays"], [flight.R1, flight.R2, flight.M1, flight.M2]):
        np.testing.assert_array_equal(source, function.get_source())
    assert first["conservative_cadence_hz"] < model.frequencies_hz[0]
    assert config.environment == ConfigDict(type="standard_atmosphere")


def test_explicit_reference_atmosphere_is_archived_without_changing_source(engineering_workspace, monkeypatch):
    """A opção de referência deve vencer MAGI somente com seleção explícita."""
    import antares_fd.reporting.postprocess as postprocess
    import antares_fd.reporting.vibration as vibration
    import antares_fd.simulation.execute as execute
    project = engineering_workspace/"Projetos/reference"
    path = project/"config/environment.yaml"
    path.write_text("environment:\n  type: MAGI\n")
    original = path.read_bytes()
    # Este teste verifica seleção/arquivo da atmosfera, não exportadores gráficos.
    monkeypatch.setattr(postprocess, "postprocess_flight", lambda *a, **k: None)
    monkeypatch.setattr(vibration, "export_vibration", lambda *a, **k: None)
    output = execute.execute_run(engineering_workspace, "reference", report=False, reference_atmosphere=True)
    import json
    override = json.loads((output/"environment_override.json").read_text())
    assert override["requested_environment"]["type"] == "MAGI"
    assert override["effective_environment"]["type"] == "standard_atmosphere"
    assert json.loads((output/"run.json").read_text())["execution_options"]["reference_atmosphere"] is True
    assert path.read_bytes() == original
    assert execute.verify_run(output)["valid"]
