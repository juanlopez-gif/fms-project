"""Operator-facing regression coverage for the physical audit."""
from copy import deepcopy
import json
import math
from pathlib import Path

import pytest
import yaml
from fms.cli import main
from fms.domain.schemas import Instance, load_instance
from fms.experiments.config import load_config as load_benchmark
from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.config import load_config as load_layout
from fms.layout import search
from fms.routing.graph import build_graph
from fms.validation.spacetime_enumeration import enumerate_joint
from fms.routing.spacetime_model import BuildBudgetExceeded, expand_graph, solve
from fms.simulation.spacetime_replay import verify_bundle

ROOT = Path(__file__).resolve().parents[2]
TINY = ROOT / 'instances/tiny/p6_joint.json'


@pytest.mark.parametrize('edit,detail', [
    ({'initial_location_ref': {'kind':'dock','id':'dock_M0'}}, 'position mismatch'),
    ({'initial_location_ref': {'kind':'dock','id':'absent'}}, 'dock:absent'),
    ({'initial_location_ref': {'kind':'parking','id':'source_dock'}}, 'parking:source_dock'),
    ({'initial_location_ref': {'kind':'initial','id':'AMR0'}}, 'initial:AMR0'),
    ({'terminal_parking_id':'nonexistent'}, 'unknown terminal parking'),
])
def test_vehicle_references_validated_before_planning(edit, detail, tmp_path, capsys):
    raw = json.loads(TINY.read_text())
    raw['vehicles'][0].update(edit)
    path = tmp_path/'input.json'
    path.write_text(json.dumps(raw))
    assert main(['validate-instance','--instance',str(path)]) == 2
    assert detail in capsys.readouterr().err


def test_identity_layout_preserves_entire_input():
    instance = load_instance(TINY)
    assert apply_candidate(instance, LayoutCandidate(id='identity')).model_dump() == instance.model_dump()


def test_exact_service_yaw_and_modular_boundaries():
    raw = json.loads(TINY.read_text())
    raw['vehicles'][0]['initial_yaw'] = .1
    for dock in raw['docks']:
        dock.update(yaw=.1, yaw_tolerance=0.)
    instance = Instance.model_validate(raw)
    plan = solve(instance, root=ROOT)
    assert (plan.status, plan.objective, plan.movement_objective) == ('OPTIMAL',12,4)
    oracle = enumerate_joint(instance, {v.id:build_graph(instance,v) for v in instance.vehicles})
    assert oracle['exhaustive'] and (oracle['objective'],oracle['secondary_objective'])==(12,4)
    assert all(s.start_yaw==s.end_yaw==.1 for s in plan.trajectories)
    assert verify_bundle(instance, plan)['report']['executable']
    raw['docks'][1]['yaw'] = math.nextafter(.1, math.inf)
    assert solve(Instance.model_validate(raw),root=ROOT).status=='INFEASIBLE'
    # Represented pi is a binary approximation. Its actual circular distance
    # from -pi is positive and below 3e-16 radians.
    raw['vehicles'][0]['initial_yaw'] = -math.pi
    for dock in raw['docks']:
        dock.update(yaw=math.pi, yaw_tolerance=3e-16)
    instance = Instance.model_validate(raw)
    assert verify_bundle(instance, solve(instance,root=ROOT))['report']['executable']
    raw['docks'][0]['yaw_tolerance'] = 1e-16
    assert solve(Instance.model_validate(raw),root=ROOT).status=='INFEASIBLE'


@pytest.mark.parametrize('kind', ['dock','parking'])
@pytest.mark.parametrize('rate,tolerance,expected', [(0.,0.,'NO_PATH_IN_DISCRETIZATION'),
                                                      (0.,math.pi/2,'FOUND'),(1.,0.,'FOUND')])
