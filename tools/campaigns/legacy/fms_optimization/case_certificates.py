"""Attach justified, scoped objective bounds to the final portfolio cases."""

import argparse
import json
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.layout.candidates import scenario_identity
from fms.orchestration.state import atomic_json
from fms.routing.mission_dock_bounds import exact_closed_dock_witness
from fms.routing.parallel_bounds import analytic_bound, gap_against_validated_makespan
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest


PHASE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def bound_sources():
    proofs = PHASE/'bounds_worktree/artifacts/certified_floor'
    c1 = PHASE/'evidence'
    answer = {}
    for demo, source in (('cell', 'run_cell_loaded_c3_full'), ('expanded', 'run_expanded_c3_121')):
        proof = proofs/source/'result.json'
        lower = read(proof)['accepted_lower_bound_ticks']
        original = load_instance(PHASE/'baseline'/f'instances/demo/{demo}.yaml')
        threshold = proofs/'run_cell_c3_92'/'result.json' if demo == 'cell' else None
        answer[scenario_identity(original)] = dict(demo=demo, lower_bound_ticks=lower, exact_proof=str(proof),
                                                   closed_dock_threshold=str(threshold) if threshold else None,
                                                   c1_proof=str(c1/f'baseline_c1_{demo}'/'result.json'))
    return answer


def measure(rows, sources):
    result = {}
    for case, entry in rows.items():
        candidate = next(item for item in entry['profiles'] if item['profile'] == 'portfolio')
        if candidate['at_cutoff'] is None:
            result[case] = dict(status='no_validated_plan_before_cutoff', candidate=candidate)
            continue
        instance = load_instance(Path(entry['path']))
        plan = read(Path(candidate['cutoff_plan']))
        replay = verify_bundle(instance, plan)
        if not replay['report']['executable']:
            raise ValueError(f'mismatched validated plan: {case}')
        nominal = analytic_bound(instance, code_snapshot=plan['code_snapshot'])
        nominal_gap = gap_against_validated_makespan(instance, nominal, plan['objective'])
        identity = scenario_identity(instance)
        exact = None
        if identity in sources:
            proof = sources[identity]
            witness = exact_closed_dock_witness(instance, plan)
            if witness['valid']:
                bound = proof['lower_bound_ticks']
                if bound > plan['objective']:
                    raise ValueError(f'exact bound contradicts incumbent: {case}')
                exact = dict(**proof, witness=witness,
                             gap=(plan['objective']-bound)/max(1, plan['objective']))
            else:
                exact = dict(witness=witness, scope_unverified=True)
        result[case] = dict(status='validated_and_bounded' if nominal_gap['gap'] is not None or
                            exact and exact.get('gap') is not None else 'validated_heuristic',
                            objective=candidate['at_cutoff'], plan_hash=digest(plan), trace_hash=digest(replay['trace']),
                            plan_path=candidate['cutoff_plan'], physical_identity=identity,
                            nominal_scope_bound=nominal, nominal_scope_gap=nominal_gap, exact_scope=exact,
                            time_to_first_solution=candidate['first_solution'],
                            CPU_seconds=candidate['cpu'], wall_seconds=candidate['wall'],
                            measured_solver_seconds=candidate['solver_wall'], rss_kib=candidate['rss'],
                            evolution=candidate['progress'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public', type=Path, required=True)
    parser.add_argument('--reserve', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    sources = bound_sources()
    atomic_json(args.out, dict(gap_definition='(UB-LB)/max(1,UB)', public=measure(read(args.public)['cases'], sources),
                               reserve=measure(read(args.reserve)['cases'], sources)))
