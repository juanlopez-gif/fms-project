"""Joint oracle tests independent of CP model construction."""
import copy
from pathlib import Path
import pytest
from fms.domain.schemas import Instance, load_instance
from fms.routing.graph import build_graph
from fms.validation.spacetime_enumeration import enumerate_joint, _separated

ROOT=Path(__file__).parents[2]

def tiny(**changes):
    data=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump()
    data.update(changes)
    return Instance.model_validate(data)

def oracle(instance,**kwargs):
    return enumerate_joint(instance,{v.id:build_graph(instance,v) for v in instance.vehicles},**kwargs)

def test_joint_hand_calculated_optimum_and_multitick_transit():
    # 6 handling ticks + 2 process ticks + 2+2 loaded travel ticks.
    result=oracle(tiny())
    assert result['exhaustive'] and result['status']=='OPTIMAL'
    assert (result['objective'],result['secondary_objective'])==(12,4)
    assert result['states']>0 and result['transitions']>result['states']

def test_horizon_proof_differs_from_budget_exhaustion():
    result=oracle(tiny(horizon=11))
    assert result['exhaustive'] and result['status']=='INFEASIBLE'
    for limits in ({'max_seconds':0},{'max_states':2},{'max_transitions':2}):
        result=oracle(tiny(),**limits)
        assert not result['exhaustive'] and result['status']=='UNKNOWN'
        assert result['objective'] is None

def test_calendar_requires_postponing_joint_services():
    raw=tiny().model_dump();raw['horizon']=24
    raw['machines'][0]['calendar']=[{'start':5,'end':9}]
    # Arrival D finishes t4; L could occupy machine t4..8, but calendar
    # requires delaying L to9. Then L9..10,P10..12,U12..13,C13..14,
    # loaded travel14..16,D_sink16..17.
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and result['objective']==17

def test_release_and_terminal_parking_are_not_erased():
    raw=tiny().model_dump();raw['jobs'][0]['release']=3.
    result=oracle(Instance.model_validate(raw))
    assert result['objective']==15
    raw=tiny(horizon=12).model_dump();raw['vehicles'][0]['terminal_parking_id']='park0'
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and result['status']=='INFEASIBLE'

def test_alternative_is_selected_inside_joint_enumeration():
    raw=tiny().model_dump();raw['horizon']=20
    raw['jobs'][0]['operations'][0]['alternatives'][0]['duration']=6.
    raw['jobs'][0]['operations'][0]['alternatives'].append({'machine_id':'M1','duration':1.})
    raw['machines'].append(dict(id='M1',position=[4.5,3.],radius=.3,capacity=1,in_buffer='IN_M1',out_buffer='OUT_M1',dock='dock_M1',calendar=[]))
    raw['buffers'] += [dict(id=k+'_M1',position=p,radius=.1,capacity=1,machine_id='M1',kind=k) for k,p in [('IN',[4.,2.8]),('OUT',[5.,2.8])]]
    raw['docks'].append(dict(id='dock_M1',position=[4.5,1.],radius=.2,capacity=1))
    raw['arms'].append(dict(id='R1',position=[4.5,2.3],radius=.1,capacity=1,reach=1.5,initial_pose='home',profile='home',service_duration=1.,compatible_machines=['M1']))
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and result['best_machine']=='M1'
    assert result['objective']==12

def test_unsupported_input_does_not_claim_infeasibility():
    raw=tiny().model_dump();raw['jobs'][0]['operations'].append(copy.deepcopy(raw['jobs'][0]['operations'][0]))
    raw['jobs'][0]['operations'][1]['id']='second'
    result=oracle(Instance.model_validate(raw))
    assert result['status']=='UNSUPPORTED_FEATURE' and not result['exhaustive']

@pytest.mark.parametrize('a,b,c,d',[
    ([0,0],[2,0],[2,0],[0,0]),
    ([0,1],[2,1],[1,0],[1,2]),
    ([0,0],[2,2],[1,1],[1,1]),
])
def test_analytic_continuous_collision(a,b,c,d):
    assert not _separated(a,b,c,d,.2)
    assert _separated(a,b,[c[0]+10,c[1]],[d[0]+10,d[1]],.2)

