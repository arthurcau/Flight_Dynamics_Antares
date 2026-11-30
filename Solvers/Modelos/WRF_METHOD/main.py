"""Independent WRF-ARW workflow and native-column extraction; requires external WRF/WPS."""

from pathlib import Path
import numpy as np
from profile_io import (
    parser,
    request_from,
    configuration,
    geometric_height,
    metadata,
    resample,
    export,
    sha256,
    utc,
)


def column(path, request):
    """Reconstruct mass-point pressure/temperature/height and rotate staggered winds.

    Uses native WRF constants g=9.81 m/s² and Rd/Cp=287/1004.5, T+300 K,
    P+PB Pa and (PH+PHB)/g at interfaces. Adjacent interfaces/faces are averaged
    to mass points. Grid winds are rotated using COSALPHA/SINALPHA. One exact
    output time and the nearest interior mass cell are selected explicitly.
    """
    import xarray as xr

    with xr.open_dataset(path, decode_times=False) as dataset:
        times = dataset["Times"].values
        times = [
            bytes(row).decode().rstrip("\x00")
            if np.ndim(row) == 0
            else b"".join(row).decode().rstrip("\x00")
            for row in times
        ]
        index = next(
            (
                i
                for i, t in enumerate(times)
                if utc(t.replace("_", "T") + "Z") == request.datetime
            ),
            None,
        )
        if index is None:
            raise ValueError(
                "WRF output lacks the exact requested valid time; no other time is substituted."
            )
        ds = dataset.isel(Time=index)
        lat, lon = np.asarray(ds.XLAT), np.asarray(ds.XLONG)
        distance = (lat - request.latitude) ** 2 + (
            ((lon - request.longitude + 180) % 360 - 180)
            * np.cos(np.radians(request.latitude))
        ) ** 2
        iy, ix = np.unravel_index(np.nanargmin(distance), distance.shape)
        if iy in (0, lat.shape[0] - 1) or ix in (0, lat.shape[1] - 1):
            raise ValueError(
                "Requested point is outside the reliable interior WRF domain."
            )

        def at(name):
            """Load a single native mass column rather than a complete WRF domain."""
            return np.asarray(
                ds[name].isel(south_north=iy, west_east=ix).load(), dtype=float
            )

        pressure = at("P") + at("PB")
        temperature = (at("T") + 300) * (pressure / 100000) ** (287 / 1004.5)
        height = (at("PH") + at("PHB")) / 9.81
        height = geometric_height((height[:-1] + height[1:]) / 2)
        u = np.asarray(
            ds.U.isel(south_north=iy, west_east_stag=slice(ix, ix + 2)).load()
        ).mean(axis=-1)
        v = np.asarray(
            ds.V.isel(south_north_stag=slice(iy, iy + 2), west_east=ix).load()
        ).mean(axis=-1)
        cosine, sine = float(at("COSALPHA")), float(at("SINALPHA"))
        fields = {
            "altitude_m": height,
            "pressure_pa": pressure,
            "temperature_k": temperature,
            "wind_u_ms": u * cosine - v * sine,
            "wind_v_ms": v * cosine + u * sine,
        }
        if "QVAPOR" in ds:
            mixing = at("QVAPOR")
            fields["specific_humidity_kgkg"] = mixing / (1 + mixing)
        if "W" in ds:
            w = at("W")
            fields["vertical_velocity_ms"] = (w[:-1] + w[1:]) / 2
        terrain = float(geometric_height(at("HGT")))
        above = height >= terrain
        fields = {n: v[above] for n, v in fields.items()}
        notes = {
            "dataset_version": dataset.attrs.get("TITLE"),
            "source_grid_coordinates": {
                "latitude": float(lat[iy, ix]),
                "longitude": float(lon[iy, ix]),
                "south_north_index": int(iy),
                "west_east_index": int(ix),
            },
            "horizontal_resolution": {
                "dx_m": dataset.attrs.get("DX"),
                "dy_m": dataset.attrs.get("DY"),
            },
            "source_surface_elevation_m": terrain,
            "original_vertical_levels": list(range(len(pressure))),
            "vertical_level_type": "WRF terrain-following mass levels",
            "interpolation_methods": {
                "horizontal": "nearest_interior_mass_cell",
                "temporal": "exact_output_time",
                "vertical": "log_pressure_linear_other_fields",
            },
            "original_units": {
                "P/PB": "Pa",
                "T": "potential_temperature_perturbation_K",
                "PH/PHB": "m2/s2",
                "U/V/W": "m/s",
                "QVAPOR": "kg/kg mixing ratio",
            },
            "wrf_simulation_start": dataset.attrs.get("SIMULATION_START_DATE"),
            "quality_flags": [
                "WRF_GEOPOTENTIAL_TO_GEOMETRIC_SPHERICAL_CONVERSION",
                "NEAR_SURFACE_NOT_EXTRAPOLATED",
                "VERTICAL_WIND_PRESERVED_NOT_USED_BY_ROCKETPY",
            ],
        }
        return fields, notes


def main(argv=None):
    """Process an authentic wrfout, or execute independently installed WPS/WRF stages."""
    arguments = parser(__doc__)
    arguments.add_argument("--source-file", type=Path)
    arguments.add_argument("--num-workers", type=int, default=1)
    args = arguments.parse_args(argv)
    request = request_from(args)
    settings = configuration(args.configuration)
    source = args.source_file
    workflow_info = None
    if source is None:
        if args.offline:
            raise ValueError(
                "--offline requires a cached --source-file; it never launches a solver."
            )
        from workflow import run

        source, workflow_info = run(settings, args.cache_dir, args.num_workers)
    fields, notes = column(source, request)
    fields, flags = resample(fields, request, allow_partial=args.allow_partial)
    flags += notes.pop("quality_flags")
    info = metadata(
        request,
        "WRF-ARW",
        "NCAR / WRF community",
        "Locally executed WRF-ARW simulation",
        "https://github.com/wrf-model/WRF",
        **notes,
        actual_valid_datetime_utc=request.datetime.isoformat(),
        quality_flags=flags,
        raw_file={"path": str(source.resolve()), "sha256": sha256(source)},
        execution_provenance=workflow_info,
        uncertainty_notes=[
            "Results depend on initial/boundary data, grid and physical parameterizations.",
            "Nearest-cell extraction does not resolve subgrid turbulence.",
            "WRF may share initialization data with another compared model.",
        ],
    )
    export(
        fields, info, args.output, output_format=args.output_format, plots=args.plots
    )
    print(args.output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        raise SystemExit(f"WRF workflow failed: {exc}")
