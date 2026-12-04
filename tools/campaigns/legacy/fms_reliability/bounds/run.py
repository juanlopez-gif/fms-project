"""Reproduce the prior C3 threshold, then exercise new necessary resource cuts."""
import argparse
from itertools import product
import json
from pathlib import Path
import sys
from time import monotonic

import ortools
from ortools.sat import cp_model_pb2
from ortools.sat.python import cp_model

from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve, inherited_paths
from fms.orchestration.state import atomic_json
from fms.routing.mission_bounds import _add_ordered_missions
from fms.routing.mission_dock_bounds import exact_closed_dock_witness
from fms.routing.parallel_bounds import EXACT_SCOPE, _add_transport_relaxation
from fms.scheduling.handling_model import build_model

from direct_dock import add_mixed_contact, add_mixed_contacts
from energy import Mode, Service, add_energy, analytic_floor, mandatory_energy, overlap

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREVIOUS = ROOT / 'artifacts/fms_optimization/bounds_worktree/artifacts/certified_floor'
sys.path.append(str(PREVIOUS))
from check_model import check_emitted_dock_cuts
from dock_cuts import add_dock_cuts
from tight_motion import assert_assignment, digest, fixture


def validate_wall(seconds):
    if seconds < 0 or seconds > 120 or (seconds and not inherited_paths()):
        raise ValueError("request 0–120 seconds, using the phase runner for solver calls")


def check_energies():
    cases = 0
    for ready, latest, duration, left, right in product(range(4), range(7), range(1, 4), range(6), range(1, 8)):
        if ready + duration > latest or left >= right:
            continue
        exact = min(overlap(t, t + duration, left, right) for t in range(ready, latest - duration + 1))
        assert mandatory_energy(ready, latest, duration, left, right) == exact
        cases += 1
    forced = Service('two_ticks_only_R1', 2, 1, (Mode(None, 2, 'R1'),))
    alternative = Service('two_modes', 0, 0, (Mode(None, 1, 'R2'), Mode(None, 4, 'R1')))
    floor_result = analytic_floor([forced, alternative], {'R1': 1, 'R2': 1})
    assert floor_result['floor_ticks'] == 5
    assert floor_result['witness']['activity_count'] == 1
    return dict(interval_cases=cases, analytical_alternative_case=floor_result,
                mixed_dock=check_emitted_dock_cuts(),
                direct_mixed=check_direct_contacts())


def check_direct_contacts():
    checked = 0
    for same, first_kind, before_selected, after_selected, arc_selected, before_end, after_start in product(
        (False, True), ('load', 'unload'), (0, 1), (0, 1), (0, 1), (1, 2), (1, 2, 3)
    ):
        if same and arc_selected:
            continue
        model = cp_model.CpModel()
        before = model.new_bool_var('presence_before')
        after = model.new_bool_var('presence_after')
        arc = model.new_bool_var('successor')
        first_end = model.new_int_var(1, 2, 'first_end')
        second_start = model.new_int_var(1, 3, 'second_start')
        first_id, second_id = 'mission_1', ('mission_1' if same else 'mission_2')
        first = first_kind, before, dict(end=first_end, mission_id=first_id)
        second_kind = 'unload' if first_kind == 'load' else 'load'
        second = second_kind, after, dict(start=second_start, mission_id=second_id)
        successor = {} if same else {(first_id, second_id): [arc]}
        add_mixed_contact(model, first, second, successor)
        expected = (not before_selected or not after_selected or before_end != after_start or
                    (first_kind == 'load' and same) or (first_kind == 'unload' and arc_selected))
        try:
            verify_assignment(model.proto.SerializeToString(deterministic=True),
                              [before_selected, after_selected, arc_selected, before_end, after_start])
            accepted = True
        except AssertionError:
            accepted = False
        assert expected == accepted
        checked += 1
    return checked


def verify_assignment(body, assignment):
    # The archived oracle covers linear constraints. A disjunction has an
    # exact 0–1 linear form. Keep row indexes for interval references.
    proto = cp_model_pb2.CpModelProto.FromString(body)
    for row in proto.constraints:
        if not row.HasField('bool_or'):
            continue
        literals = list(row.bool_or.literals)
        row.ClearField('bool_or')
        row.linear.vars.extend(lit if lit >= 0 else -lit-1 for lit in literals)
        row.linear.coeffs.extend(1 if lit >= 0 else -1 for lit in literals)
        row.linear.domain.extend((1-sum(lit < 0 for lit in literals), (1 << 63)-1))
    return assert_assignment(proto, assignment)


def solve_model(model, makespan, ceiling, seconds, workers, seed, out, repair_hint=False):
    body = model.proto.SerializeToString(deterministic=True)
    out.mkdir(parents=True, exist_ok=False)
    (out/'model.pb').write_bytes(body)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = seed
    solver.parameters.max_time_in_seconds = seconds
    if repair_hint:
        solver.parameters.repair_hint = True
        solver.parameters.hint_conflict_limit = 1000
    result = dict(model_sha256=digest(body), ceiling_ticks=ceiling, workers=workers, seed=seed,
                  solver_seconds=0, relaxed_witness_ticks=None, status='MODEL_PREPARED',
                  ortools_version=ortools.__version__, source_snapshot=snapshot(Path.cwd()))
    validation = model.validate()
    if validation:
        raise ValueError(validation)
    if seconds:
        outcome = budgeted_solve(solver, model)
        status = solver.status_name(outcome.status)
        result.update(invoked=outcome.invoked, status=status, allowance_seconds=outcome.allowance_seconds)
        if outcome.invoked:
            response = solver.response_proto
            response_bytes = response.SerializeToString(deterministic=True)
            (out/'response.pb').write_bytes(response_bytes)
            result.update(response_sha256=digest(response_bytes), solver_seconds=solver.wall_time,
                          conflicts=solver.num_conflicts, branches=solver.num_branches)
            if status in ('OPTIMAL', 'FEASIBLE'):
                assignment = list(response.solution)
                result['constraints_recounted'] = verify_assignment(body, assignment)
                result['relaxed_witness_ticks'] = solver.value(makespan)
    return result


