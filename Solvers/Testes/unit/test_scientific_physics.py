"""Referências independentes das trajetórias, dos balanços e das propriedades de massa."""
import copy

import numpy as np
import pytest

from casos import G, MASS, falling_reference, reference_flight
from antares_fd.builders.motor import build_motor
from antares_fd.config.components import mass_properties


@pytest.mark.scientific("PHY-MOV-001")
def test_uniform_motion_and_quaternion_sign(verify):
    """q e -q representam a mesma orientação; sem forças, r=r0+v0*t."""
    for quaternion in ((1, 0, 0, 0), (-1, 0, 0, 0)):
        flight = reference_flight(gravity=0, velocity=(2, -3, 20), quaternion=quaternion)
        state = np.asarray(flight.solution)
        expected = np.array([0, 0, 1000]) + state[:, :1] * np.array([2, -3, 20])
        verify("position", state[:, 1:4], expected, "m")
        verify("quaternion_norm", np.linalg.norm(state[:, 7:11], axis=1), np.ones(len(state)), "1")


@pytest.mark.scientific("PHY-BAL-001")
def test_ballistic_solution_and_energy(verify):
    """A conservação aplica-se ao caso de massa constante sem arrasto/propulsão."""
    flight = reference_flight()
    state = np.asarray(flight.solution)
    t = state[:, 0]
    verify("altitude", state[:, 3], 1000 + 80 * t - G * t**2 / 2, "m", coordinate=t)
    verify("velocity", state[:, 6], 80 - G * t, "m/s", coordinate=t)
    energy = MASS * (state[:, 6]**2 / 2 + G * state[:, 3])
    verify("mechanical_energy", energy, np.full(len(t), MASS * (80**2 / 2 + G * 1000)), "J")
    verify("apogee_time", flight.apogee_time, 80 / G, "s")


@pytest.mark.scientific("PHY-DRG-001")
def test_quadratic_drag_exact_solution(verify):
    """Nariz alinhado à queda, Cd/rho/m constantes; compare toda a malha nativa."""
    flight = reference_flight(drag=0.8, velocity=(0, 0, 0))
    state = np.asarray(flight.solution)
    altitude, velocity = falling_reference(state[:, 0])
    verify("altitude", state[:, 3], altitude, "m", coordinate=state[:, 0])
    verify("velocity", state[:, 6], velocity, "m/s", coordinate=state[:, 0])
    assert np.all(np.diff(state[:, 3]) <= 1e-9)


@pytest.mark.scientific("NUM-CONV-001")
def test_step_refinement_against_exact_solution(verify):
    """Uma referência analítica impede circularidade entre duas execuções do solver."""
    errors = []
    for step in (2, 1, 0.25):
        flight = reference_flight(drag=0.8, velocity=(0, 0, 0), step=step, rtol=0.1)
        state = np.asarray(flight.solution)
        altitude, _ = falling_reference(state[:, 0])
        errors.append(float(np.max(np.abs(state[:, 3] - altitude))))
    assert errors[2] < errors[1] < errors[0], errors
    verify("fine_grid_max_error", errors[-1], 0.0, "m")


@pytest.mark.scientific("PHY-MASS-001")
def test_mass_translation_and_scaling(verify):
    """Transformações mantêm CG relativo e transportam inércia sem dupla contagem."""
    rows = [{"id": key, "mass_kg": mass, "axial_position_m": z, "inertia_model": "point_mass"}
            for key, mass, z in (("a", 2.0, 0.0), ("b", 4.0, 3.0))]
    document = {"schema_version": 1, "coverage": "COMPLETE", "components": rows}
    result = mass_properties(document)
    verify("mass", result["mass_without_motor"], 6, "kg")
    verify("CG", result["center_of_mass_without_motor"], 2, "m")
    verify("I11", result["inertia"]["I11"], 12, "kg m²")
    moved = copy.deepcopy(document)
    for row in moved["components"]:
        row["axial_position_m"] += 17
        row["mass_kg"] *= 3
    shifted = mass_properties(moved)
    verify("translated_CG", shifted["center_of_mass_without_motor"], 19, "m")
    verify("scaled_I11", shifted["inertia"]["I11"], 36, "kg m²")


@pytest.mark.scientific("PHY-MOT-001")
def test_triangular_impulse_and_mass_budget(verify, tmp_path):
    """Curva e geometria artificiais têm integrais e massa inicial conhecidas."""
    config = {"thrust_source": np.array([[0, 0], [1, 100], [2, 0]]), "burn_time": (0, 2),
              "dry_mass": 2, "dry_inertia": (0.02, 0.02, 0.002), "center_of_dry_mass_position": 0,
              "grains_center_of_mass_position": 0, "grain_number": 1, "grain_separation": 0,
              "grain_density": 1800, "grain_outer_radius": 0.02, "grain_initial_inner_radius": 0.01,
              "grain_initial_height": 0.1, "nozzle_radius": 0.01, "throat_radius": 0.003,
              "interpolation_method": "linear"}
    motor = build_motor(config, tmp_path)
    mass = np.pi * (0.02**2 - 0.01**2) * 0.1 * 1800
    verify("impulse", motor.total_impulse, 100, "N s")
    verify("propellant_mass", motor.propellant_initial_mass, mass, "kg")
    times = np.linspace(0, 2, 1001)
    consumed = -np.trapezoid(motor.total_mass_flow_rate(times), times)
    verify("integrated_consumption", consumed, mass, "kg")
    verify("burnout_propellant", motor.propellant_mass(2), 0, "kg")
    assert np.all(np.diff(motor.propellant_mass(times)) <= 1e-10)
