import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import sys

from ortools.sat import cp_model_pb2
from ortools.sat.python import cp_model

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.snapshot import snapshot
from fms.routing.mission_bounds import _add_ordered_missions
from fms.routing.mission_dock_bounds import _add_closed_docks, exact_closed_dock_witness
from fms.routing.parallel_bounds import EXACT_SCOPE, _add_transport_relaxation
from fms.scheduling.handling_model import build_model
from fms.simulation.spacetime_replay import verify_bundle


HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ARTIFACTS = BASE.parent


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read_model(folder):
    result = load(folder / 'result.json')
    for kind in ('model', 'response'):
        assert sha(folder / f'{kind}.pb') == result[f'{kind}_sha256']
    model = cp_model_pb2.CpModelProto.FromString((folder / 'model.pb').read_bytes())
    response = cp_model_pb2.CpSolverResponse.FromString((folder / 'response.pb').read_bytes())
    return model, response


def inside(value, domain):
    return any(start <= value <= end for start, end in zip(domain[::2], domain[1::2], strict=True))


def literal(assignment, index):
    return assignment[index] == 1 if index >= 0 else assignment[-index - 1] == 0


def linear(assignment, variables, coefficients):
    return sum(assignment[index] * weight for index, weight in zip(variables, coefficients, strict=True))


def check_assignment(model, assignment):
    active = {}
    forms = Counter()

    def lit(index):
        return literal(assignment, index)

    def expr(expression):
        return linear(assignment, expression.vars, expression.coeffs) + expression.offset

    def check_usage(intervals, demands, capacity):
        changes = defaultdict(int)
        for idx, demand in zip(intervals, demands, strict=True):
            if idx in active:
                first, last = active[idx]
                changes[first] += demand
                changes[last] -= demand
        count = 0
        for tick in sorted(changes):
            count += changes[tick]
            assert 0 <= count <= capacity, (tick, count, capacity)
        assert count == 0

    assert len(model.variables) == len(assignment)
    for value, var in zip(assignment, model.variables, strict=True):
        assert inside(value, var.domain), var.name
    present = [(idx, row, row.WhichOneof('constraint')) for idx, row in enumerate(model.constraints)
               if all(map(lit, row.enforcement_literal))]
    for idx, row, kind in present:
        if kind == 'interval':
            first, length, last = map(expr, (row.interval.start, row.interval.size, row.interval.end))
            assert length >= 0 and first + length == last, idx
            active[idx] = first, last
    for idx, row, kind in present:
        forms[kind] += 1
        if kind == 'linear':
            assert inside(linear(assignment, row.linear.vars, row.linear.coeffs), row.linear.domain), idx
        elif kind == 'exactly_one':
            assert sum(map(lit, row.exactly_one.literals)) == 1, idx
        elif kind == 'at_most_one':
            assert sum(map(lit, row.at_most_one.literals)) <= 1, idx
        elif kind == 'bool_or':
            assert any(map(lit, row.bool_or.literals)), idx
        elif kind == 'lin_max':
            assert expr(row.lin_max.target) == max(map(expr, row.lin_max.exprs)), idx
        elif kind == 'no_overlap':
            check_usage(row.no_overlap.intervals, [1] * len(row.no_overlap.intervals), 1)
        elif kind == 'cumulative':
            check_usage(row.cumulative.intervals, map(expr, row.cumulative.demands), expr(row.cumulative.capacity))
        else:
            assert kind == 'interval', kind
    return dict(forms)


def decision(instance, ceiling, seconds, *, strengthen=False, fixed_machine=None):
    built = build_model(instance, spatial=True, fleet=True)
    _add_transport_relaxation(instance, built, scope=EXACT_SCOPE)
    choices = _add_ordered_missions(instance, built)
    built.model.clear_objective()
    built.model.add(built.makespan <= ceiling)
    if strengthen:
        sys.path.insert(0, str(BASE / 'bounds'))
        from direct_dock import add_mixed_contacts
        from energy import add_energy

        choices.update(_add_closed_docks(instance, built))
        choices['mixed_dock_rows'] = add_mixed_contacts(instance, built)
        choices['energy'] = add_energy(instance, built, ceiling)
    if fixed_machine is not None:
        built.model.add(built.choices[instance.jobs[0].operations[0].id, fixed_machine] == 1)
    assert not built.model.validate() and not built.model.proto.HasField('solution_hint')
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1
    solver.parameters.max_time_in_seconds = seconds
    outcome = budgeted_solve(solver, built.model)
    assert outcome.invoked, outcome.reason
    suffix = f'_{fixed_machine}' if fixed_machine else ''
    folder = HERE / Path.cwd().name / f'decision_{instance.instance_id}_{ceiling}{suffix}'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'model.pb').write_bytes(built.model.proto.SerializeToString(deterministic=True))
    (folder / 'response.pb').write_bytes(solver.response_proto.SerializeToString(deterministic=True))
    result = dict(status=solver.status_name(outcome.status), instance_hash=instance.content_hash(),
                  ceiling=ceiling, wall_seconds=solver.wall_time, workers=1, inherited_floor=None,
                  model_sha256=sha(folder / 'model.pb'), response_sha256=sha(folder / 'response.pb'),
                  eligibility=choices, machine_mode_literals=len(built.choices), fixed_machine=fixed_machine)
    if outcome.status in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        result['assignment_recount'] = check_assignment(built.model.proto, solver.response_proto.solution)
        result['present_machine_modes'] = sorted(mid for (_, mid), lit in built.choices.items() if solver.value(lit))
        result['present_vehicle_start_arcs'] = sorted(var.name for var, assignment in
                                                      zip(built.model.proto.variables, solver.response_proto.solution)
                                                      if var.name.startswith('first:') and assignment)
    return result


