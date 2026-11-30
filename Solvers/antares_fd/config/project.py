"""Localização, leitura e cópia das entradas de cada foguete."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil

import yaml


def identifier(value: str) -> str:
    """Valide um nome de projeto/execução sem aceitar caminhos arbitrários."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value):
        raise ValueError("Use letras, números, hífen ou underscore no identificador.")
    return value


def contained(root: Path, relative: str | Path, *, exists: bool = False) -> Path:
    """Resolva arquivo relativo à raiz, recusando escape e links simbólicos."""
    root, relative = Path(root).absolute(), Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("O caminho deve permanecer dentro da pasta informada.")
    candidate = root
    for part in relative.parts:
        candidate /= part
        if candidate.is_symlink():
            raise ValueError("Links simbólicos não são aceitos nas entradas.")
    if not candidate.resolve().is_relative_to(root.resolve()):
        raise ValueError("Caminho fora da pasta informada.")
    if exists and not candidate.exists():
        raise FileNotFoundError(str(relative))
    return candidate


def project_path(root: Path, name: str) -> Path:
    """Encontre um foguete em Projetos/, ignorando apenas a capitalização do nome."""
    identifier(name)
    directory = contained(root, "Projetos", exists=True)
    for path in directory.iterdir():
        if path.name.lower() == name.lower():
            path = contained(directory, path.name, exists=True)
            if path.is_dir():
                return path
    raise FileNotFoundError(f"Foguete não encontrado em Projetos/: {name}")


def results_path(root: Path, project: str) -> Path:
    """Retorne a pasta de resultados dentro do projeto, sem criar arquivos."""
    return contained(root, f"Projetos/{identifier(project)}/Resultados")


def resolve_saved_path(root: Path, value: str | Path) -> Path:
    """Localize referências do layout anterior sem reescrever arquivos de evidência."""
    root, path = Path(root).resolve(), Path(value)
    if path.is_absolute():
        if path.exists() or not path.is_relative_to(root):
            return path
        path = path.relative_to(root)
    if (root / path).exists():
        return root / path
    parts = path.parts
    if parts and parts[0] == "data":
        path = Path("Projetos/neblina_1/Dados", *parts[1:])
    elif len(parts) >= 2 and parts[0] == "results":
        path = Path("Projetos", parts[1], "Resultados", *parts[2:])
    elif parts and parts[0] == "projects":
        path = Path("Projetos", *parts[1:])
    return root / path


def read_documents(project: Path) -> dict:
    """Leia YAMLs de configuração como mapeamentos finitos; não modifique a origem."""
    documents = {}
    for path in sorted((project / "config").glob("*.yaml")):
        path = contained(project, path.relative_to(project), exists=True)
        if path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError(f"Configuração maior que 2 MiB: {path.name}")
        value = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(value, dict):
            raise ValueError(f"{path.name} deve conter um mapeamento.")
        json.dumps(value, allow_nan=False, default=str)
        documents[path.stem] = value
    return documents


def sha256(path: Path) -> str:
    """Calcule SHA-256 em blocos de 1 MiB, sem alterar o arquivo."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def input_files(project: Path) -> list[Path]:
    """Liste configurações, curvas e fontes; ignore dados de voo e resultados."""
    files = []
    for name in ("config", "aero", "motors", "sources", "Atmosferas"):
        folder = contained(project, name)
        if folder.exists():
            for path in sorted(folder.rglob("*")):
                path = contained(project, path.relative_to(project))
                if name == "Atmosferas" and path.name not in {"atmosphere.csv", "metadata.json"}:
                    continue
                if path.is_file() and path.suffix.lower() != ".md":
                    files.append(path)
    return files


def snapshot_inputs(project: Path, destination: Path) -> dict:
    """Copie entradas e confira hashes para executar sem depender de edições futuras."""
    sources = input_files(project)
    before = {path.relative_to(project).as_posix(): sha256(path) for path in sources}
    destination.mkdir(parents=True, exist_ok=False)
    for source in sources:
        relative = source.relative_to(project)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        if sha256(target) != before[relative.as_posix()] or sha256(source) != before[relative.as_posix()]:
            raise ValueError("Entrada alterada durante a cópia: " + str(relative))
    after = {path.relative_to(project).as_posix(): sha256(path) for path in input_files(project)}
    if before != after:
        raise ValueError("O projeto mudou durante a cópia das entradas.")
    return before
