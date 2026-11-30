"""Independent native atmospheric product processing; no cross-model fallback."""

from pathlib import Path
import shutil
import time
import sys

from profile_io import (
    configuration,
    export,
    metadata,
    parser,
    request_from,
    resample,
    sha256,
)
from grids import process
from provider import acquire


METHOD_CONFIGURATION = {
    "method_name": "GEFS",
    "provider": "NOAA / NCEP",
    "source_dataset": "GEFS 0.5 degree member pressure levels",
    "category": "OPERATIONAL_FORECAST_ENSEMBLE",
    "documentation": "https://nomads.ncep.noaa.gov/cgi-bin/filter_gefs_atmos_0p50a.pl",
    "description": "Independent GEFS atmospheric profiles; no cross-model fallback.",
    "height_type": "geopotential",
    "product": "gefs",
    "endpoint": "https://nomads.ncep.noaa.gov/cgi-bin/filter_gefs_atmos_0p50a.pl",
    "grid_degrees": 0.5,
    "ensemble": True,
}


def main(argv=None):
    """Acquire or reprocess one source, validate its identity, and export a profile."""
    started = time.perf_counter()
    config = METHOD_CONFIGURATION.copy()
    arguments = parser(config["description"])
    arguments.add_argument("--forecast-init")
    arguments.add_argument("--forecast-lead", type=int)
    arguments.add_argument("--member", type=int)
    arguments.add_argument(
        "--source-file",
        type=Path,
        help="reprocess an authentic native file; declare its provenance in --configuration",
    )
    args = arguments.parse_args(argv)
    request = request_from(args)
    settings = configuration(args.configuration)
    if args.offline and args.force_download:
        raise ValueError("--offline and --force-download are mutually exclusive.")
    method_config = {
        **config,
        "variables": settings.get("variables", config.get("variables", {})),
    }
    if args.member is not None and not config.get("ensemble"):
        raise ValueError(
            "--member applies only to an ensemble method; a deterministic model is not relabeled as an ensemble."
        )
    if not isinstance(method_config["variables"], dict):
        raise ValueError(
            "configuration.variables must map physical fields to native variable names."
        )
    if config["category"] == "HISTORICAL_REANALYSIS" and (
        args.forecast_init is not None or args.forecast_lead is not None
    ):
        raise ValueError("Reanalysis has no forecast initialization or lead time.")
    flags = []
    if args.source_file:
        if settings.get("source_dataset") != config["source_dataset"]:
            raise ValueError(
                "Native-file reprocessing requires configuration.source_dataset matching this method."
            )
        args.cache_dir.mkdir(parents=True, exist_ok=True)
        digest = sha256(args.source_file)
        source_file = args.cache_dir / (digest + args.source_file.suffix)
        if (
            source_file.resolve() != args.source_file.resolve()
            and not source_file.exists()
        ):
            shutil.copy2(args.source_file, source_file)
        provenance = {
            "source_url": settings.get("source_url"),
            "retrieval_timestamp_utc": settings.get("retrieval_timestamp_utc"),
            "source_file": source_file.name,
            "sha256": digest,
            "dataset_version": settings.get("dataset_version"),
            "forecast_initialization_utc": settings.get("forecast_initialization_utc"),
            "forecast_lead_hours": settings.get("forecast_lead_hours"),
        }
        flags.append("SOURCE_IDENTITY_USER_DECLARED_REPROCESSING")
    else:
        source_file, provenance = acquire(request, args, method_config)
    fields, processing = process(
        source_file, request, method_config, member=args.member
    )
    fields, coverage = resample(fields, request, allow_partial=args.allow_partial)
    flags += coverage + processing.pop("quality_flags", [])
    info = metadata(
        request,
        config["method_name"],
        config["provider"],
        config["source_dataset"],
        config["documentation"],
        method_category=config["category"],
        **processing,
    )
    info.update(provenance)
    if info.get("forecast_initialization_utc") is None:
        info["forecast_initialization_utc"] = processing.get(
            "source_forecast_initialization_utc"
        )
        info["forecast_lead_hours"] = processing.get("source_forecast_lead_hours")
    info["quality_flags"] = flags
    if config["category"] in {"HISTORICAL_REANALYSIS", "OPERATIONAL_ANALYSIS"}:
        info["forecast_initialization_utc"], info["forecast_lead_hours"] = None, None
    info["actual_valid_datetime_utc"] = request.datetime.isoformat()
    if config.get("ensemble"):
        if args.member is None:
            raise ValueError("An individual ensemble --member must be supplied.")
        info["member"] = args.member
        info["uncertainty_notes"] += [
            "Members are correlated and are not independent forecasting centers."
        ]
    info["raw_file"] = {
        "path": str(source_file.resolve()),
        "sha256": sha256(source_file),
    }
    info["processing_elapsed_seconds"] = time.perf_counter() - started
    info["processing_mode"] = (
        "offline_cache"
        if args.offline
        else "user_native_file"
        if args.source_file
        else "provider_or_cache"
    )
    result = export(
        fields, info, args.output, output_format=args.output_format, plots=args.plots
    )
    print(result)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        if "--verbose" in sys.argv:
            raise
        raise SystemExit(f"Atmospheric method failed: {exc}")
