"""Partial NRLMSIS 2.0 atmosphere: empirical density and temperature, no invented winds."""

from datetime import datetime, timezone
import json
import warnings
import numpy as np
from profile_io import parser, request_from, configuration, metadata, export, sha256


def main(argv=None):
    """Execute documented pymsis 2.0 with cached, traceable space-weather drivers.

    NRLMSIS expects WGS84 ellipsoidal altitude. Conversion uses an explicitly
    supplied geoid undulation N: h_ellipsoid = H_MSL + N. No implicit zero offset
    is applied. Winds and pressure remain missing, preventing RocketPy import.
    """
    arguments = parser(__doc__)
    args = arguments.parse_args(argv)
    request = request_from(args)
    settings = configuration(args.configuration)
    undulation = settings.get("geoid_undulation_m")
    if undulation is None or not np.isfinite(undulation):
        raise ValueError(
            "configuration.geoid_undulation_m is required; declare its source or the explicit approximation used."
        )
    if args.offline and args.force_download:
        raise ValueError("Offline mode cannot force a download.")
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    drivers = args.cache_dir / "SW-All.csv"
    source = args.cache_dir / "space_weather_source.json"
    url = "https://celestrak.org/SpaceData/SW-All.csv"
    if not drivers.exists() or args.force_download:
        if args.offline:
            raise FileNotFoundError("Space-weather drivers absent from cache.")
        import urllib.request

        print(
            "Retrieving documented pymsis space-weather drivers from CelesTrak",
            flush=True,
        )
        temporary = drivers.with_suffix(".download")
        try:
            with (
                urllib.request.urlopen(url, timeout=90) as response,
                temporary.open("wb") as stream,
            ):
                total = 0
                while block := response.read(1048576):
                    total += len(block)
                    if total > 32 * 1024 * 1024:
                        raise ValueError("Space-weather file exceeds 32 MiB budget.")
                    stream.write(block)
            temporary.replace(drivers)
            source.write_text(
                json.dumps(
                    {
                        "source_url": url,
                        "retrieval_timestamp_utc": datetime.now(
                            timezone.utc
                        ).isoformat(),
                        "sha256": sha256(drivers),
                    },
                    indent=2,
                )
                + "\n"
            )
        finally:
            temporary.unlink(missing_ok=True)
    if not source.exists():
        raise ValueError("Space-weather cache lacks its provenance manifest.")
    provenance = json.loads(source.read_text())
    if provenance["sha256"] != sha256(drivers):
        raise ValueError("Space-weather driver checksum mismatch.")
    import pymsis
    from pymsis import utils

    utils.use_space_weather_file(drivers)
    dates = np.array([np.datetime64(request.datetime.replace(tzinfo=None), "s")])
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        f107, average, ap = utils.get_f107_ap(dates)
        result = pymsis.calculate(
            dates,
            [request.longitude],
            [request.latitude],
            (request.grid() + undulation) / 1000,
            f107s=f107,
            f107as=average,
            aps=ap,
            version=2.0,
        )
    values = result.reshape(-1, 11)
    flags = [
        "PARTIAL_ATMOSPHERE_NO_PRESSURE_OR_WIND",
        "EMPIRICAL_MODEL_NOT_COMPLETE_DAY_SPECIFIC_WEATHER",
    ]
    info = metadata(
        request,
        "NRLMSIS 2.0",
        "US Naval Research Laboratory / pymsis",
        "NRLMSIS 2.0 empirical atmosphere",
        "https://swxtrec.github.io/pymsis/reference/index.html",
        dataset_version="2.0",
        quality_flags=flags,
        original_units={
            "density": "kg/m3",
            "temperature": "K",
            "input_altitude": "km ellipsoidal WGS84",
        },
        vertical_level_type="geodetic_altitude",
        actual_valid_datetime_utc=request.datetime.isoformat(),
        geoid_undulation_m=undulation,
        geoid_source=settings.get("geoid_source"),
        source_grid_coordinates={
            "latitude": request.latitude,
            "longitude": request.longitude,
        },
        interpolation_methods="empirical equations at requested points",
        solar_geomagnetic_drivers={
            "f107": f107.tolist(),
            "f107_81_day_average": average.tolist(),
            "ap": ap.tolist(),
            "provenance": provenance,
        },
        uncertainty_notes=[
            "NRLMSIS alone cannot supply a realistic wind environment.",
            "Space-weather providers may interpolate or predict drivers; warnings are retained.",
            *[str(w.message) for w in captured],
        ],
    )
    fields = {
        "altitude_m": request.grid(),
        "temperature_k": values[:, pymsis.Variable.TEMPERATURE],
        "density_kgm3": values[:, pymsis.Variable.MASS_DENSITY],
    }
    export(
        fields,
        info,
        args.output,
        output_format=args.output_format,
        plots=args.plots,
        partial=True,
    )
    print(args.output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        raise SystemExit(f"NRLMSIS failed: {exc}")
