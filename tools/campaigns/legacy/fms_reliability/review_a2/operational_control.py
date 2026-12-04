import json
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from fms.domain.schemas import Instance, load_instance
from fms.domain.spatial_solution import SpatialSolution
from fms.layout.candidates import scenario_identity
from fms.layout.evaluator import evaluate
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.routing import parallel_bounds, parallel_events, portfolio
from fms.routing.mission_patterns import MissionPatterns
from fms.simulation.spacetime_replay import verify_bundle


HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ARTIFACTS = BASE.parent
REFERENCE = ARTIFACTS / 'fms_optimization'
FINAL_V1 = (BASE / 'candidate_snapshot.txt').read_text().strip()
MANIFEST = json.loads((BASE / 'reserve_v1/manifest.json').read_text())
BASELINE = MANIFEST['base_snapshot']
NATIVE_ERROR = 'absl::container_internal::raw_hash_map<>::at'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def vector(plan):
    objective = max(a.end for a in plan.actions if a.type == 'D_sink')
    movement = sum(Fraction(str(s.end)) - Fraction(str(s.start)) for s in plan.trajectories
                   if s.type in ('MOVE', 'EMPTY_MOVE', 'TURN'))
    assert movement.denominator == 1
    return objective, int(movement)


def audit(folder, expected_snapshot, profile, policy, instance_path):
    result = read(folder / 'result.json')
    receipt = read(BASE / 'receipts' / f'{folder.name}.json')
    assert receipt['status'] == 'finished' and receipt['exit_code'] == 0
    assert receipt['source_snapshot'] == receipt['snapshot_after'] == result['source_snapshot'] == expected_snapshot
    assert sha(BASE / receipt['log']) == receipt['log_sha256']
    instrument = REFERENCE / 'run_case.py'
    assert result['instrument_sha256'] == sha(instrument)
    assert (result['profile'], result['policy']) == (profile, policy)
    assert result['instance_sha256'] == sha(instance_path)
    assert result['solver_config']['workers'] == 1
    assert result['start'] == 'cold' and result['seed_file_sha256'] is None
    assert result['operator_wall_seconds'] == 90 and result['max_iterations'] == 12
    instance = load_instance(folder / 'instance.json')
    assert instance.content_hash() == result['instance_hash'] == load_instance(instance_path).content_hash()
    history = read(folder / 'progress.json')
    previous = (float('inf'), float('inf'))
    previous_time = -1
    scores = []
    plans = sorted((folder / 'incumbents').glob('*.json'))
    for plan_path, event in zip(plans, history, strict=True):
        assert plan_path.stem == f'{len(scores) + 1:03}'
        raw = read(plan_path)
        plan = SpatialSolution.model_validate(raw)
        assert vector(plan) == (event['objective'], event['movement']) == (plan.objective, plan.movement_objective)
        assert raw['instance_hash'] == instance.content_hash()
        fingerprint = sha256(json.dumps(dict(actions=raw['actions'], trajectory=raw['trajectories']),
                                        separators=(',', ':'), sort_keys=True).encode()).hexdigest()
        assert fingerprint == event['action_trajectory_hash']
        assert vector(plan) < previous and event['elapsed_seconds'] >= previous_time
        previous = vector(plan)
        previous_time = event['elapsed_seconds']
        replay = verify_bundle(instance, plan, code_snapshot=expected_snapshot)['report']
        assert replay['executable'] and replay['status'] == event['status']
        scores.append(dict(plan=plan_path.name, wall_seconds=previous_time, score=previous, stage=event['stage'],
                           plan_sha256=sha(plan_path), replay_plan_hash=replay['plan_hash']))
    cutoff = min((idx for idx, row in enumerate(scores) if row['wall_seconds'] > 90), default=len(scores))
    assert cutoff and result['last_validated_by_cutoff'] == history[cutoff - 1]
    final = SpatialSolution.model_validate(read(folder / 'plan.json'))
    assert vector(final) == (result['objective'], result['movement']) == previous
    assert final.status == 'FEASIBLE' and not final.lexicographic_optimal and final.best_bound == 0.0
    assert final.metadata['bound_kind'] == 'trivial_nonnegative' and final.metadata['optimality_certified'] is False
    return dict(snapshot=expected_snapshot, profile=profile, policy=policy, result_sha256=sha(folder / 'result.json'),
                receipt_sha256=sha(BASE / 'receipts' / f'{folder.name}.json'), instance_hash=instance.content_hash(),
                total_checkpoints=len(scores), selected=scores[cutoff - 1], discarded_post_cutoff=scores[cutoff:],
                cooperative_close=scores[-1], planning_wall_seconds=result['planning_wall_seconds'])


