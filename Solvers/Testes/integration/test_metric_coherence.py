"""Fechamento entre posições, margem de estabilidade e estado dos eventos."""
import numpy as np

from antares_fd.analysis.metrics import extract_flight_metrics
from antares_fd.config import load_project_config
from antares_fd.simulation.orchestrator import execute_scenario


def test_real_flight_cp_margin_and_opening_events_are_coherent(engineering_workspace):
    project = engineering_workspace / "Projetos/reference"
    config = load_project_config(project)
    flight = execute_scenario(config, project, print_summary=False, export_kml=False)
    metrics = extract_flight_metrics(flight, config=config, project_dir=project)
    ts = metrics.timeseries
    sign = -1 if metrics.coordinate_system_orientation == "nose_to_tail" else 1
    from_positions = sign * (ts.cg - ts.cp) / metrics.reference_diameter_m
    # Flight.stability_margin é uma curva interpolada em outra grade. Compare
    # a equação pública do Rocket no mesmo par (Mach, tempo), sem somar erro
    # de reamostragem ao teste de fechamento geométrico.
    native = np.array([flight.rocket.stability_margin(mach, time)
                       for mach, time in zip(ts.mach, ts.time)])
    np.testing.assert_allclose(from_positions, native, atol=1e-9, rtol=1e-9)
    # A referência em M=0 é distinta da margem no Mach do voo, sem renomear
    # retrospectivamente as métricas estáticas já armazenadas.
    reference = sign * (ts.cg - metrics.cp_zero_mach_m) / metrics.reference_diameter_m
    np.testing.assert_allclose(reference, ts.static_margin, atol=1e-3, rtol=0)
    for name in ("drogue", "main"):
        trigger = getattr(metrics.events, name + "_trigger")
        opening = getattr(metrics.events, name + "_inflation")
        assert trigger is not None and opening is not None
        assert opening.time > trigger.time
        np.testing.assert_allclose(opening.altitude_agl, flight.z(opening.time) - flight.env.elevation)
        np.testing.assert_allclose(opening.dynamic_pressure, flight.dynamic_pressure(opening.time))
        assert not np.isclose(opening.altitude_agl, trigger.altitude_agl, atol=.1)
