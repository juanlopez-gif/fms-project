from copy import deepcopy
import json
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance,Instance
from fms.simulation import Engine,replay,dispatch
from fms.simulation.diagnostics import classify_block
from fms.visualization.metrics import metrics
from fms.visualization.gantt import gantt

ROOT=Path(__file__).resolve().parents[2]
@pytest.fixture
def case():
    return load_instance(ROOT/'instances/tiny/p3_single.yaml'),json.loads((ROOT/'instances/regression/p4_fleet_plan.json').read_text())
def intents(plan):
    return deepcopy(plan['actions'])+[dict(e,id='timeline/'+e['id'],resources=[dict(kind='vehicle',id=e['vehicle_id'])]) for e in plan['vehicle_timeline'] if e['type']=='EMPTY_MOVE']
def test_replay_deterministic_and_manual_metrics(case):
    i,p=case;a=replay(i,p);b=replay(i,p)
    assert a.status=='COMPLETED',a.diagnostics
    assert a.model_dump()==b.model_dump()
    m=metrics(a)
    assert (m['makespan'],m['loaded_movement'],m['empty_movement'],m['completed'])==(19,5,3,1)
    assert m['machine_occupation']=={'m1':5}
    assert m['machine_processing']=={'m1':3}
    assert m['machine_blocking']=={'m1':0}
    assert m['vehicle_mission_occupation']=={'v1':9}
    assert m['active_resource_ticks']['arm:r1']==4
    assert m['waiting_by_location']['source']==5
    assert m['denominator_ticks']==80 and m['throughput_per_tick']==1/80
    svg=gantt(a)
    for label in ['EMPTY_MOVE','PROCESS','WAIT','buffer:in1','machine occupation:m1','dock:d1']:assert label in svg
    for snapshot in a.snapshots:
        assert set(snapshot['pieces'])=={'j1'}
        for bid,buffer in snapshot['buffers'].items():assert len(buffer['reservations'])<=1
    transfer=next(s for s in a.snapshots if s['pieces']['j1']['stage']=='D' and s['pieces']['j1']['location']['kind']=='transfer')
    assert transfer['buffers']['in1']=={'pieces':[],'reservations':['j1']}
def test_engine_without_checker_and_order_invariance(case):
    i,p=case;acts=intents(p)
    first=Engine(i).run(acts);second=Engine(i).run(list(reversed(acts)))
    assert first.status=='COMPLETED'
    assert first.model_dump()==second.model_dump()
    wrong=deepcopy(acts);next(a for a in wrong if a['type']=='PROCESS')['start']=0
    assert Engine(i).run(wrong).status=='INVALID_PLAN'
def test_policy_complete_blocked_budget_and_no_solver(case):
    i,_=case;tr=dispatch(i)
    assert tr.status=='COMPLETED',tr.diagnostics
    assert metrics(tr)['makespan']==19
    assert dispatch(i).model_dump()==tr.model_dump()
    assert dispatch(i,max_events=0).status=='BUDGET_EXHAUSTED'
    raw=i.model_dump();raw['vehicles'][0]['compatible_load_classes']=['incompatible'];blocked=dispatch(Instance.model_validate(raw))
    assert blocked.status=='STALLED_ENGINE'
    assert blocked.diagnostics[-1]['resource_id']=='v1'
    assert any(d['code']=='TEMPORARY_BLOCK' for d in tr.diagnostics)
def test_block_classification():
    assert classify_block([],future_events=[8])['status']=='TEMPORARY_BLOCK'
    assert classify_block([],budget_exhausted=True)['status']=='BUDGET_EXHAUSTED'
    graph={'piece:a':['buffer:b'],'buffer:b':['piece:a']}
    assert classify_block([],wait_for=graph)['status']=='STALLED_ENGINE'
    result=classify_block([],wait_for=graph,alternatives_exhausted=True)
    assert result['status']=='DEADLOCK' and result['cycle']
