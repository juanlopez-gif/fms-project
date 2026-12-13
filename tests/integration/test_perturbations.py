"""Physical closed-loop regressions; no CP solver or hardware access."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.simulation.controller import run
from fms.simulation.portability import apply_profile, export_run
from fms.scheduling.replan import replan
from fms.validation.perturbations import verify_execution,verify_checkpoint
from fms.validation.fleet import verify as nominal_verify
from fms.validation.spacetime import digest, plan_digest

ROOT=Path(__file__).resolve().parents[2]

@pytest.fixture(scope='module')
def execution():
    instance=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    config=json.loads((ROOT/'instances/perturbations/delays.json').read_text())
    result=run(instance,config,max_seconds=10,code_snapshot='0'*64)
    assert result['executable'],result.get('diagnostics')
    return instance,result


def test_real_duration_evidence_preserves_nominal_strictness(execution):
    i,r=execution
    assert not nominal_verify(i,r['plan'],spatial=True)['valid']
    assert verify_execution(i,r['bundle'])['executable']
    assert r['metrics']['process_delay']>0 and r['metrics']['handling_delay']>0
    assert len(r['commands'])==len(r['bundle']['physical_actions'])
    assert len(r['retries'])>=len(r['commands'])
    assert any(row['reason']=='ack_lost' and row['reconciled_status']=='started' for row in r['retries'])
    assert r['metrics']['makespan']==max(a['end'] for a in r['bundle']['physical_actions'] if a['type']=='D_sink')


@pytest.mark.parametrize('field',['poses','positions','yaws'])
@pytest.mark.parametrize('mutation',['missing','extra'])
def test_checkpoint_vehicle_maps_have_exact_instance_coverage(execution,field,mutation):
    instance,result=execution
    cp=deepcopy(result['checkpoint'])
    if mutation=='missing':
        cp[field].pop(instance.vehicles[0].id)
    else:
        cp[field]['nonexistent_vehicle']=({'not_an_angle':True} if field=='yaws'
            else deepcopy(next(iter(cp[field].values()))))
    cp['digest']=digest({k:v for k,v in cp.items() if k!='digest'})
    report=verify_checkpoint(instance,cp)
    assert not report['valid'] and report['diagnostics']
    with pytest.raises(ValueError):
        replan(instance,cp,max_seconds=10)


def test_checkpoint_matching_extra_dispatch_maps_still_rejected(execution):
    instance,result=execution
    cp=deepcopy(result['checkpoint'])
    cp['positions']['nonexistent_vehicle']=[0,0]
    cp['yaws']['nonexistent_vehicle']=0
    cp['digest']=digest({k:v for k,v in cp.items() if k!='digest'})
    assert not verify_checkpoint(instance,cp)['valid']
    with pytest.raises(ValueError):
        replan(instance,cp,max_seconds=10)


@pytest.mark.parametrize('target',['duration','command','replan','latency','observation_pose','past_snapshot','trajectory','retiming'])
def test_export_corruptions_fail_independent_check(execution,target):
    i,r=execution;b=deepcopy(r['bundle'])
    if target=='duration':b['config']['process']['maximum']+=1
    elif target=='command':b['commands'][0]['payload']['end']+=1
    elif target=='replan':b['replans'][0]['preserved_active']={}
    elif target=='latency':b['observations'][0]['observation']['received_at']+=1
    elif target=='observation_pose':b['observations'][0]['observation']['state']['poses'][i.vehicles[0].id]['position']=[]
    elif target=='past_snapshot':b['trace']['snapshots'][0]['pieces'][i.jobs[0].id]['location']={'kind':'sink','id':'sink'}
    elif target=='trajectory':b['plan']['trajectories'][0]['start_position']=[999,999]
    else:
        b['plan']['actions'][0]['end']+=1
        b['trace']['plan_hash']=plan_digest(b['plan'])
        b['trajectories']['plan_hash']=plan_digest(b['plan']);b['trajectories']['trace_hash']=digest(b['trace'])
    assert not verify_execution(i,b)['executable']


def test_restore_every_action_stage_from_json(execution):
    i,r=execution
    for cp in r['checkpoints']:
        restored=replan(i,json.loads(json.dumps(cp)),max_seconds=10)
        assert restored['executable'],restored.get('diagnostics')
        prefix=cp['trace']['events']
        assert restored['actual_trace']['events'][:len(prefix)]==prefix
        assert len({a['action_id'] for a in restored['commands']})==len(restored['commands'])


@pytest.mark.parametrize('kind',['C_source','MOVE','D','L','PROCESS','U','C','D_sink'])
def test_nonpreemptive_error_retains_custody_and_can_repair(kind):
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    r=run(i,dict(fail_action_type=kind,handling=dict(minimum=2,maximum=2),process=dict(minimum=2,maximum=2)),code_snapshot='0'*64)
    assert r['status']=='SAFE_STOP'
    assert r['safe_stop_report']['valid']
    stop=r['safe_stops'][0]
    assert stop['state']['active']
    assert all(a['id'] in stop['retained_state']['completed'] for a in stop['state']['active'].values())
    if kind=='PROCESS':assert any(stop['retained_state']['machines'].values())
    if kind=='D':assert any(b['reservations'] for b in stop['retained_state']['buffers'].values())
    if kind in {'C_source','MOVE','C'}:assert any(v['cargo'] for v in stop['retained_state']['vehicles'].values())
    fixed=run(i,dict(fail_action_type=kind,recover=True),code_snapshot='0'*64)
    assert fixed['executable'],fixed.get('diagnostics')


def test_timeout_does_not_fake_completion_or_free_loaded_vehicle():
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    r=run(i,{},max_events=2,code_snapshot='0'*64)
    assert r['status']=='TIMEOUT' and not r['executable']
    assert any(v['cargo'] for v in r['checkpoint']['state']['vehicles'].values())
    assert r['safe_stop_report']['valid']
    repaired=replan(i,r['checkpoint'])
    assert repaired['executable']


def test_checkpoint_rehashed_teleport_and_forged_observation_rejected(execution):
    i,r=execution
    cp=deepcopy(next(cp for cp in r['checkpoints'] if any(a['type']=='MOVE' for a in cp['state']['active'].values())))
    cp['pending_segments'][0]['start_position']=[100,100]
    cp['digest']=digest({k:v for k,v in cp.items() if k!='digest'})
    assert not verify_checkpoint(i,cp)['valid']


def test_data_profiles_regenerate_graphs_routes_times_and_reject_narrow_access():
    cfg=json.loads((ROOT/'experiments/portability.json').read_text());rows=[]
    cfg['instance']=cfg['instance'].replace('.json','_d05.json')
    cfg['incompatible_instances']=[p.replace('.json','_d05.json') for p in cfg['incompatible_instances']]
    for profile in cfg['profiles']:
        i=apply_profile(load_instance(ROOT/cfg['instance']),profile['profile'])
        r=run(i,{},code_snapshot='0'*64)
        assert r['executable'],r.get('diagnostics')
        rows.append(r)
    assert rows[0]['metrics']['makespan']!=rows[1]['metrics']['makespan']
    assert rows[1]['metrics']['turn_movement']>0
    assert {r['result']['graph_key'] for r in rows[0]['route_attempts']}!={r['result']['graph_key'] for r in rows[1]['route_attempts']}
    path=ROOT/cfg['incompatible_instances'][0]
    compact=run(apply_profile(load_instance(path),cfg['profiles'][0]['profile']),{},code_snapshot='0'*64)
    wide=run(apply_profile(load_instance(path),cfg['profiles'][1]['profile']),{},code_snapshot='0'*64)
    assert compact['executable'] and not wide['executable']
    assert wide['status']=='SAFE_STOP_FAILED' # invalid initial footprint cannot be certified safe


def test_prestart_rejection_has_no_physical_start():
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    r=run(i,dict(fail_action_type='C_source',fail_after_start=False),code_snapshot='0'*64)
    assert r['status']=='SAFE_STOP' and r['safe_stop_report']['valid']
    assert not r['actual_trace']['events'] and len(r['commands'])==1
    assert r['acknowledgements'][-1]['status']=='failed'


def test_safe_stop_visualizes_the_verified_drained_prefix(tmp_path):
    instance = load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    receipt = run(instance, dict(fail_action_type='PROCESS'), code_snapshot='0'*64)
    checkpoint = receipt['checkpoint']
    failure = receipt['safe_stops'][0]
    assert receipt['status'] == 'SAFE_STOP' and receipt['safe_stop_report']['valid']
    assert failure['timestamp'] < failure['drained_at'] == checkpoint['timestamp']

    export_run(receipt, tmp_path, instance=instance)
    page = (tmp_path/'animation.html').read_text()
    payload = json.loads(page.split('<script id="fms-data" type="application/json">')[1].split('</script>')[0])
    window = payload['render']['window']
    assert payload['trace'] == receipt['actual_trace'] and payload['report']['status'] == 'SAFE_STOP'
    assert payload['render']['terminal_poses'] == checkpoint['poses']
    assert payload['trajectories']['segments'] == checkpoint['paths'] + checkpoint['pending_segments']
    assert window['visual_end'] == checkpoint['timestamp'] < instance.horizon
    assert window['operational_end'] is None and not window['full_horizon_available']
    stationary = next(s for s in payload['render']['observed_intervals']
                      if s['vehicle_id'] == 'AMR0' and s['end'] == checkpoint['timestamp'])
    assert stationary['type'] == 'WAIT'
    assert stationary['start'] == checkpoint['paths'][-1]['end']
    assert stationary['start_position'] == stationary['end_position'] == checkpoint['poses']['AMR0']['position']
    chart = (tmp_path/'gantt.svg').read_text()
    assert f'data-end-tick="{checkpoint["timestamp"]}"' in chart
    assert f'WAIT [{stationary["start"]},{stationary["end"]})' in chart


def test_explicit_repair_resumes_failed_command_without_reissuing_it():
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    stopped=run(i,dict(fail_action_type='PROCESS'),code_snapshot='0'*64)
    fixed=replan(i,json.loads(json.dumps(stopped['checkpoint'])),repair=True)
    assert fixed['executable'],fixed.get('diagnostics')
    failed=[a['order_id'] for a in fixed['acknowledgements'] if a['status']=='failed']
    assert len(failed)==1
    assert len([a for a in fixed['acknowledgements'] if a['order_id']==failed[0] and a['status']=='started'])==1


@pytest.mark.parametrize('replacement',[None,[],0,True,'malformed'])
@pytest.mark.parametrize('path',[
    (),('trace',),('trajectories',),('plan',),('config',),
    ('trace','events',0,'action'),('trace','snapshots',0,'vehicles'),
    ('trace','snapshots',0,'pieces','J0'),('trace','snapshots',0,'buffers'),
    ('commands',0,'payload'),('acknowledgements',0),('observations',0,'observation','state'),
    ('replans',0,'observation_basis'),('replans',0,'poses'),('checkpoints',0,'trace'),
])
def test_bundle_type_boundaries_return_diagnostics(execution,path,replacement):
    i,r=execution;b=deepcopy(r['bundle'])
    if not path:b=replacement
    else:
        parent=b
        for key in path[:-1]:parent=parent[key]
        parent[path[-1]]=replacement
    report=verify_execution(i,b)
    assert not report['valid'] and not report['executable']
    assert report['diagnostics']
    json.dumps(report,allow_nan=False)


@pytest.mark.parametrize('replacement',[None,[],0,True,'malformed'])
@pytest.mark.parametrize('path',[
    (),('trace',),('state',),('config',),('trace','events'),
    ('state','active'),('poses',),('positions',),('yaws',),('pending_segments',0),
    ('commands',0,'payload'),('replans',0),
])
def test_checkpoint_type_boundaries_return_diagnostics(execution,path,replacement):
    i,r=execution;cp=deepcopy(next(cp for cp in r['checkpoints'] if any(a['type']=='MOVE' for a in cp['state']['active'].values())))
    if not path:cp=replacement
    else:
        parent=cp
        for key in path[:-1]:parent=parent[key]
        parent[path[-1]]=replacement
        cp['digest']=digest({k:v for k,v in cp.items() if k!='digest'})
    report=verify_checkpoint(i,cp)
    assert not report['valid'] and report['diagnostics']
    json.dumps(report,allow_nan=False)


@pytest.mark.parametrize('field,value',[('stopped',False),('failure_used',False)])
def test_rehashed_fault_flags_cannot_bypass_explicit_repair(field,value):
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    stopped=run(i,dict(fail_action_type='PROCESS'),code_snapshot='0'*64)
    cp=deepcopy(stopped['checkpoint']);cp[field]=value
    cp['digest']=digest({k:v for k,v in cp.items() if k!='digest'})
    assert not verify_checkpoint(i,cp)['valid']
    with pytest.raises(ValueError,match='UNSUPPORTED_STATE'):replan(i,cp)
    assert replan(i,stopped['checkpoint'])['status']=='SAFE_STOP'
    assert replan(i,stopped['checkpoint'],repair=True)['executable']


@pytest.mark.parametrize('kind',['PROCESS','MOVE','D','C_source'])
@pytest.mark.parametrize('recover',[False,True])
def test_pending_fault_survives_midaction_json_restart(kind,recover):
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    config=dict(fail_action_type=kind,recover=recover,lost_ack=True,duplicate_submit=True,
                handling=dict(minimum=2,maximum=2),process=dict(minimum=2,maximum=2))
    original=run(i,config,code_snapshot='0'*64)
    cp=next(cp for cp in original['checkpoints'] if any(a['type']==kind for a in cp['state']['active'].values()))
    assert not cp['failure_used'] and not cp['stopped']
    resumed=replan(i,json.loads(json.dumps(cp)))
    assert resumed['status']==original['status']
    failed=lambda r:[ack for ack in r['acknowledgements'] if ack['status']=='failed']
    assert failed(resumed)==failed(original)
    assert resumed['actual_trace']['events'][:len(cp['trace']['events'])]==cp['trace']['events']
    assert resumed['retries'][:len(cp['retries'])]==cp['retries']
    assert len({(r['order_id'],r['timestamp'],r['reason']) for r in resumed['retries']})==len(resumed['retries'])
    assert all(sum(event['type']=='START' and event['action']['id']==aid for event in resumed['actual_trace']['events'])==1 for aid in cp['state']['active'])
    if recover:assert resumed['executable']
    else:assert not resumed['executable'] and resumed['safe_stop_report']['valid']


@pytest.mark.parametrize('automatic',[False,True])
def test_rejected_order_repair_uses_new_identity(automatic):
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    r=run(i,dict(fail_action_type='C_source',fail_after_start=False,recover=automatic),code_snapshot='0'*64)
    if not automatic:
        assert r['status']=='SAFE_STOP'
        original=r['commands'][0]
        r=replan(i,json.loads(json.dumps(r['checkpoint'])),repair=True)
        assert r['commands'][0]==original
    assert r['executable'],r.get('diagnostics')
    assert len({c['order_id'] for c in r['commands']})==len(r['commands'])
    assert r['commands'][0]['action_id']!=r['commands'][1]['action_id']
    assert not any(e['action']['id']==r['commands'][0]['action_id'] for e in r['actual_trace']['events'])


@pytest.mark.parametrize('raw',[None,[],17,True,'malformed',{}])
def test_malformed_perturbation_cli_is_structured_input_error(tmp_path,capsys,raw):
    from fms.cli import main
    p=tmp_path/'malformed.json';p.write_text(json.dumps(raw))
    assert main(['verify-perturbation','--bundle',str(p)])==2
    output=capsys.readouterr()
    assert json.loads(output.err)['error'] in {'ValueError','KeyError'}
    assert 'Traceback' not in output.err
    assert main(['simulate','--instance',str(ROOT/'instances/perturbations/portable_cell_d05.json'),
                 '--checkpoint',str(p),'--replan','--out',str(tmp_path/'out')])==2
    output=capsys.readouterr();assert 'Traceback' not in output.err
    assert json.loads(output.err)['detail']


@pytest.mark.parametrize('raw',[[],17,True,'malformed',{},dict(trace=None)])
def test_run_rejects_malformed_checkpoint_before_provenance_access(raw):
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    with pytest.raises(ValueError,match='UNSUPPORTED_STATE'):run(i,checkpoint=raw)


def test_repair_before_fault_does_not_authorize_later_failure():
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    r=run(i,dict(fail_action_type='PROCESS'),code_snapshot='0'*64)
    earlier=next(cp for cp in r['checkpoints'] if any(a['type']=='C_source' for a in cp['state']['active'].values()))
    resumed=replan(i,earlier,repair=True)
    assert resumed['status']=='SAFE_STOP' and not resumed['executable']
    assert not any(row['reason']=='explicit simulated repair' for row in resumed['safe_stops'])
    assert resumed['checkpoint']['failure_used'] and resumed['checkpoint']['stopped']


@pytest.mark.parametrize('raw',[False,[],17,'malformed'])
def test_controller_does_not_coerce_falsey_invalid_configuration(raw):
    i=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json')
    with pytest.raises(ValueError):run(i,raw,code_snapshot='0'*64)


@pytest.mark.parametrize('recover',[False,True])
def test_zero_duration_terminal_move_reconciles_fault_before_checkpoint(recover):
    from fms.domain.schemas import Instance
    raw=load_instance(ROOT/'instances/perturbations/portable_cell_d05.json').model_dump(mode='json')
    raw['parking_slots'][0]['position']=raw['docks'][-1]['position']
    raw['vehicles'][0]['terminal_parking_id']=raw['parking_slots'][0]['id']
    i=Instance.model_validate(raw)
    r=run(i,dict(fail_action_type='EMPTY_MOVE',recover=recover,lost_ack=True),code_snapshot='0'*64)
    assert r['status']==('FEASIBLE' if recover else 'SAFE_STOP'),r.get('diagnostics')
    failures=[ack for ack in r['acknowledgements'] if ack['status']=='failed']
    assert len(failures)==1
    assert verify_checkpoint(i,r['checkpoint'])['valid']
