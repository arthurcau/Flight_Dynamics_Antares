"""Selecione métodos independentes ou perfis concluídos sem alterar o projeto.

Aquisição remota usa a CLI de cada método em processo próprio. MAGI permanece
separado. Nenhum erro é substituído por outra atmosfera. A instalação de uma
seleção altera apenas entradas congeladas de uma execução.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

import yaml

from antares_fd.config.project import contained, sha256
from antares_fd.storage import write_json_atomic

METHODS = {
    "ISA": "ISA_METHOD",
    "ERA5": "ERA5_METHOD",
    "MERRA2": "MERRA2_METHOD",
    "GDAS": "GDAS_FNL_METHOD",
    "GFS": "GFS_METHOD",
    "IFS": "IFS_METHOD",
    "GEOS_FP": "GEOS_FP_METHOD",
    "GEFS": "GEFS_METHOD",
    "AIFS": "AIFS_METHOD",
    "AIFS_ENS": "AIFS_ENS_METHOD",
}
FORECASTS = {"GFS", "IFS", "GEFS", "AIFS", "AIFS_ENS"}
ALIASES = {
    "PROJETO": "configured",
    "CONFIGURED": "configured",
    "MERRA-2": "MERRA2",
    "GEOS-FP": "GEOS_FP",
    "AIFS_SINGLE": "AIFS",
    "GDAS_FNL": "GDAS",
}


def canonical_method(value):
    """Normalize nomes conhecidos; caminhos profile: mantêm sua capitalização."""
    value = str(value).strip()
    if value.startswith("profile:"):
        if not value[8:]:
            raise ValueError("profile: exige uma pasta de perfil")
        return value
    name = ALIASES.get(value.upper(), value.upper())
    if name not in {*METHODS, "configured", "MAGI"}:
        raise ValueError(
            f"Método atmosférico não disponível: {value}. Use um método listado ou profile:Atmosferas/<pasta>."
        )
    return name


def menu_methods(projects):
    """Liste métodos executáveis e perfis locais, sem acessar a rede."""
    result = [
        ("configured", "Atmosfera configurada em cada projeto"),
        ("MAGI", "MAGI — modelo principal"),
        ("ISA", "ISA — referência matemática, vento zero explícito"),
    ]
    for method in METHODS:
        if method == "ISA":
            continue
        note = (
            "requer credenciais"
            if method in {"ERA5", "MERRA2"}
            else "dados disponíveis/configuração do provedor"
        )
        result.append((method, f"{method} — {note}"))
    profiles = set()
    for project in projects:
        for path in (project / "Atmosferas").rglob("metadata.json"):
            if (path.parent / "atmosphere.csv").is_file():
                profiles.add("profile:" + path.parent.relative_to(project).as_posix())
    result.extend((name, "Perfil local: " + name[8:]) for name in sorted(profiles))
    return result


def method_settings(project):
    """Leia opções científicas locais por método; credenciais ficam fora do YAML."""
    path = project / "config/atmospheres.yaml"
    if not path.exists():
        return {}
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise ValueError("atmospheres.yaml exige schema_version: 1")
    result = value.get("atmospheres", {})
    if not isinstance(result, dict) or set(result) - {
        "methods",
        "max_height_agl_m",
        "vertical_step_m",
    }:
        raise ValueError(
            "atmospheres.yaml: use methods, max_height_agl_m e vertical_step_m"
        )
    if not isinstance(result.get("methods", {}), dict):
        raise ValueError("atmospheres.methods deve ser um mapeamento")
    return result


def _method_process(command, cwd, log, timeout):
    """Execute um método isolado; preserve toda a saída em seu log."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as stream:
        return subprocess.run(
            command,
            cwd=cwd,
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        ).returncode


