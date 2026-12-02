"""Analytical examples independent of routing output and solver decisions."""
from copy import deepcopy
from math import asin, cos, hypot, isinf, pi, sin, tau
from sys import float_info
from types import SimpleNamespace as N

import pytest

from fms.validation.spatial import _angle_delta, _closest, _interpolate_angle, _overlapping_segment_pairs, verify


def vehicle(vid, position, **profile):
    return N(id=vid, initial_position=position, initial_yaw=0.,availability=0.,
        initial_location_ref=None,terminal_parking_id=None,
        profile=N(radius=.2,margin=0.,speed=3.,motion='holonomic',turn_seconds=1.,**profile))


def case(*vehicles):
    return N(vehicles=list(vehicles),layout=N(width=12.,height=12.),obstacles=[],
        machines=[],arms=[],buffers=[],parking_slots=[],docks=[],horizon=10,
        time_unit=N(seconds_per_tick=1.),content_hash=lambda:'analytical-fixture')


def segment(vid,a,b,start=0.,end=4.,kind='EMPTY_MOVE',**kw):
    return dict(vehicle_id=vid,type=kind,start=start,end=end,start_position=a,
        end_position=b,start_yaw=0.,end_yaw=0.,action_id=None,job_id=None,loaded=False,**kw)


def trajectory(*ss,horizon=4.):
    return dict(segments=list(ss),horizon=horizon,instance_hash='analytical-fixture',code_snapshot='unit')


def codes(result):return {d['code'] for d in result['diagnostics']}


# A represented angle very close to zero modulo one turn. Raw subtraction
# cannot distinguish this input from the result of subtracting one radian.
LARGE_NEAR_ZERO = 3.669580910156595e16


@pytest.mark.parametrize('a,b', [
    (LARGE_NEAR_ZERO, 1.0), (1.0+tau, 1.0), (1.125, 1.0),
    (float_info.max, -float_info.max), (pi-.25, -pi+.25),
])
def test_short_arc_agrees_with_unit_vector_chord(a,b):
    chord = hypot(cos(a)-cos(b), sin(a)-sin(b))
    expected = 2*asin(min(1.0, chord/2))
    assert abs(_angle_delta(a,b)) == pytest.approx(expected, abs=1e-12, rel=0)


@pytest.mark.parametrize('start,end', [(pi-.25,-pi+.25), (LARGE_NEAR_ZERO,1.0)])
def test_interpolated_heading_follows_bounded_short_arc(start,end):
    # The normalized sum of endpoint vectors gives the midpoint of the
    # shorter arc independently of any choice of angle representatives.
    x,y = cos(start)+cos(end), sin(start)+sin(end)
    norm = hypot(x,y)
    midpoint = _interpolate_angle(start,end,.5)
    assert (cos(midpoint),sin(midpoint)) == pytest.approx((x/norm,y/norm), abs=1e-12)
    for fraction, raw_yaw in ((0,start),(1,end)):
        exact = _interpolate_angle(start,end,fraction)
        assert (cos(exact),sin(exact)) == pytest.approx((cos(raw_yaw),sin(raw_yaw)), abs=1e-12)


def test_extreme_finite_headings_report_stationary_rotation_instead_of_raising():
    low, high = -float_info.max, float_info.max
    assert isinf(high-low)
    v=vehicle('a',[2.,2.]);v.initial_yaw=low
    bad=dict(segment('a',[2.,2.],[2.,2.],kind='WAIT'), start_yaw=low, end_yaw=high)
    findings=verify(case(v),trajectory(bad))
    assert 'YAW' in codes(findings)
    assert 'FORMAT' not in codes(findings)


def test_initial_pose_and_continuity_compare_large_absolute_headings():
    v=vehicle('a',[2.,2.]);v.initial_yaw=1.0
    first=dict(segment('a',[2.,2.],[2.,2.],end=2,kind='WAIT'),
               start_yaw=LARGE_NEAR_ZERO,end_yaw=LARGE_NEAR_ZERO)
    following=dict(segment('a',[2.,2.],[2.,2.],start=2,kind='WAIT'),start_yaw=1.0,end_yaw=1.0)
    result=verify(case(v),trajectory(first,following))
    assert {'INITIAL_POSE','CONTINUITY'} <= codes(result)


