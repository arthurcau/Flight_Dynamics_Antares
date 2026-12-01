"""Oráculos analíticos de flexão; dados artificiais usados apenas como testes."""
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest

from antares_fd.analysis.vibration import (
    damping_ratios, elastic_compliance, forced_modal_response, free_free_modes,
    interpolation_matrix, point_load, tube_second_moment,
)
from antares_fd.reporting.vibration import (
    coast_response, equivalent_beam, export_vibration, resultant_modal_forces,
    rocket_station, structural_definition,
)


@pytest.fixture
def beam():
    """Viga uniforme arbitrária para comparação com solução fechada."""
    return free_free_modes(np.linspace(0, 3, 25), 20_000., 10.)


@pytest.fixture
def structural_input():
    return {"elements": 24, "modes": 3, "damping_ratio": .02,
            "sections": [{"start_fraction": 0., "end_fraction": 1.,
                          "young_modulus_pa": 20e9, "wall_thickness_m": .002}]}


@pytest.fixture
def vehicle():
    return {"geometry": {"total_length": 3., "reference_diameter": .15},
            "coordinate_system": {"origin": "nose_tip", "rocketpy_orientation": "nose_to_tail"}}


def test_free_free_matches_analytical_roots_and_refines(beam):
    # cos(beta L) cosh(beta L) = 1, excluindo dois modos rígidos.
    roots = np.array([4.730040744862704, 7.853204624095838, 10.99560783800167])
    expected = roots**2/(2*np.pi*3**2)*np.sqrt(20_000/10)
    np.testing.assert_allclose(beam.frequencies_hz, expected, rtol=2e-4)
    refined = free_free_modes(np.linspace(0, 3, 49), 20_000., 10.)
    assert np.all(abs(refined.frequencies_hz-expected) < abs(beam.frequencies_hz-expected))


def test_mass_normalization_and_rigid_motion_closure(beam):
    shapes, mass, stiffness = beam.shapes, beam.mass_matrix, beam.stiffness_matrix
    np.testing.assert_allclose(shapes.T @ mass @ shapes, np.eye(3), atol=1e-12)
    np.testing.assert_allclose(shapes.T @ stiffness @ shapes, np.diag((2*np.pi*beam.frequencies_hz)**2), rtol=1e-8, atol=1e-4)
    for rigid in (np.tile([1., 0.], len(beam.nodes_m)), np.column_stack([beam.nodes_m, np.ones_like(beam.nodes_m)]).ravel()):
        np.testing.assert_allclose(stiffness @ rigid, 0, atol=2e-7)
        np.testing.assert_allclose(shapes.T @ mass @ rigid, 0, atol=2e-7)


@pytest.mark.parametrize("ei,mu,factor", [(80_000., 10., 2.), (20_000., 40., .5)])
def test_physical_scaling(beam, ei, mu, factor):
    scaled = free_free_modes(beam.nodes_m, ei, mu)
    np.testing.assert_allclose(scaled.frequencies_hz, factor*beam.frequencies_hz, rtol=1e-7)


def test_tube_area_second_moment_and_invalid_geometry():
    assert tube_second_moment(2., .5) == pytest.approx(np.pi/64*(16-1))
    for diameter, thickness in ((0, 1), (1, 0), (1, .6), (np.nan, .1)):
        with pytest.raises(ValueError):
            tube_second_moment(diameter, thickness)


def test_interpolation_and_point_load_conserve_virtual_work(beam):
    s = np.array([0., .03, 1.2, 3.])
    translation = np.tile([1., 0.], len(beam.nodes_m))
    rotation = np.column_stack([beam.nodes_m, np.ones_like(beam.nodes_m)]).ravel()
    np.testing.assert_allclose(interpolation_matrix(beam, s) @ translation, 1.)
    np.testing.assert_allclose(interpolation_matrix(beam, s) @ rotation, s)
    np.testing.assert_allclose(interpolation_matrix(beam, s, slope=True) @ rotation, 1.)
    force = point_load(beam, 1.234, 7., 3.)
    assert translation @ force == pytest.approx(7.)
    assert rotation @ force == pytest.approx(7*1.234 + 3.)
    with pytest.raises(ValueError):
        interpolation_matrix(beam, [-.001])


def test_frf_reciprocity_and_resonance_are_conditional(beam):
    f = np.linspace(0, 60, 900)
    np.testing.assert_allclose(elastic_compliance(beam, f, 0., 2., .02), elastic_compliance(beam, f, 2., 0., .02))
    natural = beam.frequencies_hz[0]
    low = elastic_compliance(beam, [natural], 0., 0., .01)
    high = elastic_compliance(beam, [natural], 0., 0., .1)
    assert abs(low[0]) > 5*abs(high[0])


