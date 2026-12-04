"""Independent A2 checks of archived relaxations, projected plans and scope."""

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations, permutations
import json
from math import ceil, isqrt
from pathlib import Path
from types import SimpleNamespace

from ortools.sat import cp_model_pb2
from ortools.sat.python import cp_model
from pydantic import ValidationError

from fms.domain.schemas import Instance, load_instance
from fms.layout.search import _primary_lower_sum, _strictly_dominated
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.routing import mission_bounds as c1
from fms.routing import mission_dock_bounds as c3
from fms.routing import parallel_bounds as nominal
from fms.routing.mission_work import matching_floor
from fms.scheduling.handling_model import build_model
from fms.simulation.spacetime_replay import verify_bundle


OUT = Path(__file__).resolve().parent
BASE = OUT.parent
ARCHIVED = BASE.parent / 'mission_certification/bounds_worktree/artifacts/mission_bounds'
BOUNDS = BASE / 'bounds_worktree/artifacts/certified_floor'
OLD_PLANS = BASE.parent / 'parallel_planner_upgrade/worktree/artifacts/warm_candidate8'
CONTROLS = BASE / 'controls/controls-final-v1'
SNAPSHOT = '90136edd76fc44a016c427e79cc49f081e0a3de02c51da5b2479be3d0d9f9e22'


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(data):
    return sha256(data).hexdigest()


def rational(value):
    return Fraction(str(value))


def point(position):
    return tuple(map(rational, position))


def squared(delta):
    return sum(v*v for v in delta)


def difference(a, b):
    return tuple(x-y for x, y in zip(a, b, strict=True))


