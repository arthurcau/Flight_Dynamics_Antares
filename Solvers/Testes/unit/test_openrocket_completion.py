"""Conversão ORK real com exportação OpenRocket autêntica, sem Java/rede nos testes."""
from pathlib import Path
import json
import shutil

import numpy as np
import pytest
import yaml
from rocketpy import GenericMotor, Tail

from antares_fd.builders import build_motor,build_vehicle
from antares_fd.builders.profile_tail import ProfileTail,StochasticProfileTail
from antares_fd.config import load_project_config
from antares_fd.config.exceptions import ConfigurationError
from antares_fd.config.check import validate_project
from antares_fd.config.design_import import import_design,xml_root
from antares_fd.config.openrocket_completion import complete_openrocket_project,read_native,saved_reference
from antares_fd.config.project import input_files,sha256

ROOT=Path(__file__).resolve().parents[3]
SOURCE=ROOT/'Projetos/neblina_1_ork/sources/original.ork'
NATIVE=Path(__file__).parents[1]/'fixtures/design_import/neblina_native'
CONFIG='9cc4a113-5d49-4cb5-a719-706d82a645ae'


@pytest.fixture
def imported_workspace(engineering_workspace):
    root=engineering_workspace
    selection=root/'selection.yaml'
    selection.write_text(yaml.safe_dump({'schema_version':1,'motor_config_id':CONFIG}))
    import_design(root,SOURCE,'imported',configuration=selection)
    (root/'Projetos/imported/sources/reference_selection.yaml').write_text(selection.read_text())
    return root


def complete(root,**kwargs):
    return complete_openrocket_project(root,'imported',simulation_name='Nominal_experimental',launch_project='reference',engine_export=kwargs.pop('engine_export',NATIVE),**kwargs)


def fingerprints(project):
    return {p.relative_to(project).as_posix():sha256(p) for p in input_files(project)}


def test_real_completion_closes_mass_and_preserves_source(imported_workspace):
    root=imported_workspace;project=root/'Projetos/imported'
    before=sha256(project/'sources/original.ork')
    run=complete(root)
    assert validate_project(root,'imported')['valid']
    assert sha256(project/'sources/original.ork')==before
    cfg=load_project_config(project)
    assert cfg.vehicle.mass_properties.mass_without_motor==pytest.approx(24.725020990919404)
    assert cfg.vehicle.mass_properties.center_of_mass_without_motor==pytest.approx(1.663983946635221)
    assert cfg.motor.type=='generic' and 'grain_density' not in cfg.motor
    assert cfg.motor.burn_time==pytest.approx(8.277)
    assert cfg.simulation.max_time_step==.05
    assert cfg.launch.datetime.status=='planned'
    assert cfg.launch.site.latitude<0
    motor=build_motor(cfg.motor,project);rocket=build_vehicle(cfg.vehicle,motor,project,verbose=False)
    assert isinstance(motor,GenericMotor)
    assert rocket.total_mass(0)==pytest.approx(33.003,abs=.002)
    assert rocket.total_mass(20)==pytest.approx(24.877,abs=.002)
    assert any(isinstance(item.component,ProfileTail) for item in rocket.aerodynamic_surfaces)
    evidence=json.loads((project/'sources/completion.json').read_text())
    assert all(v['pass'] for v in evidence['mass_closure'].values())
    assert evidence['reference']['data_origin']=='OPENROCKET_SAVED_SIMULATION_NOT_OBSERVATION'
    assert evidence['scientific_equivalence']=='NOT_ESTABLISHED'
    assert (run/'inputs/imported/config/motor.yaml').is_file()
    original=yaml.safe_load((run/'inputs/imported/config/motor.yaml').read_text())
    assert original['motor'].get('thrust_source') is None


def test_corrupt_native_data_never_updates_project(imported_workspace,tmp_path):
    project=imported_workspace/'Projetos/imported';before=fingerprints(project)
    export=tmp_path/'corrupt';shutil.copytree(NATIVE,export)
    with (export/'structure.csv').open('a') as stream:stream.write('corrupt\n')
    with pytest.raises(ValueError,match='Hash'):
        complete(imported_workspace,engine_export=export)
    assert fingerprints(project)==before


