"""Foguete inteiramente hipotético para verificar software; não representa voo real.

Massas, geometria, arrasto constante e empuxo constante são hipóteses didáticas.
Não use seus resultados como previsão de desempenho dos foguetes Antares.
"""

from rocketpy import Rocket, SolidMotor


def build():
    """Return a fresh demonstration rocket and fixed launch/integration options."""
    motor = SolidMotor(
        thrust_source=500,
        burn_time=2,
        dry_mass=1,
        dry_inertia=(0.1, 0.1, 0.01),
        nozzle_radius=0.01,
        grain_number=1,
        grain_density=1800,
        grain_outer_radius=0.035,
        grain_initial_inner_radius=0.015,
        grain_initial_height=0.15,
        grain_separation=0,
        grains_center_of_mass_position=0.1,
        center_of_dry_mass_position=0.1,
        nozzle_position=0,
        throat_radius=0.005,
        coordinate_system_orientation="nozzle_to_combustion_chamber",
    )
    rocket = Rocket(
        radius=0.05,
        mass=5,
        inertia=(2, 2, 0.01),
        power_off_drag=0.5,
        power_on_drag=0.5,
        center_of_mass_without_motor=0.8,
        coordinate_system_orientation="tail_to_nose",
    )
    rocket.add_motor(motor, position=0)
    rocket.add_nose(length=0.2, kind="conical", position=1.5)
    rocket.add_trapezoidal_fins(
        n=3, root_chord=0.12, tip_chord=0.06, span=0.08, position=0.3
    )
    rocket.set_rail_buttons(upper_button_position=0.6, lower_button_position=0.2)
    rocket.add_parachute(
        name="Demonstration recovery",
        cd_s=1,
        trigger="apogee",
        sampling_rate=50,
        lag=0.2,
    )
    return rocket, {
        "rail_length": 3,
        "inclination": 85,
        "heading": 0,
        "max_time": 120,
        "rtol": 1e-6,
        "atol": 1e-9,
    }