def test_modal_zero_and_static_loads_do_not_create_oscillations(beam):
    times = np.linspace(4, 7, 1500)
    forces = np.zeros((len(times), 3))
    np.testing.assert_array_equal(forced_modal_response(beam, times, forces, .02), 0.)
    forces[:] = [1., 2., 3.]
    expected = forces/(2*np.pi*beam.frequencies_hz)**2
    np.testing.assert_allclose(forced_modal_response(beam, times, forces, .02), expected, rtol=2e-10)


def test_harmonic_response_matches_analytical_amplitude(beam):
    omega = 2*np.pi*beam.frequencies_hz[0]
    excitation, zeta = .8*omega, .05
    times = np.linspace(0, 10, 30000)
    forces = np.zeros((len(times), 3)); forces[:, 0] = np.cos(excitation*times)
    q = forced_modal_response(beam, times, forces, zeta, initial_equilibrium=False)[:, 0]
    final = times > 9
    fit = np.linalg.lstsq(np.column_stack([np.cos(excitation*times[final]), np.sin(excitation*times[final])]), q[final], rcond=None)[0]
    expected = 1/abs(omega**2-excitation**2+2j*zeta*omega*excitation)
    assert np.linalg.norm(fit) == pytest.approx(expected, rel=5e-4)


@pytest.mark.parametrize("value", [0, -1, 1, np.nan, [.02, .03]])
def test_invalid_damping_fails(value):
    with pytest.raises(ValueError):
        damping_ratios(value, 3)


def test_point_masses_redistribute_total_and_cg(structural_input, vehicle):
    structural_input["point_masses"] = [{"station_m": .4, "mass_kg": 4.}]
    definition = structural_definition(structural_input, vehicle)
    model = equivalent_beam(definition, 30.)
    translation = np.tile([1., 0.], len(model.nodes_m))
    rotation = np.column_stack([model.nodes_m, np.ones_like(model.nodes_m)]).ravel()
    assert translation @ model.mass_matrix @ translation == pytest.approx(30.)
    assert translation @ model.mass_matrix @ rotation/30 == pytest.approx((26*1.5+4*.4)/30)
    with pytest.raises(ValueError, match="massas pontuais"):
        equivalent_beam(definition, 3.)


def test_section_boundaries_and_gaps_are_explicit(structural_input, vehicle):
    second = deepcopy(structural_input["sections"][0]); second.update(start_fraction=.37)
    structural_input["sections"][0]["end_fraction"] = .37
    structural_input["sections"].append(second)
    model = equivalent_beam(structural_definition(structural_input, vehicle), 30.)
    assert .37*3 in model.nodes_m
    structural_input["sections"][1]["start_fraction"] = .4
    with pytest.raises(ValueError, match="seções"):
        structural_definition(structural_input, vehicle)


def test_coordinate_and_moment_signs(beam, vehicle):
    assert rocket_station(.4, vehicle, 3) == .4
    vehicle["coordinate_system"] = {"origin": "tail_tip", "rocketpy_orientation": "tail_to_nose"}
    assert rocket_station(2.6, vehicle, 3) == pytest.approx(.4)
    x, y = resultant_modal_forces(beam, [1.5], 1.5, [0], [0], [7], [9])
    slope = interpolation_matrix(beam, [1.5], slope=True) @ beam.shapes
    np.testing.assert_allclose(x, -9*slope)
    np.testing.assert_allclose(y, 7*slope)
    # Força com momento compatível ao braço: nenhum binário residual.
    x, y = resultant_modal_forces(beam, [2.], 1.5, [3], [4], [2], [-1.5])
    phi = interpolation_matrix(beam, [2.]) @ beam.shapes
    np.testing.assert_allclose(x, 3*phi)
    np.testing.assert_allclose(y, 4*phi)


def test_missing_or_disabled_structural_config_is_opt_in(tmp_path):
    assert export_vibration(None, None, tmp_path, tmp_path) is None
    (tmp_path/"config").mkdir()
    (tmp_path/"config/vibration.yaml").write_text("schema_version: 1\nenabled: false\n")
    assert export_vibration(None, None, tmp_path, tmp_path) is None


def test_absent_coast_does_not_fabricate_response(beam, vehicle):
    flight = SimpleNamespace(rocket=SimpleNamespace(motor=SimpleNamespace(burn_out_time=5)), out_of_rail_time=1, apogee_time=3, t_final=3, parachute_events=[])
    assert coast_response(flight, vehicle, {}, beam) is None
