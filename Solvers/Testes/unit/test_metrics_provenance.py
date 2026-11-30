from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from antares_fd.analysis.metrics import extract_flight_metrics


@pytest.fixture
def metric_flight():
    """Objeto artificial para conferir argumentos e instantes de amostragem."""
    def constant(value):
        return lambda _time: value

    environment = SimpleNamespace(
        elevation=100.0,
        latitude=-21.0,
        longitude=-48.0,
        atmospheric_model_type="custom_atmosphere",
        antares_atmosphere={"altitude_bounds_asl_m": [100.0, 250.0]},
        wind_velocity_x=constant(1.0),
        wind_velocity_y=constant(2.0),
        density=constant(1.1),
        speed_of_sound=constant(340.0),
    )
    motor = SimpleNamespace(
        burn_out_time=1.0,
        burn_start_time=0.0,
        thrust=lambda time: 100.0 if time < 1.0 else 0.0,
        name="test motor",
        total_impulse=100.0,
        average_thrust=100.0,
        max_thrust=100.0,
        propellant_initial_mass=1.0,
    )
    rocket = SimpleNamespace(
        name="test rocket",
        motor=motor,
        total_mass=lambda time: 10.0 - 0.1 * min(time, 1.0),
        center_of_mass=constant(0.4),
        cp_position=constant(0.5),
        radius=0.1,
        coordinate_system_orientation="nose_to_tail",
    )
    flight = SimpleNamespace(
        rocket=rocket,
        env=environment,
        name="synthetic test flight",
        out_of_rail_time=0.5,
        out_of_rail_velocity=30.0,
        apogee_time=2.0,
        t_final=3.0,
        parachute_events=[],
        z=lambda time: 100.0 + 100.0 * min(time, 2.0),
        x=lambda time: 2.0 * time,
        y=lambda time: time,
        vz=lambda time: 100.0 if time <= 2.0 else -20.0,
        speed=lambda time: abs(100.0 if time <= 2.0 else -20.0),
        mach_number=lambda time: abs(100.0 if time <= 2.0 else -20.0) / 340.0,
        ax=constant(0.0),
        ay=constant(0.0),
        az=constant(10.0),
        dynamic_pressure=lambda time: 100.0 * time,
        angle_of_attack=constant(0.01),
        static_margin=constant(0.5),
    )
    return flight


def test_metrics_never_labels_unproven_landing_coordinates_as_field_validation(metric_flight) -> None:

    metrics = extract_flight_metrics(
        metric_flight, project_dir=Path("/repo/Projetos/neblina_1"),
    )

    assert metrics.validation is None
    assert metrics.atmosphere.coverage_status == "PROFILE_LIMITED_TO_DECLARED_COVERAGE"
    assert metrics.atmosphere.coverage_bounds_asl_m == (100.0, 250.0)
    assert metrics.atmosphere.density.min() == pytest.approx(1.1)


def test_cp_uses_mach_coordinate_and_preserves_zero_mach_reference(metric_flight):
    """CP(M)=0,5+0,1M é uma função analítica artificial, não CP(t)."""
    metric_flight.rocket.cp_position = lambda mach: 0.5 + 0.1 * mach
    metrics = extract_flight_metrics(metric_flight)
    np.testing.assert_allclose(metrics.timeseries.cp, .5 + .1 * metrics.timeseries.mach, atol=1e-14)
    assert metrics.cp_zero_mach_m == .5
    assert metrics.reference_diameter_m == .2
    assert metrics.coordinate_system_orientation == "nose_to_tail"
    np.testing.assert_allclose((metrics.cp_zero_mach_m - metrics.timeseries.cg) / metrics.reference_diameter_m,
                               metrics.timeseries.static_margin, atol=1e-14)


def test_inflation_events_use_opening_state_instead_of_trigger_state(metric_flight):
    metric_flight.z = lambda time: 100 + 100 * time
    metric_flight.parachute_events = [
        (1.0, SimpleNamespace(name="Drogue", lag=.5, cd_s=.1)),
        (2.2, SimpleNamespace(name="Main", lag=.5, cd_s=1.)),
    ]
    metrics = extract_flight_metrics(metric_flight)
    assert metrics.events.drogue_trigger.altitude_agl == 100
    assert metrics.events.drogue_inflation.altitude_agl == 150
    assert metrics.events.drogue_inflation.dynamic_pressure == 150
    assert metrics.events.main_trigger.altitude_agl == pytest.approx(220)
    assert metrics.events.main_inflation.time == pytest.approx(2.7)
    assert metrics.events.main_inflation.altitude_agl == pytest.approx(270)
    assert metrics.events.main_inflation.dynamic_pressure == pytest.approx(270)


def test_opening_after_end_of_integration_is_not_reported_as_completed(metric_flight):
    metric_flight.parachute_events = [(2.9, SimpleNamespace(name="Drogue", lag=1., cd_s=.1))]
    metrics = extract_flight_metrics(metric_flight)
    assert metrics.events.drogue_trigger is not None
    assert metrics.events.drogue_inflation is None

