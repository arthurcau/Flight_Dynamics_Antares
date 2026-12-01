"""Conversão dimensional e conservação das evidências; não validação de voo."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
import pytest
import yaml

from antares_fd.config.design_import import (
    INCH, FOOT, import_design, openrocket_documents, rasaero_documents,
)
from antares_fd.config.openrocket import design_xml

FIXTURES = Path(__file__).parents[1]/"fixtures/design_import"


@pytest.fixture
def ork():
    """Caso geométrico artificial; os componentes não têm massa inventada."""
    return b'''<openrocket version="1.10"><rocket><name>Teste</name><motorconfiguration configid="chosen" default="true"/><subcomponents><stage><subcomponents>
    <nosecone><id>nose</id><length>0.3</length><shape>conical</shape><aftradius>auto 0.05</aftradius></nosecone>
    <bodytube><id>body</id><length>1.7</length><radius>0.05</radius><thickness>0.002</thickness><subcomponents>
    <trapezoidfinset><id>fins</id><fincount>4</fincount><instancecount>4</instancecount><axialoffset method="bottom">-0.05</axialoffset><rootchord>0.3</rootchord><tipchord>0.1</tipchord><sweeplength>0.12</sweeplength><height>0.15</height><cant>2.5</cant></trapezoidfinset>
    <parachute><id>chute</id><diameter>1.0</diameter><cd>1.5</cd><deployevent>apogee</deployevent><deploydelay>0.2</deploydelay></parachute>
    </subcomponents></bodytube></subcomponents></stage></subcomponents></rocket></openrocket>'''


@pytest.fixture
def cdx():
    """Mesmo foguete em dimensões imperiais explícitas, exemplo artificial."""
    return b'''<RASAeroDocument><FileVersion>2</FileVersion><RocketDesign>
    <NoseCone><Length>10</Length><Diameter>4</Diameter><Location>0</Location><Shape>Conical</Shape><BluntRadius>0</BluntRadius></NoseCone>
    <BodyTube><Length>40</Length><Diameter>4</Diameter><Location>10</Location><Fin><Count>4</Count><Chord>5</Chord><TipChord>2</TipChord><Span>3</Span><SweepDistance>2</SweepDistance><Location>8</Location></Fin></BodyTube>
    </RocketDesign><LaunchSite><RodAngle>10</RodAngle><RodLength>12</RodLength><Altitude>1000</Altitude></LaunchSite>
    <Recovery><Event1>True</Event1><DeviceType1>Parachute</DeviceType1><Size1>30</Size1><CD1>1.5</CD1><EventType1>Altitude</EventType1><Altitude1>500</Altitude1></Recovery>
    <SimulationList><Simulation><SustainerLaunchWt>10</SustainerLaunchWt><SustainerCG>20</SustainerCG></Simulation></SimulationList></RASAeroDocument>'''


def test_ork_si_positions_and_cant_agree_for_xml_zip_gzip(ork):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z: z.writestr("rocket.ork", ork)
    outputs = [openrocket_documents(content) for content in (ork, buffer.getvalue(), gzip.compress(ork))]
    for docs, report in outputs:
        vehicle = docs["vehicle"]
        assert vehicle["geometry"] == {"total_length": 2., "reference_diameter": .1}
        fin = vehicle["fin_sets"][0]
        assert fin["position"] == pytest.approx(1.65)
        assert fin["cant_angle_deg"] == 2.5  # FinSetSaver oficial já grava graus
        assert vehicle["nose"]["base_radius"] == .05
        assert fin["body_radius"] == .05
        assert report["radius_resolutions"]
        assert not report["blockers"]
        assert docs["recovery"]["devices"][0]["aerodynamics"]["reference_area"] == pytest.approx(np.pi/4)
    assert outputs[0] == outputs[1] == outputs[2]


def test_rasaero_units_fin_location_and_loaded_mass_are_correct(cdx):
    docs, report = rasaero_documents(cdx)
    vehicle = docs["vehicle"]
    assert vehicle["geometry"]["total_length"] == pytest.approx(50*INCH)
    assert vehicle["geometry"]["reference_diameter"] == pytest.approx(4*INCH)
    fin = vehicle["fin_sets"][0]
    assert fin["position"] == pytest.approx((10+40-8)*INCH)
    assert fin["sweep_length"] == pytest.approx(2*INCH)
    assert docs["launch"]["rail"]["length"] == pytest.approx(12*FOOT)
    assert docs["launch"]["rail"]["inclination_deg"] == 80
    assert docs["launch"]["site"]["elevation"] == pytest.approx(1000*FOOT)
    device = docs["recovery"]["devices"][0]
    assert device["trigger"]["altitude"]["value"] == pytest.approx(500*FOOT)
    assert device["deployment"]["lag"] is None
    assert vehicle["mass_properties"]["mass_without_motor"] is None
    assert report["simulations"][0]["SustainerLaunchWt"] == "10"


def test_real_official_projects_parse_and_report_unsupported_features():
    docs, report = openrocket_documents((FIXTURES/"openrocket_one_stage.ork").read_bytes())
    assert docs["vehicle"]["geometry"]["total_length"] == pytest.approx(1.1339475998386443)
    assert docs["vehicle"]["geometry"]["reference_diameter"] == pytest.approx(.067056)
    assert docs["vehicle"]["fin_sets"][0]["position"] == pytest.approx(.9752472932634125)
    assert report["selected_motor"]["designation"] == "G80T"
    assert len(docs["recovery"]["devices"]) == 2
    _, report = rasaero_documents((FIXTURES/"openrocket_show_off.CDX1").read_bytes())
    assert any("cilíndrica" in item for item in report["blockers"])
    assert any("boattail" in item for item in report["blockers"])
    assert report["scientific_equivalence"] == "NOT_ESTABLISHED"


@pytest.mark.parametrize("kind", ["podset", "tubefinset", "parallelstage"])
def test_no_component_is_silently_dropped(ork, kind):
    other = ork.replace(b"<parachute>", ("<"+kind+">").encode()).replace(b"</parachute>", ("</"+kind+">").encode())
    _, report = openrocket_documents(other)
    assert any(row["type"] == kind and row["status"] == "NOT_CONVERTED" for row in report["components"])
    assert report["blockers"]


def test_incomplete_import_preserves_source_and_never_invents_mass(tmp_path, ork):
    (tmp_path/"Projetos").mkdir()
    source = tmp_path/"conversion.json"; source.write_bytes(ork)  # nome não pode colidir com o relatório
    destination, report = import_design(tmp_path, source, "novo")
    assert not report["ready_to_simulate"]
    assert report["status"] == "INCOMPLETE"
    assert (destination/"sources/original.ork").read_bytes() == ork
    assert report["source_sha256"] == hashlib.sha256(ork).hexdigest()
    vehicle = yaml.safe_load((destination/"config/vehicle.yaml").read_text())["vehicle"]
    assert vehicle["mass_properties"]["mass_without_motor"] is None
    assert vehicle["motor_mount"]["position"] is None
    assert json.loads((destination/"sources/conversion.json").read_text())["validation"]["valid"] is False
    with pytest.raises(FileExistsError): import_design(tmp_path, source, "NOVO")


@pytest.mark.parametrize("relative", ["../outside", "/tmp/outside", "config/vehicle.yaml", "aero/../../outside", ""])
def test_complement_cannot_write_outside_data_directories(tmp_path, ork, relative):
    (tmp_path/"Projetos").mkdir()
    source = tmp_path/"source.ork"; source.write_bytes(ork)
    extra = tmp_path/"extra.yaml"
    extra.write_text(yaml.safe_dump({"schema_version": 1, "files": {relative: "source.ork"}}))
    with pytest.raises(ValueError): import_design(tmp_path, source, "new", configuration=extra)
    assert list((tmp_path/"Projetos").iterdir()) == []


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_dtd_is_rejected_in_supported_encodings(encoding):
    with pytest.raises(ValueError, match="DTD"):
        design_xml('<!DOCTYPE rocket [<!ENTITY a "mass">]><openrocket/>'.encode(encoding))


def test_rasaero_csv_preserves_data_and_declares_selection(tmp_path, cdx):
    (tmp_path/"Projetos").mkdir()
    source = tmp_path/"rocket.CDX1"; source.write_bytes(cdx)
    csv = tmp_path/"aero.csv"
    csv.write_text("Mach;Alpha;CD Power-Off;CD Power-On\n0,01;0;0,8;0,6\n0,5;0;0,9;0,7\n0,01;2;1,8;1,6\n")
    extra = {"schema_version": 1, "rasaero_aerodynamics": {"file": "aero.csv", "reference_area_m2": np.pi*(4*INCH)**2/4, "extend_to_mach_zero": True}}
    config = tmp_path/"extra.yaml"; config.write_text(yaml.safe_dump(extra))
    project, report = import_design(tmp_path, source, "new", configuration=config)
    np.testing.assert_allclose(np.loadtxt(project/"aero/imported_power_off.csv", delimiter=",", skiprows=1), [[0, .8], [.01, .8], [.5, .9]])
    assert report["aerodynamics"]["excluded_alpha_rows"] == 1
    assert report["aerodynamics"]["extended_constant_to_mach_zero"] is True
    assert (project/"sources/rasaero_aerodynamics.csv").read_bytes() == csv.read_bytes()
    assert report["aerodynamics"]["cp_and_lift_imported"] is False
    extra["rasaero_aerodynamics"]["reference_area_m2"] = 2.
    config.write_text(yaml.safe_dump(extra))
    with pytest.raises(ValueError, match="Sref"):
        import_design(tmp_path, source, "bad_area", configuration=config)
    assert not (tmp_path/"Projetos/bad_area").exists()


def test_motor_configuration_overrides_are_respected(ork):
    override = b'<deploymentconfiguration configid="chosen"><deployevent>altitude</deployevent><deployaltitude>50</deployaltitude><deploydelay>1</deploydelay></deploymentconfiguration>'
    content = ork.replace(b'</parachute>', override+b'</parachute>')
    docs, _ = openrocket_documents(content)
    device = docs["recovery"]["devices"][0]
    assert device["trigger"] == {"type": "altitude", "altitude": {"value": 50., "direction": "descending"}}
    assert device["deployment"]["lag"] == 1


def test_embedded_rse_thrust_is_imported_without_inventing_internal_motor(tmp_path, ork):
    (tmp_path/"Projetos").mkdir()
    mount = b'<motormount><motor configid="chosen"><designation>Test</designation><digest>aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</digest></motor></motormount>'
    content = ork.replace(b'<length>1.7</length>', b'<length>1.7</length>'+mount)
    source = tmp_path/"input.ork"
    rse = b'<engine-database><engine-list><engine code="Test" mfg="TEST"><data><eng-data t="0" f="0"/><eng-data t="1" f="100"/><eng-data t="2" f="0"/></data></engine></engine-list></engine-database>'
    with zipfile.ZipFile(source, "w") as z:
        z.writestr("rocket.ork", content)
        z.writestr("thrustcurves/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.rse", rse)
    project, report = import_design(tmp_path, source, "embedded")
    assert report["embedded_motor"]["sample_count"] == 3
    np.testing.assert_array_equal(np.loadtxt(project/"motors/embedded_thrust.csv", skiprows=1, delimiter=","), [[0,0],[1,100],[2,0]])
    motor = yaml.safe_load((project/"config/motor.yaml").read_text())["motor"]
    assert motor == {"thrust_source": "motors/embedded_thrust.csv"}
    assert report["ready_to_simulate"] is False


def test_freeform_positions_use_root_chord_not_aft_swept_tip(ork):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(ork)
    fin = root.find('.//trapezoidfinset'); fin.tag = 'freeformfinset'
    outline = ET.SubElement(fin, 'finpoints')
    points = [[0., 0.], [.1, .15], [.4, .15], [.3, 0.]]
    for x, y in points: ET.SubElement(outline, 'point', x=str(x), y=str(y))
    docs, report = openrocket_documents(ET.tostring(root))
    converted = docs['vehicle']['fin_sets'][0]
    assert converted['shape_points'] == points
    assert converted['type'] == 'freeform'
    assert converted['position'] == pytest.approx(1.65)  # raiz .3 m, extensão da ponta .4 m
    assert not report['blockers']


def test_converter_cli_exposes_help_and_returns_incomplete_status(tmp_path, ork, capsys):
    from antares_fd.cli import main
    (tmp_path/'Projetos').mkdir()
    source = tmp_path/'source.ork'; source.write_bytes(ork)
    assert main(['--repo-root', str(tmp_path), 'import-rocket', str(source), '--project', 'converted']) == 2
    assert 'INCOMPLETE' in capsys.readouterr().out
    with pytest.raises(SystemExit) as exit_info:
        main(['import-rocket', '--help'])
    assert exit_info.value.code == 0


def test_freeform_is_built_by_official_rocketpy_surface(engineering_workspace):
    from copy import deepcopy
    from antares_fd.builders import build_motor, build_vehicle
    from antares_fd.config import load_project_config
    project = engineering_workspace/'Projetos/reference'
    config = load_project_config(project)
    vehicle = deepcopy(config.vehicle)
    points = [[0., 0.], [.1, .15], [.4, .15], [.3, 0.]]
    vehicle['fin_sets'] = [{'name': 'Freeform test', 'type': 'freeform', 'enabled': True,
                            'number': 4, 'position': 2.3, 'shape_points': points}]
    motor = build_motor(config.motor, project)
    rocket = build_vehicle(vehicle, motor, project, verbose=False)
    surface = list(rocket.aerodynamic_surfaces)[-1][0]
    assert type(surface).__name__ == 'FreeFormFins'
    np.testing.assert_allclose(surface.shape_points, points)
    assert np.isfinite(rocket.cp_position(.5))


def test_low_mach_extension_is_never_implicit(tmp_path, cdx):
    (tmp_path/'Projetos').mkdir()
    source = tmp_path/'input.CDX1'; source.write_bytes(cdx)
    (tmp_path/'aero.csv').write_text('Mach,Alpha,CD Power-Off,CD Power-On\n0.01,0,0.8,0.6\n0.5,0,0.9,0.7\n')
    extra = {'schema_version': 1, 'rasaero_aerodynamics': {'file': 'aero.csv', 'reference_area_m2': np.pi*(4*INCH)**2/4}}
    configuration = tmp_path/'extra.yaml'; configuration.write_text(yaml.safe_dump(extra))
    project, report = import_design(tmp_path, source, 'low_mach', configuration=configuration)
    assert report['aerodynamics']['extended_constant_to_mach_zero'] is False
    assert report['aerodynamics']['mach_interval'][0] == .01
    assert any('Mach zero' in b for b in report['blockers'])
    assert yaml.safe_load((project/'config/model.yaml').read_text())['model']['pending_import']


@pytest.mark.parametrize('contents', ['', 'Mach,Alpha,CD Power-Off,CD Power-On,Mach\n0,0,.8,.6,0\n'])
def test_bad_aerodynamic_headers_are_rejected(tmp_path, contents):
    from antares_fd.config.design_import import import_rasaero_aerodynamics
    source = tmp_path/'bad.csv'; source.write_text(contents)
    with pytest.raises(ValueError, match='vazio|duplicados'):
        import_rasaero_aerodynamics(source, tmp_path, {'reference_area_m2': .01})


def test_attached_fin_overhang_does_not_move_following_tail(ork):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(ork)
    fin = root.find('.//trapezoidfinset')
    fin.find('axialoffset').text = '0.11'  # trailing edge 0.11 m behind body
    stage = root.find('.//stage/subcomponents')
    tail = ET.SubElement(stage, 'transition')
    for key, value in {'id': 'tail', 'length': '.2', 'shape': 'conical', 'foreradius': '.05', 'aftradius': '.03'}.items():
        ET.SubElement(tail, key).text = value
    docs, _ = openrocket_documents(ET.tostring(root))
    assert docs['vehicle']['fin_sets'][0]['position'] == pytest.approx(1.81)
    assert docs['vehicle']['tails'][0]['position'] == pytest.approx(2.)
    assert docs['vehicle']['geometry']['total_length'] == pytest.approx(2.2)


def test_middle_railbutton_with_negative_instance_separation(ork):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(ork)
    children = root.find('.//bodytube/subcomponents')
    button = ET.SubElement(children, 'railbutton')
    for key, value in {'id': 'buttons', 'instancecount': '2', 'instanceseparation': '-.8', 'angleoffset': '45', 'outerdiameter': '.01', 'height': '.01'}.items():
        ET.SubElement(button, key).text = value
    ET.SubElement(button, 'axialoffset', method='middle').text = '.27'
    docs, report = openrocket_documents(ET.tostring(root))
    guides = docs['vehicle']['rail_guides']
    assert guides['enabled']
    assert guides['upper_position'] == pytest.approx(.3+1.7/2+.27-.8)
    assert guides['lower_position'] == pytest.approx(.3+1.7/2+.27)
    assert guides['angular_position_deg'] == 45
    assert not report['blockers']


def test_real_neblina_design_positions_and_saved_simulations():
    source = Path(__file__).resolve().parents[3]/'Neblina_v1.9.2.ork'
    docs, report = openrocket_documents(source.read_bytes())
    assert len(report['components']) == 53
    assert docs['vehicle']['geometry']['total_length'] == pytest.approx(2.92)
    assert docs['vehicle']['geometry']['reference_diameter'] == pytest.approx(.1555)
    assert docs['vehicle']['fin_sets'][0]['position'] == pytest.approx(2.522)
    assert docs['vehicle']['rail_guides']['upper_position'] == pytest.approx(1.8755)
    assert docs['vehicle']['rail_guides']['lower_position'] == pytest.approx(2.6755)
    assert len(report['blockers']) == 1
    assert 'Tail cone' in report['blockers'][0]
    assert docs['recovery']['enabled'] is False
    assert report['selected_motor']['designation'] == 'Yaripo_teste__est_2'
    assert len(report['saved_simulations']) == 8
    nominal = next(s for s in report['saved_simulations'] if s['name'] == 'Nominal Flight')
    assert nominal['data_origin'] == 'OPENROCKET_SAVED_SIMULATION_NOT_OBSERVATION'
    assert nominal['summary']['maxaltitude'] == '3343.275'
    assert nominal['branches'][0]['row_count'] == 956
    _, nominal_report = openrocket_documents(source.read_bytes(), selection=nominal['configuration_id'])
    assert nominal_report['selected_motor']['designation'] == 'Yaripo_2.1'
    nominal_docs, _ = openrocket_documents(source.read_bytes(), selection=nominal['configuration_id'])
    assert len(nominal_docs['recovery']['devices']) == 2