def test_large_absolute_heading_cannot_bypass_turn_or_direction_check():
    v=vehicle('a',[2.,2.]);v.initial_yaw=1.0
    short=dict(segment('a',[2.,2.],[2.,2.],end=.5,kind='TURN'),
               start_yaw=1.0,end_yaw=LARGE_NEAR_ZERO)
    assert 'ANGULAR_SPEED' in codes(verify(case(v),trajectory(short,horizon=.5)))
    v.profile.motion='differential'
    v.initial_yaw=LARGE_NEAR_ZERO
    misaligned=dict(segment('a',[2.,2.],[2.+cos(1.0),2.+sin(1.0)],end=1),
                    start_yaw=LARGE_NEAR_ZERO,end_yaw=LARGE_NEAR_ZERO)
    assert 'HEADING' in codes(verify(case(v),trajectory(misaligned,horizon=1)))
    compatible=dict(misaligned,end_position=[3.,2.])
    assert verify(case(v),trajectory(compatible,horizon=1))['valid']


def test_dock_and_terminal_parking_alignment_use_absolute_headings():
    v=vehicle('a',[2.,2.]);v.initial_yaw=LARGE_NEAR_ZERO
    i=case(v);i.horizon=4
    v.terminal_parking_id='p'
    i.parking_slots=[N(id='p',position=[2.,2.],radius=.5,yaw=1.0)]
    i.docks=[N(id='d',position=[2.,2.],yaw=1.0)]
    service=dict(segment('a',[2.,2.],[2.,2.],kind='SERVICE'),action_id='load',job_id='j',
                 start_yaw=LARGE_NEAR_ZERO,end_yaw=LARGE_NEAR_ZERO)
    action=dict(id='load',type='C_source',start=0,end=4,vehicle_id='a',job_id='j',
                resources=[dict(kind='dock',id='d')])
    plan=dict(instance_hash=i.content_hash(),actions=[action],vehicle_timeline=[])
    assert {'SERVICE_YAW','TERMINAL_YAW'} <= codes(verify(i,trajectory(service),plan=plan))
    i.parking_slots[0].yaw=i.docks[0].yaw=0.0
    assert verify(i,trajectory(service),plan=plan)['valid']


@pytest.mark.parametrize('tolerance,valid', [(0.,False),(9.336574243354737e-18,False),(2e-16,True)])
@pytest.mark.parametrize('endpoint', ['start','end'])
def test_exact_dock_and_parking_tolerance_with_rounded_phase_alias(tolerance,valid,endpoint):
    # The independent C6 audit brackets the true modulo distance between
    # 1.4938e-16 and 1.4939e-16 rad, despite identical rounded phases.
    maximum, anchor = float_info.max, 3.136630678439006
    v=vehicle('a',[2.,2.]);v.initial_yaw=anchor;v.terminal_parking_id='p'
    i=case(v);i.horizon=4
    i.parking_slots=[N(id='p',position=[2.,2.],radius=.5,yaw=anchor,yaw_tolerance=tolerance)]
    i.docks=[N(id='d',position=[2.,2.],yaw=anchor,yaw_tolerance=tolerance)]
    service=dict(segment('a',[2.,2.],[2.,2.],kind='SERVICE'),action_id='load',job_id='j',
                 start_yaw=anchor,end_yaw=anchor)
    service[endpoint+'_yaw']=maximum
    action=dict(id='load',type='C_source',start=0,end=4,vehicle_id='a',job_id='j',
                resources=[dict(kind='dock',id='d')])
    plan=dict(instance_hash=i.content_hash(),actions=[action],vehicle_timeline=[])
    result=verify(i,trajectory(service),plan=plan)
    assert result['valid'] == valid
    if not valid:
        expected={('SERVICE_YAW',service[endpoint])}
        if endpoint=='end':
            expected.add(('TERMINAL_YAW',4.))
        assert {(d['code'],d['timestamp']) for d in result['diagnostics']} == expected


@pytest.mark.parametrize('start,end,tolerance,valid', [
    (-0., 0., 0., True),
    (float_info.max, float_info.max, 0., True),
    (1.+tau, 1., 1e-12, True),
    (1.+tau, 1., 0., False),
    (1.125, 1., .25, True),
    (1.25, 1., .25, True),
    (1.5, 1., .25, False),
])
def test_terminal_yaw_exact_boundary_controls(start,end,tolerance,valid):
    v=vehicle('a',[2.,2.]);v.initial_yaw=start;v.terminal_parking_id='p'
    i=case(v)
    i.parking_slots=[N(id='p',position=[2.,2.],radius=.5,yaw=end,yaw_tolerance=tolerance)]
    s=dict(segment('a',[2.,2.],[2.,2.],kind='WAIT'),start_yaw=start,end_yaw=start,action_id='used')
    result=verify(i,trajectory(s))
    assert result['valid'] == valid
    if not valid:
        assert codes(result) == {'TERMINAL_YAW'}


