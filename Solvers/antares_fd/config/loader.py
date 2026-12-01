import yaml
from pathlib import Path
from typing import Any

from .exceptions import ConfigurationError
from .models import ProjectConfig, ConfigDict

def _load_yaml_file(file_path: Path) -> dict:
    """Leia um arquivo YAML UTF-8 com raiz do tipo mapeamento.

    Arquivo vazio retorna dict vazio. Arquivo ausente, YAML malformado ou raiz
    incompatível gera ConfigurationError com identificação do arquivo.
    """
    if not file_path.exists():
        raise ConfigurationError(f"Configuration file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
            if data is None:
                return {}
            if not isinstance(data, dict):
                raise ConfigurationError(f"YAML root must be a mapping in {file_path}")
            return data
        except yaml.YAMLError as e:
            raise ConfigurationError(f"Malformed YAML in {file_path}: {e}")

def _dict_to_config_dict(d: Any) -> Any:
    """Converta uma árvore YAML para contêineres com acesso por atributos.

    Reconstrói dicionários como ConfigDict e listas como listas, preservando
    escalares e None. A conversão é recursiva e não altera a árvore de entrada.
    """
    if isinstance(d, dict):
        return ConfigDict({k: _dict_to_config_dict(v) for k, v in d.items()})
    elif isinstance(d, list):
        return [_dict_to_config_dict(v) for v in d]
    return d

def load_project_config(project_dir: Path, *, environment_override: dict | None = None) -> ProjectConfig:
    """
    Loads all relevant YAML configuration files from a project directory
    and returns a unified ProjectConfig object.

    Raises:
        ConfigurationError: If required files are missing or malformed.
    """
    config_dir = project_dir / "config"

    if not config_dir.exists():
        raise ConfigurationError(f"Config directory not found at {config_dir}")

    # Load required configurations
    vehicle_raw = _load_yaml_file(config_dir / "vehicle.yaml")
    recovery_raw = _load_yaml_file(config_dir / "recovery.yaml")
    launch_raw = _load_yaml_file(config_dir / "launch.yaml")

    # Isolate root sections if they exist, or take the whole file
    vehicle_data = vehicle_raw.get("vehicle", vehicle_raw)
    recovery_data = recovery_raw.get("recovery", recovery_raw)
    launch_data = launch_raw.get("launch", launch_raw)

    # Wrap dicts for dot-notation access
    vehicle_config = _dict_to_config_dict(vehicle_data)
    components_path = config_dir / "components.yaml"
    if components_path.exists() and vehicle_config.get("mass_properties", {}).get("method") == "components":
        components = _load_yaml_file(components_path)
        vehicle_config["mass_components"] = components.get("components", [])
        vehicle_config["components_coverage"] = components.get("coverage", "PARTIAL")
    recovery_config = _dict_to_config_dict(recovery_data)
    launch_config = _dict_to_config_dict(launch_data)

    # Validate required fields (fail-fast philosophy)
    # Example validation: checking if name is present
    if getattr(vehicle_config, "name", None) is None:
        raise ConfigurationError("vehicle.yaml is missing required field: name")

    # Attempt to load future configurations (optional for now)
    motor_config = None
    if (config_dir / "motor.yaml").exists():
        motor_raw = _load_yaml_file(config_dir / "motor.yaml")
        motor_config = _dict_to_config_dict(motor_raw.get("motor", motor_raw))

    environment_config = None
    if environment_override is not None or (config_dir / "environment.yaml").exists():
        env_raw = {"environment": environment_override} if environment_override is not None else _load_yaml_file(config_dir / "environment.yaml")
        environment_config = _dict_to_config_dict(env_raw.get("environment", env_raw))
        if str(environment_config.get("type", "")).lower() == "external_profile":
            from .project import contained
            directory = environment_config.get("profile_directory")
            if not isinstance(directory, str) or not directory:
                raise ConfigurationError("external_profile exige profile_directory relativo ao foguete.")
            environment_config["profile_directory"] = str(contained(project_dir, directory, exists=True))

    simulation_config = None
    if (config_dir / "simulation.yaml").exists():
        sim_raw = _load_yaml_file(config_dir / "simulation.yaml")
        simulation_config = _dict_to_config_dict(sim_raw.get("simulation", sim_raw))

    monte_carlo_config = None
    if (config_dir / "monte_carlo.yaml").exists():
        mc_raw = _load_yaml_file(config_dir / "monte_carlo.yaml")
        monte_carlo_config = _dict_to_config_dict(mc_raw.get("monte_carlo", mc_raw))

    return ProjectConfig(
        vehicle=vehicle_config,
        recovery=recovery_config,
        launch=launch_config,
        motor=motor_config,
        environment=environment_config,
        simulation=simulation_config,
        monte_carlo=monte_carlo_config
    )
