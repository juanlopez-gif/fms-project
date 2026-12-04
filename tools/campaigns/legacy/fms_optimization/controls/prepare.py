"""Reproduce the control inputs, exact floors and labelled physical witnesses."""

import argparse
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

import ortools

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.graph import build_graph
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import verify_bundle


HERE = Path(__file__).resolve().parent
PHASE = HERE.parent
PROJECT = PHASE.parent.parent
OLD_ORACLE = (PROJECT / 'artifacts/mission_certification/mission_release_worktree'
              / 'artifacts/missions_a1/small_oracle.py')


def load_oracle():
    spec = importlib.util.spec_from_file_location('prior_rational_oracle', OLD_ORACLE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def loc(kind, ident):
    return {'kind': kind, 'id': ident}


def eligible_arms(instance, waypoints, permitted, geom):
    return [arm for arm in instance['arms']
            if permitted(arm) and all(geom.squared(geom.point(arm['position']), xy) <= geom.q(arm['reach']) ** 2
                                     for xy in waypoints)]


def graph_identity(raw, carrier, geom):
    """Compare the generated connectivity with an independent rational reconstruction."""
    instance = Instance.model_validate(raw)
    vehicle = next(v for v in instance.vehicles if v.id == carrier['id'])
    generated = build_graph(instance, vehicle)
    assert generated['status'] == 'OK', generated['diagnostics']
    points = {name: geom.point(node['position']) for name, node in generated['nodes'].items()}
    rebuilt = geom.route_graph(raw, carrier, [])
    adjacency = {points[name]: set(map(points.__getitem__, neighbors))
                 for name, neighbors in generated['edges'].items()}
    assert adjacency == {point: set(neighbors) for point, neighbors in rebuilt['arcs'].items()}
    assert {tuple(name.split(':', 1)): points[node] for name, node in generated['endpoints'].items()} == rebuilt['endpoints']
    return dict(vertices=len(adjacency), arcs=sum(map(len, adjacency.values())), cache_key=generated['cache_key'])


def witness(raw, mode, graph, paths, label, geom, code):
    """Export concrete earliest serial activities of one job and one carrier."""
    instance = Instance.model_validate(raw)
    job, = raw['jobs']
    op, = job['operations']
    vehicle, = [v for v in raw['vehicles'] if job['load_class'] in v['compatible_load_classes']]
    vid, jid, oid = vehicle['id'], job['id'], op['id']
    selected = next(m for m in raw['machines'] if m['id'] == mode['machine_id'])
    mid = selected['id']
    source, sink = (raw['layout'][f'{endpoint}_dock_id'] for endpoint in ('source', 'sink'))
    machine_dock = selected['dock']
    buffers = {b['id']: geom.point(b['position']) for b in raw['buffers']}
    intake, outtake = selected['in_buffer'], selected['out_buffer']
    endpoints = graph['endpoints']
    coordinates = {d: endpoints['dock', d] for d in (source, machine_dock, sink)}
    proc_position = geom.point(selected['position'])
    dt = geom.q(raw['time_unit']['seconds_per_tick'])
    operation_arms = {
        kind: eligible_arms(raw, (a, b), lambda arm: mid in arm['compatible_machines'], geom)
        for kind, a, b in (
            ('D', coordinates[machine_dock], buffers[intake]),
            ('L', buffers[intake], proc_position),
            ('U', proc_position, buffers[outtake]),
            ('C', buffers[outtake], coordinates[machine_dock]),
        )
    }
    for kind, endpoint, dock in (('C_source', 'source', source), ('D_sink', 'sink', sink)):
        operation_arms[kind] = eligible_arms(
            raw, (geom.point(raw['layout'][endpoint]), coordinates[dock]),
            lambda arm: arm[f'serves_{endpoint}'], geom
        )
    for kind, arms in operation_arms.items():
        assert arms, (mid, kind)
        arms.sort(key=lambda arm: (arm['service_duration'], arm['id']))
    hand = {kind: geom.ceil_ticks(arms[0]['service_duration'], dt) for kind, arms in operation_arms.items()}
    process = geom.ceil_ticks(mode['duration'], dt)
    assert job['release'] == vehicle['availability'] == 0 and not selected['calendar']
    assert all(v['profile']['motion'] == 'holonomic' for v in raw['vehicles'])
    assert not raw['obstacles'] and all(d['yaw'] is None for d in raw['docks'] + raw['parking_slots'])
    assert vehicle['initial_location_ref'] == loc('dock', source)
    yaw = vehicle['initial_yaw']
    actions, segments, timeline = [], [], []
    where, position, clock = loc('dock', source), coordinates[source], 0
    on_board, station = loc('vehicle', vid), loc('machine', mid)
    input_buffer, output_buffer = loc('buffer', intake), loc('buffer', outtake)
    planned_missions = [f'{jid}/mission/{i}' for i in range(2)]

    def action(kind, duration, a, b, resources, operation=None, machine=None, mission=None, **extra):
        tag = f'control-action/{len(actions)}'
        row = dict(id=tag, type=kind, job_id=jid, start=clock, end=clock + duration,
                   origin=a, destination=b, resources=resources, operation_id=operation,
                   machine_id=machine, mission_id=mission, vehicle_id=vid if mission else None, **extra)
        actions.append(row)
        return row

    def activity(kind, duration, destination, row=None, loaded=False):
        assert duration > 0
        ident = f'control-timeline/{len(timeline)}'
        link = row['id'] if row else None
        mission = row['mission_id'] if row else None
        timeline.append(dict(id=ident, type=kind, vehicle_id=vid, start=clock, end=clock+duration,
                             origin=where, destination=destination, action_id=link,
                             mission_id=mission, loaded=loaded))
        return 'timeline/' + ident if kind == 'EMPTY_MOVE' else link

    def segment(kind, start, end, a, b, *, link=None, job_id=None, loaded=False):
        segments.append(dict(vehicle_id=vid, type=kind, start=start, end=end, loaded=loaded,
                             start_position=list(map(float, a)), end_position=list(map(float, b)),
                             start_yaw=yaw, end_yaw=yaw, action_id=link, job_id=job_id))

    def transfer(kind, a, b, mission, operation=None, machine=None):
        nonlocal clock
        arm = loc('arm', operation_arms[kind][0]['id'])
        row = action(kind, hand[kind], a, b, [arm, where, on_board], operation, machine, mission)
        loaded = kind in {'D', 'D_sink'}
        link = activity(kind, hand[kind], where, row, loaded)
        segment('SERVICE', clock, row['end'], position, position, link=link, job_id=jid, loaded=loaded)
        clock = row['end']

    def wait(until):
        nonlocal clock
        if until > clock:
            activity('WAIT', until-clock, where)
            segment('WAIT', clock, until, position, position)
            clock = until

    def go(points, destination, mission=None):
        nonlocal position, where, clock
        assert points[0] == position
        assert points[-1] == endpoints[destination['kind'], destination['id']]
        spans = [geom.travel(a, b, vehicle['profile']['speed'], dt) for a, b in zip(points, points[1:])]
        loaded = mission is not None
        kind = 'MOVE' if loaded else 'EMPTY_MOVE'
        row = (action(kind, sum(spans), on_board, on_board, [on_board], mission=mission,
                      origin_dock_id=where['id'], destination_dock_id=destination['id']) if loaded else None)
        link = activity(kind, sum(spans), destination, row, loaded)
        for duration, a, b in zip(spans, points, points[1:]):
            assert duration > 0
            segment(kind, clock, clock+duration, a, b, link=link, job_id=jid if loaded else None, loaded=loaded)
            clock += duration
        position, where = points[-1], destination

    transfer('C_source', loc('source', 'source'), on_board, planned_missions[0])
    go(paths[0], loc('dock', machine_dock), planned_missions[0])
    transfer('D', on_board, input_buffer, planned_missions[0], oid, mid)
    ready = clock
    for kind, a, b in (('L', input_buffer, station), ('PROCESS', station, station),
                       ('U', station, output_buffer)):
        duration = hand[kind] if kind in hand else process
        resources = [station] if kind == 'PROCESS' else [loc('arm', operation_arms[kind][0]['id']), station]
        row = action(kind, duration, a, b, resources, oid, mid)
        clock = row['end']
    machine_end = clock
    clock = ready
    wait(machine_end)
    transfer('C', output_buffer, on_board, planned_missions[1], oid, mid)
    go(paths[1], loc('dock', sink), planned_missions[1])
    transfer('D_sink', on_board, loc('sink', 'sink'), planned_missions[1])
    makespan = clock
    if parking := vehicle['terminal_parking_id']:
        go(paths[2], loc('parking', parking))
    operational_end = clock
    wait(raw['horizon'])
    assert clock == raw['horizon']
    sequences = [dict(vehicle_id=vid, mission_ids=planned_missions)]
    for parked in raw['vehicles']:
        if parked['id'] == vid:
            continue
        stand = parked['initial_location_ref'] or loc('initial', parked['id'])
        timeline.append(dict(id=f'control-timeline/{len(timeline)}', type='WAIT', vehicle_id=parked['id'],
                             start=0, end=raw['horizon'], origin=stand, destination=stand, loaded=False))
        segments.append(dict(vehicle_id=parked['id'], type='WAIT', start=0, end=raw['horizon'], loaded=False,
                             start_position=parked['initial_position'], end_position=parked['initial_position'],
                             start_yaw=parked['initial_yaw'], end_yaw=parked['initial_yaw']))
        sequences.append(dict(vehicle_id=parked['id'], mission_ids=[]))
    plan = assemble(instance, actions, [dict(job_id=jid, operation_id=oid, machine_id=mid)],
                    sequences, timeline, segments, method='local_dispatch', status='FEASIBLE',
                    objective=makespan, best_bound=0, gap=1, code_snapshot=code,
                    solver_version=ortools.__version__, runtime=0.0, build_runtime=0.0, solver_invoked=False,
                    metadata={'bound_kind': 'trivial_nonnegative', 'manual_fixture': label})
    bundle = dict(instance=instance.model_dump(), **verify_bundle(instance, plan))
    assert bundle['report']['executable'], bundle['report']['diagnostics']
    return bundle, dict(
        makespan=makespan, movement=plan.movement_objective, operational_end=operational_end,
        processing_ticks=process, handling_ticks_by_action=hand,
        arm_by_action={kind: arms[0]['id'] for kind, arms in operation_arms.items()},
        paths=[[list(map(float, p)) for p in path] for path in paths],
        plan_hash=bundle['report']['plan_hash'], trace_hash=bundle['report']['trace_hash'],
    )


def derive(source, code, geom, out):
    parent = source / 'instances/tiny/parallel_two_jobs.json'
    mode_case = json.loads(parent.read_text())
    mode_case.update(instance_id='optimization_control_machine_mode', horizon=26)
    mode_case['vehicles'] = [mode_case['vehicles'][0]]
    mode_case['parking_slots'] = [mode_case['parking_slots'][0]]
    mode_case['jobs'] = [mode_case['jobs'][0]]
    modes = [dict(machine_id='M0', duration=4), dict(machine_id='M1', duration=1)]
    mode_case['jobs'][0]['operations'][0]['alternatives'] = modes
    mode_case['solver_config']['max_time_seconds'] = 8
    mode_case['spatial_config']['resolution'] = 8
    assert mode_case['time_unit']['seconds_per_tick'] == 1
    atomic_json(out / 'machine_mode.json', mode_case)
    vehicle, = mode_case['vehicles']
    graph = geom.route_graph(mode_case, vehicle, [])
    ep = graph['endpoints']
    starts, ends = ep['dock', mode_case['layout']['source_dock_id']], ep['dock', mode_case['layout']['sink_dock_id']]
    parking = ep['parking', vehicle['terminal_parking_id']]
    mode_rows = {}
    for mode in modes:
        mid = mode['machine_id']
        op_dock = ep['dock', next(m['dock'] for m in mode_case['machines'] if m['id'] == mid)]
        stages = [(starts, op_dock), (op_dock, ends), (ends, parking)]
        paths = [geom.shortest_path(graph, a, b) for a, b in stages]
        # Equality to both floors lifts the certificate above the finite graph
        # for this exact holonomic single-carrier case.
        motion_bounds = [geom.travel(a, b, vehicle['profile']['speed'], Fraction(1)) for a, b in stages]
        assert [graph['lengths'][a][b] for a, b in stages] == motion_bounds
        bundle, row = witness(mode_case, mode, graph, paths, 'analytic_machine_mode_'+mid, geom, code)
        assert row['makespan'] == sum(motion_bounds[:2])+row['processing_ticks']+sum(row['handling_ticks_by_action'].values())
        assert row['movement'] == sum(motion_bounds)
        mode_rows[mid] = dict(motion_lower_bounds=motion_bounds, **row)
        atomic_json(out / f'witness_machine_{mid}.json', bundle)
        if mid == 'M1':
            atomic_json(out / 'warm_machine_M1.json', bundle['plan'])

    blocker_source = source / 'instances/tiny/parallel_static_blocker.json'
    blocker = json.loads(blocker_source.read_text())
    blocker['solver_config']['max_time_seconds'] = 8
    assert blocker['time_unit']['seconds_per_tick'] == 1
    atomic_json(out / 'static_blocker.json', blocker)
    mode, = blocker['jobs'][0]['operations'][0]['alternatives']
    active, idle = blocker['vehicles']
    graph = geom.route_graph(blocker, active, [idle])
    a, b, c = (graph['endpoints']['dock', dock] for dock in ('source_dock', 'dock_M0', 'sink_dock'))
    blocked_position = geom.point(idle['initial_position'])
    skin = geom.radius(active) + geom.radius(idle) + geom.q('1e-8')
    assert blocked_position == tuple((x+y)/2 for x, y in zip(a, b))
    assert geom.travel(a, b, active['profile']['speed'], Fraction(1)) == 2
    assert geom.point_segment_squared(blocked_position, a, b) == 0
    crossing = geom.point((1.5, 1.5))
    assert crossing not in graph['arcs']
    paths = [[a, crossing, b], [b, c]]
    geometric_margins = [geom.point_segment_squared(blocked_position, p, q)
                         for p, q in zip(paths[0], paths[0][1:])]
    assert min(geometric_margins) > skin ** 2
    continuous, row = witness(blocker, mode, graph, paths, 'analytic_static_blocker_off_graph', geom, code)
    assert (row['makespan'], row['movement']) == (13, 5)
    atomic_json(out / 'witness_blocker_off_graph.json', continuous)
    schedules, _ = geom.enumerate_schedules(blocker)
    finite_paths = [geom.shortest_path(graph, a, b), geom.shortest_path(graph, b, c)]
    finite, finite_row = witness(blocker, mode, graph, finite_paths, 'analytic_static_blocker_finite_graph', geom, code)
    assert schedules[0]['pair'] == (finite_row['makespan'], finite_row['movement']) == (14, 6)
    atomic_json(out / 'witness_blocker_finite_graph.json', finite)
    return dict(
        code_snapshot=code, prior_oracle_sha256=file_hash(OLD_ORACLE),
        machine_mode=dict(input_parent_sha256=file_hash(parent), tested_modes=mode_rows,
                          minimum=min((r['makespan'], r['movement']) for r in mode_rows.values()),
                          graph=graph_identity(mode_case, vehicle, geom),
                          scope='single-carrier exact disk/holonomic, integer schedule and free-space motion'),
        static_blocker=dict(input_parent_sha256=file_hash(blocker_source),
                            clearance_squared=str(skin**2), shortest_direct_motion_ticks=2,
                            off_graph_motion_floor=3, off_graph=row, finite_graph=finite_row,
                            finite_graph_orders=len(schedules),
                            graph=graph_identity(blocker, active, geom),
                            squared_mobile_clearances=[str(x) for x in geometric_margins],
                            scope='one active carrier, other carrier idle at its initial state until full horizon'),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=PHASE / 'operational_v1')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    result = derive(args.source, snapshot(args.source), load_oracle(), args.out)
    atomic_json(args.out / 'oracle.json', result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