def test_free_motion_and_scope():
    i=case(vehicle('a',[1.,5.]));r=verify(i,trajectory(segment('a',[1.,5.],[9.,5.])))
    assert r['valid'] and r['geometry_validated']
    assert r['scope']=='continuous_circumscribed_disks_only'


@pytest.mark.parametrize('second',[
    segment('b',[9.,5.],[1.,5.]),
    segment('b',[5.,1.],[5.,9.]),
    segment('b',[1.,1.],[9.,9.]),
    segment('b',[5.,5.],[5.,5.],kind='WAIT'),
])
def test_between_tick_collision_analytic(second):
    # A collision exactly at t=2, halfway inside each four-tick edge. Endpoints
    # are clear; a vertex-only or endpoint-only test would miss it.
    i=case(vehicle('a',[1.,5.]),vehicle('b',second['start_position']))
    r=verify(i,trajectory(segment('a',[1.,5.],[9.,5.]),second))
    found=[d for d in r['diagnostics'] if d['code']=='VEHICLE_COLLISION']
    assert found and found[0]['timestamp']==pytest.approx(2.)
    assert found[0]['separation']==pytest.approx(0.)


def test_fractional_collision_without_shared_integer_position():
    i=case(vehicle('a',[1.,5.]),vehicle('b',[4.,1.]))
    r=verify(i,trajectory(segment('a',[1.,5.],[9.,5.]),segment('b',[4.,1.],[4.,9.]),horizon=4))
    # closest approach is t=1.75 with separation sqrt(.5); enlarge disk sum.
    assert r['valid']
    for v in i.vehicles:v.profile.radius=.4
    r=verify(i,trajectory(segment('a',[1.,5.],[9.,5.]),segment('b',[4.,1.],[4.,9.])))
    d=next(d for d in r['diagnostics'] if d['code']=='VEHICLE_COLLISION')
    assert d['timestamp']==pytest.approx(1.75)


@pytest.mark.parametrize('ids,reverse', [(('a','b'),False),(('a','b'),True),(('b','a'),False),(('b','a'),True)])
def test_collision_in_overlapping_next_segment_with_simultaneous_ends(ids,reverse):
    idle,carrier=ids
    left=5.-8e-9
    idle_position=[5.,5.];origin=[4.,5.];destination=[6.5,5.]
    a=vehicle(idle,idle_position);b=vehicle(carrier,origin)
    b.profile.speed=3e8
    first=segment(carrier,origin,origin,end=5.,kind='WAIT')
    crossing=segment(carrier,origin,destination,start=left,end=left+1e-8)
    waiting=segment(idle,idle_position,idle_position,end=5.,kind='WAIT')
    remaining=segment(idle,idle_position,idle_position,start=5.,end=crossing['end'],kind='WAIT')
    order=[b,a] if reverse else [a,b]
    result=verify(case(*order),trajectory(first,crossing,waiting,remaining,horizon=crossing['end']))
    assert codes(result)=={'VEHICLE_COLLISION'}
    witness,=result['diagnostics']
    expected=left+.4*(crossing['end']-left)
    assert witness['timestamp'] == pytest.approx(expected,abs=1e-15,rel=0)
    assert witness['separation'] == pytest.approx(0.,abs=1e-12)


def test_collision_minimum_with_smallest_positive_tick_interval():
    # The admitted displacement is below positional tolerance, while dividing
    # it by the positive interval would overflow the relative velocity.
    duration=float.fromhex('0x0.0000000000001p-1022')
    position=[2.,2.];endpoint=[2.+1e-9,2.]
    moving=segment('a',position,endpoint,end=duration)
    waiting=segment('b',position,position,end=duration,kind='WAIT')
    result=verify(case(vehicle('a',position),vehicle('b',position)),trajectory(moving,waiting,horizon=duration))
    witness,=result['diagnostics']
    assert witness['code']=='VEHICLE_COLLISION'
    assert witness['timestamp']==witness['separation']==0.


def test_collision_at_shared_endpoint_retains_represented_position():
    endpoint=[2.5,2.]
    arrives=segment('a',[1e17,2.],endpoint,end=1.)
    starts=segment('b',endpoint,endpoint,start=1.,kind='WAIT')
    # Reconstructing the end with a + (b - a) cancels the endpoint's x value.
    assert _closest(arrives,starts,1.,1.) == (0.,1.)