def reserve():
    assert sha(BASE / 'reserve.py') == MANIFEST['code']
    prior = set()
    for file, fingerprint in MANIFEST['prior'].items():
        assert sha(Path(file)) == fingerprint
        prior.add(scenario_identity(load_instance(file)))
    result = {}
    for geometry, row in MANIFEST['cases'].items():
        path = Path(row['path'])
        assert sha(path) == row['file_hash']
        instance = load_instance(path)
        identity = scenario_identity(instance)
        assert identity == row['scenario_identity'] and identity not in prior
        assert row['instance_hash'] == instance.content_hash()
        prior.add(identity)
        original = load_instance(REFERENCE / f'baseline/instances/demo/{geometry}.yaml')
        original_data = original.model_dump()
        scenario_data = instance.model_dump()
        sets = ('layout', 'obstacles', 'machines', 'arms', 'docks', 'parking_slots', 'buffers', 'vehicles')
        assert all(original_data[group] == scenario_data[group] for group in sets)
        old_jobs = {job.id: job for job in original.jobs}
        releases = [job.release - old_jobs[job.id].release for job in instance.jobs]
        assert set(releases) <= {0, 4, 9, 17} and any(releases)
        duration_changes = 0
        for job in instance.jobs:
            for before, after in zip(old_jobs[job.id].operations, job.operations, strict=True):
                assert before.id == after.id
                for earlier, later in zip(before.alternatives, after.alternatives, strict=True):
                    assert earlier.machine_id == later.machine_id
                    difference = later.duration - earlier.duration
                    assert difference == (3 if later.machine_id == row['focus_machine'] else 0)
                    duration_changes += bool(difference)
        result[geometry] = dict(path=str(path), scenario_identity=identity, jobs=len(instance.jobs),
                                vehicles=len(instance.vehicles), seed=row['seed'], geometry_unchanged=True,
                                changed_processing_modes=duration_changes, changed_releases=sum(map(bool, releases)))
    return result


def r3():
    initial = REFERENCE / 'evidence/holdout_final_v1/holdout_final_v1_expanded_combined_portfolio/bundle.json'
    old = read(initial)
    instance = Instance.model_validate(old['instance'])
    validated = old['plan']
    original = None
    for item in validated['metadata']['search_attempts']:
        if any(isinstance(row, dict) and (row.get('code'), row.get('resource_id'), row.get('timestamp')) ==
               ('ARM_CAPACITY', 'R3', 272) for row in item.get('diagnostics', [])):
            original = item['candidate']
            break
    assert original is not None and original['objective'] == 282
    conflict = sorted((a['job_id'], a['type']) for a in original['actions']
                      if a['start'] <= 272 < a['end'] and {'kind': 'arm', 'id': 'R3'} in a['resources'])
    assert conflict == [('J5', 'C'), ('J8', 'U')]
    assert not verify_bundle(instance, original)['report']['executable']
    scenarios = ((original, ['J5', 'J8'], 10), (validated, [j.id for j in instance.jobs], 20))
    retiming = []
    for template, jobs, shift in scenarios:
        plan, telemetry = parallel_events.repair_mission_pattern(instance, template, monotonic() + 8,
                                                                 jobs=jobs, max_shift=shift, max_objective=282)
        assert plan is None and telemetry['status'] == 'INFEASIBLE' and telemetry['local_bound'] is None
        retiming.append(telemetry)

    patterns = MissionPatterns(instance, validated['actions'])
    order = patterns.from_plan(SpatialSolution.model_validate(validated))
    counts = Counter()
    for move in patterns.insertions(order):
        if patterns.missions[move.mission_id].job not in {'J5', 'J8'}:
            continue
        if tuple(map(bool, order)) != tuple(map(bool, move.pattern)):
            counts['changes_active_vehicle_set'] += 1
            continue
        if patterns.estimate(move.pattern) is not None:
            counts['viable_same_active_set'] += 1
            if move.source != move.target:
                counts['viable_cross_vehicle'] += 1
    assert counts['viable_cross_vehicle'] > 0
    final_folder = BASE / 'combined_candidate_missions_v1'
    eligible = [index for index, event in enumerate(read(final_folder / 'progress.json'), 1)
                if event['elapsed_seconds'] <= 90]
    witness_path = final_folder / 'incumbents' / f'{eligible[-1]:03d}.json'
    witness = read(witness_path)
    assert witness['instance_hash'] == instance.content_hash()
    assert verify_bundle(instance, witness)['report']['executable'] and witness['objective'] < 282
    layout = load_instance(BASE / 'reserve_v1/expanded.json')
    assert layout.content_hash() != instance.content_hash()
    owners = lambda raw: {a['mission_id']: a['vehicle_id'] for a in raw['actions'] if a['type'] == 'MOVE'}
    old_owners, new_owners = owners(validated), owners(witness)
    assert old_owners.keys() == new_owners.keys()
    reassigned = sum(owner != new_owners[mission] for mission, owner in old_owners.items())
    return dict(conflict=conflict, archived_bundle_sha256=sha(initial), retiming=retiming,
                admissible_reassignment_counts=dict(counts), missions_reassigned_in_counterexample=reassigned,
                global_counterexample=[witness['objective'], witness['movement_objective']],
                counterexample_sha256=sha(witness_path))