def test_unused_second_vehicle_remains_geometrically_present_through_horizon():
    raw=tiny(horizon=12).model_dump()
    idle=copy.deepcopy(raw['vehicles'][0])
    idle.update(id='idle',initial_position=[1.,3.],initial_location_ref={'kind':'parking','id':'park0'},terminal_parking_id='park0',compatible_load_classes=['unused'])
    raw['vehicles'].append(idle)
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==(12,4)
    # The same physical initial position is invalid even if it receives no load.
    raw['vehicles'][1].update(initial_position=[1.,1.],initial_location_ref={'kind':'dock','id':'source_dock'})
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and result['status']=='INFEASIBLE'

def test_differential_quarter_turn_counts_one_tick_without_heading_rounding():
    import math
    raw=tiny().model_dump()
    raw['vehicles'][0]['profile'].update(motion='differential',turn_seconds=1.)
    raw['vehicles'][0]['initial_yaw']=math.pi/2
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==(13,5)

@pytest.mark.parametrize('availability',[0.,100.])
def test_stationary_vehicle_forces_real_detour_and_later_service(availability):
    raw=tiny().model_dump()
    blocker=copy.deepcopy(raw['vehicles'][0])
    blocker.update(id='blocker',initial_position=[2.,1.],initial_location_ref=None,availability=availability,compatible_load_classes=['unused'])
    raw['vehicles'].append(blocker)
    result=oracle(Instance.model_validate(raw))
    # Direct source-to-machine edge passes through (2,1). Independent swept
    # checks reject it; the lattice detour adds two ticks before D can start.
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==(14,6)

def test_never_used_vehicle_retains_initial_state_instead_of_terminal_parking():
    raw=tiny(horizon=12).model_dump()
    idle=copy.deepcopy(raw['vehicles'][0])
    idle.update(id='idle',initial_position=[2.,3.],initial_location_ref=None,terminal_parking_id='park0',compatible_load_classes=['unused'])
    raw['vehicles'].append(idle)
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==(12,4)

def test_fractional_time_unit_and_release_use_conservative_ticks():
    raw=tiny(horizon=32).model_dump()
    raw['time_unit']['seconds_per_tick']=.5
    raw['jobs'][0]['release']=.25
    result=oracle(Instance.model_validate(raw))
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==(25,8)

def test_graph_cannot_relabel_a_dock_to_fake_service_location():
    instance=tiny()
    graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    graphs['AMR0']['endpoints']['dock:dock_M0']=graphs['AMR0']['endpoints']['dock:source_dock']
    result=enumerate_joint(instance,graphs)
    assert result['status']=='UNSUPPORTED_FEATURE' and not result['exhaustive']
    assert 'physical location' in result['diagnostics'][0]

def test_arm_workspace_obstacle_cannot_receive_false_exhaustive_optimum():
    # A1-P6-ORACLE-ARM-OBSTACLE: obstacle clears bodies and mobile routes,
    # but intersects the circular workspace required by the spatial arm profile.
    raw=tiny().model_dump()
    raw['obstacles']=[{'id':'workspace_obstacle','minimum':[1.5,2.5],'maximum':[1.6,2.6]}]
    instance=Instance.model_validate(raw)
    graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and result['status']=='INFEASIBLE'
    from fms.routing.spacetime_model import solve
    assert solve(instance,graphs=graphs,root=ROOT).status=='INFEASIBLE'


def split_carrier_case(with_parking=False):
    raw=tiny().model_dump()
    second=copy.deepcopy(raw['vehicles'][0])
    second.update(id='B',initial_position=[5.,1.],initial_location_ref={'kind':'dock','id':'sink_dock'})
    raw['vehicles'].append(second)
    if with_parking:raw['vehicles'][0]['terminal_parking_id']='park0'
    instance=Instance.model_validate(raw);graphs={}
    for v in instance.vehicles:
        nodes={n:{'position':p,'can_wait':True} for n,p in [('s',[1.,1.]),('m',[3.,1.]),('d',[5.,1.]),('p',[1.,3.])]}
        edges={n:[] for n in nodes}
        a,b=('s','m') if v.id=='AMR0' else ('m','d')
        edges[a]=[b];edges[b]=[a]
        if with_parking and v.id=='AMR0':edges['m'].append('p');edges['p']=['m']
        graphs[v.id]=dict(status='OK',cache_key='independent_split_carrier_regression',nodes=nodes,edges=edges,endpoints={'dock:source_dock':'s','dock:dock_M0':'m','dock:sink_dock':'d','parking:park0':'p','initial:'+v.id:'s' if v.id=='AMR0' else 'd'})
    return instance,graphs


