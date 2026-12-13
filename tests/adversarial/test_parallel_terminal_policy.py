"""Complete nominal holds use mission-backed positions, even at exact H."""
from copy import deepcopy
from math import atan2, cos, sin, tau
from pathlib import Path
from sys import float_info

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.routing.parallel import solve
from fms.routing.reservations import stationary
from fms.routing.spacetime_model import solve as reference
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spatial import TOL, verify as geometry
from fms.validation.spacetime import trajectory_export

ROOT = Path(__file__).resolve().parents[2]
LARGE_NEAR_ZERO = 3.669580910156595e16


@pytest.fixture(scope='module')
def nominal():
    instance = load_instance(ROOT/'instances/tiny/p6_joint_d05.json')
    plan = reference(instance, code_snapshot='5'*64)
    assert plan.status == 'OPTIMAL'
    assert verify_bundle(instance, plan)['report']['executable']
    return instance, plan.model_dump(mode='json')


def emit(instance, raw):
    return assemble(
        instance, raw['actions'], raw['assignments'], raw['vehicle_sequences'],
        raw['vehicle_timeline'], raw['trajectories'], code_snapshot=raw['code_snapshot'],
        method='reservation_decomposition', metadata={'bound_kind':'trivial_nonnegative'},
        solver_version=raw['solver_version'], status='FEASIBLE', objective=raw['objective'],
        best_bound=0, gap=1, runtime=0, build_runtime=0, solver_invoked=False,
    )


def anchor(kind, ident):
    return {'kind':kind, 'id':ident}


def event(vid, name, kind, start, end, origin, destination):
    return dict(id=name, vehicle_id=vid, type=kind, start=start, end=end,
                origin=origin, destination=destination, loaded=False)


def move(vid, name, start, end, origin, destination):
    return {
        **stationary(vid, origin, 0, start, end, action_id='timeline/'+name, kind='EMPTY_MOVE'),
        'end_position':destination,
    }


def idle_case(instance, raw):
    settings = instance.model_dump(mode='json')
    settings['vehicles'].append({
        **settings['vehicles'][0], 'id':'idle', 'initial_position':[2,3.5],
        'initial_location_ref':None, 'compatible_load_classes':['unused'],
        'terminal_parking_id':'park0',
    })
    instance = Instance.model_validate(settings)
    raw = deepcopy(raw)
    raw['vehicle_sequences'].append({'vehicle_id':'idle', 'mission_ids':[]})
    site = anchor('initial','idle')
    # Split the stationary interval and use equivalent wrapped orientations.
    for start, end, yaw in ((0,4,0), (4,instance.horizon,tau)):
        raw['vehicle_timeline'].append(event('idle',f'idle/{start}','WAIT',start,end,site,site))
        raw['trajectories'].append(stationary('idle',[2,3.5],yaw,start,end))
    return instance, raw


def reject(instance, candidate, code, vehicle, tick=None):
    # Even an independently collision-free trajectory can violate the complete
    # mission occupation policy. Verify that the rejection is for that policy.
    trajectory = trajectory_export(instance, candidate)
    assert geometry(instance, trajectory, check_terminal=False)['valid']
    result = verify_bundle(instance, candidate)['report']
    assert not result['executable']
    witnesses = [d for d in result['diagnostics'] if d['code']==code and d['resource_id']==vehicle]
    assert witnesses
    if tick is not None:
        assert witnesses[0]['timestamp']==tick
    assert all(d['timestamp'] is not None for d in witnesses)
    with pytest.raises(ValueError, match='warm start failed independent replay'):
        solve(instance, code_snapshot='5'*64, warm_start=candidate,
              max_seconds=3, max_iterations=1, neighborhoods=False)