def test_unsupported_profiles(case):
    i,p=case
    for profile in ['PROCESSING_ONLY','HANDLING_ABSTRACT_TRANSPORT']:
        p['model_profile']=profile;assert replay(i,p).status=='UNSUPPORTED_PROFILE'

def test_state_atomic_batch_conflict(case):
    i,p=case;e=Engine(i);acts=intents(p)
    # Duplicate same simultaneous source load must roll the entire timestamp back.
    source=next(a for a in acts if a['type']=='C_source');other=deepcopy(source);other['id']='conflicting-source'
    trace=e.run(acts+[other]);assert trace.status=='INVALID_PLAN'
    assert not any(x['timestamp']==source['start'] for x in trace.events)

def test_zero_move_closure_and_renamed_ids(case):
    i,p=case;acts=intents(p)
    assert any(a['type']=='EMPTY_MOVE' and a['start']==a['end'] for a in acts)
    for n,a in enumerate(acts):a['id']=str(100-n)
    assert Engine(i).run(list(reversed(acts))).status=='COMPLETED'

@pytest.mark.parametrize('family',['precedence','duration','machine','arm','buffer','dock','empty','cargo','initial','sink'])
def test_engine_mutations_direct(case,family):
    i,p=case;acts=intents(p)
    pick=lambda k:next(a for a in acts if a['type']==k)
    if family=='precedence':pick('L')['start']=pick('D')['start']
    elif family=='duration':pick('PROCESS')['end']+=1
    elif family=='machine':pick('L')['machine_id']='unknown'
    elif family=='arm':pick('L')['resources']=[r for r in pick('L')['resources'] if r['kind']!='arm']
    elif family=='buffer':pick('D')['destination']['id']='out1'
    elif family=='dock':pick('C_source')['resources']=[dict(r,id='d1') if r['kind']=='dock' else r for r in pick('C_source')['resources']]
    elif family=='empty':pick('EMPTY_MOVE')['end']+=1
    elif family=='cargo':pick('MOVE')['vehicle_id']='unknown'
    elif family=='initial':pick('EMPTY_MOVE')['origin']={'kind':'dock','id':'d1'}
    elif family=='sink':pick('D_sink')['destination']={'kind':'source','id':'source'}
    tr=Engine(i).run(acts)
    assert tr.status=='INVALID_PLAN',(family,tr.status)
    assert all(d['action_id'] and d['resource_id'] and d['timestamp'] is not None for d in tr.diagnostics)

@pytest.mark.parametrize('family',['reserve','terminal','timeline','hash','objective'])
def test_export_mutations(case,family):
    i,p=case
    if family=='reserve':p['resource_reservations'][0]['end']+=1
    elif family=='terminal':p['terminal_states'][0]['end']-=1
    elif family=='timeline':p['vehicle_timeline'][0]['end']+=1
    elif family=='hash':p['instance_hash']='0'*64
    else:p['objective']+=1
    tr=replay(i,p)
    assert tr.status=='INVALID_PLAN'
    assert all(d['action_id'] and d['resource_id'] and d['timestamp'] is not None for d in tr.diagnostics)

def test_machine_block_and_loaded_wait_metrics(case):
    i,p=case;acts=intents(p)
    # Delay U and all succeeding actions by two ticks: machine remains held.
    u=next(a for a in acts if a['type']=='U');boundary=u['start']
    for a in acts:
        if a['start']>=boundary:a['start']+=2;a['end']+=2
    e=Engine(i);tr=e.run(acts)
    assert tr.status=='COMPLETED',tr.diagnostics
    m=metrics(tr);assert m['machine_blocking']['m1']==2
    assert m['machine_occupation']['m1']==7
    assert any(s['pieces']['j1']['stage']=='U' and s['machines']['m1']=='j1' for s in tr.snapshots)

