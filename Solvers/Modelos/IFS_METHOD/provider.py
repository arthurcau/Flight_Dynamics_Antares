"""Official ECMWF Open Data client, with explicit model/run/member identity."""

from datetime import datetime, timezone
import hashlib
import json

from profile_io import sha256, utc


def acquire(request, args, config):
    """Retrieve selected pressure fields from one run; never search for another date."""
    if not args.forecast_init:
        raise ValueError(
            "--forecast-init is mandatory; no implicit latest-run substitution."
        )
    initialization = utc(args.forecast_init)
    lead = (request.datetime - initialization).total_seconds() / 3600
    if (
        lead < 0
        or lead != int(lead)
        or initialization.hour not in (0, 6, 12, 18)
        or initialization.minute
        or initialization.second
    ):
        raise ValueError(
            "ECMWF requires a declared synoptic run and a nonnegative whole-hour lead."
        )
    if args.forecast_lead is not None and args.forecast_lead != lead:
        raise ValueError("Forecast lead disagrees with the requested valid time.")
    if config.get("ensemble") and args.member is None:
        raise ValueError("--member is required; no ensemble mean is produced.")
    settings = json.loads(args.configuration.read_text()) if args.configuration else {}
    query = {
        "date": initialization.strftime("%Y%m%d"),
        "time": initialization.hour,
        "step": int(lead),
        "type": "pf"
        if config.get("ensemble") and args.member != 0
        else "cf"
        if config.get("ensemble")
        else "fc",
        "stream": "enfo" if config.get("ensemble") else "oper",
        "levtype": "pl",
        "levelist": [
            1000,
            925,
            850,
            700,
            600,
            500,
            400,
            300,
            250,
            200,
            150,
            100,
            50,
            10,
        ],
        "param": ["z", "t", "u", "v", "q", "w"]
        if config["model"] == "ifs"
        else ["z", "t", "u", "v", "q"],
    }
    if config.get("ensemble") and args.member != 0:
        query["number"] = args.member
    parameters = settings.get("native_parameters", query["param"])
    levels = settings.get("pressure_levels", query["levelist"])
    if not isinstance(parameters, list) or not set(("z", "t", "u", "v")).issubset(
        parameters
    ):
        raise ValueError(
            "ECMWF parameter selection must include z/t/u/v; optional fields stay absent."
        )
    if (
        not isinstance(levels, list)
        or not levels
        or len(levels) > 50
        or any(not isinstance(p, int) or not 1 <= p <= 1100 for p in levels)
    ):
        raise ValueError("Pressure levels must be documented hPa integers.")
    query.update(param=parameters, levelist=levels)
    identity = {"model": config["model"], "resolution": "0p25", "query": query}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    target, manifest = (
        args.cache_dir / (digest + ".grib2"),
        args.cache_dir / (digest + ".json"),
    )
    if target.exists() and manifest.exists() and not args.force_download:
        info = json.loads(manifest.read_text())
        if info["sha256"] != sha256(target):
            raise ValueError("ECMWF cache checksum mismatch.")
        return target, info
    if args.offline:
        raise FileNotFoundError("No matching cached ECMWF run/member.")
    if request.surface is None:
        raise ValueError(
            "--surface-elevation is required to mask below-ground pressure levels; no surface height is invented."
        )
    if not settings.get("allow_selected_global_fields", False):
        raise ValueError(
            "ECMWF Open Data offers field/level ranges rather than geographic subsetting through this client. Explicitly set configuration.allow_selected_global_fields=true, or reprocess your own geographic subset with --source-file. No full weather dataset is requested."
        )
    from ecmwf.opendata import Client

    client = Client(
        source="ecmwf",
        model=config["model"],
        resol="0p25",
        maximum_retries=2,
        retry_after=5,
    )
    temporary = target.with_suffix(".download")
    print(
        f"ECMWF {config['model']} {query['date']} {query['time']:02}Z lead {lead:g}, selected fields/levels; global horizontal extent",
        flush=True,
    )
    try:
        result = client.retrieve(target=str(temporary), **query)
        budget = int(settings.get("maximum_download_bytes", 192 * 1024 * 1024))
        if temporary.stat().st_size > budget:
            raise ValueError(
                "Selected ECMWF fields exceed the configured budget. Narrow fields/levels or supply a local geographic subset."
            )
        info = {
            "source_url": str(
                getattr(result, "urls", None) or "https://data.ecmwf.int/forecasts/"
            ),
            "retrieval_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "dataset_version": None,
            "source_request": identity,
            "forecast_initialization_utc": initialization.isoformat(),
            "forecast_lead_hours": int(lead),
            "member": args.member,
            "download_limitation": "Official client downloads selected global GRIB fields; local point extraction loads only neighboring cells.",
            "availability_before_launch": "NOT_ESTABLISHED_FROM_INITIALIZATION_ALONE",
            "sha256": sha256(temporary),
        }
        temporary.replace(target)
        manifest.write_text(json.dumps(info, indent=2) + "\n")
    finally:
        temporary.unlink(missing_ok=True)
    return target, info
