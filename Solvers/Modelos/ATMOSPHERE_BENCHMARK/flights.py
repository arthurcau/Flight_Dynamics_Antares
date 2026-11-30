"""Optional RocketPy comparisons using one user-supplied, reproducible rocket factory."""

import importlib.util
import json
from pathlib import Path
import random
import time
import numpy as np

from export_rocketpy import build_environment
from profile_io import sha256, utc
from main import save_figure


def run_flights(
    profiles, output, definition, latitude, longitude, elevation, date, *, plots=True
):
    """Build a fresh identical rocket per profile and retain trajectories and recovery events.

    The explicitly supplied Python definition is executable user code. Its
    build() function returns (rocket, launch_keywords). Location, time and
    atmosphere are supplied by this function and are held fixed between runs.
    """
    from rocketpy import Flight

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    definition = Path(definition).resolve()
    spec = importlib.util.spec_from_file_location("user_rocket_definition", definition)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not callable(getattr(module, "build", None)):
        raise ValueError(
            "Rocket definition must expose build() -> (fresh Rocket, launch keywords)."
        )
    results, curves = [], {}
    launch_reference = None
    for index, (name, directory) in enumerate(profiles.items()):
        random.seed(0)
        np.random.seed(0)
        rocket, launch = module.build()
        launch = dict(launch)
        encoded = json.dumps(launch, sort_keys=True, allow_nan=False)
        if launch_reference is None:
            launch_reference = encoded
        elif launch_reference != encoded:
            raise ValueError(
                "Rocket factory changed launch settings between atmospheres."
            )
        if {"rocket", "environment"} & launch.keys():
            raise ValueError(
                "Factory launch keywords cannot replace the rocket or atmosphere."
            )
        environment = build_environment(
            directory,
            latitude=latitude,
            longitude=longitude,
            elevation=elevation,
            date=utc(date),
        )
        start = time.perf_counter()
        flight = Flight(rocket=rocket, environment=environment, **launch)
        elapsed = time.perf_counter() - start
        times = np.asarray(flight.time, dtype=float)
        values = {
            "time_s": times,
            "east_m": flight.x(times),
            "north_m": flight.y(times),
            "altitude_msl_m": flight.z(times),
            "altitude_agl_m": flight.z(times) - elevation,
            "speed_ms": flight.speed(times),
            "mach": flight.mach_number(times),
            "dynamic_pressure_pa": flight.dynamic_pressure(times),
            "acceleration_ms2": flight.acceleration(times),
        }
        curves[name] = values
        events = []
        for event_time, parachute in flight.parachute_events:
            inflation_time = float(event_time + parachute.lag)
            conditions = None
            if inflation_time <= flight.t_final:
                height = float(flight.z(inflation_time))
                conditions = {
                    "altitude_agl_m": height - elevation,
                    "vertical_velocity_ms": float(flight.vz(inflation_time)),
                    "speed_ms": float(flight.speed(inflation_time)),
                    "dynamic_pressure_pa": float(
                        flight.dynamic_pressure(inflation_time)
                    ),
                    "density_kgm3": float(environment.density(height)),
                    "temperature_k": float(environment.temperature(height)),
                }
            events.append(
                {
                    "name": parachute.name,
                    "trigger_time_s": float(event_time),
                    "inflation_time_s": inflation_time,
                    "inflation_conditions": conditions,
                    "trigger_altitude_agl_m": float(flight.z(event_time) - elevation),
                    "trigger_vertical_velocity_ms": float(flight.vz(event_time)),
                }
            )
        result = {
            "name": name,
            "apogee_msl_m": float(flight.apogee),
            "apogee_agl_m": float(flight.apogee - elevation),
            "maximum_speed_ms": float(flight.max_speed),
            "maximum_mach": float(flight.max_mach_number),
            "maximum_acceleration_ms2": float(flight.max_acceleration),
            "maximum_dynamic_pressure_pa": float(flight.max_dynamic_pressure),
            "rail_exit_velocity_ms": float(flight.out_of_rail_velocity),
            "flight_time_s": float(flight.t_final),
            "horizontal_drift_m": float(
                np.hypot(flight.x(flight.t_final), flight.y(flight.t_final))
            ),
            "landing_latitude": float(flight.latitude(flight.t_final)),
            "landing_longitude": float(flight.longitude(flight.t_final)),
            "integration_time_s": elapsed,
            "recovery_events": events,
            "trajectory_file": f"flight_{index + 1:02d}.csv",
            "atmosphere_adapter_notes": environment.profile_adapter_notes,
        }
        import csv

        with (output / result["trajectory_file"]).open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(values)
            writer.writerows(zip(*values.values()))
        results.append(result)
    report = {
        "rocket_definition": str(definition),
        "rocket_definition_sha256": sha256(definition),
        "launch_settings": json.loads(launch_reference),
        "results": results,
        "limitations": [
            "User factory must include all supporting input files in its own reproducibility record.",
            "One flight per profile is a scenario comparison; multiple landing points are not a calibrated probability distribution.",
            "Only horizontal atmospheric velocity enters conventional RocketPy.",
        ],
    }
    (output / "flight_comparison.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    if plots:
        plot_flights(curves, results, output)
    return report


def plot_flights(curves, results, output):
    """Render trajectories, time histories, landing predictions, apogees and measured integration cost."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = {
        "altitude_agl_m": "Altitude AGL / m",
        "speed_ms": "Speed / m s⁻¹",
        "mach": "Mach number",
        "dynamic_pressure_pa": "Dynamic pressure / Pa",
        "acceleration_ms2": "Acceleration / m s⁻²",
    }
    for field, label in labels.items():
        figure, axis = plt.subplots(figsize=(7, 4.5), layout="constrained")
        for name, values in curves.items():
            axis.plot(values["time_s"], values[field], label=name)
        axis.set(xlabel="Time / s", ylabel=label)
        axis.grid(alpha=0.25)
        axis.legend()
        save_figure(figure, output, field)
        plt.close(figure)
    figure = plt.figure(figsize=(7, 6), layout="constrained")
    axis = figure.add_subplot(projection="3d")
    for name, v in curves.items():
        axis.plot(v["east_m"], v["north_m"], v["altitude_agl_m"], label=name)
    axis.set(xlabel="East / m", ylabel="North / m", zlabel="Altitude AGL / m")
    axis.legend()
    save_figure(figure, output, "trajectory_3d")
    plt.close(figure)
    for landing_only in (False, True):
        figure, axis = plt.subplots(figsize=(6, 6), layout="constrained")
        for name, v in curves.items():
            if not landing_only:
                axis.plot(v["east_m"], v["north_m"], label=name)
            else:
                axis.scatter(v["east_m"][-1], v["north_m"][-1], label=name)
        axis.set(
            xlabel="East / m",
            ylabel="North / m",
            title="Landing predictions: no probability claim"
            if landing_only
            else "Ground track",
        )
        axis.set_aspect("equal", adjustable="datalim")
        axis.grid(alpha=0.25)
        axis.legend()
        save_figure(
            figure, output, "landing_predictions" if landing_only else "ground_track"
        )
        plt.close(figure)
    for field, label in (
        ("apogee_agl_m", "Apogee AGL / m"),
        ("integration_time_s", "Measured integration time / s"),
    ):
        figure, axis = plt.subplots(figsize=(7, 4), layout="constrained")
        axis.bar([r["name"] for r in results], [r[field] for r in results])
        axis.set(ylabel=label)
        save_figure(figure, output, field)
        plt.close(figure)