def test_batch_buffer_competition_rolls_back(case):
    i,p=case;raw=i.model_dump()
    raw['jobs'].append(dict(raw['jobs'][0],id='j2',operations=[dict(raw['jobs'][0]['operations'][0],id='o2')]))
    raw['vehicles'].append(dict(raw['vehicles'][0],id='v2',initial_position=[0.,1.]))
    # The validated instance requires explicit travel rows for every compatible vehicle.
    raw['arms'].append(dict(raw['arms'][0],id='r2'))
    i2=Instance.model_validate(raw);e=Engine(i2)
    # Two already-arrived carriers at separate docks contend for a shared IN.
    # Direct state fixture isolates reservation arbitration, independent of travel.
    base=next(a for a in p['actions'] if a['type']=='D');a=deepcopy(base);b=deepcopy(base)
    for act,jid,vid,oid in [(a,'j1','v1','o1'),(b,'j2','v2','o2')]:
        act.update(id='deposit/'+jid,job_id=jid,vehicle_id=vid,operation_id=oid,mission_id=jid+'/mission/0',start=0,end=1)
        act['origin']=dict(kind='vehicle',id=vid)
        act['resources']=[dict(r,id=vid) if r['kind']=='vehicle' else dict(r,id='r2') if jid=='j2' and r['kind']=='arm' else r for r in act['resources']]
        e.state.pieces[jid].update(stage='D',location=loc_for_test('vehicle',vid),ready=0)
        e.state.vehicles[vid].update(location=loc_for_test('dock','d1'),cargo=jid,mission=jid+'/mission/0',ready=0)
    # Both intents also share an arm/dock: the batch must reject, never pick one.
    from fms.simulation.engine import Violation
    before=e.state.export()
    with pytest.raises(Violation) as caught:e.advance(0,[a,b])
    assert caught.value.diagnostic['code']=='BUFFER_CAPACITY'
    assert e.state.export()==before and not e.trace.events

def loc_for_test(kind,ident):return dict(kind=kind,id=ident)

def test_reproducible_blocked_fixture():
    i=load_instance(ROOT/'instances/regression/p4_incompatible_policy.json')
    a=dispatch(i);assert a.status=='STALLED_ENGINE'
    assert a.model_dump()==dispatch(i).model_dump()
    assert a.diagnostics[-1]['resource_id']=='v1'

@pytest.mark.parametrize('arrival',[21,80])
def test_engine_checks_required_terminal_without_offline_checker(case,arrival):
    i,p=case;raw=i.model_dump();raw['vehicles'][0]['terminal_parking_id']='park1'
    for dock in raw['docks']:
        raw['fleet_transport']['travel_times'].append(dict(vehicle_id='v1',mode='empty',origin=loc_for_test('dock',dock['id']),destination=loc_for_test('parking','park1'),duration=2.))
    i=Instance.model_validate(raw);acts=intents(p)
    missing=Engine(i).run(acts)
    assert missing.status=='INVALID_PLAN'
    diagnostic=missing.diagnostics[-1]
    assert diagnostic['code']=='TERMINAL_PARKING' and diagnostic['resource_id']=='park1'
    assert diagnostic['action_id'] and diagnostic['timestamp']==80 and 'v1' in diagnostic['detail']
    move=deepcopy(next(a for a in acts if a['type']=='EMPTY_MOVE'))
    move.update(id='required-terminal-move',start=arrival-2,end=arrival,
                origin=loc_for_test('dock','sink_dock'),destination=loc_for_test('parking','park1'))
    completed=Engine(i).run(acts+[move])
    assert completed.status=='COMPLETED',completed.diagnostics
    assert completed.snapshots[-1]['vehicles']['v1']['location']==loc_for_test('parking','park1')

def test_idle_vehicle_terminal_option_does_not_invent_movement(case):
    i,p=case;raw=i.model_dump()
    idle=deepcopy(raw['vehicles'][0]);idle.update(id='unused',initial_position=[0.,1.],terminal_parking_id='park1',compatible_load_classes=['unused'])
    raw['vehicles'].append(idle)
    trace=Engine(Instance.model_validate(raw)).run(intents(p))
    assert trace.status=='COMPLETED',trace.diagnostics
    assert trace.snapshots[-1]['vehicles']['unused']['location']==loc_for_test('initial','unused')