def test_closed_interval_sweep_matches_cartesian_intersections():
    def intervals(pairs):
        return [dict(start=a,end=b,index=i) for i,(a,b) in enumerate(pairs)]

    left=intervals([(0.,5.),(5.-8e-9,5.-4e-9),(5.-6e-9,5.-5e-9),(5.,6.)]
                   +[(n,n+1) for n in range(6,80)])
    right=intervals([(0.,5.),(5.-7e-9,5.),(5.,7.)]+[(n,n+1) for n in range(7,80)])
    for a,b in ((left,right),(right,left)):
        expected={(x['index'],y['index']) for x in a for y in b
                  if max(x['start'],y['start']) <= min(x['end'],y['end'])}
        checked=[(x['index'],y['index']) for x,y in _overlapping_segment_pairs(a,b)]
        assert len(checked)==len(expected) and set(checked)==expected
        assert len(checked)<len(a)*len(b)/10


@pytest.mark.parametrize('clearance,valid', [(.4,False),(.4+1e-7,True)])
def test_vehicle_tangency_and_separation_on_adjacent_intervals(clearance,valid):
    a,b=[2.,2.],[2.+clearance,2.]
    ss=[segment('a',a,a,start=lo,end=hi,kind='WAIT') for lo,hi in ((0.,2.),(2.,4.))]
    ss.append(segment('b',b,b,kind='WAIT'))
    result=verify(case(vehicle('a',a),vehicle('b',b)),trajectory(*ss))
    assert result['valid']==valid
    if not valid:
        assert codes(result)=={'VEHICLE_COLLISION'}


def test_idle_and_completed_vehicle_remain_to_common_horizon():
    i=case(vehicle('a',[1.,5.]),vehicle('b',[5.,5.]))
    r=verify(i,trajectory(segment('a',[1.,5.],[9.,5.])))
    assert 'COVERAGE' in codes(r)
    r=verify(i,trajectory(segment('a',[1.,5.],[9.,5.]),segment('b',[5.,5.],[5.,5.],end=1,kind='WAIT')))
    assert 'COVERAGE' in codes(r)


@pytest.mark.parametrize('mutation,expected',[
    ('gap','CONTINUITY'),('overlap','CONTINUITY'),('teleport','CONTINUITY'),
    ('speed','SPEED'),('service_moves','STATIONARY'),('yaw_jump','YAW'),
    ('load','LOAD'),('initial','INITIAL_POSE'),('nan','FORMAT'),('negative','FORMAT')])
def test_trajectory_mutations(mutation,expected):
    i=case(vehicle('a',[1.,5.]))
    a=segment('a',[1.,5.],[5.,5.],end=2)
    b=segment('a',[5.,5.],[9.,5.],start=2)
    if mutation=='gap':b['start']=2.2
    elif mutation=='overlap':b['start']=1.8
    elif mutation=='teleport':b['start_position']=[6.,5.]
    elif mutation=='speed':i.vehicles[0].profile.speed=1
    elif mutation=='service_moves':a['type']='SERVICE'
    elif mutation=='yaw_jump':a['end_yaw']=1
    elif mutation=='load':a['loaded']=True
    elif mutation=='initial':a['start_position']=[2.,5.]
    elif mutation=='nan':a['end_position']=[float('nan'),5.]
    elif mutation=='negative':a['start']=-1
    assert expected in codes(verify(i,trajectory(a,b)))


def test_rectangle_segment_crossing_and_corner_clearance():
    i=case(vehicle('a',[1.,5.]));i.obstacles=[N(id='box',minimum=[4.,4.],maximum=[6.,6.])]
    assert 'OBSTACLE' in codes(verify(i,trajectory(segment('a',[1.,5.],[9.,5.]))))
    i.vehicles[0].initial_position=[3.,6.1]
    r=verify(i,trajectory(segment('a',[3.,6.1],[7.,6.1])))
    assert 'OBSTACLE' in codes(r)  # center line outside, swept disk intersects.
    i.vehicles[0].initial_position=[3.,6.3]
    assert verify(i,trajectory(segment('a',[3.,6.3],[7.,6.3])))['valid']


@pytest.mark.parametrize('family',['machines','arms','buffers'])
def test_every_fixed_body_is_solid(family):
    i=case(vehicle('a',[1.,5.]));setattr(i,family,[N(id='body',position=[5.,5.],radius=.4)])
    assert 'SOLID_BODY' in codes(verify(i,trajectory(segment('a',[1.,5.],[9.,5.]))))


