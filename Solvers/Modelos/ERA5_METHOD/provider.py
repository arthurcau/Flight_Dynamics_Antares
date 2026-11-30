"""Official CDS acquisition for an independent ERA5 pressure-level method."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import zipfile

from profile_io import sha256


def acquire(request, args, config):
    """Request small hourly GRIB boxes; retain pressure and surface source bytes."""
    identity = {
        "latitude": request.latitude,
        "longitude": request.longitude,
        "datetime": request.datetime.isoformat(),
        "dataset": config["source_dataset"],
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    cache = args.cache_dir / digest
    manifest = cache / "source.json"
    target = cache / "native.grib2"
    if manifest.exists() and target.exists() and not args.force_download:
        info = json.loads(manifest.read_text())
        if sha256(target) != info["sha256"]:
            raise ValueError("ERA5 cache checksum mismatch.")
        return target, info
    if args.offline:
        raise FileNotFoundError(
            "ERA5 request absent from cache; offline acquisition is disabled."
        )
    if not (
        os.environ.get("CDSAPI_KEY")
        or Path(os.environ.get("CDSAPI_RC", str(Path.home() / ".cdsapirc"))).exists()
    ):
        raise RuntimeError(
            "REQUIRES_CREDENTIALS: configure CDS as documented at https://cds.climate.copernicus.eu/how-to-api and accept both ERA5 licences."
        )
    import cdsapi

    client = cdsapi.Client(timeout=120, retry_max=2)
    cache.mkdir(parents=True, exist_ok=True)
    start = request.datetime.replace(minute=0, second=0, microsecond=0)
    times = (
        [start] if start == request.datetime else [start, start + timedelta(hours=1)]
    )
    parts, requests = [], []
    for time in times:
        common = {
            "product_type": ["reanalysis"],
            "year": [time.strftime("%Y")],
            "month": [time.strftime("%m")],
            "day": [time.strftime("%d")],
            "time": [time.strftime("%H:00")],
            "area": [
                min(90, request.latitude + 0.5),
                max(-180, request.longitude - 0.5),
                max(-90, request.latitude - 0.5),
                min(180, request.longitude + 0.5),
            ],
            "data_format": "grib",
            "download_format": "unarchived",
        }
        for product, variables in (
            (
                "pressure-levels",
                [
                    "temperature",
                    "u_component_of_wind",
                    "v_component_of_wind",
                    "geopotential",
                    "specific_humidity",
                    "vertical_velocity",
                ],
            ),
            ("single-levels", ["surface_pressure", "geopotential"]),
        ):
            query = {**common, "variable": variables}
            if product == "pressure-levels":
                query["pressure_level"] = [
                    str(p)
                    for p in (
                        1000,
                        975,
                        950,
                        925,
                        900,
                        875,
                        850,
                        825,
                        800,
                        775,
                        750,
                        700,
                        650,
                        600,
                        550,
                        500,
                        450,
                        400,
                        350,
                        300,
                        250,
                        225,
                        200,
                        175,
                        150,
                        125,
                        100,
                        70,
                        50,
                        30,
                        20,
                        10,
                        7,
                        5,
                        3,
                        2,
                        1,
                    )
                ]
            dataset = "reanalysis-era5-" + product
            raw = cache / (time.strftime("%Y%m%dT%H") + "-" + product + ".grib2")
            print(
                f"CDS request {dataset} {time.isoformat()} (small launch-site box)",
                flush=True,
            )
            client.retrieve(dataset, query, str(raw))
            if zipfile.is_zipfile(raw):
                raise ValueError(
                    "CDS returned an archive instead of requested unarchived GRIB; source retained. Check current CDS format documentation."
                )
            if raw.read_bytes()[:4] != b"GRIB":
                raise ValueError(
                    "CDS response is not GRIB; source retained for inspection."
                )
            parts.append(raw)
            requests.append(
                {
                    "dataset": dataset,
                    "query": query,
                    "file": raw.name,
                    "sha256": sha256(raw),
                }
            )
    with target.open("wb") as output:
        for part in parts:
            with part.open("rb") as source:
                while block := source.read(1048576):
                    output.write(block)
    info = {
        "source_url": "https://cds.climate.copernicus.eu/",
        "retrieval_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "sha256": sha256(target),
        "source_requests": requests,
        "dataset_version": None,
        "forecast_initialization_utc": None,
        "forecast_lead_hours": None,
    }
    manifest.write_text(json.dumps(info, indent=2) + "\n")
    return target, info