def test_last_unload_pose_persists_when_carriers_change_without_parking():
    # A1-P6-ORACLE-FINAL-PERSISTENCE: AMR0 can deliver only to M0;
    # B can deliver only from M0 to sink. AMR0 cannot leave its final dock,
    # so it blocks B even after the piece has left the vehicle.
    instance,graphs=split_carrier_case()
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and result['status']=='INFEASIBLE'
    from fms.routing.spacetime_model import solve
    assert solve(instance,graphs=graphs,root=ROOT).status=='INFEASIBLE'


def test_terminal_parking_legitimately_clears_dock_for_second_carrier():
    instance,graphs=split_carrier_case(with_parking=True)
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==(12,9)
    from fms.routing.spacetime_model import solve
    plan=solve(instance,graphs=graphs,root=ROOT)
    assert plan.status=='OPTIMAL' and (plan.objective,plan.movement_objective)==(12,9)

@pytest.mark.parametrize('dock',['source_dock','dock_M0','sink_dock'])
def test_service_cannot_invent_wait_transition_at_forbidden_dock(dock):
    # A2-P6-ORACLE-NO-WAIT: service immobilization must intersect the
    # supplied transition relation, not silently insert a stationary arc.
    instance=tiny();graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    graph=graphs['AMR0'];graph['nodes'][graph['endpoints']['dock:'+dock]]['can_wait']=False
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and result['status']=='INFEASIBLE'
    from fms.routing.spacetime_model import solve
    assert solve(instance,graphs=graphs,root=ROOT).status=='INFEASIBLE'

@pytest.mark.parametrize('availability,expected',[(0.,'OPTIMAL'),(1.,'INFEASIBLE')])
def test_availability_obeys_initial_node_transition_relation(availability,expected):
    raw=tiny(horizon=24).model_dump()
    raw['vehicles'][0].update(initial_position=[1.,3.],initial_location_ref={'kind':'parking','id':'park0'},availability=availability)
    instance=Instance.model_validate(raw);graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    graph=graphs['AMR0'];graph['nodes'][graph['endpoints']['initial:AMR0']]['can_wait']=False
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and result['status']==expected
    from fms.routing.spacetime_model import solve
    plan=solve(instance,graphs=graphs,root=ROOT)
    assert plan.status==expected
    if expected=='OPTIMAL':assert (result['objective'],result['secondary_objective'])==(plan.objective,plan.movement_objective)==(16,8)

def test_unused_vehicle_cannot_invent_initial_wait_transition():
    raw=tiny().model_dump();idle=copy.deepcopy(raw['vehicles'][0])
    idle.update(id='idle',initial_position=[1.,3.],initial_location_ref={'kind':'parking','id':'park0'},compatible_load_classes=['unused'])
    raw['vehicles'].append(idle);instance=Instance.model_validate(raw)
    graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    graph=graphs['idle'];graph['nodes'][graph['endpoints']['initial:idle']]['can_wait']=False
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and result['status']=='INFEASIBLE'
    from fms.routing.spacetime_model import solve
    assert solve(instance,graphs=graphs,root=ROOT).status=='INFEASIBLE'

def test_no_wait_intermediate_node_still_allows_valid_transit():
    raw=tiny().model_dump();blocker=copy.deepcopy(raw['vehicles'][0])
    blocker.update(id='blocker',initial_position=[2.,1.],initial_location_ref=None,compatible_load_classes=['unused'])
    raw['vehicles'].append(blocker);instance=Instance.model_validate(raw)
    graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    for graph in graphs.values():
        for node in graph['nodes'].values():
            if node['position']==[2.,2.]:node['can_wait']=False
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==(14,6)
    from fms.routing.spacetime_model import solve
    plan=solve(instance,graphs=graphs,root=ROOT)
    assert plan.status=='OPTIMAL' and (plan.objective,plan.movement_objective)==(14,6)