def test_tangency_margin_border_and_unit_speed():
    i=case(vehicle('a',[1.,1.]));i.machines=[N(id='body',position=[5.,1.6],radius=.4)]
    s=segment('a',[1.,1.],[9.,1.]);assert 'SOLID_BODY' in codes(verify(i,trajectory(s)))
    i.machines=[];i.vehicles[0].profile.margin=.8
    assert 'BORDER' in codes(verify(i,trajectory(s)))
    i.vehicles[0].profile.margin=0;i.time_unit.seconds_per_tick=.5
    assert 'SPEED' in codes(verify(i,trajectory(s)))


def test_differential_turn_and_heading():
    v=vehicle('a',[2.,2.]);v.profile.motion='differential';v.profile.turn_seconds=2
    i=case(v)
    turn=segment('a',[2.,2.],[2.,2.],end=2,kind='TURN');turn['end_yaw']=pi/2
    move=segment('a',[2.,2.],[2.,6.],start=2);move['start_yaw']=move['end_yaw']=pi/2
    assert verify(i,trajectory(turn,move))['valid']
    turn['end']=1;move['start']=1
    assert 'ANGULAR_SPEED' in codes(verify(i,trajectory(turn,move)))
    turn['end']=2;move['start']=2;move['start_yaw']=move['end_yaw']=0
    assert 'HEADING' in codes(verify(i,trajectory(turn,move)))
    v.profile.turn_seconds=0
    assert 'INVALID_GEOMETRY' in codes(verify(i,trajectory(turn,move)))


def test_availability_and_terminal_parking():
    v=vehicle('a',[1.,5.]);v.availability=2;i=case(v)
    assert 'AVAILABILITY' in codes(verify(i,trajectory(segment('a',[1.,5.],[9.,5.]))))
    v.availability=0;v.terminal_parking_id='p';i.parking_slots=[N(id='p',position=[9.,5.],radius=1.,yaw=0.)]
    s=segment('a',[1.,5.],[8.,5.]);s['action_id']='trip'
    assert 'TERMINAL_PARKING' in codes(verify(i,trajectory(s)))
    s['end_position']=[9.,5.]
    assert verify(i,trajectory(s))['valid']
    i.parking_slots[0].radius=.1
    assert 'PARKING_FIT' in codes(verify(i,trajectory(s)))


def test_service_link_mutation_and_unknown_action():
    i=case(vehicle('a',[2.,2.]));i.horizon=4;i.docks=[N(id='d',position=[2.,2.],yaw=0.)]
    s=segment('a',[2.,2.],[2.,2.],kind='SERVICE');s.update(action_id='load',job_id='j')
    a=dict(id='load',type='C_source',start=0.,end=4.,vehicle_id='a',job_id='j',resources=[dict(kind='dock',id='d')])
    p=dict(instance_hash=i.content_hash(),actions=[a],vehicle_timeline=[])
    assert verify(i,trajectory(s),plan=p)['valid']
    s['loaded']=True
    assert 'SERVICE_CARGO' in codes(verify(i,trajectory(s),plan=p))
    s['loaded']=False;s['action_id']='unknown'
    assert 'ACTION_LINK' in codes(verify(i,trajectory(s),plan=p))


def test_empty_endpoints_and_action_coverage():
    i=case(vehicle('a',[1.,5.]));i.horizon=4;i.docks=[N(id='d',position=[9.,5.],yaw=None)]
    s=segment('a',[1.,5.],[8.,5.]);s['action_id']='timeline/e'
    a=dict(id='e',type='EMPTY_MOVE',start=0.,end=4.,vehicle_id='a',origin=dict(kind='initial',id='a'),destination=dict(kind='dock',id='d'))
    p=dict(instance_hash=i.content_hash(),actions=[],vehicle_timeline=[a])
    assert 'MOVE_ENDPOINT' in codes(verify(i,trajectory(s),plan=p))
    s['end_position']=[9.,5.];assert verify(i,trajectory(s),plan=p)['valid']
    s['action_id']=None
    assert 'ACTION_COVERAGE' in codes(verify(i,trajectory(s),plan=p))


def test_checker_has_no_routing_or_solver_dependency():
    import ast,inspect
    import fms.validation.spatial as module
    imports=[n.module for n in ast.walk(ast.parse(inspect.getsource(module))) if isinstance(n,ast.ImportFrom)]
    assert all(not name.startswith(('fms.routing','fms.scheduling','ortools')) for name in imports if name)


