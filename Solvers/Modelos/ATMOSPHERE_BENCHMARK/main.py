"""Read completed atmospheric profiles and compare them without generating weather."""

from __future__ import annotations
import argparse
from itertools import combinations
import csv
import json
from pathlib import Path

import numpy as np
from profile_io import derived, read, validate, sha256

VARIABLES = {
    "temperature_k": "Temperature / K",
    "pressure_pa": "Pressure / Pa",
    "density_kgm3": "Density / kg m⁻³",
    "wind_speed_ms": "Wind speed / m s⁻¹",
    "wind_direction_deg": "Wind FROM / deg",
    "wind_u_ms": "Eastward wind / m s⁻¹",
    "wind_v_ms": "Northward wind / m s⁻¹",
    "wind_shear_s-1": "Vector wind shear / s⁻¹",
    "speed_of_sound_ms": "Speed of sound / m s⁻¹",
    "specific_humidity_kgkg": "Specific humidity / kg kg⁻¹",
}


def interpolate(fields, name, grid):
    """Align one variable within its original coverage without bridging missing values."""
    if name not in fields:
        return None
    values = fields[name]
    if name == "wind_direction_deg":
        u, v = (
            interpolate(fields, "wind_u_ms", grid),
            interpolate(fields, "wind_v_ms", grid),
        )
        if u is None or v is None:
            return None
        return np.where(
            np.hypot(u, v) > 1e-9, np.mod(np.degrees(np.arctan2(-u, -v)), 360), np.nan
        )
    result = np.full(len(grid), np.nan)
    z = fields["altitude_m"]
    finite = np.isfinite(values)
    # Interpolate only adjacent valid observations, never across a missing row.
    for index in np.where(finite[:-1] & finite[1:])[0]:
        inside = (grid >= z[index]) & (grid <= z[index + 1])
        segment = values[index : index + 2]
        if name == "pressure_pa":
            result[inside] = np.exp(
                np.interp(grid[inside], z[index : index + 2], np.log(segment))
            )
        else:
            result[inside] = np.interp(grid[inside], z[index : index + 2], segment)
    return result


def differences(left, right, step):
    """Return altitude-dependent pair differences and scalar statistics on common coverage."""
    minimum = max(left["altitude_m"][0], right["altitude_m"][0])
    maximum = min(left["altitude_m"][-1], right["altitude_m"][-1])
    if maximum <= minimum or step <= 0:
        raise ValueError(
            "Profiles lack overlapping coverage or --vertical-step is invalid."
        )
    grid = np.arange(minimum, maximum, step)
    grid = np.append(grid, maximum)
    rows, metrics = {}, {}
    for name in VARIABLES:
        a, b = interpolate(left, name, grid), interpolate(right, name, grid)
        if a is None or b is None:
            continue
        delta = a - b
        if name == "wind_direction_deg":
            delta = (delta + 180) % 360 - 180
        good = np.isfinite(delta)
        if not good.any():
            continue
        values = delta[good]
        correlation = None
        if (
            name != "wind_direction_deg"
            and np.std(a[good]) > 1e-12
            and np.std(b[good]) > 1e-12
        ):
            correlation = float(np.corrcoef(a[good], b[good])[0, 1])
        metrics[name] = dict(
            mean_difference=float(np.mean(values)),
            mean_absolute_difference=float(np.mean(np.abs(values))),
            root_mean_square_difference=float(np.sqrt(np.mean(values**2))),
            maximum_absolute_difference=float(np.max(np.abs(values))),
            correlation=correlation,
            levels=int(good.sum()),
        )
        rows[name] = delta
    winds = [
        interpolate(f, n, grid)
        for f in (left, right)
        for n in ("wind_u_ms", "wind_v_ms")
    ]
    if all(v is not None for v in winds):
        u, v, ur, vr = winds
        vector = np.hypot(u - ur, v - vr)
        rows["wind_vector_difference_ms"] = vector
        valid = vector[np.isfinite(vector)]
        if len(valid):
            metrics["wind_vector_difference_ms"] = {
                "vector_rmse": float(np.sqrt(np.mean(valid**2))),
                "maximum": float(np.max(valid)),
            }
    return grid, rows, metrics


def save_figure(figure, output, name):
    """Write one figure in all required publication/export formats."""
    for extension in ("png", "svg", "pdf"):
        figure.savefig(output / (name + "." + extension), dpi=180)