def test_native_hashes_cannot_hide_wrong_mass(imported_workspace,tmp_path):
    project=imported_workspace/'Projetos/imported';before=fingerprints(project)
    export=tmp_path/'wrong_mass';shutil.copytree(NATIVE,export)
    path=export/'structure.csv';content=path.read_text().splitlines();values=content[1].split(',');values[0]=str(float(values[0])+1)
    path.write_text(content[0]+'\n'+','.join(values)+'\n')
    metadata=json.loads((export/'metadata.json').read_text());metadata['files']['structure.csv']=sha256(path)
    (export/'metadata.json').write_text(json.dumps(metadata))
    with pytest.raises(ValueError,match='Balanço'):
        complete(imported_workspace,engine_export=export)
    assert fingerprints(project)==before


@pytest.mark.parametrize('key,value',[('source_sha256','wrong'),('configuration_id','wrong'),('engine_version','wrong'),('reference_altitude_m',0),('aerodynamic_aoa_rad',.1)])
def test_native_package_has_to_match_case(tmp_path,key,value):
    export=tmp_path/'package';shutil.copytree(NATIVE,export)
    info=json.loads((export/'metadata.json').read_text());info[key]=value
    (export/'metadata.json').write_text(json.dumps(info))
    with pytest.raises(ValueError,match='não corresponde'):
        read_native(export,SOURCE,CONFIG,495)


def test_cache_keeps_pressurization_and_burnout_without_time_shift():
    data=saved_reference(SOURCE,'Nominal_experimental',CONFIG)
    assert data['thrust'][0,0]==0
    assert data['thrust'][-1].tolist()==[8.277,0]
    assert data['thrust'][np.argmax(data['thrust'][:,1]),0]==pytest.approx(2.937)
    assert data['propellant_mass_kg']==pytest.approx(8.126)
    assert data['source_time_step_s']==.05
    assert data['motor_dry_mass_kg']==pytest.approx(.152)


def test_outdated_cache_is_rejected(tmp_path):
    import xml.etree.ElementTree as ET
    root=xml_root(SOURCE.read_bytes())
    sim=next(s for s in root.findall('simulations/simulation') if s.findtext('name')=='Nominal_experimental')
    sim.set('status','outdated')
    source=tmp_path/'outdated.ork';source.write_bytes(ET.tostring(root))
    with pytest.raises(ValueError,match='desatualizado'):
        saved_reference(source,'Nominal_experimental',CONFIG)


def test_generic_motor_and_profile_tail_do_not_require_java(imported_workspace,monkeypatch):
    monkeypatch.setattr(shutil,'which',lambda name:None)
    complete(imported_workspace)
    assert validate_project(imported_workspace,'imported')['valid']


def test_profile_tail_roundtrip_and_monte_carlo_keep_cp():
    reference=Tail(.08,.05,.2,.08)
    points=[[0,.08],[.1,.065],[.2,.05]]
    tail=ProfileTail(.08,.05,.2,.08,cp_local_m=reference.cpz,profile_points=points)
    restored=ProfileTail.from_dict(tail.to_dict())
    sampled=StochasticProfileTail(tail).create_object()
    for item in (restored,sampled):
        assert isinstance(item,ProfileTail)
        assert item.cp==tail.cp
        assert item.profile_points==points
        assert item.clalpha(.3)==pytest.approx(reference.clalpha(.3))


@pytest.mark.parametrize('cp,points',[(.5,[[0,.08],[.1,.065],[.2,.05]]),(.1,[[0,.08],[.2,.065],[.1,.05]])])
def test_profile_tail_rejects_invalid_geometry(cp,points):
    with pytest.raises(ConfigurationError):
        ProfileTail(.08,.05,.2,.08,cp_local_m=cp,profile_points=points)
