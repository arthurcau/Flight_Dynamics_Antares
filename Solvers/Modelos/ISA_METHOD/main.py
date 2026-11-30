"""ISA-compatible dry reference atmosphere using COESA 1976 layer equations."""

import time
import numpy as np

from profile_io import (
    EARTH_RADIUS,
    G0,
    RD,
    parser,
    request_from,
    metadata,
    export,
    configuration,
)


def isa(altitude_m):
    """Return pressure Pa and temperature K for geometric MSL heights 0..86 km."""
    z = np.asarray(altitude_m, dtype=float)
    if np.any(z < 0) or np.any(z > 86000):
        raise ValueError("This ISA implementation covers 0..86000 m geometric MSL.")
    h = EARTH_RADIUS * z / (EARTH_RADIUS + z)
    bases = np.array(
        [0.0, 11000.0, 20000.0, 32000.0, 47000.0, 51000.0, 71000.0, 84852.1]
    )
    lapse = np.array([-0.0065, 0.0, 0.001, 0.0028, 0.0, -0.0028, -0.002])
    temperatures, pressures = [288.15], [101325.0]
    for index, gradient in enumerate(lapse):
        delta = bases[index + 1] - bases[index]
        temperature = temperatures[-1] + gradient * delta
        if gradient:
            pressure = pressures[-1] * (temperature / temperatures[-1]) ** (
                -G0 / (RD * gradient)
            )
        else:
            pressure = pressures[-1] * np.exp(-G0 * delta / (RD * temperatures[-1]))
        temperatures.append(temperature)
        pressures.append(pressure)
    indices = np.clip(np.searchsorted(bases, h, side="right") - 1, 0, len(lapse) - 1)
    t0, p0 = np.asarray(temperatures)[indices], np.asarray(pressures)[indices]
    gradient, delta = lapse[indices], h - bases[indices]
    temperature = t0 + gradient * delta
    pressure = np.empty_like(temperature)
    linear = gradient != 0
    pressure[linear] = p0[linear] * (temperature[linear] / t0[linear]) ** (
        -G0 / (RD * gradient[linear])
    )
    pressure[~linear] = p0[~linear] * np.exp(-G0 * delta[~linear] / (RD * t0[~linear]))
    return pressure, temperature


def main(argv=None):
    """Generate a mathematical reference; zero wind requires an explicit flag."""
    started = time.perf_counter()
    arguments = parser(__doc__)
    arguments.add_argument(
        "--zero-wind",
        action="store_true",
        help="explicit reference assumption; never measured wind",
    )
    args = arguments.parse_args(argv)
    request = request_from(args)
    configuration(args.configuration)
    altitude = request.grid()
    pressure, temperature = isa(altitude)
    fields = {
        "altitude_m": altitude,
        "pressure_pa": pressure,
        "temperature_k": temperature,
    }
    flags = [
        "REFERENCE_ATMOSPHERE_NOT_WEATHER",
        "NOT_DATE_SPECIFIC",
        "NOT_LOCATION_SPECIFIC",
    ]
    if args.zero_wind:
        fields.update(
            wind_u_ms=np.zeros(len(altitude)), wind_v_ms=np.zeros(len(altitude))
        )
        flags.append("WIND_ASSUMED_ZERO_EXPLICITLY")
    else:
        flags.append("WIND_NOT_PROVIDED")
    info = metadata(
        request,
        "ISA",
        "COESA / NOAA / NASA / USAF",
        "US Standard Atmosphere 1976 below 86 km",
        "https://ntrs.nasa.gov/citations/19770009539",
        dataset_version="1976",
        method_category="EMPIRICAL_REFERENCE",
        quality_flags=flags,
        vertical_level_type="analytical_geopotential_layers",
        original_vertical_levels=[0, 11000, 20000, 32000, 47000, 51000, 71000, 84852.1],
        interpolation_methods="none; layer equations at requested geometric heights",
        original_units={
            "geometric_altitude": "m",
            "temperature": "K",
            "pressure": "Pa",
        },
        uncertainty_notes=[
            "ISA-compatible dry layer reference; not a forecast or observation.",
            "Wind is unavailable unless zero wind was explicitly selected.",
        ],
    )
    info.update(
        processing_elapsed_seconds=time.perf_counter() - started,
        processing_mode="analytical_reference",
    )
    output = export(
        fields,
        info,
        args.output,
        output_format=args.output_format,
        plots=args.plots,
        partial=not args.zero_wind,
    )
    print(output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc))
