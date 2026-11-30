"""NOAA NOMADS geographic GRIB subsetting; no other model is substituted."""

from datetime import datetime, timezone
import hashlib
import json
import math

from profile_io import sha256, utc


def acquire(request, args, config):
    """Retrieve only a small launch-site box for one declared run and lead time."""
    import requests

    if not args.forecast_init:
        raise ValueError(
            "--forecast-init is required; current forecasts never replace a historical request."
        )
    initialization = utc(args.forecast_init)
    hours = (request.datetime - initialization).total_seconds() / 3600
    if hours < 0 or hours != int(hours):
        raise ValueError(
            "Requested valid time must be a nonnegative whole-hour lead from forecast initialization."
        )
    lead = int(hours)
    if args.forecast_lead is not None and args.forecast_lead != lead:
        raise ValueError(
            "--forecast-lead does not agree with initialization and valid time."
        )
    if (
        initialization.hour not in (0, 6, 12, 18)
        or initialization.minute
        or initialization.second
    ):
        raise ValueError("NOAA initialization must be 00/06/12/18 UTC.")
    member = args.member
    if config.get("ensemble") and (member is None or not 0 <= member <= 30):
        raise ValueError(
            "Select one GEFS --member between 0 and 30; averaging is never automatic."
        )
    date, cycle = initialization.strftime("%Y%m%d"), initialization.strftime("%H")
    product = config.get("product", "gfs")
    if product == "gfs":
        filename, directory = (
            f"gfs.t{cycle}z.pgrb2.0p25.f{lead:03d}",
            f"/gfs.{date}/{cycle}/atmos",
        )
    elif product == "gdas":
        if lead != 0:
            raise ValueError(
                "This GDAS analysis workflow requires lead zero at the analysis time."
            )
        filename, directory = (
            f"gdas.t{cycle}z.pgrb2.0p25.f000",
            f"/gdas.{date}/{cycle}/atmos",
        )
    else:
        kind = "gec00" if member == 0 else f"gep{member:02d}"
        filename, directory = (
            f"{kind}.t{cycle}z.pgrb2a.0p50.f{lead:03d}",
            f"/gefs.{date}/{cycle}/atmos/pgrb2ap5",
        )
    spacing = config.get("grid_degrees", 0.25)
    longitude = request.longitude % 360
    west = math.floor(longitude / spacing) * spacing - spacing
    east = math.ceil(longitude / spacing) * spacing + spacing
    if west < 0 or east > 360:
        raise ValueError(
            "NOMADS requests crossing the longitude seam require explicit separate subsets."
        )
    params = {
        "file": filename,
        "dir": directory,
        "all_lev": "on",
        "subregion": "",
        "leftlon": west,
        "rightlon": east,
        "bottomlat": max(
            -90, math.floor(request.latitude / spacing) * spacing - spacing
        ),
        "toplat": min(90, math.ceil(request.latitude / spacing) * spacing + spacing),
    }
    for variable in ("HGT", "TMP", "UGRD", "VGRD", "SPFH", "RH", "VVEL", "PRES"):
        params["var_" + variable] = "on"
    endpoint = config["endpoint"]
    identity = hashlib.sha256(
        json.dumps([endpoint, params], sort_keys=True).encode()
    ).hexdigest()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    target = args.cache_dir / (identity + ".grib2")
    manifest = args.cache_dir / (identity + ".json")
    if target.exists() and manifest.exists() and not args.force_download:
        source = json.loads(manifest.read_text())
        if source["sha256"] != sha256(target):
            raise ValueError("Cached NOAA source failed its checksum.")
        return target, source
    if args.offline:
        raise FileNotFoundError(
            "No matching cached NOAA request. Offline mode cannot acquire data."
        )
    if args.force_download and args.offline:
        raise ValueError("--offline and --force-download are mutually exclusive.")
    budget = int(config.get("maximum_download_bytes", 64 * 1024 * 1024))
    temporary = target.with_suffix(".download")
    print(
        f"NOAA {product}: {filename}; geographic subset {params['bottomlat']}..{params['toplat']} lat, {west}..{east} lon",
        flush=True,
    )
    try:
        with requests.get(
            endpoint, params=params, stream=True, timeout=(30, 240)
        ) as response:
            response.raise_for_status()
            if int(response.headers.get("Content-Length", 0)) > budget:
                raise ValueError(
                    "NOAA response exceeds the configured download budget."
                )
            count = 0
            with temporary.open("wb") as stream:
                for chunk in response.iter_content(65536):
                    count += len(chunk)
                    if count > budget:
                        raise ValueError(
                            "NOAA response exceeds the configured download budget."
                        )
                    stream.write(chunk)
            with temporary.open("rb") as stream:
                if stream.read(4) != b"GRIB":
                    raise ValueError(
                        "NOAA did not return GRIB data; the product/date may be unavailable."
                    )
            source = {
                "source_url": response.url,
                "retrieval_timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "forecast_initialization_utc": initialization.isoformat(),
                "forecast_lead_hours": lead,
                "actual_valid_datetime_utc": request.datetime.isoformat(),
                "member": member,
                "source_request": params,
                "http_last_modified": response.headers.get("Last-Modified"),
                "etag": response.headers.get("ETag"),
                "source_file": target.name,
                "bytes": count,
                "sha256": sha256(temporary),
                "dataset_version": None,
                "availability_before_launch": "NOT_ESTABLISHED_FROM_INITIALIZATION_ALONE",
            }
        temporary.replace(target)
        manifest.write_text(json.dumps(source, indent=2) + "\n")
        print(f"Downloaded {count} bytes; source retained in {target}", flush=True)
    finally:
        temporary.unlink(missing_ok=True)
    return target, source