def test_route_resolves_destination_pose(kind,rate,tolerance,expected,tmp_path):
    raw = json.loads(TINY.read_text())
    raw['vehicles'][0]['profile']['turn_seconds'] = rate
    destination = raw['docks'][-1] if kind=='dock' else raw['parking_slots'][0]
    destination.update(yaw=math.pi/2, yaw_tolerance=tolerance)
    src=tmp_path/'input.json';out=tmp_path/'route.json';src.write_text(json.dumps(raw))
    rc=main(['route','--instance',str(src),'--origin','initial:AMR0','--destination',
             kind+':'+destination['id'],'--vehicle','AMR0','--out',str(out)])
    route=json.loads(out.read_text())
    assert route['status']==expected and rc==(0 if expected=='FOUND' else 4)
    from fms.routing.pathfinding import route as route_api
    checked=Instance.model_validate(raw)
    individual=route_api(checked,checked.vehicles[0],'initial:AMR0',kind+':'+destination['id'])
    assert individual['status']==expected and individual['segments']==route['segments']

    if expected=='FOUND':
        segments=route['segments']
        assert segments[-1]['end_position']==destination['position']
        assert segments[-1]['end_yaw']==(math.pi/2 if rate else 0.)
        for first,second in zip(segments,segments[1:]):
            assert first['end']==second['start']
            assert first['end_position']==second['start_position']
            assert first['end_yaw']==second['start_yaw']
    else:
        assert not route['executable'] and 'not continuous infeasibility' in route['diagnostics'][0]


def test_resource_limits_remain_inconclusive_in_the_cli(tmp_path):
    raw=json.loads(TINY.read_text())
    raw['spatial_config']['max_nodes']=1
    limited=tmp_path/'limited.json'; limited.write_text(json.dumps(raw))
    out=tmp_path/'limited'
    assert main(['--root',str(ROOT),'solve','--profile','spatial-reference','--instance',str(limited),'--out',str(out)])==4
    plan=json.loads((out/'plan.json').read_text())
    assert plan['status']=='UNKNOWN' and not plan['solver_invoked']
    assert plan['metadata']['stage']=='graph' and plan['metadata']['budget']['max_nodes']==1
    instance=load_instance(TINY)
    good=solve(instance,root=ROOT)
    assert (good.objective,good.movement_objective)==(12,4)
    plan_path=tmp_path/'good.json';plan_path.write_text(good.model_dump_json())
    for events,rc,status in [(0,4,'BUDGET_EXHAUSTED'),(1000,0,'SPATIOTEMPORAL_VALIDATED')]:
        dest=tmp_path/str(events)
        assert main(['--root',str(ROOT),'spatial-replay','--instance',str(TINY),'--plan',str(plan_path),
                     '--out',str(dest),'--max-events',str(events)])==rc
        bundle=json.loads((dest/'spatial_bundle.json').read_text())
        assert bundle['report']['status']==status
        if rc:
            assert bundle['trace']['status']==status
            assert bundle['report']['budget']==dict(max_events=0)
            assert bundle['report']['stage']=='event_replay'
            assert not bundle['report']['executable'] and not bundle['report']['geometry_validated']
    damaged=good.model_dump()
    damaged['trajectories'][0]['start_position']=[-10.,0.]
    report=verify_bundle(instance,damaged)['report']
    assert report['status']=='SPATIAL_INVALID' and not report.get('retryable')


