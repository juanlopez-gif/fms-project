from copy import deepcopy
from pathlib import Path
import json
import pytest
from ortools.sat.python import cp_model
from fms.domain.schemas import Instance,load_instance
from fms.domain.fleet_solution import FleetSolution
from fms.scheduling.fleet_model import solve,build_model,mission_circuit
from fms.validation.fleet import verify
from fms.validation.fleet_enumeration import enumerate_tiny
from fms.orchestration.solver_budget import budgeted_solve
ROOT=Path(__file__).resolve().parents[2]
HASH='0'*64

def fixture():return load_instance(ROOT/'instances/tiny/p3_single.yaml')
def parsed(raw):return Instance.model_validate(raw)
def solve_built(b):
    s=cp_model.CpSolver();s.parameters.max_time_in_seconds=3.;s.parameters.num_search_workers=1
    status=budgeted_solve(s,b.model).status
    return s,status

def test_manual_enumeration_and_complete_exports():
    i=fixture();p=solve(i,HASH);r=verify(i,p);assert r['valid'],r
    assert p.status=='OPTIMAL' and p.objective==19 and p.movement_objective==8 and p.lexicographic_optimal
    assert p.optimization_passes[0].objective==19 and p.optimization_passes[1].objective==8
    assert p.execution_profile=='TEMPORAL_RELAXATION' and not r['executable'] and not p.trajectories
    oracle=enumerate_tiny(i);assert oracle['exhaustive'] and oracle['objective']==p.objective and oracle['movement']==p.movement_objective
    assert not enumerate_tiny(i,max_nodes=1)['exhaustive']
    assert FleetSolution.model_validate_json(p.model_dump_json())==p
    assert p.vehicle_terminal_states[0].end==i.horizon
    for k in p.vehicle_reservations:
        if k.kind=='vehicle':
            actions=[a for a in p.actions if a.mission_id==k.mission_id]
            assert k.start==min(a.start for a in actions) and k.end==max(a.end for a in actions)

@pytest.mark.parametrize('selected',[[],[0],[1],[1,1],[1,0,1]])
def test_circuit_zero_one_many(selected):
    m=cp_model.CpModel();zs=[m.new_bool_var(str(i)) for i in range(len(selected))]
    for z,v in zip(zs,selected):m.add(z==v)
    idle,arcs=mission_circuit(m,zs);s=cp_model.CpSolver();s.parameters.max_time_in_seconds=1.
    assert budgeted_solve(s,m).status==cp_model.OPTIMAL
    assert s.value(idle)==(not any(selected))
    active=[(a,b) for (a,b),q in arcs.items() if s.value(q)]
    assert len(active)==sum(selected)+(1 if any(selected) else 0)

def test_initial_availability_asymmetric_and_no_abstract_matrix():
    raw=fixture().model_dump();raw['handling_transport']={'travel_times':[{'origin_dock_id':'source_dock','destination_dock_id':'d1','duration':99.}]}
    p=solve(parsed(raw),HASH);assert p.objective==19 and verify(parsed(raw),p)['valid']
    load=next(a for a in p.actions if a.type=='C_source');assert load.start==5
    raw['vehicles'][0]['availability']=7.;p=solve(parsed(raw),HASH);assert p.objective==24
    for t in raw['fleet_transport']['travel_times']:
        if t['mode']=='loaded' and t['origin']['id']=='source_dock' and t['destination']['id']=='d1':t['duration']=5.
    p=solve(parsed(raw),HASH);assert p.objective==27 and verify(parsed(raw),p)['valid']

def add_vehicle(raw,ident='idle vehicle'):
    v=deepcopy(raw['vehicles'][0]);v['id']=ident;v['initial_position']=[0.,1.];v['availability']=0.;raw['vehicles'].append(v)
    for t in deepcopy(raw['fleet_transport']['travel_times']):
        t['vehicle_id']=ident
        for side in ['origin','destination']:
            if t[side]['kind']=='initial':t[side]['id']=ident
        raw['fleet_transport']['travel_times'].append(t)
    return v

