"""Decode native pressure-level products with bounded point extraction."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from profile_io import G0, geometric_height


ALIASES = {
    "temperature_k": ("t", "T", "tmp", "temperature"),
    "wind_u_ms": ("u", "U", "ugrd", "u_wind"),
    "wind_v_ms": ("v", "V", "vgrd", "v_wind"),
    "height": ("z", "gh", "H", "h", "hgt", "geopotential", "geopotential_height"),
    "specific_humidity_kgkg": ("q", "QV", "qv", "spfh", "specific_humidity"),
    "relative_humidity_pct": ("r", "RH", "rh", "relative_humidity"),
    "pressure_vertical_velocity_pas": ("w", "OMEGA", "omega", "vvel"),
}


def _bracket(values, target):
    """Find adjacent source coordinates; refuse extrapolation and ambiguous grids."""
    values = np.asarray(values, dtype=float)
    if (
        values.ndim != 1
        or not np.isfinite(values).all()
        or np.any(np.diff(values) <= 0)
    ):
        raise ValueError("Interpolation coordinates must increase strictly.")
    if len(values) == 1:
        if abs(values[0] - target) > 1e-7:
            raise ValueError(
                "Single source coordinate does not match the requested point."
            )
        return [0]
    if target < values[0] - 1e-7 or target > values[-1] + 1e-7:
        raise ValueError("Requested coordinate lies outside the source domain.")
    upper = min(
        max(int(np.searchsorted(values, target, side="right")), 1), len(values) - 1
    )
    return [upper - 1, upper]


def point(dataset, request, *, member=None):
    """Subset before loading; bilinear regular grids and nearest native cells are explicit."""
    latitude = next(
        (name for name in ("latitude", "lat", "clat") if name in dataset.coords), None
    )
    longitude = next(
        (name for name in ("longitude", "lon", "clon") if name in dataset.coords), None
    )
    if latitude is None or longitude is None:
        raise ValueError("Native latitude and longitude coordinates are required.")
    notes = {
        "source_grid_coordinates": {},
        "interpolation_methods": {},
        "horizontal_resolution": None,
    }
    for name in (latitude, longitude):
        unit = dataset[name].attrs.get("units", "")
        if "radian" in unit:
            dataset = dataset.assign_coords({name: np.degrees(dataset[name])})
    for dimension in ("number", "member", "ensemble"):
        if dimension in dataset.dims:
            if member is None:
                raise ValueError("Ensemble member must be explicitly selected.")
            dataset = dataset.sel({dimension: member})
        elif dimension in dataset.coords and member is not None:
            if int(dataset[dimension]) != member:
                raise ValueError("Native ensemble member differs from --member.")
    lat, lon = dataset[latitude], dataset[longitude]
    if lat.ndim == lon.ndim == 1 and lat.dims != lon.dims:
        dataset = (
            dataset.assign_coords({longitude: (lon + 180) % 360 - 180})
            .sortby(longitude)
            .sortby(latitude)
        )
        lons, lats = dataset[longitude].values, dataset[latitude].values
        # Cyclic halo is used only when the source actually covers a global regular grid.
        if len(lons) > 2 and lons[-1] - lons[0] + np.median(np.diff(lons)) >= 359.9:
            import xarray as xr

            dataset = xr.concat(
                [
                    dataset.isel({longitude: [-1]}).assign_coords(
                        {longitude: [lons[-1] - 360]}
                    ),
                    dataset,
                    dataset.isel({longitude: [0]}).assign_coords(
                        {longitude: [lons[0] + 360]}
                    ),
                ],
                dim=longitude,
            )
            lons = dataset[longitude].values
        ilat, ilon = _bracket(lats, request.latitude), _bracket(lons, request.longitude)
        dataset = dataset.isel({latitude: ilat, longitude: ilon})
        notes["source_grid_coordinates"] = {
            "latitude": lats[ilat].tolist(),
            "longitude": lons[ilon].tolist(),
        }
        if len(lats) > 1 and len(lons) > 1:
            notes["horizontal_resolution"] = {
                "latitude_degrees": float(np.median(np.diff(lats))),
                "longitude_degrees": float(np.median(np.diff(lons))),
            }
        horizontal = "bilinear_latitude_longitude"
    elif lat.shape == lon.shape:
        # Native ICON/curvilinear processing: nearest physical cell, never fake bilinear lat/lon.
        lats, lons = np.asarray(lat), (np.asarray(lon) + 180) % 360 - 180
        latitude_radians = np.radians(lats)
        target_radians = np.radians(request.latitude)
        longitude_difference = np.radians((lons - request.longitude + 180) % 360 - 180)
        distance = (
            np.sin((latitude_radians - target_radians) / 2) ** 2
            + np.cos(latitude_radians)
            * np.cos(target_radians)
            * np.sin(longitude_difference / 2) ** 2
        )
        index = np.unravel_index(np.nanargmin(distance), lat.shape)
        dataset = dataset.isel({dim: int(value) for dim, value in zip(lat.dims, index)})
        notes["source_grid_coordinates"] = {
            "latitude": float(lats[index]),
            "longitude": float(lons[index]),
        }
        notes["nearest_native_cell_distance_km"] = float(
            2 * 6371 * np.arcsin(np.sqrt(np.clip(distance[index], 0, 1)))
        )
        horizontal = "nearest_native_cell_no_bilinear_assumption"
    else:
        raise ValueError("Unsupported horizontal coordinate topology.")
    time_name = next(
        (name for name in ("valid_time", "time") if name in dataset.coords), None
    )
    target = np.datetime64(request.datetime.replace(tzinfo=None), "ns")
    temporal = "exact_valid_time"
    if time_name:
        times = dataset[time_name]
        if times.ndim == 0:
            if (
                abs(
                    (times.values.astype("datetime64[ns]") - target)
                    / np.timedelta64(1, "s")
                )
                > 1
            ):
                raise ValueError(
                    "Source valid time differs from the request; no substitution is allowed."
                )
        elif times.ndim == 1:
            if time_name not in dataset.dims:
                dataset = dataset.swap_dims({times.dims[0]: time_name})
            dataset = dataset.sortby(time_name)
            numeric = (
                dataset[time_name].values.astype("datetime64[ns]").astype(np.int64)
            )
            indices = _bracket(numeric.astype(float), float(target.astype(np.int64)))
            dataset = dataset.isel({time_name: indices})
            temporal = "linear_between_valid_times_same_product"
        else:
            raise ValueError(
                "Select one forecast initialization before temporal interpolation."
            )
    else:
        raise ValueError("Source lacks a documented valid-time coordinate.")
    dataset = dataset.load()
    for name in ("sp", "ps", "pres"):
        if name not in dataset:
            continue
        data = dataset[name]
        if name == "pres" and data.attrs.get("GRIB_typeOfLevel") != "surface":
            continue
        if str(data.attrs.get("units", "")).lower() != "pa":
            raise ValueError("Native surface pressure must declare Pa.")
        if not np.isfinite(data).all():
            raise ValueError(
                "Missing surface pressure in interpolation cells; terrain mask cannot be justified."
            )
        notes["minimum_surface_pressure_in_interpolation_cells_pa"] = float(data.min())
    if horizontal.startswith("bilinear"):
        for name, target_value in (
            (latitude, request.latitude),
            (longitude, request.longitude),
        ):
            if name in dataset.dims:
                if dataset.sizes[name] == 1:
                    dataset = dataset.isel({name: 0})
                else:
                    import xarray as xr

                    coordinates = dataset[name].values
                    exact = np.flatnonzero(np.abs(coordinates - target_value) < 1e-7)
                    if len(exact):
                        dataset = dataset.isel({name: int(exact[0])})
                    else:
                        weight = float(
                            (target_value - coordinates[0])
                            / (coordinates[-1] - coordinates[0])
                        )
                        with xr.set_options(keep_attrs=True):
                            left = dataset.isel({name: 0}).astype(float)
                            right = dataset.isel({name: -1}).astype(float)
                            dataset = left + weight * (right - left)
                        dataset = dataset.assign_coords({name: target_value})
    if time_name in dataset.dims:
        if dataset.sizes[time_name] == 1:
            dataset = dataset.isel({time_name: 0})
        else:
            times = dataset[time_name].values.astype("datetime64[ns]")
            exact = np.flatnonzero(times == target)
            if len(exact):
                dataset = dataset.isel({time_name: int(exact[0])})
                temporal = "exact_valid_time"
            else:
                import xarray as xr

                weight = float((target - times[0]) / (times[-1] - times[0]))
                with xr.set_options(keep_attrs=True):
                    left, right = (
                        dataset.isel({time_name: 0}),
                        dataset.isel({time_name: -1}),
                    )
                    dataset = left + weight * (right - left)
                dataset = dataset.assign_coords({time_name: target})
    notes["interpolation_methods"].update(
        horizontal=horizontal,
        temporal=temporal,
        vertical="log_pressure_linear_other_variables_in_geometric_altitude",
    )
    return dataset, notes


def _field(dataset, names):
    """Find an explicit variable alias without substituting data from another method."""
    for name in names:
        if name in dataset.data_vars:
            return dataset[name]
    return None


def _convert(data, kind):
    """Convert declared native units, refusing unsupported or absent units."""
    unit = str(data.attrs.get("units", "")).lower().replace(" ", "").replace("**", "^")
    values = np.asarray(data, dtype=float).squeeze()
    if kind == "temperature_k":
        if unit in {"k", "kelvin"}:
            return values
        if unit in {"c", "degc", "celsius", "degree_celsius", "degrees_celsius"}:
            return values + 273.15
    elif kind in {"wind_u_ms", "wind_v_ms"}:
        if unit in {"ms^-1", "ms-1", "m/s", "metersecond-1", "meterspersecond"}:
            if int(data.attrs.get("GRIB_uvRelativeToGrid", 0)) != 0:
                raise ValueError(
                    "Grid-relative winds require an explicit rotation to geographic east/north."
                )
            return values
    elif kind == "specific_humidity_kgkg":
        if unit in {"kgkg^-1", "kgkg-1", "kg/kg", "1"}:
            return values
        if unit in {"gkg^-1", "gkg-1", "g/kg"}:
            return values / 1000
    elif kind == "relative_humidity_pct" and unit in {"%", "percent"}:
        return values
    elif kind == "pressure_vertical_velocity_pas" and unit in {
        "pas^-1",
        "pas-1",
        "pa/s",
    }:
        return values
    raise ValueError(
        f"Unsupported or missing units for {kind}: {data.attrs.get('units')!r}"
    )


def _surface(column, surfaces):
    """Retain only documented surface fields, never tropopause or layer pressure."""
    for name in ("sp", "ps", "pres", "orog", "gh"):
        if name not in column or column[name].size != 1:
            continue
        data = column[name]
        level = data.attrs.get("GRIB_typeOfLevel")
        if name in ("pres", "gh") and level != "surface":
            continue
        if name in ("sp", "ps", "pres"):
            unit = str(data.attrs.get("units", "")).lower()
            if unit != "pa":
                raise ValueError("Surface pressure must declare Pa.")
            surfaces["sp"] = float(data.values)
        else:
            unit = str(data.attrs.get("units", "")).lower()
            if unit not in ("m", "gpm"):
                raise ValueError("Surface height must declare m or gpm.")
            surfaces["orog"] = float(data.values)


def process(path: Path, request, config: dict, *, member=None):
    """Decode a provider file into a native vertical column and scientific metadata."""
    import xarray as xr

    if path.suffix.lower() in {".grib", ".grib2", ".grb", ".grb2"}:
        import cfgrib

        datasets = []
        for level_type in ("isobaricInhPa", "isobaricInPa", "surface"):
            datasets.extend(
                cfgrib.open_datasets(
                    str(path),
                    backend_kwargs={
                        "indexpath": "",
                        "read_keys": ["uvRelativeToGrid"],
                        "filter_by_keys": {"typeOfLevel": level_type},
                    },
                )
            )
    else:
        datasets = [xr.open_dataset(path)]
    columns, surfaces, units, info = [], {}, {}, {}
    aliases = {**ALIASES, **config.get("variables", {})}
    try:
        for dataset in datasets:
            vertical = next(
                (
                    name
                    for name in (
                        "isobaricInhPa",
                        "isobaricInPa",
                        "pressure_level",
                        "level",
                        "lev",
                        "plev",
                    )
                    if name in dataset.coords and dataset[name].size >= 2
                ),
                None,
            )
            if vertical is None:
                # Surface fields are retained separately; no fabricated boundary layer is appended.
                if any(name in dataset for name in ("sp", "pres", "orog", "ps", "gh")):
                    surface, surface_notes = point(dataset, request, member=member)
                    if (
                        "minimum_surface_pressure_in_interpolation_cells_pa"
                        in surface_notes
                    ):
                        surfaces["minimum_corner_pressure"] = surface_notes[
                            "minimum_surface_pressure_in_interpolation_cells_pa"
                        ]
                    _surface(surface, surfaces)
                continue
            column, notes = point(dataset, request, member=member)
            info.update(notes)
            _surface(column, surfaces)
            if "minimum_surface_pressure_in_interpolation_cells_pa" in notes:
                surfaces["minimum_corner_pressure"] = notes[
                    "minimum_surface_pressure_in_interpolation_cells_pa"
                ]
            if (
                all(name in column.coords for name in ("time", "step", "valid_time"))
                and column.time.ndim == column.step.ndim == 0
            ):
                info["source_forecast_initialization_utc"] = (
                    np.datetime_as_string(column.time.values, unit="s") + "+00:00"
                )
                info["source_forecast_lead_hours"] = float(
                    column.step.values / np.timedelta64(1, "h")
                )
            native_pressure = np.array(column[vertical], dtype=float, copy=True)
            pressure_units = str(column[vertical].attrs.get("units", "")).lower()
            if vertical == "isobaricInhPa" or pressure_units in {
                "hpa",
                "millibar",
                "mb",
            }:
                native_pressure *= 100
            elif vertical != "isobaricInPa" and pressure_units != "pa":
                raise ValueError(
                    "Pressure coordinate must declare Pa or hPa; hybrid levels need a model-specific decoder."
                )
            record = {"pressure_pa": native_pressure}
            for kind, names in aliases.items():
                data = _field(
                    column,
                    names
                    if isinstance(names, list)
                    else [names]
                    if isinstance(names, str)
                    else names,
                )
                if data is None or vertical not in data.dims:
                    continue
                units[kind] = data.attrs.get("units")
                if kind == "height":
                    unit = (
                        str(data.attrs.get("units", ""))
                        .lower()
                        .replace(" ", "")
                        .replace("**", "^")
                    )
                    values = np.asarray(data, dtype=float).squeeze()
                    if unit in {"m^2s^-2", "m2s-2", "m^2/s^2", "m2s^-2"}:
                        record["geopotential_m2s2"] = values.copy()
                        values = values / G0
                    elif unit not in {
                        "m",
                        "gpm",
                        "geopotentialmeter",
                        "geopotentialmetre",
                    }:
                        raise ValueError(
                            "Unrecognized geopotential/height units: " + unit
                        )
                    record["altitude_m"] = (
                        values
                        if config.get("height_type") == "geometric"
                        else geometric_height(values)
                    )
                    if (
                        config.get("height_type") != "geometric"
                        and "geopotential_m2s2" not in record
                    ):
                        record["geopotential_m2s2"] = G0 * values
                else:
                    record[kind] = _convert(data, kind)
            columns.append(record)
        if not columns:
            raise ValueError(
                "No documented pressure-level atmospheric variables found."
            )
        # Match variables by their physical pressure coordinate, not positional indices.
        levels = sorted(
            set(float(value) for column in columns for value in column["pressure_pa"]),
            reverse=True,
        )
        joined = {
            name: np.full(len(levels), np.nan)
            for name in set().union(*(column.keys() for column in columns))
        }
        joined["pressure_pa"] = np.array(levels)
        positions = {value: index for index, value in enumerate(levels)}
        for column in columns:
            for native_index, pressure in enumerate(column["pressure_pa"]):
                for name, values in column.items():
                    if name != "pressure_pa":
                        joined[name][positions[float(pressure)]] = values[native_index]
        required = ("altitude_m", "temperature_k", "wind_u_ms", "wind_v_ms")
        if any(name not in joined for name in required):
            raise ValueError(
                "Product lacks a complete pressure/temperature/height/horizontal-wind column."
            )
        flags = []
        complete = np.logical_and.reduce(
            [np.isfinite(joined[name]) for name in required]
        )
        if not complete.all():
            # Missing end levels may be omitted, but internal gaps are refused.
            good = np.where(complete)[0]
            if len(good) < 2 or np.any(~complete[good[0] : good[-1] + 1]):
                raise ValueError(
                    "Internal native missing-value gap; interpolation refused."
                )
            joined = {name: values[complete] for name, values in joined.items()}
            flags.append("INCOMPLETE_NATIVE_END_LEVELS_OMITTED")
        terrain_pressure = surfaces.get("sp", surfaces.get("pres"))
        terrain_height = (
            float(geometric_height(surfaces["orog"])) if "orog" in surfaces else None
        )
        if terrain_pressure is not None:
            threshold = surfaces.get("minimum_corner_pressure", terrain_pressure)
            above = joined["pressure_pa"] <= threshold
            flags.append("CONSERVATIVE_MASK_ABOVE_ALL_SURFACE_PRESSURE_CELLS")
        elif terrain_height is not None:
            above = joined["altitude_m"] >= terrain_height
        elif request.surface is not None:
            above = joined["altitude_m"] >= request.surface
            flags.append("BELOW_GROUND_MASK_USES_USER_SURFACE_ELEVATION")
        else:
            raise ValueError(
                "Surface pressure/height or explicit --surface-elevation is required to identify below-ground levels."
            )
        joined = {name: values[above] for name, values in joined.items()}
        order = np.argsort(joined["altitude_m"])
        joined = {name: values[order] for name, values in joined.items()}
        if len(joined["altitude_m"]) < 2:
            raise ValueError("Insufficient above-ground native levels.")
        info.update(
            original_units=units,
            original_vertical_levels=levels,
            vertical_level_type="pressure_Pa",
            source_surface_pressure_pa=terrain_pressure,
            source_surface_elevation_m=terrain_height,
            minimum_surface_pressure_in_interpolation_cells_pa=surfaces.get(
                "minimum_corner_pressure"
            ),
            height_conversion="geopotential_to_geometric_spherical_COESA"
            if config.get("height_type") != "geometric"
            else "source_geometric_height",
            quality_flags=flags
            + [
                "NEAR_SURFACE_NOT_EXTRAPOLATED",
                "MODEL_TERRAIN_DIFFERS_FROM_REAL_TERRAIN",
            ],
        )
        return joined, info
    finally:
        for dataset in datasets:
            dataset.close()
