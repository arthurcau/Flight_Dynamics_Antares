"""Casos analíticos artificiais: não são dados meteorológicos ou projetos reais."""
from __future__ import annotations

import numpy as np

G = 9.80665
MASS = 5.0
RADIUS = 0.1
RHO = 1.2


def reference_flight(*, gravity=G, drag=0.0, velocity=(0, 0, 80), step=0.25,
                     rtol=1e-9, duration=15.0, quaternion=None):
    """Integre um corpo sem motor/superfícies, sob g e densidade constantes.

    Usa a API pública RocketPy. A rotação terrestre é desativada explicitamente
    neste ambiente de teste, para corresponder às equações cartesianas declaradas.
    Na queda com arrasto, o nariz aponta para baixo: o teste não pressupõe
    validade do modelo axial para escoamento reverso. Não edita nenhum modelo.
    """
    from rocketpy import Environment, Flight, Function, Rocket

    env = Environment(gravity=gravity, latitude=0, longitude=0, elevation=0)
    env.set_atmospheric_model(type="custom_atmosphere", pressure=101325,
                              temperature=288.15, wind_u=0, wind_v=0)
    env.earth_rotation_vector = [0, 0, 0]
    env.density = Function(RHO)
    rocket = Rocket(radius=RADIUS, mass=MASS, inertia=(1, 1, 1),
                    power_off_drag=drag, power_on_drag=drag, center_of_mass_without_motor=0)
    if quaternion is None:
        quaternion = (0, 1, 0, 0) if drag and velocity[2] <= 0 else (1, 0, 0, 0)
    return Flight(rocket=rocket, environment=env, rail_length=1,
                  initial_solution=[0, 0, 0, 1000, *velocity, *quaternion, 0, 0, 0],
                  max_time=duration, rtol=rtol, atol=1e-10, max_time_step=step,
                  ode_solver="RK45", verbose=False)


def falling_reference(times, drag=0.8):
    """Solução exata de queda a partir do repouso com arrasto quadrático constante."""
    terminal = np.sqrt(2 * MASS * G / (RHO * drag * np.pi * RADIUS**2))
    return (1000 - terminal**2 / G * np.log(np.cosh(G * times / terminal)),
            -terminal * np.tanh(G * times / terminal))


def worker_case(case):
    """Worker importável para comparar casos reais em execução serial/paralela."""
    case_id, velocity = case
    flight = reference_flight(velocity=(0, 0, velocity), duration=4)
    return case_id, np.asarray(flight.solution)[-1, 1:7].tolist()
