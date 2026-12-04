"""Check the historical C1 protobuf assignments without invoking CP-SAT."""

from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from ortools.sat import cp_model_pb2


ROOT = Path(__file__).resolve().parents[3]
PRE = ROOT / 'artifacts' / 'mission_certification'
ARCHIVE = PRE / 'bounds_worktree' / 'artifacts' / 'mission_bounds'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def domain_holds(value, domain):
    return any(lo <= value <= hi for lo, hi in zip(domain[::2], domain[1::2], strict=True))


def audit(model, solution):
    assert len(solution) == len(model.variables)
    fail = [f'domain:{i}' for i, v in enumerate(model.variables) if not domain_holds(solution[i], v.domain)]

    def literal(ref):
        return solution[ref] if ref >= 0 else 1 - solution[-ref - 1]

    def active(row):
        return all(literal(ref) for ref in row.enforcement_literal)

    def linear(terms):
        assert all(ref >= 0 for ref in terms.vars)
        return sum(solution[ref] * coeff for ref, coeff in zip(terms.vars, terms.coeffs, strict=True))

    def affine(terms):
        return linear(terms) + terms.offset

    def times(index):
        row = model.constraints[index]
        assert row.HasField('interval')
        return affine(row.interval.start), affine(row.interval.end)

    kinds = Counter()
    for index, c in enumerate(model.constraints):
        if not active(c):
            continue
        kind = c.WhichOneof('constraint')
        kinds[kind] += 1
        if kind == 'linear':
            passed = domain_holds(linear(c.linear), c.linear.domain)
        elif kind == 'lin_max':
            passed = affine(c.lin_max.target) == max(map(affine, c.lin_max.exprs))
        elif kind == 'interval':
            start, end = times(index)
            passed = end - start == affine(c.interval.size) >= 0
        elif kind in {'exactly_one', 'at_most_one'}:
            count = sum(literal(ref) for ref in getattr(c, kind).literals)
            passed = count == 1 if kind == 'exactly_one' else count <= 1
        elif kind == 'no_overlap':
            intervals = [times(i) for i in c.no_overlap.intervals if active(model.constraints[i])]
            passed = all(a_end <= b_start or b_end <= a_start
                         for (a_start, a_end), (b_start, b_end) in combinations(intervals, 2))
        elif kind == 'cumulative':
            intervals = [(times(i), affine(demand)) for i, demand in
                         zip(c.cumulative.intervals, c.cumulative.demands, strict=True) if active(model.constraints[i])]
            endpoints = {start for (start, _), _ in intervals}
            capacity = affine(c.cumulative.capacity)
            passed = all(sum(demand for (start, end), demand in intervals if start <= t < end) <= capacity
                         for t in endpoints)
        else:
            raise ValueError(f'unhandled constraint index {index}: {kind}')
        if not passed:
            fail.append(f'{kind}:{index}')
    return fail, kinds


def check_case(label, expected):
    lead = ARCHIVE / f'full_objective_{label}'
    meta = json.loads((lead / 'result.json').read_text())
    receipt = json.loads((PRE / 'receipts' / f'c1_full_{label}.json').read_text())
    argv = receipt['argv']
    physical = Path(argv[argv.index('--bundle') + 1])
    assert digest(physical) == meta['physical_bundle_sha256']
    plan = json.loads(physical.read_text())['plan']
    assert plan['instance_hash'] == meta['instance_hash']
    assert plan['objective'] == meta['validated_upper_ticks'] > expected
    assert meta['scope'] == 'exact_ordered_mission_spatial_makespan'
    model_path, response_path = lead / 'model.pb', lead / 'response.pb'
    assert digest(model_path) == meta['model_sha256']
    assert digest(response_path) == meta['response_sha256']
    model = cp_model_pb2.CpModelProto.FromString(model_path.read_bytes())
    response = cp_model_pb2.CpSolverResponse.FromString(response_path.read_bytes())
    prior = ARCHIVE / f'extended_next_{label}'
    prior_meta = prior / 'result.json'
    assert digest(prior_meta) == meta['prior_proof_sha256']
    prior_data = json.loads(prior_meta.read_text())
    prior_response_path = prior / 'response.pb'
    assert digest(prior_response_path) == prior_data['response_sha256']
    prior_response = cp_model_pb2.CpSolverResponse.FromString(prior_response_path.read_bytes())
    assert prior_response.status == cp_model_pb2.INFEASIBLE
    assert prior_data['lower_bound_ticks'] == meta['inherited_lower_ticks']
    assert response.status == cp_model_pb2.OPTIMAL
    fail, counts = audit(model, response.solution)
    assert not fail, fail
    variable, = model.objective.vars
    assert model.variables[variable].name == 'sink_makespan'
    assert list(model.objective.coeffs) == [1]
    assert model.objective.scaling_factor == 1 and model.objective.offset == 0
    assert response.solution[variable] == response.objective_value == response.best_objective_bound == expected
    altered = list(response.solution)
    altered[variable] -= 1
    altered_fails, _ = audit(model, altered)
    assert any(f.startswith('lin_max:') for f in altered_fails)
    return dict(scope=meta['scope'], optimum_reported_by_archived_cp_sat=response.objective_value,
                independent_relaxed_assignment_check='pass', checked_active_counts=counts, checked_variables=len(altered),
                decrease_objective_negative_control=altered_fails, physical_pair=[plan['objective'], plan['movement_objective']],
                relative_gap=(plan['objective'] - expected) / plan['objective'],
                model_sha256=digest(model_path), response_sha256=digest(response_path), physical_bundle_sha256=digest(physical),
                inherited_floor_proven_by_archived_ceiling_check=meta['inherited_lower_ticks'],
                inherited_response_sha256=digest(prior_response_path),
                original_solver_seconds=response.wall_time, reproduced_solver_seconds=0)


if __name__ == '__main__':
    print(json.dumps({label: check_case(label, expected) for label, expected in
                      (('cell', 92), ('expanded', 121))}, indent=2, sort_keys=True))