@pytest.mark.parametrize('fmt',['yaml','json'])
@pytest.mark.parametrize('path,loader,key',[
    ('instances/tiny/p6_joint.json',load_instance,'horizon'),
    ('instances/tiny/p6_joint.json',load_instance,'duration'),
    ('experiments/layout.yaml',load_layout,'routing_seconds'),
    ('experiments/comparison_tiny.yaml',load_benchmark,'solver_seconds'),
])
def test_structured_inputs_reject_duplicates_at_location(fmt,path,loader,key,tmp_path):
    text=(ROOT/path).read_text()
    document=json.loads(text) if path.endswith('.json') else yaml.safe_load(text)
    dump=(lambda data: json.dumps(data,indent=2)) if fmt=='json' else (lambda data: yaml.safe_dump(data,sort_keys=False))
    source=tmp_path/('input.'+fmt);source.write_text(dump(document))
    assert loader(source)
    lines=source.read_text().splitlines()
    index=next(i for i,line in enumerate(lines) if line.strip().split(':')[0].strip('"')==key)
    line=lines[index]
    if fmt=='json':
        lines.insert(index,line.rstrip(',')+',')
    else:
        lines.insert(index,line)
    source.write_text('\n'.join(lines))
    with pytest.raises(ValueError) as raised:loader(source)
    assert key in str(raised.value) and str(source) in str(raised.value)
    assert f'line {index+2}' in str(raised.value)
    assert 'column' in str(raised.value)


def test_horizon_filter_and_clock_inside_expansion():
    instance=load_instance(TINY)
    graph={'status':'OK','nodes':{'a':{'position':[1.,1.],'can_wait':True},
                                 'b':{'position':[5.,1.],'can_wait':True}},
           'edges':{'a':['b'],'b':[]},'endpoints':{'initial:AMR0':'a'}}
    vehicle=instance.vehicles[0]
    vehicle.profile.speed=.25
    valid=expand_graph(instance,vehicle,graph)
    assert [m['duration'] for m in valid['macros'] if m['type']=='MOVE']==[16]
    vehicle.profile.speed=.24
    short=expand_graph(instance,vehicle,graph)
    assert len(short['states'])==2 and len(short['transitions'])==2
    # Expire only after the first seven transit ticks have been materialized.
    vehicle.profile.speed=.25
    calls=0
    def clock():
        nonlocal calls
        calls+=1
        return float(calls)
    with pytest.raises(BuildBudgetExceeded,match='automaton') as raised:
        expand_graph(instance,vehicle,graph,deadline=19.,clock=clock)
    assert calls==19 and raised.value.stage=='automaton'

    # With no waits and all movement longer than H, the domain is sound and
    # exhaustive search proves finite-horizon infeasibility.
    vehicle.profile.speed=.0002
    full=build_graph(instance,vehicle)
    for node in full['nodes'].values():
        node['can_wait']=False
    graphs={vehicle.id:full}
    assert solve(instance,root=ROOT,graphs=graphs).status=='INFEASIBLE'
    oracle=enumerate_joint(instance,graphs)
    assert oracle['exhaustive'] and oracle['status']=='INFEASIBLE'


def test_layout_decisions_compare_common_physical_units(tmp_path, monkeypatch):
    fixture=json.loads((ROOT/'instances/tiny/layout_design_center.json').read_text())
    config=load_layout(ROOT/'experiments/layout.yaml').model_dump()
    config['candidates']=config['candidates'][:2]
    config.update(scenarios=[], design_scenario_ids=['one','two'],evaluation_scenario_ids=['held'])
    for index,name in enumerate(['one','two','held']):
        config['scenarios'].append(dict(id=name,instance=str(tmp_path/(name+'.json'))))
    evaluated=[]
    def write(units):
        for index,(scenario,unit) in enumerate(zip(config['scenarios'],units)):
            raw=deepcopy(fixture);raw['instance_id']=scenario['id']
            raw['time_unit']['seconds_per_tick']=unit;raw['jobs'][0]['release']=index+1
            Path(scenario['instance']).write_text(json.dumps(raw))
    def evaluate(instance,*args,**kwargs):
        evaluated.append(instance.instance_id)
        center=instance.machines[0].position==fixture['machines'][0]['position']
        seconds=10 if center else (4 if instance.instance_id=='one' else 40)
        ticks=int(seconds/instance.time_unit.seconds_per_tick)
        return dict(status='FEASIBLE', objective=ticks, movement=0, operational_optimal=True,cache_hit=False,
                    instance_hash=instance.content_hash(), makespan_lower_bound=dict(scope='validated_spatial_makespan',
                        instance_hash=instance.content_hash(), lower_bound_ticks=ticks))
    monkeypatch.setattr(search,'evaluate',evaluate)
    for units in [(1.,10.,1.),(1.,1.,10.)]:
        write(units)
        with pytest.raises(ValueError,match='common seconds_per_tick'):search.optimize(config,tmp_path/'mixed',ROOT)
        assert not evaluated
    for unit in (1.,.5):
        write([unit]*3)
        result=search.optimize(config,tmp_path/str(unit),ROOT)
        assert result['selected_candidate_id']=='center'
        scores={r['candidate_id']:(r['score_sum'][0]*unit,r['primary_lower_sum']*unit) for r in result['summaries']}
        assert scores=={'left':(44.,44.),'center':(20.,20.)}
        assert not search._strictly_dominated(scores['center'][1],scores['left'][0])
        assert all(row['seconds_per_tick']==unit for row in result['design_results']+result['oos_results'])
        assert result['certificate']['score_unit']=={'unit':'ticks','seconds_per_tick':unit}


