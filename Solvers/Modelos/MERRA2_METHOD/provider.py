"""Earthdata-authenticated lazy acquisition of a small MERRA-2 native subset."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path

from profile_io import sha256


def acquire(request, args, config):
    """Find official M2I3NPASM granules and fetch neighboring cells via range I/O."""
    identity = {
        "dataset": "M2I3NPASM",
        "version": "5.12.4",
        "latitude": request.latitude,
        "longitude": request.longitude,
        "datetime": request.datetime.isoformat(),
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    target, manifest = (
        args.cache_dir / (digest + ".nc"),
        args.cache_dir / (digest + ".json"),
    )
    if target.exists() and manifest.exists() and not args.force_download:
        info = json.loads(manifest.read_text())
        if info["sha256"] != sha256(target):
            raise ValueError("MERRA-2 cached subset checksum mismatch.")
        return target, info
    if args.offline:
        raise FileNotFoundError(
            "No matching cached MERRA-2 subset; offline mode cannot contact Earthdata."
        )
    strategy = (
        "environment"
        if os.environ.get("EARTHDATA_USERNAME") and os.environ.get("EARTHDATA_PASSWORD")
        else "netrc"
    )
    if (
        strategy == "netrc"
        and not Path(os.environ.get("NETRC", str(Path.home() / ".netrc"))).exists()
    ):
        raise RuntimeError(
            "REQUIRES_CREDENTIALS: configure NASA Earthdata environment variables or .netrc; see https://earthaccess.readthedocs.io/en/stable/user/explanation/access/ . No interactive password prompt is opened."
        )
    import earthaccess
    import xarray as xr
    import numpy as np

    auth = earthaccess.login(strategy=strategy, persist=False)
    if not auth.authenticated:
        raise RuntimeError(
            "NASA Earthdata authentication failed. Accept GES DISC access terms in your account."
        )
    start = request.datetime.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    granules = earthaccess.search_data(
        short_name="M2I3NPASM",
        version="5.12.4",
        temporal=(start.isoformat(), end.isoformat()),
    )
    if not granules:
        raise FileNotFoundError(
            "No authentic M2I3NPASM granules for the requested date; no replacement dataset is used."
        )
    handles = earthaccess.open(
        granules,
        show_progress=True,
        open_kwargs={"cache_type": "blockcache", "block_size": 1048576},
    )
    subsets, urls = [], []
    try:
        for granule, handle in zip(granules, handles):
            with xr.open_dataset(handle, engine="h5netcdf") as dataset:
                # Keep native grid/time for the separate, documented interpolation stage.
                lat = np.asarray(dataset.lat)
                lon = np.asarray(dataset.lon)
                ilat = np.argsort(np.abs(lat - request.latitude))[:2]
                ilon = np.argsort(np.abs((lon - request.longitude + 180) % 360 - 180))[
                    :2
                ]
                variables = [
                    name
                    for name in ("T", "U", "V", "H", "QV", "OMEGA")
                    if name in dataset
                ]
                if not all(name in variables for name in ("T", "U", "V", "H")):
                    raise ValueError(
                        "M2I3NPASM does not expose the required native fields."
                    )
                subset = dataset[variables].isel(lat=sorted(ilat), lon=sorted(ilon))
                times = np.asarray(subset.time).astype("datetime64[ns]")
                wanted = np.datetime64(request.datetime.replace(tzinfo=None), "ns")
                near = np.argsort(np.abs(times - wanted))[:2]
                subsets.append(subset.isel(time=sorted(near)).load())
                urls += granule.data_links()
        merged = xr.concat(subsets, dim="time").sortby("time")
        _, unique = np.unique(merged.time.values, return_index=True)
        merged = merged.isel(time=sorted(unique))
        merged.to_netcdf(target)
    finally:
        for handle in handles:
            handle.close()
    info = {
        "source_url": sorted(set(urls)),
        "retrieval_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": "5.12.4",
        "source_request": identity,
        "sha256": sha256(target),
        "forecast_initialization_utc": None,
        "forecast_lead_hours": None,
        "cache_representation": "Lossless decoded native-variable spatial/time subset; original global files are not downloaded. Native coordinates and original source URLs are retained.",
        "surface_limitation": "M2I3NPASM pressure levels require explicit launch elevation for below-ground masking; no local near-surface weather is inferred.",
    }
    manifest.write_text(json.dumps(info, indent=2) + "\n")
    return target, info
