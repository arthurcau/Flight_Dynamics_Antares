"""Conversão -> builders reais -> voo offline, com referência física congelada."""
import math
from dataclasses import replace
import xml.etree.ElementTree as ET

import numpy as np
import pytest
import yaml

from antares_fd.config import load_project_config
from antares_fd.config.models import ConfigDict
from antares_fd.config.check import validate_project
from antares_fd.config.design_import import import_design
from antares_fd.simulation.orchestrator import execute_scenario


@pytest.mark.parametrize("source_format", ["openrocket", "rasaero"])
def test_converted_design_builds_and_matches_reference_flight(engineering_workspace, source_format):
    """O XML artificial codifica geometria da referência, não dados de um voo real."""
    root = engineering_workspace
    original = root/"Projetos/reference"
    config = load_project_config(original)
    # Reduza o erro do integrador antes de comparar duas geometrias que só
    # diferem por arredondamento da conversão polegada->metro.
    solver = {"rtol": 1e-9, "atol": 1e-10}
    config = replace(config, simulation=ConfigDict(solver))
    vehicle = config.vehicle
    rocket = ET.Element("openrocket", version="1.10", creator="ANTARES TEST ONLY")
    design = ET.SubElement(rocket, "rocket"); ET.SubElement(design, "name").text = "TEST ONLY"
    stage = ET.SubElement(ET.SubElement(design, "subcomponents"), "stage")
    parts = ET.SubElement(stage, "subcomponents")
    def text(parent, key, value):
        """Escreva um escalar da referência no documento artificial."""
        ET.SubElement(parent, key).text = str(value)
    nose = ET.SubElement(parts, "nosecone")
    text(nose, "length", vehicle.nose.length)
    text(nose, "shape", "haack"); text(nose, "shapeparameter", 0)
    text(nose, "aftradius", vehicle.geometry.reference_diameter/2)
    body = ET.SubElement(parts, "bodytube")
    text(body, "length", vehicle.geometry.total_length-vehicle.nose.length)
    text(body, "radius", vehicle.geometry.reference_diameter/2)
    children = ET.SubElement(body, "subcomponents")
    for item in vehicle.fin_sets:
        fin = ET.SubElement(children, "trapezoidfinset")
        ET.SubElement(fin, "axialoffset", method="top").text = str(item.position-vehicle.nose.length)
        for key, value in {"fincount": item.number, "rootchord": item.root_chord, "tipchord": item.tip_chord,
                           "height": item.span, "sweeplength": item.span*math.tan(math.radians(item.sweep_angle_deg)), "cant": 0}.items():
            text(fin, key, value)
    if source_format == "rasaero":
        rocket = ET.Element("RASAeroDocument")
        text(rocket, "FileVersion", 2)
        design = ET.SubElement(rocket, "RocketDesign")
        nose = ET.SubElement(design, "NoseCone")
        for key, value in {"Length": vehicle.nose.length/.0254, "Diameter": vehicle.geometry.reference_diameter/.0254,
                           "Location": 0, "Shape": "Von Karman Ogive", "BluntRadius": 0}.items(): text(nose, key, value)
        body = ET.SubElement(design, "BodyTube")
        for key, value in {"Length": (vehicle.geometry.total_length-vehicle.nose.length)/.0254,
                           "Diameter": vehicle.geometry.reference_diameter/.0254, "Location": vehicle.nose.length/.0254}.items(): text(body, key, value)
        for item in vehicle.fin_sets:
            fin = ET.SubElement(body, "Fin")
            for key, value in {"Count": item.number, "Chord": item.root_chord/.0254, "TipChord": item.tip_chord/.0254,
                               "Span": item.span/.0254, "SweepDistance": item.span*math.tan(math.radians(item.sweep_angle_deg))/.0254,
                               "Location": (vehicle.geometry.total_length-item.position)/.0254}.items(): text(fin, key, value)
    source = root/("artificial_geometry.ork" if source_format == "openrocket" else "artificial_geometry.CDX1")
    source.write_bytes(ET.tostring(rocket))
    # Dados não presentes no design são fornecidos explicitamente; o conversor
    # nunca copia massas ou motor de outro foguete por conta própria.
    raw = lambda name: yaml.safe_load((original/"config"/(name+".yaml")).read_text())[name]
    mass = raw("vehicle")["mass_properties"]
    supplement = {"schema_version": 1, "sections": {
        "vehicle": {"mass_properties": mass, "drag": raw("vehicle")["drag"],
                    "motor_mount": raw("vehicle")["motor_mount"], "rail_guides": raw("vehicle")["rail_guides"]},
        "motor": raw("motor"), "launch": raw("launch"), "recovery": raw("recovery"), "environment": {"type": "standard_atmosphere"}, "simulation": solver},
        "files": {p.relative_to(original).as_posix(): p.relative_to(root).as_posix() for directory in ("motors", "aero") for p in (original/directory).glob("*") if p.is_file()}}
    extra = root/"supplement.yaml"; extra.write_text(yaml.safe_dump(supplement))
    imported, report = import_design(root, source, "converted", configuration=extra)
    assert report["ready_to_simulate"], report["validation"]
    assert validate_project(root, "converted")["valid"]
    converted = load_project_config(imported)
    assert converted.vehicle.geometry == pytest.approx({"total_length": vehicle.geometry.total_length, "reference_diameter": vehicle.geometry.reference_diameter}, abs=1e-12)
    a = execute_scenario(config, original, print_summary=False)
    b = execute_scenario(converted, imported, print_summary=False)
    assert b.apogee == pytest.approx(a.apogee, rel=1e-7)
    assert b.t_final == pytest.approx(a.t_final, rel=1e-7)
    np.testing.assert_allclose([b.rocket.cp_position(m) for m in [0, .5, 1, 2]], [a.rocket.cp_position(m) for m in [0, .5, 1, 2]], atol=1e-12)
    np.testing.assert_allclose([b.rocket.total_mass(t) for t in [0, 1, 10]], [a.rocket.total_mass(t) for t in [0, 1, 10]], atol=1e-12)