@pytest.mark.parametrize('tag',['!!omap','!!pairs'])
def test_ordered_pair_tags_cannot_bypass_mapping_validation(tag):
    from fms.domain.structured_input import load_mapping_document
    with pytest.raises(ValueError,match='budget|YAML'):
        load_mapping_document(f'budget: {tag} [{{solver: 1}}, {{solver: 2}}]', 'yaml')


def test_wrapped_quarter_turn_uses_one_physical_duration_convention():
    from fms.routing.pathfinding import angle_delta
    from fms.validation.yaw import shortest_signed_arc
    from fms.domain.units import turn_ticks
    for a,b in ((3*math.pi/4,-3*math.pi/4),(-3*math.pi/4,3*math.pi/4),(0.1,0.1)):
        assert angle_delta(a,b)==shortest_signed_arc(a,b)
        assert turn_ticks(abs(angle_delta(a,b)),1,1)==turn_ticks(abs(shortest_signed_arc(a,b)),1,1)


@pytest.mark.parametrize('ext,payload',[
    ('yaml','seed: 1\nseed: 2\n'),
    ('json','{"seed":1,"seed":2}')
])
def test_operational_configurations_reject_duplicate_seed(tmp_path,ext,payload,capsys):
    conf=tmp_path/('scenario.'+ext);conf.write_text(payload)
    for command in (
        ['simulate','--instance',str(ROOT/'instances/perturbations/portable_cell.json'),'--replan','--perturbations',str(conf)],
        ['portability','--config',str(conf)],
    ):
        assert main([*command,'--out',str(tmp_path/'unused')])==2
        saved=capsys.readouterr()
        assert 'duplicate' in saved.err.lower() and 'seed' in saved.err

@pytest.mark.parametrize("config", ["item: {<<: {true: inherited}, 1: explicit}", "item: {<<: !custom {solver: 3}}"])
def test_yaml_merge_rejects_unrepresentable_or_tagged_mapping(config):
    from fms.domain.structured_input import load_mapping_document
    with pytest.raises(ValueError):
        load_mapping_document(config, 'yaml')
    assert load_mapping_document("item: {<<: {solver: 2}, solver: 3}", "yaml")=={"item":{"solver":3}}

@pytest.mark.parametrize('source', ['x: !!null bogus', "x: !!binary '@@@'"])
def test_malformed_explicit_yaml_scalar_identifies_location(source):
    from fms.domain.structured_input import load_mapping_document
    with pytest.raises(ValueError, match='line 1'):
        load_mapping_document(source, 'yaml')


def test_yaml_duplicate_alias_points_to_each_key_use():
    from fms.domain.structured_input import load_mapping_document
    with pytest.raises(ValueError) as error:
        load_mapping_document("name: &field solver\nbudget:\n  ? *field\n  : 2\n  ? *field\n  : 3\n", 'yaml')
    assert "line 3, column 5" in str(error.value) and "line 5, column 5" in str(error.value)
    assert load_mapping_document("x: !!binary 'aGk='\ny: !!null null", 'yaml')=={'x':b'hi','y':None}