def compare(
    profiles, output, *, reference=None, step=50, allow_mismatch=False, plots=True
):
    """Compare read-only inputs; model differences become errors only with a declared reference."""
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("Choose a new, empty benchmark output directory.")
    output.mkdir(parents=True, exist_ok=True)
    loaded = {}
    hashes = {}
    for name, directory in profiles.items():
        fields, info = read(Path(directory))
        validate(fields, complete=False)
        fields = derived(fields, [])
        loaded[name] = (fields, info)
        hashes[name] = sha256(Path(directory) / "atmosphere.csv")
    if reference and reference not in loaded:
        raise ValueError("Reference must name one supplied profile.")
    pairs = (
        list(combinations(loaded, 2))
        if not reference
        else [(n, reference) for n in loaded if n != reference]
    )
    results = []
    for a, b in pairs:
        left, lmeta = loaded[a]
        right, rmeta = loaded[b]
        mismatches = []
        for key in (
            "requested_latitude",
            "requested_longitude",
            "actual_valid_datetime_utc",
            "altitude_reference",
        ):
            x, y = lmeta.get(key), rmeta.get(key)
            # Reference atmospheres intentionally have no weather valid time.
            if x is not None and y is not None and x != y:
                mismatches.append(key)
        if mismatches and not allow_mismatch:
            raise ValueError(
                f"{a}/{b}: incompatible comparison conditions {mismatches}. Use --allow-mismatch only for a declared diagnostic."
            )
        grid, rows, metrics = differences(left, right, step)
        identifier = f"pair_{len(results) + 1:02d}"
        with (output / (identifier + ".csv")).open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["altitude_m", *rows])
            writer.writerows(zip(grid, *rows.values()))
        results.append(
            dict(
                left=a,
                right=b,
                kind="difference_to_declared_reference"
                if reference
                else "model_difference_not_observational_error",
                reference=reference,
                condition_mismatches=mismatches,
                metrics=metrics,
                altitude_dependent_file=identifier + ".csv",
            )
        )
    diagnostics = {}
    for name, (fields, meta) in loaded.items():
        bands = []
        if "wind_shear_s-1" in fields:
            z = fields["altitude_m"]
            shear = fields["wind_shear_s-1"]
            for lower in np.arange(np.floor(z[0] / 1000) * 1000, z[-1], 1000):
                mask = (z >= lower) & (z <= lower + 1000) & np.isfinite(shear)
                if mask.any():
                    bands.append(
                        {
                            "lower_msl_m": float(lower),
                            "upper_msl_m": float(lower + 1000),
                            "maximum_vector_shear_s-1": float(np.max(shear[mask])),
                        }
                    )
        diagnostics[name] = {
            "wind_shear_altitude_bands": bands,
            "processing_elapsed_seconds": meta.get("processing_elapsed_seconds"),
            "processing_mode": meta.get("processing_mode"),
        }
    report = {
        "inputs": {
            name: {
                "path": str(Path(profiles[name]).resolve()),
                "sha256": hashes[name],
                "metadata": meta,
            }
            for name, (_, meta) in loaded.items()
        },
        "individual_diagnostics": diagnostics,
        "reference": reference,
        "comparisons": results,
        "limitations": [
            "Model agreement does not demonstrate accuracy.",
            "Interpolated output spacing is not native model resolution.",
            "Models may share observations, initial conditions and systematic biases.",
            "A declared model reference is not an observation.",
        ],
    }
    (output / "comparison.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    if plots:
        plot_comparisons(loaded, results, output, step)
    for name, path in profiles.items():
        if sha256(Path(path) / "atmosphere.csv") != hashes[name]:
            raise RuntimeError("An input changed during benchmarking: " + name)
    return report


def plot_comparisons(loaded, results, output, step):
    """Render atmospheric overlays, vector differences and a comparison summary."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {
        name: plt.get_cmap("tab10")(index % 10) for index, name in enumerate(loaded)
    }
    for index, (variable, label) in enumerate(VARIABLES.items(), 1):
        figure, axis = plt.subplots(figsize=(5.8, 6.4), layout="constrained")
        present = []
        for name, (fields, meta) in loaded.items():
            if variable not in fields or not np.isfinite(fields[variable]).any():
                continue
            present.append(name)
            values = fields[variable].copy()
            if variable == "wind_direction_deg":
                values[1:][np.abs(np.diff(values)) > 180] = np.nan
            validity = meta.get("actual_valid_datetime_utc") or "reference"
            axis.plot(
                values,
                fields["altitude_m"] / 1000,
                label=f"{name} | {validity}",
                color=colors[name],
                lw=1.5,
            )
        axis.set(
            xlabel=label,
            ylabel="Geometric altitude MSL / km",
            title="Native-profile estimates; interpolated spacing ≠ accuracy",
        )
        absent = set(loaded) - set(present)
        if absent:
            axis.text(
                0.02,
                0.02,
                "Unavailable: " + ", ".join(sorted(absent)),
                transform=axis.transAxes,
                fontsize=7,
            )
        if present:
            axis.legend(fontsize=7, loc="best")
        axis.grid(alpha=0.25)
        save_figure(figure, output, f"{index:02d}_{variable}")
        plt.close(figure)
    figure, axis = plt.subplots(figsize=(5.8, 6.4), layout="constrained")
    for result in results:
        a, b = result["left"], result["right"]
        grid, rows, _ = differences(loaded[a][0], loaded[b][0], step)
        if "wind_vector_difference_ms" in rows:
            axis.plot(
                rows["wind_vector_difference_ms"], grid / 1000, label=f"{a} − {b}"
            )
    axis.set(
        xlabel="Vector wind difference / m s⁻¹", ylabel="Geometric altitude MSL / km"
    )
    axis.grid(alpha=0.25)
    if axis.lines:
        axis.legend(fontsize=7)
    save_figure(figure, output, "11_pairwise_wind_vectors")
    plt.close(figure)
    figure, axis = plt.subplots(
        figsize=(9, max(2, 0.5 * len(results) + 1)), layout="constrained"
    )
    axis.axis("off")
    rows = []
    for result in results:
        m = result["metrics"]
        rows.append(
            [
                result["left"] + " / " + result["right"],
                f"{m.get('wind_vector_difference_ms', {}).get('vector_rmse', float('nan')):.3g}",
                f"{m.get('temperature_k', {}).get('root_mean_square_difference', float('nan')):.3g}",
            ]
        )
    if rows:
        axis.table(
            cellText=rows,
            colLabels=[
                "Pair",
                "Vector wind RMS difference / m s⁻¹",
                "Temperature RMS difference / K",
            ],
            loc="center",
        )
    save_figure(figure, output, "12_comparison_summary")
    plt.close(figure)
    costs = [
        (name, meta.get("processing_elapsed_seconds"), meta.get("processing_mode"))
        for name, (_, meta) in loaded.items()
        if meta.get("processing_elapsed_seconds") is not None
    ]
    if costs:
        figure, axis = plt.subplots(figsize=(7, 4.5), layout="constrained")
        axis.bar(
            [name + "\n" + str(mode) for name, _, mode in costs],
            [seconds for _, seconds, _ in costs],
            color=[colors[name] for name, _, _ in costs],
        )
        axis.set(
            ylabel="Recorded acquisition/processing time / s",
            title="Modes differ; excludes plot/export time",
        )
        save_figure(figure, output, "13_recorded_processing_cost")
        plt.close(figure)


def main(argv=None):
    """Import independent completed outputs; optionally execute identical RocketPy setups."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        action="append",
        required=True,
        help="unique_name=/path/to/completed/profile",
    )
    parser.add_argument("--reference")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--vertical-step", type=float, default=50)
    parser.add_argument("--allow-mismatch", action="store_true")
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument(
        "--rocket-definition",
        type=Path,
        help="trusted Python file exposing build() -> (fresh Rocket, launch keyword dict)",
    )
    parser.add_argument("--latitude", type=float)
    parser.add_argument("--longitude", type=float)
    parser.add_argument("--elevation", type=float)
    parser.add_argument("--datetime")
    args = parser.parse_args(argv)
    entries = [item.split("=", 1) for item in args.profile]
    if any(len(item) != 2 for item in entries) or len(
        set(item[0] for item in entries)
    ) != len(entries):
        parser.error("--profile requires unique name=directory entries.")
    profiles = dict(entries)
    if len(profiles) < 2:
        parser.error("Supply at least two profiles.")
    compare(
        profiles,
        args.output,
        reference=args.reference,
        step=args.vertical_step,
        allow_mismatch=args.allow_mismatch,
        plots=not args.no_plots,
    )
    if args.rocket_definition:
        if any(
            v is None
            for v in (args.latitude, args.longitude, args.elevation, args.datetime)
        ):
            parser.error(
                "Rocket comparison requires latitude, longitude, elevation and datetime."
            )
        from flights import run_flights

        run_flights(
            profiles,
            args.output / "flights",
            args.rocket_definition,
            args.latitude,
            args.longitude,
            args.elevation,
            args.datetime,
            plots=not args.no_plots,
        )
    print(args.output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        raise SystemExit(f"Benchmark failed: {exc}")
