"""Independent NOAA IGRA observation acquisition and quality-controlled decoding."""

from datetime import datetime, timezone
import json
import re
import zipfile
import numpy as np
from profile_io import parser, request_from, metadata, export, geometric_height, sha256

BASE = "https://www.ncei.noaa.gov/pub/data/igra/"


def cached(url, path, *, offline=False, force=False):
    """Download a bounded public source atomically and preserve its retrieval record."""
    record = path.with_suffix(path.suffix + ".json")
    if path.exists() and record.exists() and not force:
        info = json.loads(record.read_text())
        if info["sha256"] != sha256(path):
            raise ValueError("IGRA cache checksum mismatch.")
        return info
    if offline:
        raise FileNotFoundError("IGRA source is not cached: " + url)
    import urllib.request

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".download")
    print("NOAA IGRA: " + url, flush=True)
    try:
        with (
            urllib.request.urlopen(url, timeout=120) as response,
            temporary.open("wb") as stream,
        ):
            count = 0
            while block := response.read(1048576):
                count += len(block)
                if count > 64 * 1024 * 1024:
                    raise ValueError(
                        "IGRA source exceeds 64 MiB; supply a smaller documented archive."
                    )
                stream.write(block)
        info = {
            "source_url": url,
            "retrieval_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": sha256(temporary),
        }
        temporary.replace(path)
        record.write_text(json.dumps(info, indent=2) + "\n")
    finally:
        temporary.unlink(missing_ok=True)
    return info


def stations(path, latitude, longitude, year):
    """Rank stations with year coverage by great-circle launch-site separation."""
    result = []
    for line in path.read_text().splitlines():
        if not line[12:20].strip() or not line[21:30].strip():
            continue
        lat, lon = float(line[12:20]), float(line[21:30])
        first, last = int(line[72:76]), int(line[77:81])
        if abs(lat) > 90 or abs(lon) > 180 or not first <= year <= last:
            continue
        a, b = np.radians([lat, latitude])
        delta = np.radians(lon - longitude)
        distance = (
            6371
            * 2
            * np.arcsin(
                np.sqrt(
                    np.sin((a - b) / 2) ** 2
                    + np.cos(a) * np.cos(b) * np.sin(delta / 2) ** 2
                )
            )
        )
        result.append(
            {
                "id": line[:11],
                "latitude": lat,
                "longitude": lon,
                "elevation_m": float(line[31:37]),
                "name": line[41:71].strip(),
                "distance_km": float(distance),
            }
        )
    return sorted(result, key=lambda item: item["distance_km"])


def soundings(lines):
    """Decode fixed-width IGRA 2.2 records using the official NOAA field layout."""
    iterator = iter(lines)
    for header in iterator:
        if not header.startswith("#"):
            continue
        count = int(header[32:36])
        records = [next(iterator) for _ in range(count)]
        year, month, day, hour = (
            int(header[13:17]),
            int(header[18:20]),
            int(header[21:23]),
            int(header[24:26]),
        )
        if hour == 99:
            continue
        date = datetime(year, month, day, hour, tzinfo=timezone.utc)
        rows = []
        for line in records:

            def value(start, end, scale=1, offset=0):
                number = int(line[start:end])
                return np.nan if number in (-9999, -8888) else number * scale + offset

            height = value(16, 21)
            if not np.isfinite(height):
                continue
            pressure = value(9, 15)
            temp = value(22, 27, 0.1, 273.15)
            direction = value(40, 45)
            speed = value(46, 51, 0.1)
            if any(line[index] not in (" ", "A", "B") for index in (15, 21, 27)):
                continue
            if (
                pressure <= 0
                or temp <= 0
                or speed < 0
                or not (np.isnan(direction) or 0 <= direction <= 360)
            ):
                continue
            rows.append(
                [
                    float(geometric_height(height)),
                    pressure,
                    temp,
                    -speed * np.sin(np.radians(direction)),
                    -speed * np.cos(np.radians(direction)),
                    value(28, 33, 0.1),
                ]
            )
        if len(rows) < 2:
            continue
        rows = np.asarray(sorted(rows, key=lambda r: r[0]))
        _, indices = np.unique(rows[:, 0], return_index=True)
        rows = rows[sorted(indices)]
        fields = {
            name: rows[:, i]
            for i, name in enumerate(
                (
                    "altitude_m",
                    "pressure_pa",
                    "temperature_k",
                    "wind_u_ms",
                    "wind_v_ms",
                    "relative_humidity_pct",
                )
            )
        }
        yield (
            date,
            fields,
            {
                "station_id": header[1:12],
                "nominal_datetime_utc": date.isoformat(),
                "release_time_hhmm": header[27:31],
                "latitude": int(header[55:62]) / 10000,
                "longitude": int(header[63:71]) / 10000,
                "native_rows": count,
                "usable_geopotential_height_rows": len(rows),
            },
        )