def test_explicit_empty_graph_never_becomes_a_default_graph(tmp_path):
    graph=tmp_path/'empty.json';graph.write_text('{}')
    out=tmp_path/'run'
    case=Path(__file__).resolve().parents[2]/'instances/tiny/p6_joint.json'
    assert main(['solve','--profile','spatial-reference','--instance',str(case),'--graphs',str(graph),'--out',str(out)])==5
    assert json.loads((out/'plan.json').read_bytes())['status']=='MODEL_INVALID'
    assert not (out/'spatial_bundle.json').exists()


def test_p9_half_turn_agrees_at_each_observed_checkpoint():
    from fms.orchestration.snapshot import build_snapshot
    from fms.simulation.controller import run
    from fms.validation.perturbations import verify_checkpoint
    from fms.visualization.spatial import pose_at
    raw=load_instance(ROOT/'instances/perturbations/portable_cell.json').model_dump()
    v=raw['vehicles'][0];v['initial_yaw']=0.;v['profile']['turn_seconds']=2.
    for dock in raw['docks']:
        dock['yaw']=0. if dock['id']=='source_dock' else math.pi
        dock['yaw_tolerance']=0.
    instance=Instance.model_validate(raw);samples=[]
    result=run(instance,code_snapshot=build_snapshot(),on_checkpoint=samples.append)
    assert result['executable']
    segments=result['plan']['trajectories'];intermediate=[]
    for checkpoint in samples:
        tick=checkpoint['timestamp']
        for turn in segments:
            if turn['type']!='TURN' or turn['start_yaw']!=0 or turn['end_yaw']!=math.pi or not turn['start']<tick<turn['end']:
                continue
            fraction=(tick-turn['start'])/(turn['end']-turn['start'])
            expected=math.pi*fraction
            observed=checkpoint['poses'][v['id']]['yaw']
            rendered=pose_at({'segments':segments},v,tick)['yaw']
            assert observed==pytest.approx(expected) and rendered==pytest.approx(expected)
            assert verify_checkpoint(instance,checkpoint)['valid']
            intermediate.append(tick)
    assert intermediate


@pytest.mark.parametrize('origin,target',[(-3.,3.),(3.,-3.)])
def test_reserved_route_preserves_wrapped_target_for_zero_tolerance_service(origin,target):
    from fms.orchestration.snapshot import build_snapshot
    from fms.routing.pathfinding import route as individual
    from fms.routing.reservations import route as reserved
    from fms.simulation.controller import run
    raw=load_instance(ROOT/'instances/perturbations/portable_cell.json').model_dump()
    raw['vehicles'][0]['initial_yaw']=origin;raw['vehicles'][0]['profile']['turn_seconds']=2.
    for dock in raw['docks']:
        dock['yaw']=origin if dock['id']=='source_dock' else target
        dock['yaw_tolerance']=0.
    instance=Instance.model_validate(raw);vehicle=instance.vehicles[0]
    for route in (individual,reserved):
        result=route(instance,vehicle,'dock:source_dock','dock:dock_M0')
        assert result['status']=='FOUND' and result['end_yaw']==target
    receipt=run(instance,code_snapshot=build_snapshot())
    assert receipt['executable'] and receipt['status']=='FEASIBLE'


