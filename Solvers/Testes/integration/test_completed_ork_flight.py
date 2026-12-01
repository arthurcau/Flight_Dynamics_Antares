"""Execute RocketPy real no ORK concluído; ISA explícita, sem validação de voo real."""
from pathlib import Path
import dataclasses
import json

import pytest
import yaml

from antares_fd import cli
from antares_fd.config import load_project_config
from antares_fd.config.design_import import import_design
from antares_fd.config.models import ConfigDict
from antares_fd.config.openrocket_completion import complete_openrocket_project
from antares_fd.simulation.orchestrator import execute_scenario

ROOT=Path(__file__).resolve().parents[3]
NATIVE=Path(__file__).parents[1]/'fixtures/design_import/neblina_native'


@pytest.fixture
def completed_ork(engineering_workspace):
    root=engineering_workspace;selection=root/'selection.yaml'
    selection.write_text('schema_version: 1\nmotor_config_id: 9cc4a113-5d49-4cb5-a719-706d82a645ae\n')
    project,_=import_design(root,ROOT/'Projetos/neblina_1_ork/sources/original.ork','completed',configuration=selection)
    (project/'sources/reference_selection.yaml').write_text(selection.read_text())
    complete_openrocket_project(root,'completed',simulation_name='Nominal_experimental',launch_project='reference',engine_export=NATIVE)
    (project/'config/environment.yaml').write_text('schema_version: 1\nenvironment:\n  type: standard_atmosphere\n')
    return root,project


def test_completed_flight_leaves_rail_and_converges(completed_ork):
    root,project=completed_ork;cfg=load_project_config(project)
    first=execute_scenario(cfg,project,print_summary=False)
    second=execute_scenario(cfg,project,print_summary=False)
    assert first.apogee-first.env.elevation>3000
    assert 1<first.out_of_rail_time<4
    assert 100<first.t_final<200
    assert first.apogee==pytest.approx(second.apogee,abs=1e-7)
    refined=dataclasses.replace(cfg,simulation=ConfigDict(max_time_step=.025,max_time=1200))
    fine=execute_scenario(refined,project,print_summary=False)
    assert abs(first.apogee-fine.apogee)<2


def test_completed_ork_monte_carlo_supports_generic_motor_and_curved_tail(completed_ork):
    root,project=completed_ork
    assert cli.main(['--repo-root',str(root),'mc','completed','--profile','debug','--samples','2','--workers','1'])==0
    campaign=next(p for p in (project/'Resultados').iterdir() if (p/'manifest.json').is_file())
    info=json.loads((campaign/'manifest.json').read_text())
    assert info['status'] in {'COMPLETE','COMPLETE_NOT_CONVERGED'}
    import pandas as pd
    outputs=pd.read_parquet(campaign/'scenarios/nominal/outputs.parquet')
    assert len(outputs)==2
    assert (outputs['apogee_agl']>3000).all()
