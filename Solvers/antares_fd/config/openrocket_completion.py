"""Conclua uma importação ORK usando cálculo nativo e a referência salva escolhida.

O motor Java é necessário somente na extração. Perfis e agregados exportados são
arquivos portáteis, com hashes; as simulações seguintes usam apenas RocketPy.
Uma trajetória salva fornece empuxo/massa amostrados, nunca observações de voo.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import uuid
import zipfile

import numpy as np
import yaml

from antares_fd.config.check import validate_project
from antares_fd.config.design_import import openrocket_documents, xml_root
from antares_fd.config.project import contained, input_files, project_path, sha256, snapshot_inputs
from antares_fd.storage import write_json_atomic


ENGINE_FILES = ('structure.csv','aerodynamics.csv','surfaces.csv','loader_warnings.txt')


def export_native(source: Path, configuration_id: str, jar: Path, output: Path, *, elevation_m: float):
    """Execute somente leitura/cálculo OpenRocket 24.12, com memória e tempo limitados.

    Não baixa Java/JAR nem instala dependências. Preferences são isoladas na run.
    Java 17+ precisa oferecer source-file mode/jdk.compiler. Scripts/extensões da
    simulação não são executados. O arquivo original nunca é salvo pelo Java.
    """
    jar = jar.resolve()
    if not jar.is_file():
        raise FileNotFoundError('Informe o JAR oficial do OpenRocket: '+str(jar))
    with zipfile.ZipFile(jar) as archive:
        manifest = archive.read('META-INF/MANIFEST.MF').decode('utf-8')
    if 'Implementation-Version: 24.12' not in manifest:
        raise ValueError('A ponte foi verificada com OpenRocket 24.12; outra versão exige validação da API.')
    java = shutil.which('java')
    if java is None:
        raise ValueError('Java ausente. Use Java com source-file mode ou --engine-export já produzido.')
    output.mkdir(parents=True,exist_ok=False)
    bridge = Path(__file__).with_name('OpenRocketExport.java')
    command = [java,'-Xmx768m','-Djava.awt.headless=true',
               '-Djava.util.prefs.userRoot='+str(output/'preferences'),
               '--class-path',str(jar),str(bridge),str(source),configuration_id,str(output),str(elevation_m)]
    log = output/'engine.log'
    with log.open('w',encoding='utf-8') as stream:
        code = subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT,timeout=180,check=False).returncode
    if code:
        raise ValueError('OpenRocket não concluiu a extração: '+log.read_text(encoding='utf-8',errors='replace')[-2500:])
    names = list(ENGINE_FILES)+[p.name for p in sorted(output.glob('shape_*.csv'))]
    record = {'schema_version':1,'engine':'OpenRocket','engine_version':'24.12',
              'source_sha256':sha256(source),'configuration_id':configuration_id,
              'jar_sha256':sha256(jar),'bridge_sha256':sha256(bridge),
              'reference_altitude_m':float(elevation_m),'aerodynamic_aoa_rad':0.,
              'aerodynamic_reference':'OpenRocket ExtendedISAModel at the declared reference altitude',
              'command':command,'processed_utc':datetime.now(timezone.utc).isoformat(),
              'files':{name:sha256(output/name) for name in names}}
    write_json_atomic(record,output/'metadata.json')
    return output


def read_native(directory: Path, source: Path, config_id: str, elevation_m: float):
    """Verifique identidade e integridade de um pacote nativo antes de reutilizá-lo."""
    metadata = json.loads(contained(directory,'metadata.json',exists=True).read_text(encoding='utf-8'))
    if (metadata.get('schema_version')!=1 or metadata.get('engine')!='OpenRocket'
            or metadata.get('engine_version')!='24.12' or metadata.get('source_sha256')!=sha256(source)
            or metadata.get('configuration_id')!=config_id
            or not math.isclose(metadata.get('reference_altitude_m',float('nan')),elevation_m,abs_tol=1e-9)
            or metadata.get('aerodynamic_aoa_rad')!=0):
        raise ValueError('Exportação nativa não corresponde ao arquivo, configuração ou estado de referência solicitado.')
    for name in ENGINE_FILES:
        if name not in metadata.get('files',{}):
            raise ValueError('Pacote nativo incompleto: '+name)
    for name,digest in metadata['files'].items():
        if not (name in ENGINE_FILES or name.startswith('shape_') and name.endswith('.csv')):
            raise ValueError('Arquivo nativo não autorizado: '+name)
        if sha256(contained(directory,name,exists=True))!=digest:
            raise ValueError('Hash nativo incorreto: '+name)
    return metadata


def read_csv(path):
    """Leia um pequeno CSV científico como registros, sem aceitar arquivos enormes."""
    if path.stat().st_size>16*1024*1024:
        raise ValueError('CSV de conversão excede 16 MiB')
    with path.open(encoding='utf-8',newline='') as stream:
        return list(csv.DictReader(stream))


def saved_reference(source: Path, name: str, config_id: str):
    """Leia uma simulação uptodate de um estágio e extraia empuxo/massa em SI.

    Preserva o tempo de ignição do cache, inclusive pressurização antes do liftoff.
    O ponto de burnout usa o evento explícito e empuxo zero. Não desloca o .eng
    candidato nem apresenta amostras do cache como aquisição direta do ensaio.
    """
    root = xml_root(source.read_bytes())
    matches = [s for s in root.findall('simulations/simulation') if s.findtext('name')==name and s.findtext('conditions/configid')==config_id]
    if len(matches)!=1:
        raise ValueError('Selecione uma única simulação salva que corresponda ao motor: '+name)
    simulation = matches[0]
    if simulation.get('status')!='uptodate':
        raise ValueError('Cache desatualizado não pode fechar as propriedades da montagem atual.')
    branches = simulation.findall('flightdata/databranch')
    if len(branches)!=1:
        raise ValueError('A conclusão automática requer um estágio e uma única trajetória salva.')
    branch = branches[0]
    columns = branch.get('types','').split(',')
    required = ('Time','Thrust','Motor mass','Mass','CG location','Longitudinal moment of inertia','Rotational moment of inertia')
    if not set(required)<=set(columns):
        raise ValueError('Cache incompleto; faltam colunas de empuxo e propriedades de massa.')
    values = np.array([[float(v) for v in p.text.split(',')] for p in branch.findall('datapoint')])
    data = {key:values[:,columns.index(key)] for key in required}
    time = data['Time']
    if len(time)<3 or not all(np.isfinite(v).all() for v in data.values()) or np.any(np.diff(time)<=0) or abs(time[0])>1e-9:
        raise ValueError('Cache precisa de tempo crescente desde ignição t=0 e valores finitos.')
    burnout = [float(e.get('time')) for e in branch.findall('event') if e.get('type')=='burnout']
    if len(burnout)!=1 or not 0<burnout[0]<time[-1]:
        raise ValueError('Cache não identifica um único burnout dentro da trajetória.')
    burn = burnout[0]
    after = time>burn+1e-6
    dry = float(np.median(data['Motor mass'][after]))
    wet = float(data['Motor mass'][0]);propellant = wet-dry
    if dry<0 or propellant<=0 or np.ptp(data['Motor mass'][after])>0.002:
        raise ValueError('Massas inicial/final do motor não fecham.')
    before = time<burn
    thrust = np.c_[time[before],data['Thrust'][before]]
    thrust = np.vstack([thrust,[burn,0.]])
    if np.any(thrust[:,1]<0) or np.trapezoid(thrust[:,1],thrust[:,0])<=0:
        raise ValueError('Empuxo do cache inválido')
    motor = root.find(f'.//motor[@configid="{config_id}"]')
    if motor is None:
        raise ValueError('Descritor do motor selecionado ausente')
    dimensions = {field:float(motor.findtext(field)) for field in ('length','diameter')}
    timestep=float(simulation.findtext('conditions/timestep'))
    maximum_time=float(simulation.findtext('conditions/maxtime'))
    if not np.isfinite([timestep,maximum_time]).all() or not 0<timestep<maximum_time:
        raise ValueError('Cache exige limites de tempo numéricos explícitos e válidos')
    return {'name':name,'config_id':config_id,'data_origin':'OPENROCKET_SAVED_SIMULATION_NOT_OBSERVATION',
            'source_status':simulation.get('status'),'burn_time_s':burn,'motor_dry_mass_kg':dry,
            'motor_wet_mass_kg':wet,'propellant_mass_kg':propellant,'dimensions':dimensions,
            'thrust':thrust,'mass_reference':{key:data[key] for key in required if key!='Thrust'},
            'source_time_step_s':timestep,'source_max_time_s':maximum_time,
            'cached_summary':dict(simulation.find('flightdata').attrib),
            'cached_conditions_xml':__import__('xml.etree.ElementTree',fromlist=['tostring']).tostring(simulation.find('conditions'),encoding='unicode')}


def apply_reference(docs, report, reference, native, native_dir, launch, sampling_rate):
    """Feche os YAMLs por dados nativos e hipótese genérica explícita de inércia."""
    rows = read_csv(native_dir/'structure.csv')
    if len(rows)!=1:
        raise ValueError('Agregado estrutural nativo inválido')
    structure = {key:float(value) for key,value in rows[0].items()}
    if not all(math.isfinite(v) for v in structure.values()) or min(structure.values())<=0:
        raise ValueError('Massa/tensor nativo inválido')
    vehicle = docs['vehicle']
    vehicle['mass_properties'] = {'method':'manual','mass_without_motor':structure['mass_kg'],
        'center_of_mass_without_motor':structure['cg_m'],
        'inertia':{key:structure[key+'_kgm2'] for key in ('I11','I22','I33')}}
    vehicle['provenance'] = {key:{'type':'CALCULATED','source':'sources/engine_export/metadata.json',
                                'notes':'OpenRocket 24.12; agregado estrutural sem motor/propelente; não é pesagem do voo.'}
                             for key in ('mass','center_of_mass','inertia','aerodynamics')}
    selected = report['selected_motor'];length=reference['dimensions']['length'];radius=reference['dimensions']['diameter']/2
    if not np.isfinite([length,radius]).all() or min(length,radius)<=0:
        raise ValueError('Dimensões do motor inválidas')
    dry=reference['motor_dry_mass_kg']
    docs['motor'] = {'type':'generic','thrust_source':'motors/openrocket_cached_thrust.csv',
        'burn_time':reference['burn_time_s'],'chamber_radius':radius,'chamber_height':length,
        'chamber_position':length/2,'propellant_initial_mass':reference['propellant_mass_kg'],
        'dry_mass':dry,'dry_inertia':[dry*(3*radius**2+length**2)/12]*2+[dry*radius**2/2],
        'center_of_dry_mass_position':length/2,'nozzle_position':length,'nozzle_radius':0.,
        'coordinate_system_orientation':'combustion_chamber_to_nozzle','interpolation_method':'linear',
        'reference':{'configuration_id':reference['config_id'],'simulation_name':reference['name'],
                     'data_origin':reference['data_origin'],'evidence':'sources/completion.json'},
        'assumptions':['Inércias de motor/propelente usam cilindro uniforme com envelope do motor OpenRocket.',
                       'nozzle_radius=0 é parâmetro desativado: não há correção de empuxo por pressão de saída.',
                       'Massa seca é o resíduo da tabela de motor; a carcaça modelada como componente já está na estrutura.']}
    vehicle['motor_mount']['position'] = selected['mount_aft_m']-length
    if vehicle['motor_mount']['position']<0:
        raise ValueError('Montagem do motor fora do foguete')
    surfaces = {r['id']:r for r in read_csv(native_dir/'surfaces.csv')}
    component_rows = report['inventory']['components']['components']
    curved = [row for row in component_rows if row['source_type']=='transition']
    resolved = set()
    for row in curved:
        key=row['id'];surface=surfaces.get(key);filename='shape_'+key+'.csv'
        if surface is None or filename not in native['files']:
            raise ValueError('Transição sem cálculo nativo: '+row['name'])
        points=np.array([[float(p['x_local_m']),float(p['radius_m'])] for p in read_csv(native_dir/filename)])
        cp=float(surface['cp_m'])-row['start_m']
        top,bottom=points[0,1],points[-1,1];body_radius=vehicle['geometry']['reference_diameter']/2
        cna=2*((bottom/body_radius)**2-(top/body_radius)**2)
        if not math.isclose(cna,float(surface['cna_per_rad']),rel_tol=1e-6,abs_tol=1e-6):
            raise ValueError('Declive da transição não equivale ao modelo de superfície importado')
        vehicle['tails']=[t for t in vehicle['tails'] if t.get('name')!=row['name']]
        vehicle['tails'].append({'name':row['name'],'type':'profile','enabled':True,'top_radius':float(top),
            'bottom_radius':float(bottom),'length':float(points[-1,0]),'position':row['start_m'],
            'cp_local_m':cp,'profile_points':points.tolist(),'source':'sources/engine_export/'+filename})
        resolved.add(key)
    report['blockers']=[b for b in report['blockers'] if not any(b.startswith(k+' ') for k in resolved)]
    for item in report['components']:
        if item['id'] in resolved:
            item.update(status='CONVERTED_PROFILE_WITH_NATIVE_CP',reason=None)
    if report['blockers']:
        raise ValueError('Recursos ainda sem representação: '+'; '.join(report['blockers']))
    for device in docs['recovery']['devices']:
        device['sampling']['rate']=float(sampling_rate)
        device['sampling']['provenance']='ASSUMED_NUMERICAL: frequência de avaliação do disparo, não taxa medida da aviônica.'
    docs['launch']=launch
    # Um passo ilimitado pode saltar toda a curva enquanto o foguete está
    # parado na rampa. Preserve o limite numérico declarado no OpenRocket.
    docs['simulation'].update(max_time_step=reference['source_time_step_s'],max_time=reference['source_max_time_s'])
    vehicle['drag']={key:{'source_type':'file','file':'aero/openrocket_drag.csv','interpolation':'linear','extrapolation':'forbidden'} for key in ('power_on','power_off')}
    return structure


def complete_openrocket_project(root: Path, project_id: str, *, simulation_name: str,
                                launch_project: str, jar: Path|None=None, engine_export: Path|None=None,
                                sampling_rate: float=100):
    """Prepare/valide a conversão e só então atualize arquivos, com backup e rollback.

    Exige escolha de simulação e referência de lançamento. O importador não
    transforma lançamento planejado em observado. Não usa o .eng inconsistente;
    a curva é extraída da simulação salva explicitamente selecionada.
    """
    from antares_fd.config import load_project_config
    from antares_fd.builders import build_motor,build_vehicle
    root=Path(root).resolve();project=project_path(root,project_id)
    if (jar is None)==(engine_export is None):
        raise ValueError('Escolha --jar ou --engine-export')
    if isinstance(sampling_rate,bool) or not math.isfinite(sampling_rate) or not 0<sampling_rate<=10000:
        raise ValueError('sampling_rate deve estar entre 0 e 10000 Hz')
    source=contained(project,'sources/original.ork',exists=True)
    selection=project/'sources/reference_selection.yaml'
    config_id=(yaml.safe_load(selection.read_text(encoding='utf-8')) or {}).get('motor_config_id') if selection.is_file() else None
    docs,report=openrocket_documents(source.read_bytes(),selection=config_id)
    config_id=report['selected_configuration_id']
    if not report.get('selected_motor'):
        raise ValueError('Selecione primeiro uma configuração com exatamente um motor')
    reference=saved_reference(source,simulation_name,config_id)
    launch_source=project_path(root,launch_project)/'config/launch.yaml'
    launch_document=yaml.safe_load(launch_source.read_text(encoding='utf-8'))
    launch=launch_document.get('launch',launch_document)
    elevation=float(launch['site']['elevation'])
    run=project/'Resultados'/('conversao_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6])
    run.mkdir(parents=True,exist_ok=False)
    record={'status':'RUNNING','project':project.name,'source_sha256':sha256(source),'simulation':simulation_name,
            'launch_reference_project':launch_project,'launch_reference_sha256':sha256(launch_source)}
    write_json_atomic(record,run/'completion_run.json')
    original=run/'inputs'/project.name
    before=snapshot_inputs(project,original)
    prepared=run/'prepared'/project.name
    shutil.copytree(original,prepared)
    try:
        if jar is not None:
            native_dir=export_native(source,config_id,jar,run/'engine_export',elevation_m=elevation)
        else:
            native_dir=Path(engine_export).resolve()
        native=read_native(native_dir,source,config_id,elevation)
        target=prepared/'sources/engine_export'
        if target.exists(): shutil.rmtree(target)
        target.mkdir(parents=True)
        for name in [*native['files'],'metadata.json']:
            shutil.copy2(native_dir/name,target/name)
        structure=apply_reference(docs,report,reference,native,native_dir,launch,sampling_rate)
        (prepared/'motors').mkdir(exist_ok=True);(prepared/'aero').mkdir(exist_ok=True)
        np.savetxt(prepared/'motors/openrocket_cached_thrust.csv',reference['thrust'],delimiter=',',header='time_s,thrust_n',comments='',fmt='%.17g')
        aero=read_csv(native_dir/'aerodynamics.csv')
        curve=np.array([[float(r['mach']),float(r['cd'])] for r in aero])
        if (len(curve)<2 or not np.isfinite(curve).all() or np.any(curve<0) or np.any(np.diff(curve[:,0])<=0)
                or any(not math.isclose(float(r['reference_area_m2']),math.pi*docs['vehicle']['geometry']['reference_diameter']**2/4,rel_tol=1e-8) for r in aero)):
            raise ValueError('Curva aerodinâmica nativa inválida ou com área de referência incompatível')
        np.savetxt(prepared/'aero/openrocket_drag.csv',curve,delimiter=',',header='Mach,Cd',comments='',fmt='%.17g')
        for key,value in docs.items():
            (prepared/'config'/(key+'.yaml')).write_text(yaml.safe_dump({'schema_version':1,key:value},allow_unicode=True,sort_keys=False),encoding='utf-8')
        old_model=yaml.safe_load((original/'config/model.yaml').read_text(encoding='utf-8'))
        model=old_model.get('model',{})
        model.update(pending_import=False,simulation_readiness='READY_WITH_DECLARED_ASSUMPTIONS',
                     validation_status='REFERENCE_ONLY',flight_validation_status='PENDING_REAL_FLIGHT_METADATA',
                     completion_evidence='sources/completion.json')
        (prepared/'config/model.yaml').write_text(yaml.safe_dump({'schema_version':1,'model':model},allow_unicode=True,sort_keys=False),encoding='utf-8')
        validation=validate_project(prepared.parent,prepared.name,direct=True)
        if not validation['valid']:
            raise ValueError('Entradas preparadas inválidas: '+json.dumps(validation['issues'],ensure_ascii=False))
        parsed=load_project_config(prepared);motor=build_motor(parsed.motor,prepared);rocket=build_vehicle(parsed.vehicle,motor,prepared,verbose=False)
        observed=reference['mass_reference']
        checks={}
        # RocketPy fornece I sobre o CG seco; OpenRocket salva sobre o CG instantâneo.
        transverse_com = rocket.I_11(0)-rocket.total_mass(0)*(rocket.center_of_mass(0)-rocket.center_of_dry_mass_position)**2
        for key,actual,tolerance in [('Mass',rocket.total_mass(0),.002),('CG location',rocket.center_of_mass(0),.0015),
                                     ('Longitudinal moment of inertia',transverse_com,.01),('Rotational moment of inertia',rocket.I_33(0),.002)]:
            expected=float(observed[key][0]);difference=float(actual-expected)
            checks[key]={'cached_value':expected,'converted_value':float(actual),'difference':difference,'absolute_tolerance':tolerance,'pass':abs(difference)<=tolerance}
        if not all(row['pass'] for row in checks.values()):
            raise ValueError('Balanço de massa/CG/inércias não fecha com a referência salva: '+json.dumps(checks))
        cached_motor=observed['Motor mass'];time=observed['Time']
        error=float(np.max(np.abs(motor.total_mass(time)-cached_motor)))
        if error>.015:
            raise ValueError(f'Consumo de massa difere do cache em {error} kg; reveja a curva salva.')
        completion={'schema_version':1,**record,'status':'READY_WITH_DECLARED_ASSUMPTIONS','engine':native,
                    'reference':{k:v for k,v in reference.items() if k not in {'thrust','mass_reference'}},
                    'structure':structure,'mass_closure':checks,'motor_mass_max_difference_kg':error,
                    'launch_status':launch.get('datetime',{}).get('status','UNCONFIRMED'),
                    'sampling_rate_hz':float(sampling_rate),'sampling_origin':'ASSUMED_NUMERICAL',
                    'aerodynamics':{'aoa_rad':0,'mach_interval':curve[[0,-1],0].tolist(),
                        'reference_altitude_m':elevation,'power_on_equals_power_off':True,
                        'limitations':'Cd(Mach) em um estado ISA de referência, sem Reynolds/altitude variáveis nem correção de pluma.'},
                    'remaining_flight_metadata':['Data/hora real do voo','Rampa real e incertezas','Equivalência do ensaio com o motor voado','Incertezas físicas dos componentes/recuperação'],
                    'scientific_equivalence':'NOT_ESTABLISHED','original_import_record':'inputs/'+project.name+'/sources/conversion.json'}
        write_json_atomic(completion,prepared/'sources/completion.json')
        prior_report=json.loads((original/'sources/conversion.json').read_text(encoding='utf-8'))
        prior_report.update(blockers=report['blockers'],components=report['components'],validation=validation,
                            ready_to_simulate=True,status='READY_WITH_DECLARED_ASSUMPTIONS',completion='sources/completion.json')
        write_json_atomic(prior_report,prepared/'sources/conversion.json')
        # Commit só depois de validação física. Arquivos históricos em Resultados/
        # e o .ork de origem ficam intactos; alteração concorrente aborta o commit.
        current={p.relative_to(project).as_posix():sha256(p) for p in input_files(project)}
        if current!=before:
            raise ValueError('O projeto mudou durante a conversão; nenhuma atualização foi aplicada.')
        updated=[]
        try:
            paths=sorted(input_files(prepared),key=lambda p:p.name=='model.yaml')
            for path in paths:
                relative=path.relative_to(prepared);destination=contained(project,relative)
                if destination.is_file() and sha256(destination)==sha256(path): continue
                destination.parent.mkdir(parents=True,exist_ok=True)
                os.replace(path,destination);updated.append(relative)
        except BaseException:
            for relative in reversed(updated):
                old=original/relative;destination=project/relative
                if old.exists(): shutil.copy2(old,destination)
                else: destination.unlink(missing_ok=True)
            raise
        record.update(status='COMPLETE',ready_to_simulate=True,updated_files=[p.as_posix() for p in updated],mass_closure=checks)
        return run
    except BaseException as exc:
        record.update(status='CANCELLED' if isinstance(exc,KeyboardInterrupt) else 'FAILED',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        write_json_atomic(record,run/'completion_run.json')
