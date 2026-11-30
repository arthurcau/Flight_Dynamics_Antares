"""NASA NCCS GEOS-FP analysis acquisition via documented OPeNDAP service."""

from datetime import datetime, timezone
import hashlib
import json
import numpy as np
from profile_io import sha256

URL = "https://opendap.nccs.nasa.gov/dods/GEOS-5/fp/0.25_deg/assim/inst3_3d_asm_Np"
UNITS = {
    "t": "K",
    "u": "m/s",
    "v": "m/s",
    "h": "m",
    "qv": "kg/kg",
    "omega": "Pa/s",
    "ps": "Pa",
    "phis": "m2 s-2",
}
SPECIFICATION = "https://gmao.gsfc.nasa.gov/media/publications/zbly36ziNFDQeVqPhUoFbmYmvh/GEOS_5_FP_File_Specification_ON4v2_0_fqkxorzhgte_FgpliLt.pdf"
GLOSSARY = "https://gmao.gsfc.nasa.gov/media/gmao_products/IqPeIBhIWLGrweILfVPj9Vmdoc/GEOS-5_Filespec_Glossary.pdf"


def acquire(request, args, config):
    """Load only adjacent native coordinates and times, preserving a lossless subset.

    The GrADS DAP gateway omits variable units in its DAS. Restored units follow
    the official GEOS-FP file specification and remain explicitly documented.
    No forecast is substituted for an unavailable analysis time.
    """
    identity = {
        "url": URL,
        "datetime": request.datetime.isoformat(),
        "latitude": request.latitude,
        "longitude": request.longitude,
        "units_specification": "GEOS-FP Office Note 4 v2.0",
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    target, manifest = (
        args.cache_dir / (digest + ".nc"),
        args.cache_dir / (digest + ".json"),
    )
    if target.exists() and manifest.exists() and not args.force_download:
        info = json.loads(manifest.read_text())
        if sha256(target) != info["sha256"]:
            raise ValueError("GEOS-FP cached subset checksum mismatch.")
        return target, info
    if args.offline:
        raise FileNotFoundError("GEOS-FP matching native subset absent from cache.")
    import xarray as xr
    from grids import _bracket

    print("NASA GEOS-FP: bounded native OPeNDAP subset", flush=True)
    with xr.open_dataset(URL, engine="netcdf4") as source:
        available = [name for name in UNITS if name in source]
        if any(name not in available for name in ("t", "u", "v", "h", "ps")):
            raise ValueError("GEOS-FP service lacks required native fields.")
        numeric = np.array([np.datetime64(str(t), "ns") for t in source.time.values])
        target_time = np.datetime64(request.datetime.replace(tzinfo=None), "ns")
        indices = _bracket(
            numeric.astype(np.int64).astype(float), float(target_time.astype(np.int64))
        )
        lat, lon = source.lat.values, source.lon.values
        subset = (
            source[available]
            .isel(
                time=indices,
                lat=_bracket(lat, request.latitude),
                lon=_bracket(lon, request.longitude),
            )
            .load()
        )
        subset = subset.assign_coords(time=numeric[indices])
    restored = {}
    for name in available:
        if not subset[name].attrs.get("units"):
            subset[name].attrs["units"] = UNITS[name]
            restored[name] = UNITS[name]
    # PS is the model terrain mask; PHIS supplies a separate model-terrain height.
    if "phis" in subset:
        subset["orog"] = subset.phis / 9.80665
        subset["orog"].attrs["units"] = "gpm"
    subset.to_netcdf(target)
    info = {
        "source_url": URL,
        "retrieval_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "sha256": sha256(target),
        "source_request": identity,
        "dataset_version": None,
        "forecast_initialization_utc": None,
        "forecast_lead_hours": None,
        "cache_representation": "Lossless native spatial/time subset obtained via OPeNDAP; source URL and coordinate metadata retained.",
        "units_restored_from_official_product_specification": restored,
        "units_reference": SPECIFICATION,
        "height_interpretation": "H is geopotential height as defined by the GEOS variable glossary; spherical geometric conversion is applied.",
        "height_definition_reference": GLOSSARY,
    }
    manifest.write_text(json.dumps(info, indent=2) + "\n")
    return target, info