@pytest.mark.parametrize('mutation',[
    'coincident_arms','touching_arms','solid_border','solid_obstacle',
    'overlapping_obstacles','touching_obstacles','small_parking','unknown_parking',
])
def test_fixed_layout_preconditions_reject_invalid_domain_before_certificate(mutation):
    # A3-P6-ORACLE-FIXED-GEOMETRY and the rest of the fixed-layout contract.
    base=tiny();graphs={v.id:build_graph(base,v) for v in base.vehicles};raw=base.model_dump()
    if mutation in ('coincident_arms','touching_arms'):
        arm=copy.deepcopy(raw['arms'][0]);arm['id']='duplicate_arm'
        if mutation=='touching_arms':arm['position']=[3.2,2.3]
        raw['arms'].append(arm)
    elif mutation=='solid_border':raw['arms'][1]['position']=[.1,2.]
    elif mutation=='solid_obstacle':raw['obstacles']=[dict(id='solid_intersection',minimum=[2.95,2.25],maximum=[3.05,2.35])]
    elif mutation in ('overlapping_obstacles','touching_obstacles'):
        raw['obstacles']=[dict(id='box1',minimum=[1.6,3.4],maximum=[1.7,3.5]),dict(id='box2',minimum=[1.65,3.45] if mutation=='overlapping_obstacles' else [1.7,3.5],maximum=[1.8,3.6])]
    else:
        raw['vehicles'][0]['terminal_parking_id']='park0' if mutation=='small_parking' else 'missing'
        if mutation=='small_parking':raw['parking_slots'][0]['radius']=.05
        else:
            with pytest.raises(ValueError, match='unknown terminal parking'):
                Instance.model_validate(raw)
            return
    instance=Instance.model_validate(raw)
    result=enumerate_joint(instance,graphs)
    assert result['status']=='MODEL_INVALID' and not result['exhaustive'] and result['objective'] is None
    assert result['diagnostics']
    from fms.routing.spacetime_model import solve
    assert solve(instance,graphs=graphs,root=ROOT).status=='MODEL_INVALID'

@pytest.mark.parametrize('mutation',['unknown_endpoint','nonfinite_unused_node','empty_transitions','short_edge','missing_status'])
def test_graph_preconditions_cannot_hide_invalid_unused_data(mutation):
    instance=tiny();graphs={v.id:build_graph(instance,v) for v in instance.vehicles};g=graphs['AMR0']
    if mutation=='unknown_endpoint':g['endpoints']['dock:ghost']=g['endpoints']['dock:source_dock']
    elif mutation=='nonfinite_unused_node':
        g['nodes']['bad']={'position':[float('nan'),3.5],'can_wait':True};g['edges']['bad']=[]
    elif mutation=='short_edge':
        g['nodes']['short']={'position':[1.+5e-11,1.],'can_wait':True};g['edges']['short']=[];g['edges'][g['endpoints']['dock:source_dock']].append('short')
    elif mutation=='missing_status':g.pop('status')
    else:
        for node in g['nodes'].values():node['can_wait']=False
        g['edges']={node:[] for node in g['nodes']}
    result=enumerate_joint(instance,graphs)
    assert not result['exhaustive'] and result['objective'] is None
    assert result['status']=='UNSUPPORTED_FEATURE'
    from fms.routing.spacetime_model import solve
    assert solve(instance,graphs=graphs,root=ROOT).status=='MODEL_INVALID'

def test_instance_schema_is_revalidated_before_oracle_certificate():
    instance=tiny();graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    invalid=instance.model_copy(update={'horizon':0})
    result=enumerate_joint(invalid,graphs)
    assert result['status']=='MODEL_INVALID' and not result['exhaustive']

@pytest.mark.parametrize('differential,expected',[(False,(24,16)),(True,(31,23))])
def test_complete_decimal_inputs_define_geometry_ticks_without_float_quotient_loss(differential,expected):
    import math
    # One tick beyond the longer expected completion keeps this exhaustive
    # numerical regression within the explicitly bounded oracle's state budget.
    raw=tiny(horizon=32).model_dump();raw['time_unit']['seconds_per_tick']=.01
    for arm in raw['arms']:arm['service_duration']=.01
    raw['jobs'][0]['operations'][0]['alternatives'][0]['duration']=.02
    # Serialized speed is28.57142857142857: exact2/speed/.01 is slightly
    # greater than7, although the intermediate binary quotient rounds to.07.
    raw['vehicles'][0]['profile']['speed']=2/.07
    if differential:
        raw['vehicles'][0]['profile'].update(motion='differential',turn_seconds=.07)
        raw['vehicles'][0]['initial_yaw']=math.pi/2
    instance=Instance.model_validate(raw);graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==expected
    from fms.routing.spacetime_model import solve
    plan=solve(instance,graphs=graphs,root=ROOT)
    assert plan.status=='OPTIMAL' and (plan.objective,plan.movement_objective)==expected
    from fms.simulation.spacetime_replay import verify_bundle
    report=verify_bundle(instance,plan)['report']
    assert not report['executable'] and any(d.get('code')=='ARM_SEPARATION' for d in report['diagnostics'])

