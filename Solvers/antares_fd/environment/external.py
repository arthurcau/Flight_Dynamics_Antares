"""Importação de perfis concluídos, sem adquirir dados ou depender do MAGI."""

import csv
from datetime import datetime
import json
from pathlib import Path

import numpy as np

from antares_fd.config.exceptions import ConfigurationError
from antares_fd.config.project import sha256
from antares_fd.environment.atmosphere import AtmosphericProfile


def load_external_profile(directory: Path, environment):
    """Leia CSV/metadata do contrato comum e confira identidade, datum e integridade.

    Requer perfil completo na posição e no instante do lançamento. Atmosferas
    de referência explicitamente identificadas podem declarar validade nula,
    que permanece nula no objeto e na proveniência. Velocidade vertical permanece
    nos dados científicos; o adapter convencional aplica apenas u e v.
    """
    directory = Path(directory)
    info = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    path = directory / "atmosphere.csv"
    if info.get("profile_sha256") and info["profile_sha256"] != sha256(path):
        raise ConfigurationError("Perfil atmosférico difere de seu SHA-256 registrado.")
    datum = str(info.get("altitude_reference", "")).lower()
    if datum not in {
        "geometric_msl",
        "geometric_msl_spherical_geopotential_conversion_when_required",
    }:
        raise ConfigurationError(
            "O perfil externo deve declarar altitude geométrica MSL; AGL e geopotencial exigem conversão explícita."
        )
    for key, value in (
        ("requested_latitude", environment.latitude),
        ("requested_longitude", environment.longitude),
    ):
        coordinate = info.get(key)
        if coordinate is None or not np.isfinite(float(coordinate)) or abs(float(coordinate) - value) > 1e-5:
            raise ConfigurationError("Coordenada do perfil incompatível: " + key)

    def date(value):
        """Converta um instante com fuso explícito, recusando hora local ambígua."""
        if value is None:
            return None
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ConfigurationError("A validade atmosférica deve declarar UTC/offset.")
        return result

    valid = date(info.get("actual_valid_datetime_utc"))
    is_reference = (
        info.get("method_category") == "EMPIRICAL_REFERENCE"
        and {"REFERENCE_ATMOSPHERE_NOT_WEATHER", "NOT_DATE_SPECIFIC"}.issubset(
            info.get("quality_flags") or []
        )
        and info.get("forecast_initialization_utc") is None
        and info.get("forecast_lead_hours") is None
    )
    if valid is None and not is_reference:
        raise ConfigurationError(
            "Perfil meteorológico exige actual_valid_datetime_utc; validade nula é permitida somente para referência explicitamente declarada."
        )
    if valid and abs((valid - environment.datetime_date).total_seconds()) > 1:
        raise ConfigurationError(
            "Validade atmosférica difere do instante do lançamento."
        )
    with path.open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    names = {
        "altitude_asl_m": "altitude_m",
        "pressure_pa": "pressure_pa",
        "temperature_k": "temperature_k",
        "wind_u_mps": "wind_u_ms",
        "wind_v_mps": "wind_v_ms",
    }
    try:
        arrays = {
            key: np.array([float(row[column]) for row in rows])
            for key, column in names.items()
        }
    except (ValueError, KeyError, TypeError) as exc:
        raise ConfigurationError("Perfil externo incompleto: " + str(exc)) from exc
    humidity = None
    if rows and "specific_humidity_kgkg" in rows[0]:
        humidity = np.array([float(row["specific_humidity_kgkg"]) for row in rows])
    return AtmosphericProfile(
        **arrays,
        source=str(info.get("source_url")),
        source_type="external_profile",
        model=info.get("method_name"),
        run_time_utc=date(info.get("forecast_initialization_utc")),
        valid_time_utc=valid,
        latitude_deg=environment.latitude,
        longitude_deg=environment.longitude,
        member_id=info.get("member"),
        specific_humidity_kg_kg=humidity,
        metadata={
            **info,
            "vertical_air_velocity_used_in_flight": False,
            "input_profile_sha256": sha256(path),
        },
    )
