"""Official RocketPy custom_atmosphere adapter, independent of other models."""

from datetime import datetime
from pathlib import Path
import argparse

import numpy as np

from profile_io import RD, EPSILON, read, validate, utc


def build_environment(
    directory: Path,
    *,
    latitude: float,
    longitude: float,
    elevation: float,
    date: datetime,
):
    """Import a complete profile; preserve humidity density and reject extrapolation.

    Require geometric MSL heights and a verified valid time, except for an
    explicitly declared, date-independent reference atmosphere such as ISA.
    Vertical air velocity stays in the scientific CSV. RocketPy's conventional
    custom_atmosphere API receives horizontal wind only; this adapter does not
    alter flight dynamics or private RocketPy methods.
    """
    from rocketpy import Environment, Function

    fields, info = read(Path(directory))
    validate(fields)
    datum = str(info.get("altitude_reference", "")).lower()
    if datum not in {
        "geometric_msl",
        "geometric_msl_spherical_geopotential_conversion_when_required",
    }:
        raise ValueError(
            "Profile altitude_reference must declare geometric MSL; convert AGL or geopotential coordinates explicitly before import."
        )
    z = fields["altitude_m"]
    if not z[0] <= elevation < z[-1]:
        raise ValueError("Profile does not cover the launch elevation.")
    for key, expected in (
        ("requested_latitude", latitude),
        ("requested_longitude", (longitude + 180) % 360 - 180),
    ):
        coordinate = info.get(key)
        if coordinate is None or not np.isfinite(float(coordinate)) or abs(float(coordinate) - expected) > 1e-5:
            raise ValueError(
                "Requested launch coordinate differs from the profile: " + key
            )
    valid = info.get("actual_valid_datetime_utc")
    is_reference = (
        info.get("method_category") == "EMPIRICAL_REFERENCE"
        and {"REFERENCE_ATMOSPHERE_NOT_WEATHER", "NOT_DATE_SPECIFIC"}.issubset(
            info.get("quality_flags") or []
        )
        and info.get("forecast_initialization_utc") is None
        and info.get("forecast_lead_hours") is None
    )
    if valid is None and not is_reference:
        raise ValueError(
            "Weather profiles require actual_valid_datetime_utc; only an explicitly declared reference atmosphere may have null validity."
        )
    if date.tzinfo is None:
        raise ValueError("Launch datetime requires an explicit UTC offset.")
    if valid is not None and abs((utc(valid) - date).total_seconds()) > 1:
        raise ValueError("Launch time differs from the atmospheric valid time.")

    def bounded(column):
        """Interpolate within the profile; hold ground values only below launch impact."""
        data = fields[column]

        def evaluate(height):
            """Evaluate an ASL height without extending the upper atmosphere."""
            if np.any(np.asarray(height) > z[-1]):
                raise ValueError(
                    "Rocket exceeded the supplied atmospheric altitude coverage."
                )
            return np.interp(height, z, data)

        return evaluate

    environment = Environment(
        latitude=latitude, longitude=longitude, elevation=elevation
    )
    environment.set_date(date)
    # A native pressure table gives RocketPy a bounded numerical barometric
    # inverse, avoiding unconstrained root searches outside supplied coverage.
    environment.set_atmospheric_model(
        type="custom_atmosphere",
        pressure=np.column_stack((z, fields["pressure_pa"])),
        temperature=bounded("temperature_k"),
        wind_u=bounded("wind_u_ms"),
        wind_v=bounded("wind_v_ms"),
    )
    environment.pressure = Function(
        bounded("pressure_pa"), inputs="Height MSL (m)", outputs="Pressure (Pa)"
    )
    environment.calculate_density_profile()
    environment.calculate_speed_of_sound_profile()
    environment.calculate_dynamic_viscosity()
    q = fields.get("specific_humidity_kgkg")
    if q is not None and np.isfinite(q).all():
        humidity = Function(bounded("specific_humidity_kgkg"))
        environment.density = environment.pressure / (
            RD * environment.temperature * (1 + (1 / EPSILON - 1) * humidity)
        )
    environment.max_expected_height = float(z[-1])
    environment.profile_provenance = info
    environment.profile_adapter_notes = [
        "custom_atmosphere: horizontal wind only",
        "dry-air sound-speed approximation",
    ]
    return environment


def main():
    """Construct an Environment as a minimal executable compatibility example."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--latitude", type=float, required=True)
    parser.add_argument("--longitude", type=float, required=True)
    parser.add_argument("--elevation", type=float, required=True)
    parser.add_argument("--datetime", required=True)
    args = parser.parse_args()
    environment = build_environment(
        args.profile,
        latitude=args.latitude,
        longitude=args.longitude,
        elevation=args.elevation,
        date=utc(args.datetime),
    )
    print(
        "RocketPy Environment ready; ground pressure / Pa:",
        environment.pressure(args.elevation),
    )


if __name__ == "__main__":
    main()
