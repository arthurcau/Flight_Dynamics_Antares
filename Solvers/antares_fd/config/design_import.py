"""Converta projetos ORK/CDX1 em entradas Antares/RocketPy com rastreabilidade.

Não executa código, extensões ou simulações do arquivo de origem. Equivalência
numérica entre solvers não é prometida. Dados insuficientes e recursos sem
representação ficam no relatório e bloqueiam a simulação, sem valores fictícios.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import io
import csv

import numpy as np
import yaml

from antares_fd.config.openrocket import MAX_BYTES, design_xml, numeric, parse_openrocket
from antares_fd.config.project import contained, identifier, sha256
from antares_fd.storage import write_json_atomic

INCH, FOOT, POUND = .0254, .3048, .45359237
FIN_TYPES = {"trapezoidfinset": "trapezoidal", "ellipticalfinset": "elliptical", "freeformfinset": "freeform"}
ASSEMBLIES = {"rocket", "stage"}
INTERNAL = {"innertube", "tubecoupler", "centeringring", "bulkhead", "engineblock", "masscomponent", "shockcord"}
NOSE_OR = {"conical": "conical", "ellipsoid": "elliptical", "ogive": "ogive"}
NOSE_RA = {"Conical": "conical", "Conic": "conical", "Tangent Ogive": "ogive", "Ogive": "ogive",
           "Von Karman Ogive": "vonkarman", "LV-Haack": "lvhaack", "Elliptical": "elliptical"}


def xml_root(content):
    """Leia XML/ZIP/GZip com limites de tamanho, profundidade e número de nós."""
    try:
        root = ET.fromstring(design_xml(content))
    except (ET.ParseError, zipfile.BadZipFile, OSError) as exc:
        raise ValueError("Projeto XML inválido: " + str(exc)) from exc
    stack, count = [(root, 0)], 0
    while stack:
        node, depth = stack.pop(); count += 1
        if count > 10000 or depth > 64:
            raise ValueError("Árvore de projeto excede limites de nós/profundidade")
        stack.extend((child, depth+1) for child in node)
    return root


def base_documents(name):
    """Crie apenas o contrato necessário; valores físicos ausentes ficam null.

    Não copia as propriedades ou condições de outro foguete. Métodos numéricos
    opcionais continuam usando os padrões documentados do solver existente.
    """
    vehicle = {"name": name, "status": "imported", "coordinate_system": {"origin": "nose_tip", "longitudinal_axis": "nose_to_tail", "rocketpy_orientation": "nose_to_tail", "axial_position_unit": "m"},
        "geometry": {"total_length": None, "reference_diameter": None},
        "mass_properties": {"method": "manual", "mass_without_motor": None, "center_of_mass_without_motor": None,
                            "inertia": {"I11": None, "I22": None, "I33": None}},
        "drag": {kind: {"source_type": "file", "file": None, "interpolation": "linear", "extrapolation": "forbidden"} for kind in ("power_on", "power_off")},
        "nose": {"enabled": False}, "fin_sets": [], "tails": [], "rail_guides": {"enabled": False},
        "motor_mount": {"enabled": True, "position": None}, "staging": {"enabled": False}, "provenance": {}}
    launch = {"site": {"latitude": None, "longitude": None, "elevation": None},
              "rail": {"length": None, "inclination_deg": None, "heading_deg": None},
              "datetime": {"date": None, "time": None, "timezone": "UTC"}}
    return {"vehicle": vehicle, "motor": {}, "launch": launch, "recovery": {"enabled": False, "devices": []},
            "environment": {"type": "MAGI"}, "simulation": {}}


def recovery_device(name, diameter, cd, event, altitude, lag):
    """Converta diâmetro/CD em área e disparo; não invente atraso ou sensor."""
    trigger = {"type": event}
    if event == "altitude":
        trigger["altitude"] = {"value": altitude, "direction": "descending"}
    return {"id": name, "name": name, "type": "parachute", "enabled": True,
            "aerodynamics": {"drag_coefficient": cd, "reference_area": None if diameter is None else math.pi*diameter**2/4},
            "trigger": trigger, "deployment": {"lag": lag},
            "sampling": {"rate": None}}


def saved_simulation_inventory(root):
    """Indexe referências OpenRocket salvas, separadas de observações reais.

    Mantém nomes, configuração, condições e rótulos originais. O estado
    'uptodate' é a declaração do arquivo, não uma execução independente aqui.
    Séries completas permanecem no arquivo original preservado pelo conversor.
    """
    records = []
    for simulation in root.findall("simulations/simulation"):
        data = simulation.find("flightdata")
        branches = []
        if data is not None:
            for branch in data.findall("databranch"):
                columns = branch.get("types", "").split(",")
                points = branch.findall("datapoint")
                edges = []
                for point in points[:1] + points[-1:] if points else []:
                    values = (point.text or "").split(",")
                    edges.append(dict(zip(columns, values)) if len(columns) == len(values) else None)
                branches.append({"name": branch.get("name"), "columns": columns,
                                 "row_count": len(points), "first_row": edges[0] if edges else None,
                                 "last_row": edges[-1] if edges else None,
                                 "events": [dict(event.attrib) for event in branch.findall("event")]})
        conditions = simulation.find("conditions")
        records.append({"name": simulation.findtext("name"), "configuration_id": simulation.findtext("conditions/configid"),
                        "source_status": simulation.get("status"), "data_origin": "OPENROCKET_SAVED_SIMULATION_NOT_OBSERVATION",
                        "summary": dict(data.attrib) if data is not None else {}, "branches": branches,
                        "conditions_xml": ET.tostring(conditions, encoding="unicode") if conditions is not None else None})
    return records


def openrocket_documents(content, selection=None):
    """Mapeie um .ork: geometria SI, inventário, recuperação e configuração motor.

    Raios automáticos são resolvidos somente por vizinhos explícitos do mesmo
    estágio. Parâmetros armazenados após 'auto' são preservados, não tratados
    como medições. A massa agregada só é usada quando o parser a fecha.
    """
    root = xml_root(content)
    if root.tag != "openrocket" or root.find("rocket") is None:
        raise ValueError("Arquivo não é um projeto OpenRocket")
    rocket = root.find("rocket")
    resolved = deepcopy(root)
    resolutions = []
    for stage in resolved.findall("rocket/subcomponents/stage"):
        external = [e for e in stage.findall("subcomponents/*") if e.tag in {"nosecone", "bodytube", "transition"}]
        for _ in range(len(external)+1):
            changed = False
            for i, part in enumerate(external):
                for field, neighbor, neighbor_field in (("radius", i-1, "aft"), ("foreradius", i-1, "aft"), ("aftradius", i+1, "fore")):
                    element = part.find(field)
                    if element is None or not (element.text or "").strip().startswith("auto") or not 0 <= neighbor < len(external):
                        continue
                    adjacent = external[neighbor]
                    value = numeric(adjacent, "radius") if adjacent.tag == "bodytube" else numeric(adjacent, neighbor_field+"radius")
                    if value is not None and value > 0:
                        element.text = str(value); changed = True
                        resolutions.append({"component": part.findtext("name"), "field": field, "value_m": value, "rule": "adjacent_explicit_radius"})
            if not changed: break
    inventory = parse_openrocket(ET.tostring(resolved, encoding="utf-8"))
    inventory["resolved_xml_sha256"] = inventory.pop("sha256")
    docs = base_documents(inventory["name"])
    default = next((e.get("configid") for e in rocket.findall("motorconfiguration") if e.get("default") == "true"), None)
    chosen = selection or default
    vehicle, recovery = docs["vehicle"], docs["recovery"]
    rows = inventory["components"]["components"]
    elements = list(resolved.find("rocket").iter())
    by_id = {}
    def index_tree(e):
        """Mantenha a mesma ordem pré-ordem do parser de inventário."""
        key = e.findtext("id") or f"ork-{len(by_id):04d}"
        by_id[key] = e
        for child in e.findall("subcomponents/*"): index_tree(child)
    index_tree(resolved.find("rocket"))
    mapped, blockers, assumptions = [], [], []
    stages = rocket.findall("subcomponents/stage")
    if len(stages) != 1:
        blockers.append("staging: múltiplos estágios exigem dinâmica de separação não implementada")
        vehicle["staging"]["enabled"] = True
    lengths, radii, rails = [], [], []
    motor_options = []
    for row in rows:
        e, kind = by_id[row["id"]], row["source_type"]
        start, length = row["start_m"], row["geometry"]["length_m"]
        result, reason = "CONVERTED_GEOMETRY", None
        parent = next((r for r in rows if r["id"] == row["parent_id"]), None)
        parent_e = None if parent is None else by_id[parent["id"]]
        body_radius = numeric(parent_e, "radius") if parent_e is not None else None
        if kind in {"bodytube", "nosecone", "transition"}:
            if start is None or length is None:
                blockers.append(f"{row['id']}: posição/comprimento não resolvido")
            else: lengths.append(start+length)
            for field in ("radius", "aftradius", "foreradius"):
                radius = numeric(e, field)
                if radius is not None: radii.append(radius)
        if kind == "nosecone":
            shape = e.findtext("shape")
            nose_kind = NOSE_OR.get(shape)
            if shape == "haack":
                parameter = numeric(e, "shapeparameter")
                nose_kind = "vonkarman" if parameter == 0 else "lvhaack" if parameter == 1/3 else None
            if vehicle["nose"]["enabled"] or not nose_kind or e.findtext("isflipped", "false") == "true" or (shape == "ogive" and numeric(e, "shapeparameter", 1.) != 1.):
                reason = "múltiplas ogivas, perfil invertido ou parametrização sem equivalente"
            else:
                vehicle["nose"] = {"enabled": True, "name": row["name"], "length": length, "position": start, "type": nose_kind, "base_radius": numeric(e, "aftradius")}
                if vehicle["nose"]["base_radius"] is None: reason = "raio automático da ogiva não resolvido"
        elif kind == "transition":
            if e.findtext("shape") != "conical": reason = "transição curva sem equivalente no builder"
            else: vehicle["tails"].append({"name": row["name"], "enabled": True, "top_radius": numeric(e, "foreradius"), "bottom_radius": numeric(e, "aftradius"), "length": length, "position": start})
        elif kind in FIN_TYPES:
            fin = {"name": row["name"], "enabled": True, "type": FIN_TYPES[kind], "number": numeric(e, "fincount"), "position": start,
                   "root_chord": numeric(e, "rootchord"), "span": numeric(e, "height"), "body_radius": body_radius,
                   # FinSetSaver grava Math.toDegrees(getCantAngle()).
                   "cant_angle_deg": numeric(e, "cant", 0)}
            if kind == "trapezoidfinset": fin.update(tip_chord=numeric(e, "tipchord"), sweep_length=numeric(e, "sweeplength"))
            if kind == "freeformfinset":
                try:
                    fin["shape_points"] = [[float(p.get("x")), float(p.get("y"))] for p in e.findall("finpoints/point")]
                except (TypeError, ValueError):
                    fin["shape_points"] = None
            if fin["number"] is not None and fin["number"].is_integer(): fin["number"] = int(fin["number"])
            if body_radius is None or parent is None or parent["source_type"] != "bodytube": reason = "aletas fora de tubo cilíndrico exigem modelo de interferência específico"
            if numeric(e, "radiusoffset", 0) != 0: reason = "afastamento radial das aletas não representado"
            if (parent_e is not None and e.find("instancecount") is not None and numeric(e, "instancecount") != fin["number"]): reason = "instâncias de aletas divergentes de fincount"
            vehicle["fin_sets"].append(fin)
            assumptions.append(f"{row['id']}: perfil, espessura, filetes e rotação azimutal preservados na origem; lift/CP recalculados pelo RocketPy")
        elif kind == "parachute":
            deployment = deepcopy(e)
            overrides = e.findall("deploymentconfiguration")
            for override in overrides:
                if override.get("configid") != chosen: continue
                for child in override:
                    old = deployment.find(child.tag)
                    if old is not None: deployment.remove(old)
                    deployment.append(deepcopy(child))
            event = deployment.findtext("deployevent")
            device = recovery_device(row["id"], numeric(e, "diameter"), numeric(e, "cd"), event, numeric(deployment, "deployaltitude"), numeric(deployment, "deploydelay"))
            if event == "never": result = "PRESERVED_INACTIVE"
            else:
                recovery["enabled"] = True; recovery["devices"].append(device)
                if event not in {"apogee", "altitude"}: reason = "disparo de recuperação sem equivalente"
                if overrides and chosen is None: reason = "recuperação por configuração precisa de seleção explícita"
        elif kind == "railbutton":
            count = numeric(e, "instancecount", 1)
            sep = numeric(e, "instanceseparation", 0)
            angle = numeric(e, "angleoffset", 0)
            if start is not None and count in (1, 2) and sep is not None:
                rails.extend((start+j*sep, angle) for j in range(int(count)))
            else: reason = "geometria de botões não resolvida"
        elif kind == "launchlug":
            assumptions.append(f"{row['id']}: launch lug preservado; informe posições efetivas de contato na rampa")
            result = "PRESERVED_ONLY"
        elif kind in INTERNAL or kind in ASSEMBLIES:
            result = "MASS_INVENTORY"
        elif kind != "bodytube": reason = "componente sem equivalente implementado"
        if kind not in FIN_TYPES and numeric(e, "instancecount", 1) != 1 and kind != "railbutton": reason = "instâncias não coaxiais/replicadas não representadas"
        if e.findtext("clusterconfiguration", "single") != "single": reason = "cluster de motores não implementado"
        if e.find("overridecd") is not None: reason = "override local de Cd não transferível para curva global"
        if reason:
            blockers.append(f"{row['id']} ({row['name']}): {reason}"); result = "NOT_CONVERTED"
        mapped.append({"id": row["id"], "type": kind, "name": row["name"], "status": result, "reason": reason})
        mount = e.find("motormount")
        if mount is not None:
            for motor in mount.findall("motor"):
                ignition = next((c for c in mount.findall("ignitionconfiguration") if c.get("configid") == motor.get("configid")), mount)
                motor_options.append({"config_id": motor.get("configid"), "designation": motor.findtext("designation"), "manufacturer": motor.findtext("manufacturer"),
                                      "digest": motor.findtext("digest"), "length_m": numeric(motor, "length"),
                                      "mount_aft_m": None if start is None or length is None else start+length+(numeric(mount, "overhang", 0) or 0),
                                      "ignition_event": ignition.findtext("ignitionevent", mount.findtext("ignitionevent")), "ignition_delay_s": numeric(ignition, "ignitiondelay", numeric(mount, "ignitiondelay"))})
    vehicle["geometry"] = {"total_length": max(lengths) if lengths else None, "reference_diameter": 2*max(radii) if radii else None}
    if len(rails) == 2 and rails[0][1] == rails[1][1]:
        positions = sorted(s for s, _ in rails)
        vehicle["rail_guides"] = {"enabled": True, "upper_position": positions[0], "lower_position": positions[1], "angular_position_deg": rails[0][1]}
    elif rails: blockers.append("rail_guides: são necessários dois botões no mesmo azimute")
    if inventory["mass_properties"] is not None:
        vehicle["mass_properties"] = {"method": "manual", **inventory["mass_properties"]}
    selected = [m for m in motor_options if m["config_id"] == chosen] if chosen else motor_options if len(motor_options) == 1 else []
    if len(selected) == 1:
        if selected[0]["ignition_event"] not in {None, "automatic", "launch"} or selected[0]["ignition_delay_s"] not in {None, 0.}:
            blockers.append("motor: ignição atrasada/não convencional não representada")
    elif motor_options: blockers.append("motor: selecione um config_id com exatamente um motor")
    configs = [ET.tostring(e, encoding="unicode") for e in elements if e.tag in {"deploymentconfiguration", "ignitionconfiguration"}]
    if root.find("simulations/simulation/flightdata") is not None:
        assumptions.append("Resultados de simulação OpenRocket preservados; não usados como dados de voo medidos.")
    if any(list(e) for e in root.findall("simulations/simulation/extensions")):
        blockers.append("simulations/extensions: controles/scripts de simulação não são executados pelo conversor")
    return docs, {"source_format": "OpenRocket", "source_version": root.get("version"), "components": mapped,
                  "blockers": blockers, "assumptions": assumptions, "radius_resolutions": resolutions,
                  "inventory": inventory, "motor_options": motor_options, "selected_motor": selected[0] if len(selected) == 1 else None,
                  "configuration_overrides_xml": configs,
                  "selected_configuration_id": chosen,
                  "saved_simulations": saved_simulation_inventory(root),
                  "scientific_equivalence": "NOT_ESTABLISHED"}


def rasaero_documents(content):
    """Converta CDX1 v2; polegadas/ft/lb -> SI, s positivo nariz->cauda.

    Location de aleta é distância da traseira do componente à borda de ataque,
    portanto s_fin = s_parent + L_parent - Location. Peso/CG carregados ficam
    como evidência; nunca são tratados como massa/CG sem motor do RocketPy.
    """
    root = xml_root(content)
    if root.tag != "RASAeroDocument" or root.find("RocketDesign") is None:
        raise ValueError("Arquivo não é um projeto RASAero CDX1")
    if root.findtext("FileVersion") != "2": raise ValueError("Somente CDX1 FileVersion 2 é suportado")
    docs = base_documents("RASAero importado")
    vehicle = docs["vehicle"]
    mapped, blockers, assumptions, ends, radii = [], [], [], [], []
    design = root.find("RocketDesign")
    for i, e in enumerate(design):
        if not list(e): continue  # opções escalares, preservadas no XML
        kind, key = e.tag, f"rasaero-{i:04d}"
        start, length, diameter = (numeric(e, f) for f in ("Location", "Length", "Diameter"))
        reason = None
        if start is not None: start *= INCH
        if length is not None: length *= INCH
        if diameter is not None: diameter *= INCH; radii.append(diameter/2)
        if start is None or length is None: reason = "posição/comprimento ausente"
        else: ends.append(start+length)
        if kind == "NoseCone":
            shape = NOSE_RA.get(e.findtext("Shape"))
            if shape is None or vehicle["nose"]["enabled"]: reason = "perfil de ogiva sem equivalente ou múltiplas ogivas"
            else: vehicle["nose"] = {"enabled": True, "type": shape, "position": start, "length": length, "base_radius": None if diameter is None else diameter/2}
            if numeric(e, "BluntRadius", 0) != 0: reason = "ogiva com ponta romba exige equivalência geométrica específica"
        elif kind in {"Transition", "BoatTail"}:
            rear = numeric(e, "RearDiameter")
            vehicle["tails"].append({"enabled": True, "top_radius": None if diameter is None else diameter/2, "bottom_radius": None if rear is None else rear*INCH/2, "position": start, "length": length})
            if rear is not None: radii.append(rear*INCH/2)
        elif kind == "BodyTube": pass
        else: reason = "componente RASAero sem equivalente: " + kind
        if numeric(e, "BoattailLength", 0) != 0: reason = "boattail interno ao componente exige revisão de geometria"
        if numeric(e, "LaunchShoeArea", 0) != 0: reason = "launch shoe sem modelo equivalente"
        for fin in e.findall("Fin"):
            location, chord, tip, span, sweep = (numeric(fin, f) for f in ("Location", "Chord", "TipChord", "Span", "SweepDistance"))
            count = numeric(fin, "Count")
            count = int(count) if count is not None and count.is_integer() else count
            vehicle["fin_sets"].append({"name": key+" fin", "type": "trapezoidal", "enabled": True, "number": count,
                "position": None if None in (start, length, location) else start+length-location*INCH,
                "body_radius": None if diameter is None else diameter/2,
                "root_chord": None if chord is None else chord*INCH, "tip_chord": None if tip is None else tip*INCH,
                "span": None if span is None else span*INCH, "sweep_length": None if sweep is None else sweep*INCH, "cant_angle_deg": 0.})
            if kind != "BodyTube": reason = "aletas em superfície não cilíndrica exigem modelo específico"
            assumptions.append(f"{key}: perfil {fin.findtext('AirfoilSection')} preservado; lift e CP serão os do RocketPy")
        mapped.append({"id": key, "type": kind, "status": "NOT_CONVERTED" if reason else "CONVERTED_GEOMETRY", "reason": reason})
        if reason: blockers.append(key+": "+reason)
    if design.findtext("UseBooster1", "False").lower() == "true" or design.findtext("UseBooster2", "False").lower() == "true":
        vehicle["staging"]["enabled"] = True; blockers.append("staging: boosters/separação não implementados")
    vehicle["geometry"] = {"total_length": max(ends) if ends else None, "reference_diameter": 2*max(radii) if radii else None}
    launch = root.find("LaunchSite")
    if launch is not None:
        altitude, rod, angle = (numeric(launch, f) for f in ("Altitude", "RodLength", "RodAngle"))
        docs["launch"]["site"]["elevation"] = None if altitude is None else altitude*FOOT
        docs["launch"]["rail"].update(length=None if rod is None else rod*FOOT, inclination_deg=None if angle is None else 90-angle)
        assumptions.append("Vento, pressão e temperatura do LaunchSite preservados; não substituem perfil atmosférico vertical.")
    recovery = root.find("Recovery")
    if recovery is not None:
        for j in (1, 2):
            if recovery.findtext(f"Event{j}", "False").lower() != "true": continue
            diameter, altitude = numeric(recovery, f"Size{j}"), numeric(recovery, f"Altitude{j}")
            event = recovery.findtext(f"EventType{j}", "").lower()
            docs["recovery"]["enabled"] = True
            docs["recovery"]["devices"].append(recovery_device(f"parachute_{j}", None if diameter is None else diameter*INCH, numeric(recovery, f"CD{j}"), event,
                                                               None if altitude is None else altitude*FOOT, None))
            if recovery.findtext(f"DeviceType{j}") != "Parachute": blockers.append(f"recovery_{j}: dispositivo sem equivalente")
            if event not in {"apogee", "altitude"}: blockers.append(f"recovery_{j}: disparo sem equivalente")
    simulations = [{child.tag: child.text for child in sim} for sim in root.findall("SimulationList/Simulation")]
    assumptions.append("SustainerLaunchWt (lb) e SustainerCG (in) incluem motor: não são convertidos em propriedades sem motor sem dados adicionais.")
    return docs, {"source_format": "RASAero", "source_version": "2", "components": mapped, "blockers": blockers,
                  "assumptions": assumptions, "simulations": simulations, "scientific_equivalence": "NOT_ESTABLISHED"}


def merge_explicit(base, supplied):
    """Aplique dados complementares explícitos em cópia, sem alterar entradas."""
    result = deepcopy(base)
    for key, value in supplied.items():
        result[key] = merge_explicit(result.get(key, {}), value) if isinstance(value, dict) and isinstance(result.get(key, {}), dict) else deepcopy(value)
    return result


def import_design(root: Path, source: Path, project_id: str, *, configuration: Path | None = None):
    """Crie um projeto novo, atômico, e relatório de fidelidade; nunca sobrescreva.

    Complemento YAML contém sections (configuração canônica SI), files
    (destino relativo -> arquivo relativo ao complemento) e motor_config_id.
    Somente arquivos explicitamente citados são copiados. O arquivo de origem
    inteiro permanece em sources/. Validação usa os mesmos builders do voo.
    """
    root, source = Path(root).resolve(), Path(source).resolve()
    identifier(project_id)
    projects = contained(root, "Projetos", exists=True)
    if any(p.name.casefold() == project_id.casefold() for p in projects.iterdir()):
        raise FileExistsError("Projeto já existe; escolha outro nome: " + project_id)
    if not source.is_file() or source.stat().st_size > MAX_BYTES:
        raise ValueError("Arquivo de projeto ausente ou maior que 16 MiB")
    content = source.read_bytes()
    supplement = {}
    if configuration is not None:
        configuration = Path(configuration).resolve()
        if configuration.stat().st_size > 2*1024*1024: raise ValueError("Complemento maior que 2 MiB")
        supplement = yaml.safe_load(configuration.read_text(encoding="utf-8"))
        if not isinstance(supplement, dict) or set(supplement)-{"schema_version", "sections", "files", "motor_config_id", "rasaero_aerodynamics"}:
            raise ValueError("Complemento: use schema_version, sections, files, motor_config_id e rasaero_aerodynamics")
        if supplement.get("schema_version") != 1: raise ValueError("Complemento exige schema_version: 1")
    tag = xml_root(content).tag
    if tag == "openrocket": docs, report = openrocket_documents(content, supplement.get("motor_config_id"))
    elif tag == "RASAeroDocument": docs, report = rasaero_documents(content)
    else: raise ValueError("Formato desconhecido: use OpenRocket .ork ou RASAero .CDX1")
    sections = supplement.get("sections", {})
    if not isinstance(sections, dict) or set(sections)-set(docs) or any(not isinstance(v, dict) for v in sections.values()):
        raise ValueError("sections deve conter mapeamentos das configurações conhecidas")
    system = sections.get("vehicle", {}).get("coordinate_system", {})
    if any(system.get(key, expected) != expected for key, expected in docs["vehicle"]["coordinate_system"].items()):
        raise ValueError("A conversão usa origem nose_tip e eixo nose_to_tail; complemento não pode trocar esse referencial")
    docs = merge_explicit(docs, sections)
    # A identidade e o referencial de entrada são parte do contrato do conversor.
    docs["vehicle"]["name"] = project_id
    report.update(source_name=source.name, source_sha256=hashlib.sha256(content).hexdigest(),
                  imported_utc=datetime.now(timezone.utc).isoformat(), supplied_sections=sorted(sections),
                  original_source_preserved=True, converter_version="1.0")
    if configuration is not None: report["configuration_sha256"] = sha256(configuration)
    destination = projects/project_id
    with tempfile.TemporaryDirectory(prefix=".import-", dir=projects) as temporary:
        staging = Path(temporary)/project_id
        (staging/"config").mkdir(parents=True)
        (staging/"sources").mkdir()
        saved_source = "sources/original.ork" if tag == "openrocket" else "sources/original.CDX1"
        (staging/saved_source).write_bytes(content)
        report["source_archive"] = saved_source
        report["copied_files"] = {saved_source: report["source_sha256"]}
        if configuration:
            (staging/"sources/import_configuration.yaml").write_bytes(configuration.read_bytes())
        if tag == "openrocket":
            embedded = import_embedded_motor(content, report.get("selected_motor"), staging)
            report["embedded_motor"] = embedded
            if embedded and not docs["motor"].get("thrust_source"):
                docs["motor"]["thrust_source"] = embedded["thrust_source"]
        files = supplement.get("files", {})
        if not isinstance(files, dict): raise ValueError("files deve ser um mapeamento destino: origem")
        for relative, source_relative in files.items():
            if not isinstance(relative, str) or not isinstance(source_relative, str):
                raise ValueError("files exige caminhos em texto")
            path = Path(relative)
            if not path.parts or path.parts[0] not in {"motors", "aero", "Atmosferas"}: raise ValueError("Copie dados apenas para motors/, aero/ ou Atmosferas/")
            target = contained(staging, relative)
            original = contained(configuration.parent, source_relative, exists=True)
            if not original.is_file() or original.stat().st_size > MAX_BYTES: raise ValueError("Dado complementar inválido/grande: "+str(source_relative))
            target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(original.read_bytes())
            report["copied_files"][relative] = sha256(target)
        if supplement.get("rasaero_aerodynamics") is not None:
            aero = supplement["rasaero_aerodynamics"]
            if not isinstance(aero, dict) or "file" not in aero or "reference_area_m2" not in aero:
                raise ValueError("rasaero_aerodynamics exige file e reference_area_m2")
            if not isinstance(aero["file"], str): raise ValueError("rasaero_aerodynamics.file deve ser caminho em texto")
            path = contained(configuration.parent, aero["file"], exists=True)
            report["aerodynamics"] = import_rasaero_aerodynamics(path, staging, aero)
            docs["vehicle"]["drag"] = {kind: {"source_type": "file", "file": f"aero/imported_{kind}.csv", "interpolation": "linear", "extrapolation": "forbidden"} for kind in ("power_on", "power_off")}
            report["assumptions"].append("Cd(Mach) RASAero usado apenas no Alpha selecionado; CP, lift e momentos continuam calculados pelo RocketPy. Sref precisa coincidir com π Dref²/4.")
            diameter = docs["vehicle"]["geometry"].get("reference_diameter")
            if not isinstance(diameter, (int, float)) or isinstance(diameter, bool) or not math.isfinite(diameter) or diameter <= 0:
                raise ValueError("Sref exige diâmetro de referência positivo e conhecido")
            reference_area = math.pi*diameter**2/4
            if not math.isclose(float(aero["reference_area_m2"]), reference_area, rel_tol=1e-5):
                raise ValueError("Sref do CSV difere da área de referência do RocketPy; conversão de coeficientes não aplicada")
            if report["aerodynamics"]["mach_interval"][0] > 0:
                report["blockers"].append("Cd não cobre Mach zero; declare extend_to_mach_zero explicitamente ou forneça curva com cobertura adequada")
        for key, value in docs.items():
            (staging/"config"/(key+".yaml")).write_text(yaml.safe_dump({"schema_version": 1, key: value}, sort_keys=False, allow_unicode=True), encoding="utf-8")
        if "inventory" in report:
            (staging/"config/components.yaml").write_text(yaml.safe_dump(report["inventory"]["components"], sort_keys=False, allow_unicode=True), encoding="utf-8")
        model = {"stage": "DESIGN", "pending_import": bool(report["blockers"]), "source_format": report["source_format"], "source_sha256": report["source_sha256"]}
        (staging/"config/model.yaml").write_text(yaml.safe_dump({"schema_version": 1, "model": model}), encoding="utf-8")
        from antares_fd.config.check import validate_project
        validation = validate_project(Path(temporary), project_id, direct=True)
        report["validation"] = validation
        report["ready_to_simulate"] = validation["valid"] and not report["blockers"]
        report["status"] = "READY_WITH_DECLARED_ASSUMPTIONS" if report["ready_to_simulate"] else "INCOMPLETE"
        write_json_atomic(report, staging/"sources/conversion.json")
        lines = ["# Conversão de projeto", "", f"Origem: {report['source_format']} / {source.name}", f"Estado: {report['status']}", "",
                 "A geometria convertida não implica equivalência entre os solvers. A fonte completa foi preservada.", "", "## Recursos pendentes", ""]
        lines += ["- "+item for item in report["blockers"]]
        lines += ["- "+i["path"]+": "+i["message"] for i in validation["issues"] if i["severity"] == "error"]
        lines += ["", "## Hipóteses e diferenças", ""] + ["- "+a for a in report["assumptions"]]
        lines += ["", "Consulte sources/conversion.json e config/. Nenhum motor, massa, inércia, perfil atmosférico ou propriedade estrutural ausente foi inventado."]
        (staging/"README.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
        if destination.exists(): raise FileExistsError(str(destination))
        staging.rename(destination)
    return destination, report


def import_rasaero_aerodynamics(source: Path, project: Path, options: dict):
    """Extraia Cd on/off de CSV RASAero no Alpha escolhido, sem médias ocultas.

    Reconhece cabeçalhos Mach, Alpha, CD Power-Off, CD Power-On; aceita vírgula,
    ponto-e-vírgula ou tabulação como separador. Preserva arquivo e Sref declarado.
    Extensão constante até Mach zero exige seleção explícita e é registrada.
    Não converte CSV de trajetória em lei aerodinâmica multidimensional.
    """
    if set(options)-{"file", "alpha_deg", "reference_area_m2", "extend_to_mach_zero"}:
        raise ValueError("Opção desconhecida em rasaero_aerodynamics")
    if source.stat().st_size > MAX_BYTES: raise ValueError("CSV aerodinâmico maior que 16 MiB")
    area = options.get("reference_area_m2")
    if isinstance(area, bool) or not isinstance(area, (int, float)) or not math.isfinite(area) or area <= 0:
        raise ValueError("reference_area_m2 deve ser um número positivo e finito")
    alpha = options.get("alpha_deg", 0.)
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not math.isfinite(alpha):
        raise ValueError("alpha_deg deve ser um número finito")
    alpha = float(alpha)
    if type(options.get("extend_to_mach_zero", False)) is not bool: raise ValueError("extend_to_mach_zero deve ser booleano")
    text = source.read_text(encoding="utf-8-sig")
    if not text.strip(): raise ValueError("CSV RASAero vazio")
    first = text.splitlines()[0]
    delimiter = ";" if ";" in first else "\t" if "\t" in first else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    def normalize(value):
        """Normalize apenas espaços e hífens dos cabeçalhos oficiais."""
        return value.strip().casefold().replace("-", "").replace(" ", "")
    columns = {normalize(name): name for name in (reader.fieldnames or [])}
    if len(columns) != len(reader.fieldnames or []): raise ValueError("CSV RASAero contém cabeçalhos duplicados")
    required = ["mach", "alpha", "cdpoweroff", "cdpoweron"]
    if not all(k in columns for k in required): raise ValueError("CSV RASAero exige Mach, Alpha, CD Power-Off, CD Power-On")
    rows, excluded = [], 0
    for line, row in enumerate(reader, 2):
        try:
            if None in row: raise ValueError("colunas extras")
            values = [float(row[columns[k]].strip().replace(",", ".")) for k in required]
            if not np.isfinite(values).all() or min(values[0], values[2], values[3]) < 0: raise ValueError("valor fora dos limites")
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"CSV RASAero linha {line}: {exc}") from exc
        if not math.isclose(values[1], alpha, abs_tol=1e-8, rel_tol=0): excluded += 1; continue
        rows.append([values[0], values[2], values[3]])
    rows.sort(key=lambda row: row[0])
    if len(rows) < 2 or np.any(np.diff(np.array(rows)[:, 0]) <= 0): raise ValueError("CSV precisa de >= 2 Mach distintos no Alpha selecionado; duplicatas não são promediadas")
    extended = False
    if rows[0][0] > 0 and options.get("extend_to_mach_zero", False):
        rows.insert(0, [0., *rows[0][1:]]); extended = True
    (project/"aero").mkdir(exist_ok=True)
    (project/"sources/rasaero_aerodynamics.csv").write_bytes(source.read_bytes())
    for column, kind in ((1, "power_off"), (2, "power_on")):
        np.savetxt(project/f"aero/imported_{kind}.csv", np.array(rows)[:, [0, column]], delimiter=",", header="Mach,Cd", comments="")
    return {"source_sha256": sha256(source), "alpha_deg": alpha, "excluded_alpha_rows": excluded,
            "mach_interval": [rows[0][0], rows[-1][0]], "reference_area_m2": float(options["reference_area_m2"]),
            "extended_constant_to_mach_zero": extended, "cp_and_lift_imported": False}


def import_embedded_motor(content: bytes, selected: dict | None, project: Path):
    """Leia RSE embutido do motor selecionado; exporte curva, não invente grãos.

    Dados RSE de tempo/empuxo usam s/N. Demais atributos e séries de massa/CG
    ficam preservados no RSE original; não são ajustados a um SolidMotor.
    """
    import re
    if selected is None or not zipfile.is_zipfile(io.BytesIO(content)): return None
    digest = selected.get("digest") or ""
    if not re.fullmatch(r"[a-fA-F0-9]{32,64}", digest): return None
    name = "thrustcurves/"+digest+".rse"
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if name not in archive.namelist(): return None
        if archive.namelist().count(name) != 1: raise ValueError("Motor RSE duplicado no arquivo ORK")
        payload = archive.read(name)
    root = xml_root(payload)
    engines = root.findall("engine-list/engine")
    if len(engines) != 1: raise ValueError("RSE embutido deve identificar exatamente um motor")
    engine = engines[0]
    try:
        points = np.array([[float(p.attrib["t"]), float(p.attrib["f"])] for p in engine.findall("data/eng-data")])
        if (points.ndim != 2 or points.shape[1] != 2 or len(points) < 2 or not np.isfinite(points).all()
                or (points < 0).any() or np.any(np.diff(points[:, 0]) <= 0) or not (points[:, 1] > 0).any()):
            raise ValueError("curva de empuxo inválida")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("RSE embutido inválido: "+str(exc)) from exc
    (project/"motors").mkdir(exist_ok=True)
    (project/"sources/embedded_motor.rse").write_bytes(payload)
    np.savetxt(project/"motors/embedded_thrust.csv", points, delimiter=",", header="Time(s),Thrust(N)", comments="")
    return {"digest": digest, "attributes": dict(engine.attrib), "thrust_source": "motors/embedded_thrust.csv",
            "source_sha256": hashlib.sha256(payload).hexdigest(), "sample_count": len(points),
            "note": "Curva importada; geometria interna, inércia e origem do motor ainda exigem dados explícitos."}