def control(out, seconds):
    path = ROOT/'instances/tiny/layout_design_center.json'
    instance = load_instance(path)
    probe = dict(subtests=check_energies(), controls=[])
    for ceiling in (11, 12):
        built = build_model(instance, spatial=True, fleet=True)
        model = built.model
        _add_transport_relaxation(instance, built, scope=EXACT_SCOPE)
        _add_ordered_missions(instance, built)
        model.add(built.makespan <= ceiling)
        model.clear_objective()
        add_dock_cuts(instance, built, 'vehicle')
        energy = add_energy(instance, built, ceiling)
        row = solve_model(model, built.makespan, ceiling, seconds/2, 1, 1, out/str(ceiling))
        if seconds:
            assert row['status'] == ('INFEASIBLE' if ceiling == 11 else 'OPTIMAL'), row
        probe['controls'].append({**row, **energy, 'instance': instance.content_hash()})
    atomic_json(out/'result.json', probe)
    return probe


def run(case, category, ceiling, variant, seconds, out):
    started = monotonic()
    instance, built, plan, _, archived = fixture(case)
    model = built.model
    model.clear_hints()
    model.clear_objective()
    known = {'cell': 93, 'expanded': 121}[case]
    if not known <= ceiling < plan['objective']:
        raise ValueError('ceiling must test an improvement below the exact incumbent')
    model.add(built.makespan <= ceiling)
    model.add(built.makespan >= archived['lower_bound_ticks'])
    original = PREVIOUS/f'run_{case}_c3_{ceiling}'
    if category == 'direct_hint' and (case, ceiling) != ('expanded', 121):
        raise ValueError('direct hinted probe requires the authenticated Expanded target 121')
    # Authenticate the previous expanded same-category model before strengthening.
    if case == 'expanded' and ceiling == 121:
        base = built.model.clone()
        add_dock_cuts(instance, built, 'same_kind')
        assert built.model.proto.SerializeToString(deterministic=True) == (original/'model.pb').read_bytes()
        built.model.proto.CopyFrom(base.proto)
    dock = add_dock_cuts(instance, built, 'same_kind' if category == 'direct_hint' else category)
    if category == 'direct_hint':
        dock['mixed_direct_rows'] = add_mixed_contacts(instance, built)
    witness = exact_closed_dock_witness(instance, plan)
    assert witness['valid']
    energy = add_energy(instance, built, ceiling) if variant == 'energy' else {}
    prior_witness = None
    hint = None
    if case == 'expanded' and ceiling == 121 and category == 'same_kind':
        previous = cp_model_pb2.CpSolverResponse.FromString((original/'response.pb').read_bytes())
        assert len(previous.solution) == len(model.proto.variables)
        verify_assignment(model.proto.SerializeToString(deterministic=True), previous.solution)
        prior_witness = previous.solution[built.makespan.index]
    if category == 'direct_hint':
        previous_bytes = (original/'response.pb').read_bytes()
        previous = cp_model_pb2.CpSolverResponse.FromString(previous_bytes)
        assert len(previous.solution) == len(model.proto.variables)
        for index, value in enumerate(previous.solution):
            model.add_hint(model.get_int_var_from_proto_index(index), value)
        hint = dict(variables=len(previous.solution), source_response_sha256=digest(previous_bytes),
                    repair_conflict_limit=1000, direct_contact_assignments_verified=check_direct_contacts())
    result = solve_model(model, built.makespan, ceiling, seconds, 4, 1, out,
                         repair_hint=hint is not None)
    lower_bound = known
    if result['status'] == 'INFEASIBLE' and result['invoked']:
        lower_bound = ceiling + 1
    result.update(case=case, input_hash=instance.content_hash(), dock_variant=category,
                  cut_variant=variant, accepted_lower_bound_ticks=lower_bound,
                  archive_c1_ticks=archived['lower_bound_ticks'], c3_previous_ticks=known,
                  physical_incumbent_ticks=plan['objective'], exact_witness=witness,
                  prior_relaxation_witness_ticks=prior_witness,
                  dock_cuts=dock, energy=energy, hint=hint, process_wall_seconds=monotonic()-started)
    atomic_json(out/'result.json', result)
    return {k: v for k, v in result.items() if k not in ('exact_witness',)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=('expanded', 'cell', 'control'))
    parser.add_argument('--ceiling', type=int, default=121)
    parser.add_argument('--dock', choices=('same_kind', 'vehicle', 'direct_hint'), default='vehicle')
    parser.add_argument('--variant', choices=('energy', 'dock_only'), default='energy')
    parser.add_argument('--seconds', type=float, default=0)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    validate_wall(args.seconds)
    if args.case == 'control':
        print(json.dumps(control(args.out, args.seconds), indent=2))
    else:
        print(json.dumps(run(args.case, args.dock, args.ceiling, args.variant, args.seconds, args.out), indent=2))


if __name__ == '__main__':
    main()