def resolve_environment(
    root, project, selector, output, *, offline=False, process=None, source_project=None
):
    """Prepare uma seleção por local/instante, retornando override e proveniência.

    Perfis de provedores são validados no local, tempo, datum, campos e cobertura
    da rampa antes do voo. Ensemble exige membro explícito. A CLI independente
    conserva dados nativos no cache da execução; não importa MAGI para os outros
    métodos. Falta de dados/credenciais resulta em erro identificável.
    """
    from antares_fd.config import load_project_config
    from antares_fd.builders.environment import _base_environment
    from antares_fd.environment.external import load_external_profile

    selector = canonical_method(selector)
    # Uma atmosfera antiga inválida não deve impedir a escolha explícita de outra.
    config = load_project_config(
        project, environment_override={"type": "standard_atmosphere"}
    )
    selected = {}
    if selector == "configured":
        config = load_project_config(project)
        selected = dict(config.environment or {})
        if str(selected.get("type", "")).lower() not in {"magi", "standard_atmosphere", "external_profile"}:
            raise ValueError("Declare environment.type em config/environment.yaml ou selecione explicitamente uma atmosfera, como ISA.")
        if offline and str(selected.get("type", "")).lower() == "magi":
            raise ValueError(
                "Modo offline: MAGI não será consultado. Selecione um perfil MAGI exportado em profile:Atmosferas/<pasta>."
            )
        if str(selected.get("type", "")).lower() != "external_profile":
            return None, {
                "selection": selector,
                "type": selected.get("type"),
                "source": "project_configuration",
            }
        directory = Path(selected["profile_directory"])
    elif selector == "MAGI":
        if offline:
            raise ValueError(
                "Modo offline: selecione um perfil MAGI já exportado, usando profile:Atmosferas/<pasta>."
            )
        path = project / "config/environment.yaml"
        document = (
            yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
        )
        selected = dict((document or {}).get("environment", {}))
        environment = _base_environment(config.launch)
        selected = selected if str(selected.get("type", "")).lower() == "magi" else {}
        selected.update(
            type="MAGI",
            target_date=environment.datetime_date.isoformat(),
            fallback={"enabled": False},
        )
        selected.pop("target_time", None)
        return selected, {
            "selection": selector,
            "requested_datetime_utc": environment.datetime_date.isoformat(),
            "source": "MAGI_public_interface",
            "cross_model_fallback": False,
        }
    else:
        directory = None
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    environment = _base_environment(config.launch)
    settings = method_settings(project)
    maximum = settings.get("max_height_agl_m", 10000.0)
    step = settings.get("vertical_step_m", 50.0)
    if any(
        isinstance(v, bool)
        or not isinstance(v, (int, float))
        or not math.isfinite(v)
        or v <= 0
        for v in (maximum, step)
    ):
        raise ValueError(
            "Faixa vertical: max_height_agl_m e vertical_step_m devem ser positivos e finitos"
        )
    if selector.startswith("profile:"):
        relative = selector[8:]
        if not relative.startswith("Atmosferas/"):
            relative = "Atmosferas/" + relative
        directory = contained(project, relative, exists=True)
    elif selector in METHODS:
        directory = output / "profile"
        method_dir = Path(root) / "Solvers/Modelos" / METHODS[selector]
        if not (method_dir / "main.py").is_file():
            method_dir = (
                Path(__file__).resolve().parents[2] / "Modelos" / METHODS[selector]
            )
        if not (method_dir / "main.py").is_file():
            raise ValueError(f"CLI independente ausente: {method_dir}")
        opts = settings.get("methods", {}).get(selector, {})
        allowed = {
            "configuration",
            "forecast_init",
            "forecast_lead",
            "member",
            "source_file",
            "offline",
            "force_download",
            "timeout_s",
            "cache_dir",
        }
        if not isinstance(opts, dict) or set(opts) - allowed:
            raise ValueError(f"Opções inválidas para {selector}: use {sorted(allowed)}")
        if selector in FORECASTS and (
            not opts.get("forecast_init") or opts.get("forecast_lead") is None
        ):
            raise ValueError(
                f"{selector} exige forecast_init e forecast_lead em config/atmospheres.yaml; previsões atuais não substituem previsões históricas."
            )
        if selector in {"GEFS", "AIFS_ENS"} and opts.get("member") is None:
            raise ValueError(
                f"{selector} exige member explícito; membros não são promediados."
            )
        use_offline = offline or opts.get("offline", False)
        if use_offline and opts.get("force_download", False):
            raise ValueError("--offline é incompatível com force_download")
        executable = method_dir / ".venv/bin/python"
        if not executable.is_file():
            executable = Path(sys.executable)
        command = [
            str(executable),
            str(method_dir / "main.py"),
            "--latitude",
            str(environment.latitude),
            "--longitude",
            str(environment.longitude),
            "--datetime",
            environment.datetime_date.isoformat(),
            "--min-altitude",
            str(environment.elevation),
            "--max-altitude",
            str(environment.elevation + maximum),
            "--vertical-step",
            str(step),
            "--surface-elevation",
            str(environment.elevation),
            "--output",
            str(directory),
            "--cache-dir",
            str(
                contained(source_project or project, opts["cache_dir"], exists=True)
                if opts.get("cache_dir")
                else output / "cache"
            ),
        ]
        if selector == "ISA":
            command.append("--zero-wind")
        if use_offline:
            command.append("--offline")
        if opts.get("force_download"):
            command.append("--force-download")
        for key in ("configuration", "source_file"):
            if opts.get(key):
                origin = source_project or project
                source = contained(origin, opts[key], exists=True)
                # Arquivos escolhidos são preservados antes do processamento.
                target = output / "native_inputs" / key / source.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                command += ["--" + key.replace("_", "-"), str(target)]
        for key in ("forecast_init", "forecast_lead", "member"):
            if opts.get(key) is not None:
                command += ["--" + key.replace("_", "-"), str(opts[key])]
        timeout = opts.get("timeout_s", 600)
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not 1 <= timeout <= 3600
        ):
            raise ValueError("timeout_s deve estar entre 1 e 3600 segundos")
        log = output / "method.log"
        write_json_atomic(
            {"method": selector, "command": command, "offline": bool(use_offline)},
            output / "request.json",
        )
        try:
            code = (process or _method_process)(
                command, method_dir, log, float(timeout)
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(
                f"{selector}: aquisição excedeu {timeout}s; consulte {log}"
            ) from exc
        if code:
            tail = log.read_text(encoding="utf-8", errors="replace")[-1800:]
            raise ValueError(
                f"{selector}: método independente terminou com código {code}. {tail.strip()}\nLog: {log}"
            )
    if directory is None:
        raise ValueError("Seleção atmosférica não resolvida: " + selector)
    for filename in ("atmosphere.csv", "metadata.json"):
        if not (directory / filename).is_file():
            raise ValueError(f"Perfil incompleto: {directory / filename}")
    profile = load_external_profile(directory, environment)
    if profile.altitude_asl_m[0] > environment.elevation:
        raise ValueError(
            "Perfil não cobre a elevação da rampa; não será extrapolado para preencher o solo."
        )
    if (
        selector in METHODS or "max_height_agl_m" in settings
    ) and profile.altitude_asl_m[-1] < environment.elevation + maximum - 1e-6:
        raise ValueError(
            f"Perfil não cobre a altura AGL solicitada de {maximum} m. Ajuste a faixa em config/atmospheres.yaml."
        )
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    identity = {
        "selection": selector,
        "method_name": metadata.get("method_name"),
        "valid_datetime_utc": metadata.get("actual_valid_datetime_utc"),
        "profile_sha256": sha256(directory / "atmosphere.csv"),
        "metadata_sha256": sha256(directory / "metadata.json"),
        "forecast_initialization_utc": metadata.get("forecast_initialization_utc"),
        "forecast_lead_hours": metadata.get("forecast_lead_hours"),
        "member": metadata.get("member"),
    }
    if selector in METHODS:
        name = (
            str(metadata.get("method_name", ""))
            .upper()
            .replace("-", "")
            .replace("_", "")
            .replace(" ", "")
        )
        names = {
            "MERRA2": {"MERRA2"},
            "GEOS_FP": {"GEOSFP", "GEOSFPANALYSIS"},
            "AIFS": {"AIFS", "AIFSSINGLE"},
            "AIFS_ENS": {"AIFSENS"},
        }
        if name not in names.get(selector, {selector.replace("_", "")}):
            raise ValueError(
                f"Identidade do perfil incompatível com {selector}: {metadata.get('method_name')}"
            )
    write_json_atomic(identity, output / "selection.json")
    return {
        "type": "external_profile",
        "profile_directory": str(directory.resolve()),
    }, identity


def install_environment(snapshot, override, identity=None):
    """Instale apenas no snapshot e preserve a configuração originalmente pedida.

    Perfis externos são copiados com CSV/metadados e hashes para Atmosferas/selected;
    a configuração efetiva usa caminho relativo, portátil com a execução.
    """
    if override is None:
        return
    snapshot = Path(snapshot)
    original = snapshot / "config/environment.yaml"
    sources = snapshot / "sources"
    sources.mkdir(exist_ok=True)
    if original.exists():
        shutil.copy2(original, sources / "requested_environment.yaml")
    effective = dict(override)
    if effective.get("type") == "external_profile":
        directory = Path(effective["profile_directory"])
        target = snapshot / "Atmosferas/selected"
        target.mkdir(parents=True, exist_ok=True)
        for name in ("atmosphere.csv", "metadata.json"):
            source = directory / name
            if source.is_symlink() or not source.is_file():
                raise ValueError("Arquivo de perfil inválido: " + str(source))
            if source.resolve() != (target / name).resolve():
                shutil.copy2(source, target / name)
        effective["profile_directory"] = "Atmosferas/selected"
    original.write_text(
        yaml.safe_dump(
            {"schema_version": 1, "environment": effective},
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    write_json_atomic(
        {
            "selection": identity,
            "requested_environment_file": "sources/requested_environment.yaml",
            "effective_environment": effective,
        },
        sources / "atmosphere_selection.json",
    )