@pytest.mark.parametrize('small_angle',[5e-11,5e-10])
def test_oriented_automata_have_same_declared_angular_resolution(small_angle):
    import time
    from fms.validation.spacetime_enumeration import _automaton
    from fms.routing.spacetime_model import expand_graph
    raw=tiny().model_dump();raw['vehicles'][0]['profile'].update(motion='differential',turn_seconds=1.)
    instance=Instance.model_validate(raw);v=instance.vehicles[0];g=build_graph(instance,v)
    g['nodes']['tilted']={'position':[2.,1.+small_angle],'can_wait':True};g['edges']['tilted']=[]
    g['edges'][g['endpoints']['dock:source_dock']].append('tilted')
    independent=_automaton(instance,v,g,time.monotonic()+10,100000)
    reference=expand_graph(instance,v,g)
    assert len(independent['positions'])==len(reference['states'])
    assert sum(map(len,independent['adj']))==len(reference['transitions'])

@pytest.mark.parametrize('required_yaw,expected',[(5e-11,(13,5)),(5e-10,(14,6))])
def test_service_yaw_uses_declared_orientation_tolerance(required_yaw,expected):
    raw=tiny().model_dump();raw['vehicles'][0]['profile'].update(motion='differential',turn_seconds=1.)
    for dock in raw['docks']:
        if dock['id']=='source_dock':dock.update(yaw=required_yaw,yaw_tolerance=0.)
    instance=Instance.model_validate(raw);graphs={v.id:build_graph(instance,v) for v in instance.vehicles}
    result=enumerate_joint(instance,graphs)
    assert result['exhaustive'] and (result['objective'],result['secondary_objective'])==expected
    from fms.routing.spacetime_model import solve
    plan=solve(instance,graphs=graphs,root=ROOT)
    assert plan.status=='OPTIMAL' and (plan.objective,plan.movement_objective)==expected
    from fms.simulation.spacetime_replay import verify_bundle
    report=verify_bundle(instance,plan)['report']
    assert not report['executable'] and any(d.get('code')=='ARM_SEPARATION' for d in report['diagnostics'])


def two_jobs(horizon,jobs=2):
    # Built as in the P12-T10 oracle: J1 copies J0; AMR1 copies AMR0 at park0.
    raw=tiny(horizon=horizon).model_dump()
    for n in range(1,jobs):
        job=copy.deepcopy(raw['jobs'][0]);job['id']=f'J{n}';job['operations'][0]['id']=f'J{n}_O0'
        raw['jobs'].append(job)
    vehicle=copy.deepcopy(raw['vehicles'][0]);vehicle['id']='AMR1';vehicle['initial_position']=[1.,3.]
    vehicle['initial_location_ref']={'kind':'parking','id':'park0'};raw['vehicles'].append(vehicle)
    return Instance.model_validate(raw)

TWO_JOB_BUDGET=dict(max_seconds=900.,max_states=10**8,max_transitions=10**9)

def test_two_jobs_share_machine_arms_and_vehicles_exhaustively():
    # Reference CP (spatial-reference) value: OPTIMAL (20,12). Ignoring the
    # shared machine/arm/buffer would allow a makespan below 20.
    result=oracle(two_jobs(21),**TWO_JOB_BUDGET)
    assert result['exhaustive'] and result['status']=='OPTIMAL'
    assert (result['objective'],result['secondary_objective'])==(20,12)
    assert result['best_machines']==['M0','M0']

def test_two_jobs_short_horizon_is_exhaustive_infeasibility():
    result=oracle(two_jobs(19),**TWO_JOB_BUDGET)
    assert result['exhaustive'] and result['status']=='INFEASIBLE'
    assert result['objective'] is None

@pytest.mark.parametrize('limits',[{'max_seconds':0},{'max_states':2},{'max_transitions':2},{'max_states':5000}])
def test_two_jobs_budget_exhaustion_is_unknown(limits):
    result=oracle(two_jobs(21),**{**TWO_JOB_BUDGET,**limits})
    assert result['status']=='UNKNOWN' and not result['exhaustive']
    assert result['objective'] is None and result['secondary_objective'] is None

def test_three_jobs_are_unsupported_not_infeasible():
    result=oracle(two_jobs(21,jobs=3),**TWO_JOB_BUDGET)
    assert result['status']=='UNSUPPORTED_FEATURE' and not result['exhaustive']
    assert result['objective'] is None