def test_no_parking_cannot_leave_the_last_unload_dock(nominal):
    instance, raw = nominal
    raw = deepcopy(raw)
    vid = 'AMR0'
    finish, end = raw['objective'], instance.horizon
    departure, destination = anchor('dock','sink_dock'), anchor('dock','dock_M0')
    raw['vehicle_timeline'].pop()
    raw['trajectories'].pop()
    raw['vehicle_timeline'] += [
        event(vid,'unapproved','EMPTY_MOVE',finish,finish+2,departure,destination),
        event(vid,'new_wait','WAIT',finish+2,end,destination,destination),
    ]
    raw['trajectories'] += [
        move(vid,'unapproved',finish,finish+2,[5,1],[3,1]),
        stationary(vid,[3,1],0,finish+2,end),
    ]
    reject(instance, emit(instance,raw), 'TERMINAL_MOVEMENT', vid, finish)


@pytest.mark.parametrize('returns', [False,True])
def test_unassigned_vehicle_stays_initial_even_with_configured_parking(nominal, returns):
    instance, raw = idle_case(*nominal)
    allowed = emit(instance, raw)
    assert verify_bundle(instance, allowed)['report']['executable']
    unused = [t for t in allowed.vehicle_terminal_states if t.vehicle_id=='idle'][0]
    assert unused.start==0 and unused.location.model_dump()==anchor('initial','idle')
    origin, destination = anchor('initial','idle'), anchor('parking','park0')
    horizon = instance.horizon
    raw['vehicle_timeline'].pop()
    raw['trajectories'].pop()
    raw['vehicle_timeline'].append(event('idle','depart','EMPTY_MOVE',4,6,origin,destination))
    raw['trajectories'].append(move('idle','depart',4,6,[2,3.5],[1,3]))
    if returns:
        raw['vehicle_timeline'].append(event('idle','return','EMPTY_MOVE',6,8,destination,origin))
        raw['trajectories'].append(move('idle','return',6,8,[1,3],[2,3.5]))
    where, position = (origin,[2,3.5]) if returns else (destination,[1,3])
    finish = 8 if returns else 6
    raw['vehicle_timeline'].append(event('idle','hold','WAIT',finish,horizon,where,where))
    raw['trajectories'].append(stationary('idle',position,0,finish,horizon))
    reject(instance, emit(instance,raw), 'IDLE_MOVEMENT', 'idle', 4)


@pytest.mark.parametrize('is_idle', [False,True])
@pytest.mark.parametrize('axis', ['position','yaw'])
def test_stationary_anchor_rejects_accumulated_subtolerance_drift(nominal, is_idle, axis):
    instance, raw = idle_case(*nominal) if is_idle else (nominal[0],deepcopy(nominal[1]))
    vid = 'idle' if is_idle else 'AMR0'
    start = 0 if is_idle else raw['objective']
    old_waits = [s for s in raw['trajectories'] if s['vehicle_id']==vid and s['start']>=start]
    assert old_waits and all(s['type']=='WAIT' for s in old_waits)
    raw['trajectories'] = [s for s in raw['trajectories'] if s not in old_waits]
    position = old_waits[0]['start_position']
    yaw = old_waits[0]['start_yaw']
    step = 0.75*TOL
    ticks = list(range(start,instance.horizon+1))
    for index,(lo,hi) in enumerate(zip(ticks,ticks[1:])):
        segment = stationary(vid,position,yaw,lo,hi)
        if axis=='position':
            segment['start_position'][0] += index*step
            segment['end_position'][0] += (index+1)*step
        else:
            segment['start_yaw'] += index*step
            segment['end_yaw'] += (index+1)*step
        raw['trajectories'].append(segment)
    reject(instance, emit(instance,raw), 'IDLE_POSE' if is_idle else 'TERMINAL_POSE',
           vid, start+2)