@pytest.mark.parametrize('change', ['wait_text','wait_integer','nodes_list','edge_as_text','unknown_node','coordinate_bool','coordinate_shape','bad_endpoint'])
def test_explicit_graph_requires_typed_topology_before_certification(tmp_path,change):
    from fms.validation.spacetime_enumeration import enumerate_joint
    instance=load_instance(TINY);vehicle=instance.vehicles[0]
    graph=build_graph(instance,vehicle,use_cache=False);node=next(iter(graph['nodes']))
    if change=='wait_text':graph['nodes'][node]['can_wait']='false'
    elif change=='wait_integer':graph['nodes'][node]['can_wait']=1
    elif change=='nodes_list':graph['nodes']=[]
    elif change=='edge_as_text':graph['edges'][node]=node
    elif change=='unknown_node':graph['edges'][node]=['missing-node']
    elif change=='coordinate_bool':graph['nodes'][node]['position']=[True,1.]
    elif change=='coordinate_shape':graph['nodes'][node]['position']=[1.]
    elif change=='bad_endpoint':graph['endpoints']['initial:'+vehicle.id]=[]
    graphs={vehicle.id:graph}
    path=tmp_path/'graph.json';path.write_text(json.dumps(graphs));out=tmp_path/'run'
    assert main(['solve','--profile','spatial-reference','--instance',str(TINY),'--graphs',str(path),'--out',str(out)])==5
    assert json.loads((out/'plan.json').read_bytes())['status']=='MODEL_INVALID'
    assert not (out/'spatial_bundle.json').exists()
    oracle = enumerate_joint(instance, graphs)
    assert not oracle['exhaustive'] and oracle['status'] == 'UNSUPPORTED_FEATURE'
    assert oracle['diagnostics']


@pytest.mark.parametrize('change', ['initial', 'drift', 'discontinuity'])
def test_replay_requires_exact_heading_without_an_explicit_turn(change):
    raw = load_instance(TINY).model_dump()
    raw['vehicles'][0]['initial_yaw'] = 0.1
    for dock in raw['docks']:
        dock.update(yaw=0.1, yaw_tolerance=0)
    nominal = Instance.model_validate(raw)
    plan = solve(nominal, root=ROOT).model_dump()
    assert (plan['objective'], plan['movement_objective']) == (12, 4)
    assert verify_bundle(nominal, plan)['report']['executable']
    assert nominal.vehicles[0].profile.turn_seconds == 0
    segments = plan['trajectories']
    if change == 'initial':
        raw['vehicles'][0]['initial_yaw'] += 5e-9
        expected = 'SERVICE_HEADING_HISTORY'
    elif change == 'discontinuity':
        segments[-1].update(start_yaw=0.100000005, end_yaw=0.100000005)
        expected = 'HEADING_HISTORY'
    else:
        for dock in raw['docks']:
            dock['yaw'] = None
        for index, segment in enumerate(segments):
            segment.update(start_yaw=0.1 + index * 4.5e-9, end_yaw=0.1 + (index + 1) * 4.5e-9)
        assert segments[-1]['end_yaw'] - segments[0]['start_yaw'] > 1e-8
        expected = 'HEADING_HISTORY'
    instance = Instance.model_validate(raw)
    plan['instance_hash'] = instance.content_hash()
    report = verify_bundle(instance, plan)['report']
    assert not report['executable'] and report['status'] == 'SPATIAL_INVALID'
    assert expected in {issue['code'] for issue in report['diagnostics']}


@pytest.mark.parametrize(('unit', 'physical_turn', 'minimum_ticks'), [(1., 1.000000005, 2), (1e-9, 3e-9, 3)])
def test_replay_obeys_physical_quarter_turn_time_at_the_integer_boundary(unit, physical_turn, minimum_ticks):
    raw = load_instance(TINY).model_dump()
    raw['time_unit']['seconds_per_tick'] = unit
    for arm in raw['arms']:
        arm['service_duration'] *= unit
    for job in raw['jobs']:
        for operation in job['operations']:
            for alternative in operation['alternatives']:
                alternative['duration'] *= unit
    profile = raw['vehicles'][0]['profile']
    profile['turn_seconds'] = unit
    profile['speed'] = 1. if unit == 1 else 1e9
    for dock in raw['docks']:
        dock.update(yaw=0 if dock['id'] == 'source_dock' else math.pi / 2, yaw_tolerance=0)
    nominal = Instance.model_validate(raw)
    plan = solve(nominal, root=ROOT).model_dump()
    assert verify_bundle(nominal, plan)['report']['executable']
    assert any(s['type'] == 'TURN' and s['end'] - s['start'] == 1 for s in plan['trajectories'])
    profile['turn_seconds'] = physical_turn
    slower = Instance.model_validate(raw)
    plan['instance_hash'] = slower.content_hash()
    report = verify_bundle(slower, plan)['report']
    assert not report['executable'] and any(d['code'] == 'TURN_DURATION' for d in report['diagnostics'])
    repaired = solve(slower, root=ROOT)
    assert repaired.status == 'OPTIMAL'
    turns = [s for s in repaired.trajectories if s.type == 'TURN']
    assert turns and all(s.end - s.start >= minimum_ticks for s in turns)
    assert verify_bundle(slower, repaired)['report']['executable']