def layout_failure(fingerprint):
    tree = Path.cwd()
    instance = load_instance(tree / 'instances/tiny/parallel_static_blocker.json')
    config = dict(profile='spatial-portfolio', routing_seconds=8, bound_seconds=1)
    calls = []
    cache = HERE / 'layout_cache'

    def fault(*args, **kwargs):
        calls.append(kwargs['code_snapshot'])
        saved, = (cache / 'evidence').glob('*/plan.json')
        assert read(saved)['status'] == 'FEASIBLE'

        def native_failure(model):
            raise IndexError(NATIVE_ERROR)

        fake = SimpleNamespace(parameters=SimpleNamespace(max_time_in_seconds=0.01), solve=native_failure)
        return budgeted_solve(fake, None)

    with patch.object(parallel_bounds, 'relaxation_bound', fault):
        failed = evaluate(instance, config, tree, cache)
        cached = evaluate(instance, config, tree, cache)
    assert calls == [fingerprint]
    assert failed['status'] == 'FEASIBLE' and (failed['objective'], failed['movement']) == (14, 6)
    assert failed['makespan_lower_bound']['scope'] == 'validated_spatial_makespan'
    assert failed['makespan_certificate']['status'] == 'bounded_incumbent'
    assert 'additional_relaxation' not in failed and 'additional_relaxation_gap' not in failed
    assert failed['bound_solver_seconds'] == 0 and failed['bound_wall_seconds'] > 0
    assert failed['solver_failures'][0]['stage'] == 'makespan_relaxation'
    assert cached['cache_hit'] and cached['original_execution']['solver_failures'] == failed['solver_failures']
    assert cached['makespan_certificate'] == failed['makespan_certificate']
    for row in (failed, cached):
        assert not row['primary_optimal'] and not row['operational_optimal']
    bundle = read(Path(failed['evidence']['bundle']['path']))
    configured = Instance.model_validate(bundle['instance'])
    assert verify_bundle(configured, bundle['plan'])['report']['executable']
    counterfeit = dict(bundle['plan'], status='OPTIMAL', best_bound=14, gap=0)
    try:
        SpatialSolution.model_validate(counterfeit)
    except ValidationError as exc:
        assert 'cannot inherit optimization certificates' in str(exc)
    else:
        raise AssertionError('accepted heuristic optimality certificate')
    return dict(analytic=failed['makespan_certificate'], optional_fault=failed['solver_failures'],
                plan_and_trace_retained=failed['evidence'], cache_hit=cached['cache_hit'],
                local_certificate_rejected=True)


def main():
    fingerprint = (BASE / 'release_snapshot.txt').read_text().strip()
    assert snapshot(Path.cwd()) == fingerprint
    changed = check_output(('git', 'diff', '--name-only', 'cacf26f', 'HEAD'), text=True).splitlines()
    assert changed == ['src/fms/layout/evaluator.py', 'tests/integration/test_spatial_portfolio.py']
    combined_input = REFERENCE / 'holdout_primary/expanded_combined.json'
    comparisons = {
        'combined_candidate_arm_v1': (FINAL_V1, 'portfolio', 'arm_repair', combined_input),
        'combined_candidate_missions_v1': (FINAL_V1, 'portfolio', 'missions_first', combined_input),
        'combined_reference_missions': (BASELINE, 'missions', 'portfolio', combined_input),
        'combined_reference_portfolio': (BASELINE, 'portfolio', 'portfolio', combined_input),
    }
    for geometry, row in MANIFEST['cases'].items():
        instance = Path(row['path'])
        comparisons[f'reserved_{geometry}_missions_first'] = FINAL_V1, 'portfolio', 'missions_first', instance
        comparisons[f'reserved_{geometry}_base_portfolio'] = BASELINE, 'portfolio', 'portfolio', instance
        comparisons[f'reserved_{geometry}_base_missions'] = BASELINE, 'missions', 'portfolio', instance
    complete = {}
    for name, arguments in comparisons.items():
        if (BASE / 'receipts' / f'{name}.json').is_file():
            complete[name] = audit(BASE / name, *arguments)
    assert len(complete) >= 7
    output = dict(snapshot=fingerprint, only_changed_paths_from_v1=changed,
                  comparisons=complete, pending_comparisons=sorted(set(comparisons) - complete.keys()),
                  reserve=reserve(), r3=r3(), layout_failure=layout_failure(fingerprint))
    (HERE / 'operational.json').write_text(json.dumps(output, indent=2, sort_keys=True) + '\n')
    print(json.dumps(output, sort_keys=True))


if __name__ == '__main__':
    main()