@pytest.mark.parametrize('is_idle', [False,True])
@pytest.mark.parametrize('yaw,tail,valid', [
    (1.0, LARGE_NEAR_ZERO, False),
    (1.0, 1.0+tau, True),
    (1.0, 1.125, False),
    (atan2(sin(float_info.max),cos(float_info.max)), float_info.max, True),
    (-float_info.max, float_info.max, False),
])
def test_complete_nominal_holds_check_each_finite_absolute_heading(nominal, is_idle, yaw, tail, valid):
    instance, raw = idle_case(*nominal) if is_idle else (nominal[0],deepcopy(nominal[1]))
    vid = 'idle' if is_idle else 'AMR0'
    settings = instance.model_dump()
    next(vehicle for vehicle in settings['vehicles'] if vehicle['id']==vid)['initial_yaw'] = yaw
    instance = Instance.model_validate(settings)
    path = [segment for segment in raw['trajectories'] if segment['vehicle_id']==vid]
    for segment in path:
        segment.update(start_yaw=yaw,end_yaw=yaw)
    assert path[-1]['type']=='WAIT' and path[-1]['end']==instance.horizon
    path[-1]['end_yaw']=tail
    plan = emit(instance,raw)
    report = verify_bundle(instance,plan)['report']
    assert report['executable']==valid
    if not valid:
        assert any(d['code']=='YAW' and d['resource_id']==vid and d['timestamp']==path[-1]['start']
                   for d in report['diagnostics'])
        with pytest.raises(ValueError, match='warm start failed independent replay'):
            solve(instance,code_snapshot='5'*64,warm_start=plan,
                  max_seconds=3,max_iterations=1,neighborhoods=False)


def test_last_unload_exactly_at_horizon_needs_no_wait(nominal):
    base, original = nominal
    raw = deepcopy(original)
    end = raw['objective']
    instance = Instance.model_validate({**base.model_dump(), 'horizon':end})
    raw['vehicle_timeline'] = [e for e in raw['vehicle_timeline'] if e['start']<end]
    raw['trajectories'] = [s for s in raw['trajectories'] if s['start']<end]
    raw['trajectories'][-1]['end_yaw'] += tau
    plan = emit(instance,raw)
    assert plan.vehicle_terminal_states[0].start==end
    assert plan.vehicle_terminal_states[0].end==end
    assert verify_bundle(instance,plan)['report']['executable']


def test_dock_yaw_tolerance_applies_at_the_end_of_service(nominal):
    instance, original = nominal
    settings = instance.model_dump()
    sink = next(dock for dock in settings['docks'] if dock['id']=='sink_dock')
    sink.update(yaw=0.0,yaw_tolerance=2.5e-9)
    instance = Instance.model_validate(settings)
    raw = deepcopy(original)
    unload = next(a for a in raw['actions'] if a['type']=='D_sink')
    service = next(s for s in raw['trajectories'] if s.get('action_id')==unload['id'])
    final_wait = next(s for s in raw['trajectories'] if s['start']==unload['end'])
    # Keep continuity and the stationary rotation below the general 1e-8
    # tolerance. The end of this service still violates its tighter dock limit.
    service['end_yaw'] = final_wait['start_yaw'] = final_wait['end_yaw'] = 7.5e-9
    certificate = verify_bundle(instance,emit(instance,raw))['report']
    assert not certificate['executable']
    assert [d['code'] for d in certificate['diagnostics']]==['SERVICE_YAW']
    assert certificate['diagnostics'][0]['timestamp']==unload['end']
    service['end_yaw'] = final_wait['start_yaw'] = final_wait['end_yaw'] = 1.25e-9
    assert verify_bundle(instance,emit(instance,raw))['report']['executable']