def multimode():
    raw = load_instance(Path.cwd() / 'instances/tiny/parallel_two_jobs.json').model_dump()
    raw['instance_id'] = 'a2_multimode'
    raw['jobs'] = raw['jobs'][:1]
    raw['jobs'][0]['operations'][0]['alternatives'].append(dict(machine_id='M1', duration=1))
    raw['vehicles'][1]['profile']['speed'] = 2
    raw['vehicles'][1]['availability'] = 1
    arm = next(arm for arm in raw['arms'] if arm['id'] == 'R1')
    raw['arms'].append(dict(arm, id='R1_fast', position=[3.25, 6.3]))
    arm['service_duration'] = 4
    instance = Instance.model_validate(raw)
    probe = [decision(instance, 15, 2, strengthen=True),
             decision(instance, 15, 2, strengthen=True, fixed_machine='M0')]
    assert probe[0]['status'] == 'OPTIMAL' and probe[0]['present_machine_modes'] == ['M1'], probe
    assert probe[0]['present_vehicle_start_arcs'] == ['first:AMR0:0', 'first:AMR1:1'], probe
    assert probe[1]['status'] == 'INFEASIBLE', probe
    return probe


def main():
    version = Path.cwd().name
    fingerprint_path = {'final_v1': 'candidate_snapshot.txt', 'final_v2': 'release_snapshot.txt'}[version]
    fingerprint = snapshot(Path.cwd())
    assert fingerprint == (BASE / fingerprint_path).read_text().strip()
    incumbent = ARTIFACTS / 'parallel_planner_upgrade/worktree/artifacts/warm_candidate8/expanded/bundle.json'
    archive = load(incumbent)
    instance = Instance.model_validate(archive['instance'])
    assert verify_bundle(instance, archive['plan'])['report']['executable']
    scoped_witness = exact_closed_dock_witness(instance, archive['plan'])
    assert scoped_witness['valid']

    old = ARTIFACTS / 'fms_optimization/bounds_worktree/artifacts/certified_floor/run_expanded_c3_121'
    new = BASE / 'bounds/expanded_direct_hint'
    old_model, old_response = read_model(old)
    new_model, new_response = read_model(new)
    assert len(old_model.variables) == len(new_model.variables) == 3566
    assert old_model.variables == new_model.variables
    prefix = len(old_model.constraints)
    assert old_model.constraints == new_model.constraints[:prefix]
    assert not new_model.HasField('objective') and not new_model.assumptions
    makespan, = (i for i, var in enumerate(new_model.variables) if var.name == 'sink_makespan')
    assert old_response.solution[makespan] == new_response.solution[makespan] == 121
    assert old_response.status == new_response.status == cp_model_pb2.OPTIMAL
    recount = check_assignment(new_model, new_response.solution)
    changed = Counter('event_times' if var.name.startswith('(') else var.name.split(':')[0] for var, a, b in
                      zip(new_model.variables, old_response.solution, new_response.solution, strict=True) if a != b)
    violations = []
    check_assignment(old_model, old_response.solution)
    for idx, row in enumerate(new_model.constraints[prefix:], prefix):
        assert row.HasField('linear')
        if not all(literal(old_response.solution, lit) for lit in row.enforcement_literal):
            continue
        value = linear(old_response.solution, row.linear.vars, row.linear.coeffs)
        if not inside(value, row.linear.domain):
            violations.append(idx)
    assert len(violations) == 2, violations
    center = load_instance(Path.cwd() / 'instances/tiny/layout_design_center.json')
    results = {
        'snapshot': fingerprint,
        'scope': scoped_witness['scope'],
        'nominal_archive_replay': True,
        'public_expanded_exact_witness': scoped_witness,
        'public_expanded_exact_witness_objective': archive['plan']['objective'],
        'public_expanded_machine_modes_per_operation': dict(Counter(len(op.alternatives) for job in instance.jobs
                                                                   for op in job.operations)),
        'reinforced': dict(witness_ticks=121, recount_all_active_rows=recount,
                           original_constraints=prefix, added_constraints=len(new_model.constraints) - prefix,
                           prior_assignment_violations=violations, changed_variables_by_kind=dict(changed),
                           model_sha256=sha(new / 'model.pb'), response_sha256=sha(new / 'response.pb')),
        'center': [decision(center, 11, 2), decision(center, 12, 2)],
        'multimode': multimode(),
        'expanded_120_without_inherited_floor': decision(instance, 120, 20),
    }
    assert [row['status'] for row in results['center']] == ['INFEASIBLE', 'OPTIMAL']
    (HERE / version / 'bounds.json').write_text(json.dumps(results, indent=2, sort_keys=True) + '\n')
    print(json.dumps(results, sort_keys=True))


if __name__ == '__main__':
    main()