def test_unused_vehicle_initial_occupancy_and_single_mission_assignment():
    raw=fixture().model_dump();v=add_vehicle(raw);v['compatible_load_classes']=[]
    p=solve(parsed(raw),HASH);r=verify(parsed(raw),p);assert r['valid'],r
    assert next(s for s in p.vehicle_sequences if s.vehicle_id==v['id']).mission_ids==[]
    entries=[e for e in p.vehicle_timeline if e.vehicle_id==v['id']];assert len(entries)==1 and entries[0].start==0 and entries[0].end==raw['horizon']
    # Force each vehicle to exactly one mission. Logical closure has no time cycle.
    raw['vehicles'][1]['compatible_load_classes']=['general'];add_parking(raw);raw['vehicles'][1]['terminal_parking_id']=None;b=build_model(parsed(raw))
    b.model.add(b.fleet['selection'][b.missions[0]['id'],raw['vehicles'][0]['id']]==1)
    b.model.add(b.fleet['selection'][b.missions[1]['id'],raw['vehicles'][1]['id']]==1)
    _,status=solve_built(b);assert status==cp_model.OPTIMAL

def test_incompatibility_horizon_unknown():
    raw=fixture().model_dump();raw['jobs'][0]['load_class']='heavy';p=solve(parsed(raw),HASH)
    assert p.status=='INFEASIBLE' and 'NO_COMPATIBLE_VEHICLE' in p.diagnostics
    raw=fixture().model_dump();raw['horizon']=18;p=solve(parsed(raw),HASH);assert p.status=='INFEASIBLE' and 'HORIZON_OR_RESOURCE_INFEASIBLE' in p.diagnostics
    raw=fixture().model_dump();raw['solver_config']['max_time_seconds']=1e-9;p=solve(parsed(raw),HASH)
    assert p.status=='UNKNOWN' and p.objective is None and p.movement_objective is None and not p.vehicle_timeline

def add_parking(raw):
    raw['parking_slots']=[dict(id='park',position=[0.,2.],radius=.2,capacity=1)]
    for v in raw['vehicles']:
        v['terminal_parking_id']='park'
        for d in raw['docks']:
            raw['fleet_transport']['travel_times'].append(dict(vehicle_id=v['id'],mode='empty',origin=dict(kind='dock',id=d['id']),destination=dict(kind='parking',id='park'),duration=4.))

def test_terminal_parking_is_physical_and_counted():
    raw=fixture().model_dump();add_parking(raw);i=parsed(raw);p=solve(i,HASH);assert verify(i,p)['valid']
    assert p.objective==19 and p.movement_objective==12
    assert p.vehicle_terminal_states[0].location.kind=='parking' and p.vehicle_terminal_states[0].start>=23
    assert any(e.type=='EMPTY_MOVE' and e.destination.kind=='parking' and e.end-e.start==4 for e in p.vehicle_timeline)
    oracle=enumerate_tiny(i);assert oracle['exhaustive'] and oracle['objective']==19 and oracle['movement']==12

def test_initial_dock_reference_required_and_occupied_idle():
    raw=fixture().model_dump();v=add_vehicle(raw);v['compatible_load_classes']=[];v['initial_position']=raw['docks'][0]['position']
    # Rebuild durations for this initial endpoint to obey position identity.
    for t in raw['fleet_transport']['travel_times']:
        if t['vehicle_id']==v['id'] and (t['origin']['kind']=='initial' or t['destination']['kind']=='initial'):
            other=t['destination'] if t['origin']['kind']=='initial' else t['origin']
            t['duration']=0. if other['kind']=='initial' or other['id']==raw['docks'][0]['id'] else 3.
    with pytest.raises(ValueError,match='initial_location_ref'):parsed(raw)
    v['initial_location_ref']={'kind':'dock','id':raw['docks'][0]['id']}
    # Vehicle parked at machine dock makes processing deliveries impossible.
    p=solve(parsed(raw),HASH);assert p.status=='INFEASIBLE'