def main(argv=None):
    """Select one nearby sounding; preserve actual time/location and representativeness limits."""
    arguments = parser(__doc__)
    arguments.add_argument("--station")
    arguments.add_argument("--max-distance-km", type=float, default=150)
    arguments.add_argument("--max-time-hours", type=float, default=6)
    args = arguments.parse_args(argv)
    request = request_from(args)
    if args.offline and args.force_download:
        raise ValueError("Offline cannot force downloads.")
    listing = args.cache_dir / "igra2-station-list.txt"
    catalog_info = cached(
        BASE + "igra2-station-list.txt",
        listing,
        offline=args.offline,
        force=args.force_download,
    )
    candidates = stations(
        listing, request.latitude, request.longitude, request.datetime.year
    )
    if args.station:
        if not re.fullmatch(r"[A-Z0-9]{11}", args.station):
            raise ValueError("Invalid IGRA station identifier.")
        candidates = [s for s in candidates if s["id"] == args.station]
    if not candidates:
        raise FileNotFoundError(
            "No IGRA station with documented requested-year coverage."
        )
    station = candidates[0]
    if station["distance_km"] > args.max_distance_km:
        raise ValueError(
            f"Nearest requested station is {station['distance_km']:.1f} km away, outside the explicit separation limit."
        )
    # Current-year archive is much smaller; historical files use the documented period-of-record product.
    filename = station["id"] + (
        "-data-beg" + str(request.datetime.year) + ".txt.zip"
        if request.datetime.year == datetime.now(timezone.utc).year
        else "-data.txt.zip"
    )
    url = (
        BASE + "data/" + ("data-y2d/" if "beg" in filename else "data-por/") + filename
    )
    raw = args.cache_dir / filename
    provenance = cached(url, raw, offline=args.offline, force=args.force_download)
    with zipfile.ZipFile(raw) as archive:
        names = [n for n in archive.namelist() if n.endswith(".txt")]
        if len(names) != 1 or archive.getinfo(names[0]).file_size > 256 * 1024 * 1024:
            raise ValueError("Unexpected or excessive IGRA archive contents.")
        with archive.open(names[0]) as stream:
            options = list(
                soundings(line.decode("ascii").rstrip("\r\n") for line in stream)
            )
    if not options:
        raise FileNotFoundError("No usable authentic soundings in the station archive.")
    date, fields, sounding = min(
        options, key=lambda item: abs((item[0] - request.datetime).total_seconds())
    )
    offset = (date - request.datetime).total_seconds() / 3600
    if abs(offset) > args.max_time_hours:
        raise ValueError(
            "Nearest sounding lies outside the explicit temporal-separation limit."
        )
    inside = (fields["altitude_m"] >= request.minimum) & (
        fields["altitude_m"] <= request.maximum
    )
    fields = {n: v[inside] for n, v in fields.items()}
    if len(fields["altitude_m"]) < 2:
        raise ValueError("Insufficient observed height coverage.")
    info = metadata(
        request,
        "NOAA IGRA observation",
        "NOAA NCEI",
        "IGRA v2.2",
        url,
        dataset_version="2.2",
        method_category="INDEPENDENT_OBSERVATION_NOT_FORECAST",
        actual_valid_datetime_utc=date.isoformat(),
        source_grid_coordinates={
            "latitude": sounding["latitude"],
            "longitude": sounding["longitude"],
        },
        vertical_level_type="observed_geopotential_height",
        original_units={
            "temperature": "tenths Celsius",
            "pressure": "Pa",
            "height": "geopotential m",
            "speed": "tenths m/s",
            "direction": "meteorological FROM degrees",
        },
        interpolation_methods="none: original observed levels; no filling of missing values",
        station=station,
        sounding=sounding,
        station_distance_km=station["distance_km"],
        time_offset_hours=offset,
        station_catalog=catalog_info,
        raw_source=provenance,
        quality_flags=[
            "OBSERVATION_SPATIAL_TEMPORAL_SEPARATION",
            "SOURCE_QC_FLAGS_RETAINED_IN_RAW",
            "PARTIAL_REQUESTED_ALTITUDE_COVERAGE",
        ],
        uncertainty_notes=[
            "A sounding several hours or kilometers away may not represent the launch atmosphere.",
            "Observations may have been assimilated by compared products; validation independence is not established.",
            "No missing observed values are filled; surface measurements cannot validate an entire vertical column.",
        ],
    )
    info["retrieval_timestamp_utc"] = provenance["retrieval_timestamp_utc"]
    export(
        fields,
        info,
        args.output,
        output_format=args.output_format,
        plots=args.plots,
        partial=True,
    )
    print(
        f"{station['name']}: {station['distance_km']:.1f} km; nominal time offset {offset:+.1f} h; {args.output}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        raise SystemExit(f"IGRA validation source failed: {exc}")