def test_decimal_lattice_merges_exactly_coincident_parking_and_respects_short_edge_domain():
    from fractions import Fraction
    from fms.domain.spatial import MIN_EDGE_LENGTH

    raw = json.loads(TINY.read_text())
    raw['spatial_config']['resolution'] = .6
    raw['parking_slots'][0]['position'] = [1.8, 1.8]
    instance = Instance.model_validate(raw)
    vehicle = instance.vehicles[0]
    graph = build_graph(instance, vehicle, use_cache=False)
    parking = graph['endpoints']['parking:park0']
    assert graph['nodes'][parking]['position'] == [float(3 * Fraction('0.6'))] * 2
    sites = [row['position'] for row in graph['nodes'].values()]
    assert sum(math.dist(pos, [1.8, 1.8]) < MIN_EDGE_LENGTH for pos in sites) == 1
    model = expand_graph(instance, vehicle, graph)
    assert model['transitions']
    # A physically distinct near-endpoint stays distinct. Do not connect it
    # through a translation shorter than the public graph domain permits.
    raw['parking_slots'][0]['position'][0] = math.nextafter(1.8, math.inf)
    near = Instance.model_validate(raw)
    graph = build_graph(near, near.vehicles[0], use_cache=False)
    park_node = graph['endpoints']['parking:park0']
    park_position = graph['nodes'][park_node]['position']
    assert park_position == raw['parking_slots'][0]['position']
    assert any(pos['position'] == [1.8, 1.8] for pos in graph['nodes'].values())
    assert all(math.dist(park_position, graph['nodes'][n]['position']) > MIN_EDGE_LENGTH
               for n in graph['edges'][park_node])
    assert expand_graph(near, near.vehicles[0], graph)['transitions']
    from fms.routing.pathfinding import route as individual_route
    from fms.routing.reservations import route as reserved_route
    lattice_node = next(n for n, row in graph['nodes'].items() if row['position'] == [1.8, 1.8])
    graph['edges'][park_node].append(lattice_node)
    for router in (individual_route, reserved_route):
        rejected = router(near, near.vehicles[0], 'initial:AMR0', 'parking:park0', graph=graph)
        assert rejected['status'] == 'MODEL_INVALID' and 'below supported resolution' in rejected['diagnostics'][0]


@pytest.mark.parametrize('resolution', [2., 1e-308, 5e-324])
def test_finite_resolution_over_budget_stays_retryable(resolution):
    from fms.routing.pathfinding import route

    raw = json.loads(TINY.read_text())
    raw['spatial_config'].update(resolution=resolution, max_nodes=1)
    instance = Instance.model_validate(raw)
    vehicle = instance.vehicles[0]
    graph = build_graph(instance, vehicle, use_cache=False)
    assert graph['status'] == 'BUDGET_EXHAUSTED' and not graph['nodes']
    assert route(instance, vehicle, 'initial:'+vehicle.id, 'dock:source_dock')['status'] == 'BUDGET_EXHAUSTED'
    plan = solve(instance, root=ROOT)
    assert plan.status == 'UNKNOWN' and plan.metadata['stage'] == 'graph' and not plan.solver_invoked