def test_arbitrary_ids_and_schema_rejections():
    raw=fixture().model_dump();ids={x['id'] for k in ['machines','buffers','docks','vehicles','arms','jobs','parking_slots'] for x in raw[k]};ids|={o['id'] for j in raw['jobs'] for o in j['operations']}
    mapping={x:'x/"\\雪:'+x for x in ids}
    def rename(x):
        if isinstance(x,str):return mapping.get(x,x)
        if isinstance(x,list):return [rename(y) for y in x]
        if isinstance(x,dict):return {k:rename(v) for k,v in x.items()}
        return x
    i=parsed(rename(raw));p=solve(i,HASH);assert p.objective==19 and verify(i,p)['valid']
    raw['fleet_transport']['travel_times'].append(deepcopy(raw['fleet_transport']['travel_times'][0]))
    with pytest.raises(ValueError,match='duplicate fleet'):parsed(raw)

@pytest.mark.parametrize('mutation',[
 lambda p:p['vehicle_timeline'].pop(0),
 lambda p:p['vehicle_timeline'][0]['origin'].update(id='wrong'),
 lambda p:p['vehicle_timeline'][0].update(loaded=True),
 lambda p:p['vehicle_sequences'][0]['mission_ids'].reverse(),
 lambda p:p['vehicle_terminal_states'][0]['location'].update(id='wrong'),
 lambda p:p['vehicle_terminal_states'].clear(),
 lambda p:p['vehicle_reservations'].pop(),
 lambda p:p['vehicle_reservations'][0].update(start=0,end=0),
 lambda p:next(a for a in p['actions'] if a['type']=='D').update(vehicle_id='wrong'),
 lambda p:p['actions'].remove(next(a for a in p['actions'] if a['type']=='D_sink')),
 lambda p:p.update(movement_objective=0),
 lambda p:next(e for e in p['vehicle_timeline'] if e['type']=='EMPTY_MOVE').update(end=0),
 lambda p:p['actions'][0]['resources'].pop(),
])
def test_mutation_detection(mutation):
    i=fixture();raw=solve(i,HASH).model_dump();mutation(raw);r=verify(i,raw);assert not r['valid'] and r['violations']

def test_nonzero_intermission_empty_and_loaded_wait():
    raw=fixture().model_dump();job=deepcopy(raw['jobs'][0]);job['id']='j2';job['operations'][0]['id']='o2';raw['jobs'].append(job)
    i=parsed(raw);p=solve(i,HASH);r=verify(i,p);assert r['valid'],r
    empties=[e for e in p.vehicle_timeline if e.type=='EMPTY_MOVE'];assert len(empties)==4 and any(e.origin.kind=='dock' and e.end>e.start for e in empties)
    b=build_model(fixture());t=b.missions[0];b.model.add(t['unload'][0]>=t['move'][1]+5)
    solver,status=solve_built(b);assert status==cp_model.OPTIMAL
    k=next(r for z,r in b.fleet['reservations'] if r['kind']=='vehicle' and r['mission_id']==t['id'])
    assert solver.value(k['end'])-solver.value(k['start'])>=9

def test_final_dock_blocks_second_vehicle_until_explicit_parking():
    raw=fixture().model_dump();add_vehicle(raw);i=parsed(raw);b=build_model(i)
    for t,v in zip(b.missions,i.vehicles):b.model.add(b.fleet['selection'][t['id'],v.id]==1)
    _,status=solve_built(b);assert status==cp_model.INFEASIBLE
    add_parking(raw);raw['vehicles'][1]['terminal_parking_id']=None;i=parsed(raw);b=build_model(i)
    for t,v in zip(b.missions,i.vehicles):b.model.add(b.fleet['selection'][t['id'],v.id]==1)
    _,status=solve_built(b);assert status==cp_model.OPTIMAL

def test_checker_missing_empty_with_wait_replacement_and_bad_loaded_duration():
    i=fixture();raw=solve(i,HASH).model_dump();empty=next(e for e in raw['vehicle_timeline'] if e['type']=='EMPTY_MOVE');empty.update(type='WAIT',mission_id=None,destination=deepcopy(empty['origin']))
    assert not verify(i,raw)['valid']
    raw=solve(i,HASH).model_dump();e=next(e for e in raw['vehicle_timeline'] if e['type']=='EMPTY_MOVE');e['mission_id']='invented';assert not verify(i,raw)['valid']