@pytest.mark.parametrize('profile',['spatial','differential'])
def test_real_export_and_independent_mutations(profile):
    import json
    from pathlib import Path
    from fms.domain.schemas import load_instance
    from fms.simulation.spatial_replay import spatial_replay
    root=Path(__file__).resolve().parents[2]
    i=load_instance(root/f'instances/tiny/p5_{profile}.yaml')
    p=json.loads((root/f'instances/regression/p5_{profile}_plan.json').read_text())
    output=spatial_replay(i,p)
    assert output['report']['status']=='SPATIOTEMPORAL_VALIDATED',output['report']
    tr=output['trajectories'];trace=output['trace']
    assert verify(i,tr,plan=p,trace=trace)['valid']
    for field,code in [('instance_hash','INSTANCE_HASH'),('plan_hash','PLAN_HASH'),('trace_hash','TRACE_HASH')]:
        wrong=deepcopy(tr);wrong[field]='not-the-evidence'
        assert code in codes(verify(i,wrong,plan=p,trace=trace))
    wrong=deepcopy(tr);wrong['horizon']-=1
    for s in wrong['segments']:
        if s['end']>wrong['horizon']:s['end']=wrong['horizon']
    assert 'HORIZON' in codes(verify(i,wrong,plan=p,trace=trace))
    wrong=deepcopy(tr)
    wait=next(s for s in wrong['segments'] if s['type']=='WAIT' and s['action_id'] is None)
    wait['loaded']=not wait['loaded'];wait['job_id']='invented'
    assert 'WAIT_CARGO' in codes(verify(i,wrong,plan=p,trace=trace))


def test_static_witness_timestamps_and_conservative_tolerance():
    i=case(vehicle('a',[1.,5.]));s=segment('a',[1.,5.],[9.,5.])
    i.obstacles=[N(id='box',minimum=[4.,4.],maximum=[6.,6.])]
    d=next(d for d in verify(i,trajectory(s))['diagnostics'] if d['code']=='OBSTACLE')
    assert d['timestamp']==pytest.approx(1.5) and d['clearance']==0
    i.obstacles=[];i.arms=[N(id='body',position=[5.,5.7],radius=.4)]
    assert verify(i,trajectory(s))['valid']
    i.spatial_config=N(tolerance=.11)
    d=next(d for d in verify(i,trajectory(s))['diagnostics'] if d['code']=='SOLID_BODY')
    assert d['timestamp']==pytest.approx(2.)


@pytest.mark.parametrize('family',['circle_circle','circle_rectangle','rectangle_rectangle','circle_border','rectangle_outside'])
def test_invalid_fixed_layout_even_when_vehicle_is_far(family):
    i=case(vehicle('a',[1.,1.]));s=segment('a',[1.,1.],[1.,1.],kind='WAIT')
    if family=='circle_circle':
        i.machines=[N(id='m',position=[8.,8.],radius=1.)]
        i.arms=[N(id='arm',position=[9.,8.],radius=.5)]
    elif family=='circle_rectangle':
        i.machines=[N(id='m',position=[8.,8.],radius=1.)]
        i.obstacles=[N(id='box',minimum=[8.,8.],maximum=[9.,9.])]
    elif family=='rectangle_rectangle':
        i.obstacles=[N(id='a',minimum=[8.,8.],maximum=[9.,9.]),N(id='b',minimum=[8.5,8.5],maximum=[10.,10.])]
    elif family=='circle_border':i.machines=[N(id='m',position=[11.8,8.],radius=1.)]
    else:i.obstacles=[N(id='box',minimum=[8.,8.],maximum=[13.,9.])]
    assert 'INVALID_GEOMETRY' in codes(verify(i,trajectory(s)))


def test_wait_permission_independent_of_router():
    i=case(vehicle('a',[1.,5.]));i.spatial_config=N(tolerance=1e-8,allow_wait=False)
    tr=trajectory(segment('a',[1.,5.],[4.,5.],end=1),segment('a',[4.,5.],[4.,5.],start=1,end=2,kind='WAIT'),segment('a',[4.,5.],[10.,5.],start=2))
    assert 'WAIT_PERMISSION' in codes(verify(i,tr))
    i.spatial_config.allow_wait=True
    assert verify(i,tr)['valid']
    i.spatial_config.allow_wait=False;i.docks=[N(id='d',position=[4.,5.],yaw=None)]
    assert verify(i,tr)['valid']
