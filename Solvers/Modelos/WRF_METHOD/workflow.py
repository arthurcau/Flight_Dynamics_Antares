"""Execute genuine external solver binaries in an isolated working directory."""

from datetime import datetime, timezone
from fnmatch import fnmatch
import json
import os
from pathlib import Path
import shutil
import subprocess
from profile_io import sha256


def _stage_runtime(wrf, tables, work, output_pattern):
    """Copy flat WRF runtime resources and active WPS tables into the work area.

    Never link installation directories, old outputs or logs: solver writes must
    affect local copies only. Resolve table symlinks while copying so the active
    ARW/NMM table is preserved without linking back to its external installation.
    """
    generated = (
        "namelist.*", "rsl.*", "wrfout*", "wrfinput*", "wrfbdy*", "wrfrst*",
        "wrfdiag*", "auxhist*", "auxinput*", "geo_em*", "met_em*", "GRIBFILE.*",
        "FILE:*", "PFILE:*", "*.log", "*.log.*", "*.exe", "Vtable", "execution.json",
        output_pattern,
    )
    for item in wrf.iterdir():
        if item.is_file() and not any(fnmatch(item.name, pattern) for pattern in generated):
            shutil.copy2(item, work / item.name)
    for relative, source in tables.items():
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def run(config, cache, workers):
    """Stage WPS/WRF resources, run preprocessing/initialization/integration and preserve logs.

    Required configuration identifies existing WRF/WPS installations, reviewed
    namelists, a Vtable, and real GRIB initial/boundary files. External source
    trees are never edited. Missing executables or inputs fail before execution.
    """
    if not 1 <= workers <= int(config.get("maximum_workers", 6)):
        raise ValueError("Invalid worker count for this configuration.")
    required = (
        "wps_directory",
        "wrf_run_directory",
        "namelist_wps",
        "namelist_input",
        "vtable",
        "initial_boundary_files",
    )
    if any(not config.get(k) for k in required):
        raise ValueError("WRF configuration requires: " + ", ".join(required))
    wps, wrf = (
        Path(config["wps_directory"]).resolve(),
        Path(config["wrf_run_directory"]).resolve(),
    )
    sources = {
        key: Path(config[key]).resolve()
        for key in ("namelist_wps", "namelist_input", "vtable")
    }
    gribs = [Path(p).resolve() for p in config["initial_boundary_files"]]
    binaries = {
        name: (wps if name in ("geogrid", "ungrib", "metgrid") else wrf)
        / (name + ".exe")
        for name in ("geogrid", "ungrib", "metgrid", "real", "wrf")
    }
    tables = {
        relative: wps / relative
        for relative in ("geogrid/GEOGRID.TBL", "metgrid/METGRID.TBL")
    }
    for path in [*sources.values(), *gribs, *binaries.values(), *tables.values()]:
        if not path.is_file():
            raise FileNotFoundError("WRF prerequisite missing: " + str(path))
    if workers > 1 and shutil.which("mpirun") is None:
        raise FileNotFoundError("MPI execution requires mpirun.")
    identifier = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cache = Path(cache).resolve()
    if any(cache.is_relative_to(installation) for installation in (wps, wrf)):
        raise ValueError("WRF cache must be outside the external WPS/WRF installations.")
    work = cache / ("wrf_" + identifier)
    work.mkdir(parents=True, exist_ok=False)
    _stage_runtime(wrf, tables, work, config.get("output_pattern", "wrfout_d01_*"))
    shutil.copy2(sources["namelist_wps"], work / "namelist.wps")
    shutil.copy2(sources["namelist_input"], work / "namelist.input")
    shutil.copy2(sources["vtable"], work / "Vtable")
    if len(gribs) > 26**3:
        raise ValueError("Too many WPS GRIB links.")
    for index, path in enumerate(gribs):
        suffix = "".join(chr(65 + (index // (26**power)) % 26) for power in (2, 1, 0))
        (work / ("GRIBFILE." + suffix)).symlink_to(path)
    record = {
        "status": "RUNNING",
        "configuration": config,
        "workers": workers,
        "binary_hashes": {n: sha256(p) for n, p in binaries.items()},
        "input_hashes": {str(p): sha256(p) for p in [*gribs, *sources.values(), *tables.values()]},
        "stages": [],
        "started_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest = work / "execution.json"
    manifest.write_text(json.dumps(record, indent=2) + "\n")
    try:
        for name, binary in binaries.items():
            command = [str(binary)]
            if name in ("real", "wrf") and workers > 1:
                command = ["mpirun", "-np", str(workers), str(binary)]
            print(f"WRF stage {name}; logs: {work}", flush=True)
            with (work / (name + ".stdout.log")).open("wb") as log:
                subprocess.run(
                    command,
                    cwd=work,
                    env={**os.environ, "OMP_NUM_THREADS": "1"},
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=int(config.get("stage_timeout_seconds", 7200)),
                )
            record["stages"].append(
                {"name": name, "completed_utc": datetime.now(timezone.utc).isoformat()}
            )
            manifest.write_text(json.dumps(record, indent=2) + "\n")
        results = sorted(work.glob(config.get("output_pattern", "wrfout_d01_*")))
        if not results:
            raise FileNotFoundError("WRF completed without a native output file.")
        record["status"] = "COMPLETED"
        return results[-1], record
    except (OSError, subprocess.SubprocessError) as exc:
        record.update(status="FAILED", error=str(exc))
        raise RuntimeError(
            f"External WRF execution failed; inspect {manifest}: {exc}"
        ) from exc
    finally:
        manifest.write_text(json.dumps(record, indent=2) + "\n")
