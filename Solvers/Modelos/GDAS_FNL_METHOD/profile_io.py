"""Portable atmospheric profile contract; this file has no project dependencies."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform

import numpy as np

G0 = 9.80665
RD = 287.05287
EPSILON = 0.62198
EARTH_RADIUS = 6356766.0
REQUIRED = ("altitude_m", "pressure_pa", "temperature_k", "wind_u_ms", "wind_v_ms")
META_KEYS = (
    "method_name",
    "method_version",
    "provider",
    "source_dataset",
    "dataset_version",
    "source_url",
    "retrieval_timestamp_utc",
    "requested_datetime_utc",
    "actual_valid_datetime_utc",
    "forecast_initialization_utc",
    "forecast_lead_hours",
    "requested_latitude",
    "requested_longitude",
    "source_grid_coordinates",
    "horizontal_resolution",
    "vertical_level_type",
    "original_vertical_levels",
    "altitude_reference",
    "surface_elevation_m",
    "interpolation_methods",
    "extrapolation_methods",
    "original_units",
    "missing_variables",
    "uncertainty_notes",
    "quality_flags",
    "software_version",
    "processing_timestamp_utc",
)


def utc(value: str) -> datetime:
    """Parse an explicitly zoned ISO date; UTC is never inferred from naive time."""
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Datetime requires Z or an explicit UTC offset.")
    return result.astimezone(timezone.utc)


@dataclass(frozen=True)
class Request:
    latitude: float
    longitude: float
    datetime: datetime
    minimum: float
    maximum: float
    step: float
    surface: float | None = None

    def __post_init__(self):
        """Validate coordinates and a bounded, increasing geometric-MSL grid."""
        if not np.isfinite(
            [self.latitude, self.longitude, self.minimum, self.maximum, self.step]
        ).all():
            raise ValueError("Coordinates and altitude parameters must be finite.")
        if not -90 <= self.latitude <= 90 or not -360 <= self.longitude <= 360:
            raise ValueError("Invalid geographic coordinates.")
        if self.step <= 0 or self.maximum <= self.minimum:
            raise ValueError(
                "Altitude maximum must exceed minimum and step must be positive."
            )
        if (self.maximum - self.minimum) / self.step > 50000:
            raise ValueError(
                "Requested profile exceeds 50001 levels; increase the vertical step."
            )
        if self.surface is not None and not np.isfinite(self.surface):
            raise ValueError("Surface elevation must be finite when supplied.")
        object.__setattr__(self, "longitude", (self.longitude + 180) % 360 - 180)

    def grid(self) -> np.ndarray:
        """Return a grid including the exact upper boundary without overshooting it."""
        values = np.arange(self.minimum, self.maximum, self.step, dtype=float)
        return np.append(values, self.maximum)


def parser(description: str) -> argparse.ArgumentParser:
    """Expose the same physical request options in every independent method."""
    result = argparse.ArgumentParser(description=description)
    result.add_argument(
        "--latitude",
        type=float,
        required=True,
        help="geographic latitude in degrees north",
    )
    result.add_argument(
        "--longitude",
        type=float,
        required=True,
        help="geographic longitude in degrees east; normalized to [-180,180)",
    )
    result.add_argument(
        "--datetime",
        required=True,
        help="ISO 8601 time with Z or an explicit UTC offset",
    )
    result.add_argument(
        "--min-altitude",
        type=float,
        default=0,
        help="minimum geometric altitude in meters MSL",
    )
    result.add_argument(
        "--max-altitude",
        type=float,
        required=True,
        help="maximum geometric altitude in meters MSL, not AGL",
    )
    result.add_argument(
        "--vertical-step",
        type=float,
        default=50,
        help="output spacing in meters; not native model accuracy",
    )
    result.add_argument(
        "--surface-elevation",
        type=float,
        help="known launch elevation in meters MSL; distinct from source-model terrain",
    )
    result.add_argument("--output", type=Path, required=True)
    result.add_argument("--offline", action="store_true")
    result.add_argument("--force-download", action="store_true")
    result.add_argument(
        "--cache-dir", type=Path, default=Path(__file__).parent / "cache"
    )
    result.add_argument(
        "--configuration",
        type=Path,
        help="local JSON method configuration; never store credentials here",
    )
    result.add_argument(
        "--output-format", choices=("csv", "netcdf", "both"), default="csv"
    )
    result.add_argument("--verbose", action="store_true")
    result.add_argument("--plots", action="store_true")
    result.add_argument(
        "--allow-partial",
        action="store_true",
        help="export available coverage, explicitly marked partial",
    )
    return result


def request_from(args) -> Request:
    """Construct the immutable request shared by processing and provenance."""
    return Request(
        args.latitude,
        args.longitude,
        utc(args.datetime),
        args.min_altitude,
        args.max_altitude,
        args.vertical_step,
        args.surface_elevation,
    )


def configuration(path: Path | None) -> dict:
    """Read optional JSON configuration; never inspect credential files here."""
    if path is None:
        return {}
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Configuration must be a JSON object.")
    return value


def sha256(path: Path) -> str:
    """Hash a source in bounded blocks without modifying it."""
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            result.update(block)
    return result.hexdigest()


def geometric_height(geopotential_height):
    """Convert geopotential height to geometric altitude with the COESA radius."""
    height = np.asarray(geopotential_height, dtype=float)
    if np.any(height >= EARTH_RADIUS):
        raise ValueError("Invalid geopotential height for spherical conversion.")
    return EARTH_RADIUS * height / (EARTH_RADIUS - height)


def derived(fields: dict, flags: list[str]) -> dict:
    """Compute thermodynamic diagnostics only when pressure and temperature exist."""
    values = {key: np.asarray(value, dtype=float) for key, value in fields.items()}
    z = values["altitude_m"]
    p, t = values.get("pressure_pa"), values.get("temperature_k")
    if p is not None and t is not None and np.any(np.isfinite(p) & np.isfinite(t)):
        q = values.get("specific_humidity_kgkg")
        moist = q is not None and np.isfinite(q).all()
        if moist and (np.any(q < 0) or np.any(q >= 1)):
            raise ValueError("Specific humidity must be in [0, 1) kg/kg.")
        tv = t * (1 + (1 / EPSILON - 1) * q) if moist else t
        if not moist:
            flags.append("DENSITY_DRY_AIR_APPROXIMATION")
        values["density_kgm3"] = p / (RD * tv)
        values["speed_of_sound_ms"] = np.sqrt(1.4 * RD * t)
        flags.append("SOUND_SPEED_DRY_AIR_GAMMA_APPROXIMATION")
        if "pressure_vertical_velocity_pas" in values:
            values["vertical_velocity_ms"] = -values[
                "pressure_vertical_velocity_pas"
            ] / (values["density_kgm3"] * G0)
            flags.append("OMEGA_TO_W_HYDROSTATIC_APPROXIMATION")
        expected = -G0 / (RD * (tv[:-1] + tv[1:]) / 2)
        residual = np.diff(np.log(p)) / np.diff(z)
        if np.any(np.abs(residual - expected) > np.abs(expected) * 0.3):
            flags.append("HYDROSTATIC_CONSISTENCY_WARNING")
    if "wind_u_ms" in values and "wind_v_ms" in values:
        u, v = values["wind_u_ms"], values["wind_v_ms"]
        speed = np.hypot(u, v)
        values["wind_speed_ms"] = speed
        direction = np.mod(np.degrees(np.arctan2(-u, -v)), 360)
        values["wind_direction_deg"] = np.where(speed > 1e-9, direction, np.nan)
        values["wind_shear_s-1"] = np.hypot(np.gradient(u, z), np.gradient(v, z))
    return values


def validate(fields: dict, *, complete: bool = True) -> dict:
    """Check coordinate and physical invariants without smoothing unusual structure."""
    if "altitude_m" not in fields:
        raise ValueError("Profile lacks geometric altitude_m.")
    z = np.asarray(fields["altitude_m"], dtype=float)
    if len(z) < 2 or not np.isfinite(z).all() or np.any(np.diff(z) <= 0):
        raise ValueError(
            "Altitude must contain at least two finite, strictly increasing levels."
        )
    missing = []
    for name, data in fields.items():
        if np.asarray(data).shape != z.shape:
            raise ValueError("Field length differs from altitude: " + name)
    for name in REQUIRED[1:]:
        if name not in fields or not np.isfinite(fields[name]).all():
            missing.append(name)
    if complete and missing:
        raise ValueError("Incomplete atmospheric profile: " + ", ".join(missing))
    for name in ("pressure_pa", "temperature_k", "density_kgm3"):
        if name in fields:
            data = np.asarray(fields[name], dtype=float)
            if np.any(data[np.isfinite(data)] <= 0):
                raise ValueError(name + " must be positive.")
    if (
        "pressure_pa" in fields
        and np.isfinite(fields["pressure_pa"]).all()
        and np.any(np.diff(fields["pressure_pa"]) >= 0)
    ):
        raise ValueError(
            "Pressure must decrease along this geometric-altitude profile."
        )
    return {
        "valid": not missing,
        "missing_variables": missing,
        "levels": len(z),
        "coverage_m": [float(z[0]), float(z[-1])],
    }


def metadata(
    request: Request,
    method: str,
    provider: str | None,
    dataset: str | None,
    url: str | None,
    **extra,
) -> dict:
    """Construct explicit metadata; unavailable source facts remain null."""
    value = {key: None for key in META_KEYS}
    versions = {"python": platform.python_version()}
    for package in (
        "numpy",
        "xarray",
        "cfgrib",
        "eccodes",
        "rocketpy",
        "pandas",
        "netCDF4",
        "requests",
        "cdsapi",
        "earthaccess",
        "ecmwf-opendata",
        "pymsis",
        "h5py",
    ):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    value.update(
        method_name=method,
        method_version="1.0.0",
        provider=provider,
        source_dataset=dataset,
        source_url=url,
        requested_datetime_utc=request.datetime.isoformat(),
        requested_latitude=request.latitude,
        requested_longitude=request.longitude,
        altitude_reference="geometric_MSL_spherical_geopotential_conversion_when_required",
        surface_elevation_m=request.surface,
        extrapolation_methods="none",
        software_version=versions,
        processing_timestamp_utc=datetime.now(timezone.utc).isoformat(),
        quality_flags=[],
        uncertainty_notes=["No observation-based accuracy estimate supplied."],
        metadata_unavailable_reason="Null source fields are unavailable or not applicable; see method identity and notes.",
    )
    value.update(extra)
    value["processing_source_sha256"] = {
        path.name: sha256(path) for path in sorted(Path(__file__).parent.glob("*.py"))
    }
    lock = Path(__file__).with_name("requirements.lock")
    value["dependency_lock_sha256"] = sha256(lock) if lock.exists() else None
    return value


def resample(
    fields: dict, request: Request, *, allow_partial: bool = False
) -> tuple[dict, list[str]]:
    """Interpolate vertically using log pressure; never extrapolate a missing boundary."""
    z = np.asarray(fields["altitude_m"], dtype=float)
    if not np.isfinite(z).all() or len(z) < 2 or np.any(np.diff(z) <= 0):
        raise ValueError("Native heights must be finite, unique and increasing.")
    grid, flags = request.grid(), []
    inside = (grid >= z[0] - 1e-7) & (grid <= z[-1] + 1e-7)
    if not inside.all():
        if not allow_partial:
            raise ValueError(
                f"Requested coverage {request.minimum:g}..{request.maximum:g} m exceeds source {z[0]:g}..{z[-1]:g}; use --allow-partial only to export the available portion."
            )
        grid = grid[inside]
        flags.append("PARTIAL_REQUESTED_ALTITUDE_COVERAGE")
    if len(grid) < 2:
        raise ValueError("Fewer than two requested levels lie inside source coverage.")
    result = {"altitude_m": grid}
    for name, data in fields.items():
        if name == "altitude_m":
            continue
        data = np.asarray(data, dtype=float)
        if not np.isfinite(data).all():
            if name in REQUIRED:
                raise ValueError(
                    "Missing required native values; interpolation across gaps refused: "
                    + name
                )
            flags.append("MISSING_OPTIONAL_NATIVE_VALUES:" + name)
            continue
        if name == "pressure_pa":
            if np.any(data <= 0):
                raise ValueError("Native pressure must be positive.")
            result[name] = np.exp(np.interp(grid, z, np.log(data)))
        else:
            result[name] = np.interp(grid, z, data)
    return result, flags


def export(
    fields: dict,
    info: dict,
    output: Path,
    *,
    output_format: str = "csv",
    plots: bool = False,
    partial: bool = False,
) -> Path:
    """Save CSV/metadata without overwriting an existing experiment."""
    flags = list(info.get("quality_flags") or [])
    values = derived(fields, flags)
    check = validate(values, complete=not partial)
    missing = check["missing_variables"]
    for name in REQUIRED:
        values.setdefault(name, np.full(len(values["altitude_m"]), np.nan))
    info.update(
        missing_variables=missing,
        validation=check,
        quality_flags=sorted(set(flags)),
        complete_profile=not missing
        and "PARTIAL_REQUESTED_ALTITUDE_COVERAGE" not in flags,
        density_method=(
            "ideal_moist_air"
            if "specific_humidity_kgkg" in values
            and np.isfinite(values["specific_humidity_kgkg"]).all()
            else "ideal_dry_air_approximation"
        )
        if "density_kgm3" in values and "pressure_pa" in fields
        else "source_density_only",
        wind_direction_convention="meteorological_FROM_degrees_clockwise_from_north",
        wind_component_convention="u_TO_east_v_TO_north_w_up",
    )
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(
            "Output directory is not empty; use a new experiment directory."
        )
    output.mkdir(parents=True, exist_ok=True)
    columns = list(REQUIRED) + [name for name in values if name not in REQUIRED]
    with (output / "atmosphere.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for row in zip(*(values[name] for name in columns)):
            writer.writerow(
                [
                    format(float(value), ".15g") if np.isfinite(value) else ""
                    for value in row
                ]
            )
    info["available_variables"] = [
        name for name, data in values.items() if np.isfinite(data).any()
    ]
    optional = (
        "vertical_velocity_ms",
        "density_kgm3",
        "specific_humidity_kgkg",
        "relative_humidity_pct",
        "geopotential_m2s2",
        "wind_speed_ms",
        "wind_direction_deg",
        "speed_of_sound_ms",
    )
    info["unavailable_optional_variables"] = [
        name for name in optional if name not in info["available_variables"]
    ]
    info["profile_sha256"] = sha256(output / "atmosphere.csv")
    (output / "metadata.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False, default=str)
        + "\n",
        encoding="utf-8",
    )
    if output_format in {"netcdf", "both"}:
        import xarray as xr

        dataset = xr.Dataset(
            {
                name: ("altitude_m", data)
                for name, data in values.items()
                if name != "altitude_m"
            },
            coords={"altitude_m": values["altitude_m"]},
        )
        dataset.attrs.update(
            method_name=info["method_name"],
            altitude_reference=info["altitude_reference"],
        )
        units = {
            "altitude_m": "m",
            "pressure_pa": "Pa",
            "temperature_k": "K",
            "wind_u_ms": "m s-1",
            "wind_v_ms": "m s-1",
            "vertical_velocity_ms": "m s-1",
            "pressure_vertical_velocity_pas": "Pa s-1",
            "density_kgm3": "kg m-3",
            "specific_humidity_kgkg": "kg kg-1",
            "relative_humidity_pct": "%",
            "geopotential_m2s2": "m2 s-2",
            "wind_speed_ms": "m s-1",
            "wind_direction_deg": "degree",
            "speed_of_sound_ms": "m s-1",
            "wind_shear_s-1": "s-1",
        }
        for name, unit in units.items():
            if name in dataset:
                dataset[name].attrs["units"] = unit
        dataset.altitude_m.attrs.update(
            positive="up", reference=info["altitude_reference"]
        )
        dataset.attrs["provenance_json"] = json.dumps(
            info, allow_nan=False, default=str
        )
        dataset.to_netcdf(output / "atmosphere.nc")
    if plots:
        plot(values, info, output / "plots")
    return output


def read(directory: Path) -> tuple[dict, dict]:
    """Read a completed exported profile and verify its declared hash."""
    directory = Path(directory)
    info = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    if (
        info.get("profile_sha256")
        and sha256(directory / "atmosphere.csv") != info["profile_sha256"]
    ):
        raise ValueError("Atmospheric CSV differs from its recorded checksum.")
    with (directory / "atmosphere.csv").open(encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
    if not rows:
        raise ValueError("Atmospheric CSV is empty.")
    fields = {
        name: np.array([float(row[name]) if row[name] else np.nan for row in rows])
        for name in rows[0]
    }
    return fields, info


def plot(fields: dict, info: dict, output: Path):
    """Export scientific figures in PNG/SVG/PDF; absent variables stay absent."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output.mkdir(parents=True, exist_ok=True)
    labels = {
        "temperature_k": "Temperature / K",
        "pressure_pa": "Pressure / Pa",
        "density_kgm3": "Density / kg m⁻³",
        "wind_speed_ms": "Wind speed / m s⁻¹",
        "wind_direction_deg": "Wind FROM / deg",
        "wind_u_ms": "Eastward velocity / m s⁻¹",
        "wind_v_ms": "Northward velocity / m s⁻¹",
        "wind_shear_s-1": "Vector wind shear / s⁻¹",
    }
    for name, label in labels.items():
        figure, axis = plt.subplots(figsize=(5.2, 6.2), layout="constrained")
        if name in fields and np.isfinite(fields[name]).any():
            axis.plot(
                fields[name], fields["altitude_m"] / 1000, color="#2463a6", lw=1.7
            )
        else:
            axis.text(
                0.5,
                0.5,
                "Unavailable / undefined",
                transform=axis.transAxes,
                ha="center",
            )
        axis.set(
            xlabel=label,
            ylabel="Geometric altitude MSL / km",
            title=info["method_name"],
        )
        axis.grid(alpha=0.25)
        figure.suptitle(
            str(
                info.get("actual_valid_datetime_utc")
                or "Reference / no weather validity time"
            ),
            fontsize=8,
        )
        for extension in ("png", "svg", "pdf"):
            figure.savefig(output / (name + "." + extension), dpi=180)
        plt.close(figure)
