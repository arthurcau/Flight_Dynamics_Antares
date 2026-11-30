"""Execute independent methods for the documented Campinas software demonstration."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

METHODS = {
    "isa": "ISA_METHOD",
    "gfs": "GFS_METHOD",
    "gdas": "GDAS_FNL_METHOD",
    "geosfp": "GEOS_FP_METHOD",
    "era5": "ERA5_METHOD",
    "merra2": "MERRA2_METHOD",
    "igra": "OBSERVACOES_IGRA",
}


def main(argv=None):
    """Run explicitly selected projects and record successes and real blockers separately.

    This driver is optional. Methods and the comparison application do not
    import it. An existing output directory is refused to preserve provenance.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--methods", default="isa,gfs,geosfp,igra")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args(argv)
    selected = list(dict.fromkeys(args.methods.split(",")))
    if not selected or any(name not in METHODS for name in selected):
        parser.error("Select methods from: " + ", ".join(METHODS))
    if args.output.exists() and any(args.output.iterdir()):
        parser.error("Use an empty output directory.")
    args.output.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent
    runs = []
    comparable = []
    for name in selected:
        date = "2026-11-10T12:00:00Z" if name == "gdas" else "2026-11-10T15:00:00Z"
        command = [
            sys.executable,
            str(root / METHODS[name] / "main.py"),
            "--latitude",
            "-22.82",
            "--longitude",
            "-47.07",
            "--datetime",
            date,
            "--min-altitude",
            "0" if name in ("isa", "igra") else "1000",
            "--max-altitude",
            "11000",
            "--vertical-step",
            "50",
            "--output",
            str((args.output / name).resolve()),
            "--cache-dir",
            str((args.cache_dir / name).resolve()),
        ]
        if name in ("gfs", "gdas"):
            command += [
                "--forecast-init",
                "2026-11-10T12:00:00Z",
                "--forecast-lead",
                "3" if name == "gfs" else "0",
            ]
        if name == "isa":
            command += ["--zero-wind"]
        if args.offline:
            command += ["--offline"]
        if not args.no_plots:
            command += ["--plots"]
        print("Campinas: " + name + " | " + date, flush=True)
        with (args.output / (name + ".log")).open("w") as log:
            result = subprocess.run(
                command, stdout=log, stderr=subprocess.STDOUT, check=False
            )
        runs.append(
            {
                "method": name,
                "valid_time_requested_utc": date,
                "command": command,
                "exit_code": result.returncode,
                "log": name + ".log",
                "status": "PROCESSED"
                if result.returncode == 0
                else "FAILED_REQUIRES_INSPECTION_NOT_SUBSTITUTED",
            }
        )
        if result.returncode == 0 and name not in ("gdas", "igra"):
            comparable.append(name)
    comparison = None
    if args.compare and len(comparable) >= 2:
        command = [
            sys.executable,
            str(root / "ATMOSPHERE_BENCHMARK/main.py"),
            "--output",
            str((args.output / "comparison").resolve()),
        ]
        for name in comparable:
            command += ["--profile", name + "=" + str((args.output / name).resolve())]
        if args.no_plots:
            command += ["--no-plots"]
        with (args.output / "comparison.log").open("w") as log:
            result = subprocess.run(
                command, stdout=log, stderr=subprocess.STDOUT, check=False
            )
        comparison = {
            "exit_code": result.returncode,
            "command": command,
            "log": "comparison.log",
        }
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "latitude": -22.82,
        "longitude": -47.07,
        "launch_elevation_m": None,
        "requested_weather_time_utc": "2026-11-10T15:00:00Z",
        "runs": runs,
        "comparison": comparison,
        "limitations": [
            "Requested 10000 m AGL coverage from a real launch site has not been demonstrated; site elevation is unknown.",
            "Pressure-level demonstration profiles cover 1000..11000 m geometric MSL and do not complete the local surface layer.",
            "GDAS uses 12 UTC explicitly; IGRA preserves the actual observed time/location.",
            "No real rocket flight result is invented.",
        ],
    }
    (args.output / "experiment.json").write_text(json.dumps(report, indent=2) + "\n")
    print(args.output / "experiment.json")
    return int(
        any(r["exit_code"] for r in runs)
        or bool(comparison and comparison["exit_code"])
    )


if __name__ == "__main__":
    raise SystemExit(main())