def test_terminal_policy_follows_a_last_D_and_allows_pre_mission_repositioning(nominal):
    instance, raw = nominal
    settings = instance.model_dump(mode='json')
    settings['parking_slots'].append({'id':'near_machine','position':[3,.5],'radius':.25})
    settings['vehicles'][0]['terminal_parking_id'] = 'near_machine'
    settings['vehicles'].append({
        **settings['vehicles'][0],'id':'AMR1','initial_location_ref':None,
        'initial_position':[4,1.5],'terminal_parking_id':None,
    })
    parked = Instance.model_validate(settings)
    raw=deepcopy(raw)
    unload=next(a for a in raw['actions'] if a['type']=='D')
    c=next(a for a in raw['actions'] if a['type']=='C')
    assert unload['end']==4 and c['start']==8
    outbound=c['mission_id']
    for row in raw['actions']:
        if row['mission_id']!=outbound:
            continue
        row['vehicle_id']='AMR1'
        for location in [row['origin'],row['destination'],*row['resources']]:
            if location['kind']=='vehicle':
                location['id']='AMR1'
    raw['vehicle_sequences'][0]['mission_ids'].remove(outbound)
    raw['vehicle_sequences'].append({'vehicle_id':'AMR1','mission_ids':[outbound]})
    for row in raw['vehicle_timeline']:
        if row['start']>=c['start']:
            row['vehicle_id']='AMR1'
    for segment in raw['trajectories']:
        if segment['start']>=c['start']:
            segment['vehicle_id']='AMR1'
    raw['vehicle_timeline']=[row for row in raw['vehicle_timeline'] if not (4<=row['start']<8)]
    raw['trajectories']=[s for s in raw['trajectories'] if not (4<=s['start']<8)]
    dock, parking, initial = anchor('dock','dock_M0'), anchor('parking','near_machine'), anchor('initial','AMR1')
    raw['vehicle_timeline'] += [
        event('AMR0','park_after_D','EMPTY_MOVE',4,5,dock,parking),
        event('AMR0','park_hold','WAIT',5,parked.horizon,parking,parking),
        event('AMR1','before_first_trip','WAIT',0,4,initial,initial),
        event('AMR1','for_next_pickup','EMPTY_MOVE',4,6,initial,dock),
        event('AMR1','await_pickup','WAIT',6,8,dock,dock),
    ]
    raw['vehicle_timeline'].sort(key=lambda row:(row['vehicle_id'],row['start'],row['end']))
    raw['trajectories'] += [
        move('AMR0','park_after_D',4,5,[3,1],[3,.5]),
        stationary('AMR0',[3,.5],0,5,parked.horizon),
        stationary('AMR1',[4,1.5],0,0,4),
        move('AMR1','for_next_pickup',4,6,[4,1.5],[3,1]),
        stationary('AMR1',[3,1],0,6,8),
    ]
    allowed=verify_bundle(parked,emit(parked,raw))
    assert allowed['report']['executable'], allowed['report']['diagnostics']
    settings['vehicles'][0]['terminal_parking_id']=None
    unparked=Instance.model_validate(settings)
    reject(unparked,emit(unparked,raw),'TERMINAL_MOVEMENT','AMR0',4)


def test_repositioning_between_real_missions_is_permitted(nominal):
    instance, original = nominal
    raw = deepcopy(original)
    instance = Instance.model_validate({
        **instance.model_dump(),
        'parking_slots':[
            *instance.model_dump()['parking_slots'],
            {'id':'temporary','position':[3,.5],'radius':.25},
        ],
    })
    vid = 'AMR0'
    dock, parking = anchor('dock','dock_M0'), anchor('parking','temporary')
    raw['vehicle_timeline'] = [row for row in raw['vehicle_timeline'] if not (4<=row['start']<8)]
    raw['trajectories'] = [row for row in raw['trajectories'] if not (4<=row['start']<8)]
    raw['vehicle_timeline'] += [
        event(vid,'depart_early_D','EMPTY_MOVE',4,5,dock,parking),
        event(vid,'wait_for_next_mission','WAIT',5,7,parking,parking),
        event(vid,'return_for_next_mission','EMPTY_MOVE',7,8,parking,dock),
    ]
    raw['vehicle_timeline'].sort(key=lambda row:(row['start'],row['end']))
    raw['trajectories'] += [
        move(vid,'depart_early_D',4,5,[3,1],[3,.5]),
        stationary(vid,[3,.5],0,5,7),
        move(vid,'return_for_next_mission',7,8,[3,.5],[3,1]),
    ]
    plan = emit(instance,raw)
    assert len(plan.vehicle_sequences[0].mission_ids)==2
    certificate=verify_bundle(instance,plan)['report']
    assert certificate['executable'],certificate['diagnostics']