def trip_ticks(a, b, speed):
    ratio = squared(difference(point(a), point(b))) / rational(speed)**2
    root = isqrt(ratio.numerator // ratio.denominator)
    return root + (root**2 < ratio)


def position_at(path, time):
    start, end, first, last = next(leg for leg in path if leg[0] <= time <= leg[1])
    return tuple(a+(b-a)*(time-start)/(end-start) for a, b in zip(first, last, strict=True))


def audit_plan(path, instance=None, *, current=True):
    plan = read(path)
    instance = instance or load_instance(path.parent / 'instance.json')
    if current:
        assert plan['code_snapshot'] == SNAPSHOT
    checked = verify_bundle(instance, plan)['report']
    assert checked['executable'], checked['diagnostics']
    arrivals = {action['job_id']: action['end'] for action in plan['actions'] if action['type'] == 'D_sink'}
    assert set(arrivals) == {job.id for job in instance.jobs}
    makespan = max(arrivals.values())
    movement = Counter()
    paths = defaultdict(list)
    for segment in plan['trajectories']:
        begin, finish = (rational(segment[key]) for key in ('start', 'end'))
        start, end = (point(segment[key]) for key in ('start_position', 'end_position'))
        kind = segment['type']
        if kind in {'MOVE', 'EMPTY_MOVE', 'TURN'}:
            movement['loaded' if segment['loaded'] else 'empty'] += finish-begin
        paths[segment['vehicle_id']].append((begin, finish, start, end))
    assert makespan == plan['objective']
    assert sum(movement.values()) == plan['movement_objective']
    distances = []
    exact_speed = True
    radii = {}
    for vehicle in instance.vehicles:
        radii[vehicle.id] = rational(vehicle.profile.radius) + rational(vehicle.profile.margin)
        path_steps = paths[vehicle.id]
        path_steps.sort()
        assert path_steps[0][0] == 0 and path_steps[-1][1] == instance.horizon
        assert all(a[1] == b[0] and a[3] == b[2] for a, b in zip(path_steps, path_steps[1:]))
        speed = rational(vehicle.profile.speed) * rational(instance.time_unit.seconds_per_tick)
        exact_speed &= all(squared(difference(a, b)) <= ((end-start)*speed)**2 for start, end, a, b in path_steps)
    for left, right in combinations(paths, 2):
        grid = sorted({tick for vid in (left, right) for leg in paths[vid] for tick in leg[:2]})
        relative = [difference(position_at(paths[left], t), position_at(paths[right], t)) for t in grid]
        for a, b in zip(relative, relative[1:]):
            direction = difference(b, a)
            norm = squared(direction)
            u = min(1, max(0, -sum(x*y for x, y in zip(a, direction, strict=True))/norm)) if norm else 0
            margin = squared(tuple(x+u*y for x, y in zip(a, direction, strict=True))) - (radii[left]+radii[right])**2
            distances.append(margin)
    docks = {dock.id: point(dock.position) for dock in instance.docks}
    anchors = []
    for action in plan['actions']:
        if action['type'] in {'C', 'C_source', 'D', 'D_sink'}:
            dock, = [r['id'] for r in action['resources'] if r['kind'] == 'dock']
            anchors.extend(position_at(paths[action['vehicle_id']], action[t]) == docks[dock] for t in ('start', 'end'))
    witness = c3.exact_closed_dock_witness(instance, plan)
    assert witness['valid'] == (all(anchors) and all(d > 0 for d in distances) and exact_speed), witness
    return {
        'plan': str(path), 'plan_sha256': fingerprint(path.read_bytes()), 'trace_hash': checked['trace_hash'],
        'last_piece': max(arrivals, key=arrivals.get), 'makespan': makespan,
        'loaded_motion': int(movement['loaded']), 'empty_motion': int(movement['empty']),
        'last_non_wait_trajectory_tick': max(int(segment['end']) for segment in plan['trajectories'] if segment['type'] != 'WAIT'),
        'movement': int(sum(movement.values())), 'exact_dock_endpoints': sum(anchors),
        'pair_spans': len(distances), 'minimum_squared_disk_margin': str(min(distances)) if distances else None,
        'closed_docks_witness': witness['valid'], 'optimization_passes': plan['optimization_passes'],
        'engine_status': plan['status'], 'lexicographic_optimal': plan['lexicographic_optimal'],
    }


def check_rows(model, values):
    """Evaluate all CP rows in supplied assignments using integer tick occupancy."""
    def in_domain(value, bounds):
        return any(a <= value <= b for a, b in zip(bounds[::2], bounds[1::2], strict=True))

    def literal(index):
        return values[index] if index >= 0 else 1-values[~index]

    def expr(row):
        return row.offset + sum(values[var]*weight for var, weight in zip(row.vars, row.coeffs, strict=True))

    def present(row):
        return all(map(literal, row.enforcement_literal))

    for value, var in zip(values, model.variables, strict=True):
        assert in_domain(value, var.domain), var.name
    result = Counter()
    for constraint in model.constraints:
        if not present(constraint):
            continue
        kind = constraint.WhichOneof('constraint')
        row = getattr(constraint, kind)
        result[kind] += 1
        if kind == 'linear':
            assert in_domain(sum(values[v]*w for v, w in zip(row.vars, row.coeffs, strict=True)), row.domain)
        elif kind in {'exactly_one', 'at_most_one'}:
            count = sum(map(literal, row.literals))
            assert count == 1 if kind == 'exactly_one' else count <= 1
        elif kind == 'interval':
            assert expr(row.end) - expr(row.start) == expr(row.size) >= 0
        elif kind == 'lin_max':
            assert expr(row.target) == max(map(expr, row.exprs))
        elif kind in {'no_overlap', 'cumulative'}:
            occupancy = Counter()
            for i, index in enumerate(row.intervals):
                item = model.constraints[index]
                if present(item):
                    demand = expr(row.demands[i]) if kind == 'cumulative' else 1
                    for tick in range(expr(item.interval.start), expr(item.interval.end)):
                        occupancy[tick] += demand
            capacity = expr(row.capacity) if kind == 'cumulative' else 1
            assert max(occupancy.values(), default=0) <= capacity
        else:
            raise AssertionError(kind)
    return dict(result)


def reconstruct(instance, before=None, after=None, hint=None, closed=False):
    built = build_model(instance, fleet=True, spatial=True)
    nominal._add_transport_relaxation(instance, built, scope=nominal.EXACT_SCOPE)
    if before is not None:
        built.model.add(built.makespan >= before)
    if after is not None:
        built.model.add(built.makespan <= after)
    c1._add_ordered_missions(instance, built, hint_plan=hint)
    if closed:
        c3._add_closed_docks(instance, built)
    assert not built.model.validate()
    return built


def run_cp(model, cap, *, workers=1, seed=1):
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = seed
    solver.parameters.max_time_in_seconds = cap
    outcome = budgeted_solve(solver, model, root=Path.cwd())
    assert outcome.invoked, outcome.reason
    return {'status': solver.status_name(outcome.status), 'seconds': solver.wall_time, 'workers': workers,
            'branches': solver.num_branches, 'conflicts': solver.num_conflicts}


def audit_archive(case, optimum):
    source = ARCHIVED/f'full_objective_{case}'
    statement = read(source/'result.json')
    original = OLD_PLANS/case/'bundle.json'
    assert fingerprint(original.read_bytes()) == statement['physical_bundle_sha256']
    bundle = read(original)
    assert verify_bundle(inst := Instance.model_validate(bundle['instance']), bundle['plan'])['report']['executable']
    assert c3.exact_closed_dock_witness(inst, bundle['plan'])['valid']
    built = reconstruct(inst, statement['inherited_lower_ticks'], statement['validated_upper_ticks'], bundle['plan'])
    assert inst.content_hash() == statement['instance_hash']
    model = (source/'model.pb').read_bytes()
    assert built.model.proto.SerializeToString(deterministic=True) == model
    assert fingerprint(model) == statement['model_sha256']
    response = (source/'response.pb').read_bytes()
    assert fingerprint(response) == statement['response_sha256']
    response = cp_model_pb2.CpSolverResponse.FromString(response)
    assert response.status == cp_model_pb2.OPTIMAL
    assert response.solution[built.makespan.index] == response.objective_value == response.best_objective_bound == optimum
    checked_original = check_rows(built.model.proto, response.solution)
    reproduction = read(BASE/f'evidence/baseline_c1_{case}/result.json')
    assert reproduction['model_sha256'] == statement['model_sha256']
    reproduced_bytes = (BASE/f'evidence/baseline_c1_{case}/response.pb').read_bytes()
    assert fingerprint(reproduced_bytes) == reproduction['response_sha256']
    reproduced = cp_model_pb2.CpSolverResponse.FromString(reproduced_bytes)
    assert reproduced.status == cp_model_pb2.OPTIMAL
    assert reproduced.solution[built.makespan.index] == reproduced.best_objective_bound == optimum
    checked_reproduced = check_rows(built.model.proto, reproduced.solution)

    # Put only a derived analytic/matching floor into this feasibility query.
    # No artificial upper/lower cutoff from the archived solver is inherited.
    analytic_limit = nominal.exact_kinematic_bound(inst, max_seconds=0)['lower_bound_ticks']
    matching_limit = matching_floor(inst)['makespan_floor']
    baseline = max(analytic_limit, matching_limit)
    excluded = reconstruct(inst, baseline, optimum-1)
    excluded.model.clear_objective()
    fresh_c1 = run_cp(excluded.model, 6 if case == 'cell' else 16)
    assert fresh_c1['status'] in {'INFEASIBLE', 'UNKNOWN'}, fresh_c1
    print(f'{case} direct C1 threshold {optimum-1}: {fresh_c1}', flush=True)

    # The closed-dock experiment additionally constrains the archived C1 model.
    port = reconstruct(inst, statement['inherited_lower_ticks'], statement['validated_upper_ticks'], bundle['plan'])
    port.model.clear_objective()
    port.model.clear_hints()
    port.model.add(port.makespan <= optimum)
    port.model.add(port.makespan >= optimum)
    c3._add_closed_docks(inst, port)
    closed_archive = BOUNDS/f'run_{case}_c3_{optimum}'
    closed_statement = read(closed_archive/'result.json')
    closed_bytes = (closed_archive/'model.pb').read_bytes()
    assert port.model.proto.SerializeToString(deterministic=True) == closed_bytes
    assert fingerprint(closed_bytes) == closed_statement['model_sha256']
    closed_response = (closed_archive/'response.pb').read_bytes()
    assert fingerprint(closed_response) == closed_statement['response_sha256']
    closed_response = cp_model_pb2.CpSolverResponse.FromString(closed_response)
    if case == 'cell':
        assert closed_response.status == cp_model_pb2.INFEASIBLE
        fresh_c3 = run_cp(port.model, closed_statement['requested_solver_seconds'],
                          workers=closed_statement['workers'], seed=closed_statement['seed'])
        assert fresh_c3['status'] == 'INFEASIBLE', fresh_c3
        upper = BOUNDS/'run_cell_loaded_c3_full'
        upper_bytes = (upper/'response.pb').read_bytes()
        assert fingerprint(upper_bytes) == read(upper/'result.json')['response_sha256']
        upper_response = cp_model_pb2.CpSolverResponse.FromString(upper_bytes)
        port = reconstruct(inst, statement['inherited_lower_ticks'], statement['validated_upper_ticks'], bundle['plan'])
        port.model.clear_hints()
        port.model.add(port.makespan >= optimum)
        c3._add_closed_docks(inst, port)
        assert upper_response.solution[port.makespan.index] == 93
        closed_checked = check_rows(port.model.proto, upper_response.solution[:len(port.model.proto.variables)])
    else:
        assert (BOUNDS/'detached_expanded_c3_121/model.pb').read_bytes() == closed_bytes
        assert closed_response.status == cp_model_pb2.OPTIMAL and closed_response.solution[port.makespan.index] == 121
        closed_checked = check_rows(port.model.proto, closed_response.solution)
        fresh_c3 = None
    return dict(archived_c1_optimum=optimum, archive_checked_rows=checked_original,
                reproduced_checked_rows=checked_reproduced, derived_floor=baseline, fresh_c1_ceiling=fresh_c1,
                closed_dock_ceiling=closed_statement['status'], closed_dock_model_sha256=fingerprint(closed_bytes),
                fresh_closed_dock_ceiling=fresh_c3, closed_dock_checked_rows=closed_checked,
                closed_dock_relaxation_optimum=optimum+(case == 'cell'))


def dock_control():
    base = load_instance(CONTROLS/'prepared/machine_mode.json').model_dump()
    base['docks'][0]['capacity'] = 2
    try:
        Instance.model_validate(base)
    except ValidationError as error:
        assert any(item['loc'] == ('docks', 0, 'capacity') and item['type'] == 'less_than_equal'
                   for item in error.errors()), error
    else:
        raise AssertionError('the spatial domain unexpectedly accepts nonunit dock capacity')
    base['docks'][0]['capacity'] = 1
    instance = Instance.model_validate(base)
    observed = {}
    for name, kind, start in [('consecutive_loads', 'C', 1), ('separated_loads', 'C', 2),
                              ('opposite_categories', 'D', 1), ('consecutive_unloads', 'D_sink', 1)]:
        model = cp_model.CpModel()
        exports = []
        for i, (service, s, arm) in enumerate((('D' if name.endswith('unloads') else 'C_source', 0, 'R0'), (kind, start, 'R1'))):
            active = model.new_bool_var(f'active:{i}')
            model.add(active == 1)
            exports.append((active, dict(id=f'service:{i}', type=service, start=s,
                                         resources=[dict(kind='arm', id=arm), dict(kind='dock', id='source_dock')])))
        c3._add_closed_docks(instance, SimpleNamespace(model=model, exports=exports))
        observed[name] = run_cp(model, 0.5)['status']
    assert observed == {'consecutive_loads': 'INFEASIBLE', 'separated_loads': 'OPTIMAL',
                        'opposite_categories': 'OPTIMAL', 'consecutive_unloads': 'INFEASIBLE'}
    return dict(capacity_two_outside_schema=True, capacity_one_boundary_controls=observed)


def mixed_fleet_control():
    base = load_instance(Path('tests/fixtures/parallel_two_jobs.json')).model_dump()
    base['vehicles'][0]['compatible_load_classes'].append('fragile')
    base['vehicles'][1]['profile']['speed'] = 2.0
    base['vehicles'][1]['availability'] = 3.0
    # J0 can use either speed, and J1 can only use AMR0.
    base['jobs'][1]['load_class'] = 'fragile'
    inst = Instance.model_validate(base)
    product = matching_floor(inst)
    positions = {dock.id: dock.position for dock in inst.docks}
    routes = [('source_dock', 'dock_M0'), ('dock_M0', 'sink_dock'),
              ('source_dock', 'dock_M1'), ('dock_M1', 'sink_dock')]
    vehicle_list = inst.vehicles
    def eligible(index, v):
        return inst.jobs[index//2].load_class in v.compatible_load_classes
    costs, custody = [], []
    for i, (start, end) in enumerate(routes):
        costs.append([*(ceil(v.availability)+trip_ticks(v.initial_position, positions[start], v.profile.speed) if eligible(i,v) else None
                        for v in vehicle_list),
                      *(min((trip_ticks(positions[b], positions[start], v.profile.speed) for v in vehicle_list
                             if eligible(i,v) and eligible(j,v)), default=None)
                        if i//2 != j//2 or j < i else None for j, (_, b) in enumerate(routes))])
        custody.append(2+min(trip_ticks(positions[start], positions[end], v.profile.speed) for v in vehicle_list if eligible(i,v)))
    optimum = min(sum(costs[i][j] for i, j in enumerate(columns))
                  for columns in permutations(range(6), 4) if all(costs[i][j] is not None for i, j in enumerate(columns)))
    assert (costs, custody, optimum) == (product['cost_matrix'], product['custody_minima'], product['matching_cost'])
    checks = {}
    for name, mission, group, root, short, expected in [
        ('slow_group_cannot_claim_fast_travel', 0, 0, 'AMR0', 1, 'INFEASIBLE'),
        ('fast_group_has_real_root_approach', 0, 1, 'AMR1', 1, 'OPTIMAL'),
    ]:
        built = reconstruct(inst)
        built.model.clear_objective()
        by_name = {v.name: i for i, v in enumerate(built.model.proto.variables)}
        for variable in (f'group:{mission}:{group}', f'first:{root}:{mission}'):
            built.model.add(built.model.get_bool_var_from_proto_index(by_name[variable]) == 1)
        mstart, mend = built.missions[mission]['move']
        built.model.add(mend-mstart == short)
        if group == 1:
            built.model.add(built.missions[mission]['load'][0] == 5)
        checks[name] = run_cp(built.model, 2)['status']
        assert checks[name] == expected, checks
    return dict(exhaustive_matching_cost=optimum, costs=costs, custody=custody, controls=checks)


def scope_and_controls():
    inst = load_instance(CONTROLS/'prepared/machine_mode.json')
    selected = CONTROLS/'reference-machine_mode/plan.json'
    valid = audit_plan(selected, inst)
    assert (valid['makespan'], valid['movement'], valid['last_non_wait_trajectory_tick']) == (14, 12, 22)
    assert valid['lexicographic_optimal'] and [p['objective'] for p in valid['optimization_passes']] == [14, 12]
    primary = c3.closed_dock_bound(inst, baseline_seconds=0, max_seconds=1)
    report = c3.gap_against_exact_closed_dock_plan(inst, primary, read(selected))
    assert report['status'] == 'primary_optimum_proven' and 'secondary_gap' not in report
    slower = inst.model_dump()
    slower['vehicles'][0]['profile']['speed'] = 0.999999999
    slower = Instance.model_validate(slower)
    perturbed = read(selected)
    perturbed['instance_hash'] = slower.content_hash()
    assert verify_bundle(slower, perturbed)['report']['executable']
    failure = c3.gap_against_exact_closed_dock_plan(slower, c3.closed_dock_bound(slower, max_seconds=0), perturbed)
    assert failure['status'] == 'scope_unverified' and failure['gap'] is None
    assert 'exceeds exact translational speed' in str(failure['exact_closed_dock_witness']['violations'])

    blocker_inst = load_instance(CONTROLS/'prepared/static_blocker.json')
    finite = audit_plan(CONTROLS/'reference-static_blocker/plan.json', blocker_inst)
    manual = read(CONTROLS/'prepared/witness_blocker_off_graph.json')['plan']
    assert verify_bundle(blocker_inst, manual)['report']['executable']
    end = max(action['end'] for action in manual['actions'] if action['type'] == 'D_sink')
    motion = sum(rational(s['end'])-rational(s['start']) for s in manual['trajectories'] if s['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'})
    assert (end, motion) == (13, 5) < (finite['makespan'], finite['movement']) == (14, 6)
    assert finite['lexicographic_optimal'] and [p['objective'] for p in finite['optimization_passes']] == [14, 6]
    return dict(exact_primary_status=report['status'], nominal_accepted_exact_rejected=failure['status'],
                machine_mode=valid, static_blocker_graph=finite, static_blocker_manual_off_graph=(end, int(motion)))


def layout_control():
    assert not _strictly_dominated(20, 20) and _strictly_dominated(21, 20)
    assert not _strictly_dominated(None, 20)
    row = {'instance_hash': 'one', 'makespan_lower_bound': {
        'scope': nominal.SCOPE, 'lower_bound_ticks': 20, 'instance_hash': 'one'}}
    assert _primary_lower_sum([row]) == 20
    assert _primary_lower_sum([{**row, 'instance_hash': 'other'}]) is None
    assert _primary_lower_sum([{**row, 'makespan_lower_bound': {
        **row['makespan_lower_bound'], 'scope': c3.SCOPE}}]) is None
    campaign = BASE/'layout_campaign/final_v1'
    frozen = read(campaign/'campaign.json')
    assert frozen['code_snapshot'] == SNAPSHOT
    controls = {}
    for name, information in frozen['inputs']['tiny'].items():
        path = campaign/information['path']
        assert fingerprint(path.read_bytes()) == information['sha256']
        instance = load_instance(path)
        assert len(instance.jobs) == len(instance.jobs[0].operations) == len(instance.vehicles) == 1
        job, vehicle = instance.jobs[0], instance.vehicles[0]
        operation = job.operations[0]
        assert len(operation.alternatives) == 1
        alternative = operation.alternatives[0]
        machine = next(m for m in instance.machines if m.id == alternative.machine_id)
        docks = {dock.id: dock.position for dock in instance.docks}
        source, middle, sink = (docks[d] for d in (instance.layout.source_dock_id, machine.dock, instance.layout.sink_dock_id))
        unit = rational(instance.time_unit.seconds_per_tick)
        speed = rational(vehicle.profile.speed)*unit
        service = {ceil(rational(a.service_duration)/unit) for a in instance.arms}
        assert len(service) == 1
        base = 6*next(iter(service)) + ceil(rational(alternative.duration)/unit) + ceil(rational(job.release)/unit)
        controls[name] = base + trip_ticks(source, middle, speed) + trip_ticks(middle, sink, speed)
    assert controls == {'center': 12, 'center_left': 13, 'center_right': 13, 'left': 13, 'right': 13}
    return {'equal_primary_kept': True, 'strict_primary_pruned': True, 'unbounded_kept': True,
            'different_instance_or_exact_scope_cannot_prune': True, 'tiny_exact_chain_floors': controls}


def main():
    assert snapshot(Path.cwd()) == SNAPSHOT
    cases = {}
    for name, relative in [('cell', 'public_final_v1/public_final_v1_cell_cold_0_portfolio'),
                           ('expanded', 'final_ablation_expanded_no_anchor')]:
        folder = BASE/'evidence'/relative
        source_receipt = read(BASE/'receipts'/f'{folder.name}.json')
        assert source_receipt['status'] == 'finished' and source_receipt['exit_code'] == 0
        assert source_receipt['source_snapshot'] == source_receipt['snapshot_after'] == SNAPSHOT
        evidence = audit_plan(folder/'plan.json')
        assert evidence['engine_status'] == 'FEASIBLE' and not evidence['optimization_passes']
        assert not evidence['lexicographic_optimal']
        cases[name] = evidence
    result = dict(snapshot=SNAPSHOT, plans=cases, scope_controls=scope_and_controls(),
                  dock_categories=dock_control(), mixed_fleet=mixed_fleet_control(), layout=layout_control(),
                  archives={case: audit_archive(case, value) for case, value in [('cell', 92), ('expanded', 121)]})
    (OUT/'observations.json').write_text(json.dumps(result, sort_keys=True, indent=2)+'\n')
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