def test_checker_has_no_scheduler_imports():
    import ast
    for name in ['fleet.py','fleet_enumeration.py']:
        tree=ast.parse((ROOT/'src/fms/validation'/name).read_text())
        for node in ast.walk(tree):
            if isinstance(node,ast.ImportFrom):assert not (node.module or '').startswith(('fms.scheduling','ortools'))

def test_alternative_location_controls_vehicle_travel():
    raw=load_instance(ROOT/'instances/tiny/p2_shared.yaml').model_dump();raw['jobs']=raw['jobs'][:1];raw['vehicles']=fixture().model_dump()['vehicles'];raw['handling_transport']=None
    raw['jobs'][0]['operations'][0]['alternatives']=[dict(machine_id='m1',duration=1.),dict(machine_id='m2',duration=3.)]
    locs=[dict(kind='dock',id=d['id']) for d in raw['docks']]+[dict(kind='initial',id=raw['vehicles'][0]['id'])]
    rows=[]
    for mode in ['loaded','empty']:
        for a in locs:
            for b in locs:
                if mode=='loaded' and (a['kind']!='dock' or b['kind']!='dock'):continue
                duration=0. if a==b else 1.
                if mode=='loaded' and a['id']=='source_dock' and b['id']=='d1':duration=15.
                rows.append(dict(vehicle_id=raw['vehicles'][0]['id'],mode=mode,origin=a,destination=b,duration=duration))
    raw['fleet_transport']={'travel_times':rows};i=parsed(raw);p=solve(i,HASH);r=verify(i,p);assert r['valid'],r
    assert p.status=='OPTIMAL' and p.assignments[0].machine_id=='m2'
    assert enumerate_tiny(i)['objective']==p.objective

def test_last_in_slot_with_two_real_vehicles():
    raw=fixture().model_dump();raw['horizon']=80;second=deepcopy(raw['jobs'][0]);second['id']='j2';second['operations'][0]['id']='o2';raw['jobs'].append(second);add_vehicle(raw)
    add_parking(raw);raw['parking_slots'].append(dict(id='park2',position=[0.,3.],radius=.2,capacity=1));raw['vehicles'][1]['terminal_parking_id']='park2'
    for row in deepcopy(raw['fleet_transport']['travel_times']):
        if row['vehicle_id']==raw['vehicles'][1]['id'] and row['destination']==dict(kind='parking',id='park'):
            row['destination']['id']='park2';raw['fleet_transport']['travel_times'].append(row)
    b=build_model(parsed(raw));a=b.action_times
    b.model.add(b.fleet['selection']['j1/mission/0',raw['vehicles'][0]['id']]==1);b.model.add(b.fleet['selection']['j2/mission/0',raw['vehicles'][1]['id']]==1)
    b.model.add(a['j1','o1','D'][0]==8);b.model.add(a['j1','o1','L'][1]==20);b.model.add(a['j2','o2','D'][0]>=9)
    s,status=solve_built(b);assert status in {cp_model.OPTIMAL,cp_model.FEASIBLE};assert s.value(a['j2','o2','D'][0])>=20

def test_invalid_cp_model_and_unused_incompatible_vehicle_need_no_travel():
    raw=fixture().model_dump();raw['horizon']=2**62;p=solve(parsed(raw),HASH);assert p.status=='MODEL_INVALID' and p.objective is None
    raw['horizon']=2**80;p=solve(parsed(raw),HASH);assert p.status=='MODEL_INVALID' and not p.solver_invoked
    raw=fixture().model_dump();v=add_vehicle(raw);v['compatible_load_classes']=[];raw['fleet_transport']['travel_times']=[t for t in raw['fleet_transport']['travel_times'] if t['vehicle_id']!=v['id']]
    i=parsed(raw);p=solve(i,HASH);assert verify(i,p)['valid']
