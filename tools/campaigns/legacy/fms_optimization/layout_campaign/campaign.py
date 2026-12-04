"""Replay-compatible layout comparisons under the phase supervisor."""

import argparse
import csv
from fractions import Fraction
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, process_time

from fms.domain.schemas import Instance, load_instance
from fms.layout.candidates import apply_candidate, invariant_data
from fms.layout.config import EvaluatorConfig
from fms.layout.evaluator import configured_instance, evaluate
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import ENV
from fms.orchestration.state import atomic_json
from fms.routing.parallel_bounds import PROOF_VERSION, SCOPE, relaxation_bound
from fms.simulation.spacetime_replay import reproduce_executable_bundle


HERE = Path(__file__).resolve().parent
PHASE = HERE.parent
ROOT = PHASE.parent.parent
ARCHIVE = ROOT / 'artifacts/mission_certification/mission_release_worktree/artifacts/qualification'
PROFILES = ('spatial-parallel', 'spatial-missions', 'spatial-portfolio')
TINY_PROFILES = ('spatial-reference', 'spatial-portfolio')
CELL_SOURCE = 'instances/demo/cell.yaml'
TINY_SOURCE = 'instances/tiny/layout_design_center.json'
CELL_NAMES = ('original', 'toward_source', 'toward_sink')
TINY_NAMES = ('left', 'center', 'right', 'center_left', 'center_right')
MOTION_TYPES = {'MOVE', 'EMPTY_MOVE', 'TURN'}


def load(path):
    return json.loads(path.read_text())


def serialized_hash(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def physical_identity(instance):
    # Ignore only settings modified by configured_instance(). Geometry,
    # discretization, horizon, availability and every job constraint remain.
    data = instance.model_dump(mode='json')
    data.pop('solver_config')
    data['seeds'].pop('solver', None)
    data['spatial_config'].pop('max_search_seconds')
    return serialized_hash(data)


def attempt_specs(group, candidates, profiles, stage, routing, solver, iterations):
    for index, candidate in enumerate(candidates):
        for profile in profiles[index % len(profiles):] + profiles[:index % len(profiles)]:
            settings = EvaluatorConfig(profile=profile, routing_seconds=routing,
                                       solver_seconds=solver, max_iterations=iterations,
                                       workers=1, seed=0)
            yield dict(id=f'{group}-{stage}-{candidate}-{profile.removeprefix("spatial-")}',
                       group=group, candidate=candidate, stage=stage, profile=profile,
                       settings=settings.model_dump(mode='json'))


def historical_cell(out, inputs):
    rows = []
    for profile in ('parallel', 'missions'):
        source = ARCHIVE / 'release_cell_layouts_v1' / profile / 'design_results.json'
        for old in load(source):
            candidate = old['candidate_id']
            if old['status'] != 'FEASIBLE':
                continue
            spec = dict(id=f'cell-archived-{candidate}-{profile}', group='cell', stage='archive',
                        candidate=candidate, profile=f'spatial-{profile}', settings=old['budget'])
            actual = configured_instance(load_instance(out / inputs[candidate]['path']),
                                         EvaluatorConfig.model_validate(old['budget']))
            if actual.content_hash() != old['instance_hash']:
                raise ValueError('historical layout operation is a different configured instance')
            validate_artifacts(old, actual, old['code_snapshot'])
            rows.append(dict(spec=spec, status='FEASIBLE', code_snapshot=old['code_snapshot'],
                             objective=old['objective'], movement=old['movement'], evidence=old['evidence'],
                             reproduced_plan_hash=old['reproduced_plan_hash'],
                             reproduced_trace_hash=old['reproduced_trace_hash'],
                             archive_result=str(source), archive_result_sha256=file_hash(source)))
    return rows


def plan_campaign(tree, out):
    tree = tree.resolve()
    out = out.resolve()
    if not tree.is_relative_to(ROOT) or not out.is_relative_to(HERE):
        raise ValueError('campaign must use a project snapshot and its own artifact directory')
    archive = ARCHIVE / 'release_cell_layouts_v1' / 'inputs'
    legacy = load(archive / 'manifest.json')
    parallel_file = archive / 'parallel.json'
    missions_file = archive / 'missions.json'
    if (file_hash(parallel_file) != legacy['configurations']['parallel']
            or file_hash(missions_file) != legacy['configurations']['missions']):
        raise ValueError('historical Cell configuration hash mismatch')
    cell, cell_missions = load(parallel_file), load(missions_file)
    if cell['candidates'] != cell_missions['candidates'] or cell['scenarios'] != cell_missions['scenarios']:
        raise ValueError('historical Cell profiles varied candidate or scenario data')
    tiny_file = ARCHIVE / 'release_layouts_v1/inputs/joint.json'
    tiny = load(tiny_file)
    if tiny['design_scenario_ids'] != ['design'] or tiny['scenarios'][0]['instance'] != TINY_SOURCE:
        raise ValueError('historical tiny design partition differs')
    if (file_hash(tree / CELL_SOURCE) != legacy['source_sha256']
            or file_hash(tree / TINY_SOURCE) != file_hash(PHASE / 'baseline' / TINY_SOURCE)):
        raise ValueError('frozen layout input differs from archived or base design')
    for config, candidates in ((cell, CELL_NAMES), (tiny, TINY_NAMES)):
        if tuple(row['id'] for row in config['candidates']) != candidates:
            raise ValueError('historical finite layout set differs')

    specs = [*attempt_specs('cell', CELL_NAMES, PROFILES, 'uniform', 90, 5, 12),
             *attempt_specs('tiny', TINY_NAMES, TINY_PROFILES, 'control', 12, 5, 6)]
    specs.extend(dict(id=f'cell-bound-{candidate}', group='cell', candidate=candidate, stage='bound',
                      profile='nominal_timing_relaxation',
                      settings=EvaluatorConfig(profile='spatial-parallel', solver_seconds=20,
                                               routing_seconds=90, max_iterations=12,
                                               workers=1, seed=0).model_dump(mode='json'))
                 for candidate in CELL_NAMES)
    specs.extend(attempt_specs('cell', CELL_NAMES, PROFILES, 'refinement', 120, 5, 16))
    out.mkdir(parents=True, exist_ok=False)
    inputs = {}
    for group, name, config in (('cell', CELL_SOURCE, cell), ('tiny', TINY_SOURCE, tiny)):
        base = load_instance(tree / name)
        inputs[group] = {}
        for row in config['candidates']:
            instance = apply_candidate(base, row)
            if invariant_data(instance) != invariant_data(base):
                raise ValueError('candidate changed fixed inventory, demand or constraints')
            ident = row['id']
            if group == 'cell' and instance.content_hash() != legacy['finite_candidates'][ident]:
                raise ValueError(f'archived Cell identity mismatch for {ident}')
            path = out / 'instances' / group / (ident + '.json')
            atomic_json(path, instance.model_dump(mode='json'))
            inputs[group][ident] = dict(path=str(path.relative_to(out)), sha256=file_hash(path),
                                        instance_hash=instance.content_hash(), physical_hash=physical_identity(instance),
                                        design_positions=row, base_path=name, base_sha256=file_hash(tree / name))
    manifest = dict(schema_version=1, experiment=out.name, tree=str(tree), code_snapshot=snapshot(tree),
                    campaign_source_sha256=file_hash(Path(__file__)),
                    attempt_specs=specs, inputs=inputs, historical_cell=historical_cell(out, inputs['cell']),
                    historical_inputs={
                        str(path): file_hash(path) for path in (archive/'manifest.json', parallel_file,
                                                                 missions_file, tiny_file)},
                    objective=['last_delivery_makespan_ticks', 'translation_and_turn_ticks'],
                    restrictions='one worker, exclusive phase lock, cold independent attempt and fresh cache',
                    refinement_rule='missing bound or nominal lower bound <= best validated primary upper bound')
    atomic_json(out / 'campaign.json', manifest)
    return manifest


def checked_manifest(path):
    manifest = load(path)
    if manifest['campaign_source_sha256'] != file_hash(Path(__file__)):
        raise ValueError('campaign instrumentation changed after preparation')
    return manifest


def read_input(path, manifest, spec):
    expected = manifest['inputs'][spec['group']][spec['candidate']]
    source = path.parent / expected['path']
    inst = load_instance(source)
    if (file_hash(source) != expected['sha256'] or inst.content_hash() != expected['instance_hash']
            or physical_identity(inst) != expected['physical_hash']):
        raise ValueError(f'invalid frozen instance for {spec["id"]}')
    return expected, inst


def execute(path, attempt_id):
    manifest = checked_manifest(path)
    spec = next(row for row in manifest['attempt_specs'] if row['id'] == attempt_id)
    if str(PHASE / 'ledger.json') not in json.loads(os.environ.get(ENV, '[]')):
        raise RuntimeError('execute layout work via the phase runner with its common solver ledger')
    actual = snapshot(Path.cwd())
    if Path.cwd() != Path(manifest['tree']) or actual != manifest['code_snapshot']:
        raise ValueError('source changed from the frozen campaign manifest')
    expected, inst = read_input(path, manifest, spec)
    destination = path.parent / 'attempts' / attempt_id
    destination.mkdir(parents=True, exist_ok=False)
    config = EvaluatorConfig.model_validate(spec['settings'])
    prepared = configured_instance(inst, config)
    if physical_identity(prepared) != expected['physical_hash']:
        raise ValueError('evaluator budget altered physical equivalence')
    atomic_json(destination / 'configured_instance.json', prepared.model_dump(mode='json'))
    atomic_json(destination / 'attempt.json', dict(spec=spec, input=expected, code_snapshot=actual))
    start, cpu = perf_counter(), process_time()
    if spec['stage'] == 'bound':
        bound = relaxation_bound(prepared, root=Path.cwd(), max_seconds=config.solver_seconds, code_snapshot=actual)
        row = dict(status=bound['status'], makespan_lower_bound=bound,
                   solver_runtime=bound.get('solver', {}).get('runtime_seconds'))
    else:
        row = evaluate(inst, config, Path.cwd(), destination / 'cache', code_snapshot=actual)
        if row.get('cache_hit'):
            raise ValueError('a cold layout comparison may not use cached solver results')
        validate_artifacts(row, prepared, actual)
    if snapshot(Path.cwd()) != actual:
        raise ValueError('frozen snapshot changed during attempt')
    row.update(spec=spec, code_snapshot=actual, instance_hash=prepared.content_hash(),
               physical_hash=expected['physical_hash'], supervisor_input_hash=file_hash(path),
               instrumentation_wall_seconds=perf_counter()-start, instrumentation_cpu_seconds=process_time()-cpu)
    atomic_json(destination / 'result.json', row)


def validate_artifacts(row, instance, code):
    for artifact in row['evidence'].values():
        if file_hash(Path(artifact['path'])) != artifact['sha256']:
            raise ValueError('layout evidence file hash mismatch')
    if row['status'] != 'FEASIBLE':
        return
    bundle = load(Path(row['evidence']['bundle']['path']))
    checked = reproduce_executable_bundle(bundle)
    if checked['report']['code_snapshot'] != code or checked['report']['instance_hash'] != instance.content_hash():
        raise ValueError('layout evidence snapshot or instance mismatch')
    actions = checked['plan']['actions']
    makespan = max((a['end'] for a in actions if a['type'] == 'D_sink'), default=0)
    movement = sum(s['end']-s['start'] for s in checked['trajectories']['segments'] if s['type'] in MOTION_TYPES)
    if (makespan, movement) != (row['objective'], row['movement']):
        raise ValueError('layout evaluator metrics differ from its reproduced plan')
    row['reproduced_plan_hash'] = checked['report']['plan_hash']
    row['reproduced_trace_hash'] = checked['report']['trace_hash']


def accepted_result(path, manifest, spec):
    runid = f'layout-{manifest["experiment"]}-{spec["id"]}'
    receipt_path = PHASE / 'receipts' / f'{runid}.json'
    if not receipt_path.is_file():
        journal = PHASE / 'ledger.json'
        receipt = next((row for row in load(journal)['commands'] if row['id'] == runid), None)
        if receipt is None:
            return dict(spec=spec, status='PENDING', launched=False)
        if 'wall_seconds' not in receipt:
            return dict(spec=spec, status=receipt['status'].upper(), launched=True,
                        phase_record_source=str(journal), wall_seconds=None)
        receipt_path = journal
    else:
        receipt = load(receipt_path)
    common = dict(spec=spec, receipt=str(receipt_path), phase_wall_seconds=receipt['wall_seconds'],
                  phase_user_cpu_seconds=receipt['child_user_cpu_seconds'],
                  phase_system_cpu_seconds=receipt['child_system_cpu_seconds'],
                  phase_max_rss_kib=receipt['child_max_rss_kib'],
                  phase_measured_solver_seconds=(receipt['solver_after']['measured_seconds']
                                                 - receipt['solver_before']['measured_seconds']),
                  phase_charged_solver_seconds=(receipt['solver_after']['charged_seconds']
                                                - receipt['solver_before']['charged_seconds']),
                  launched=True)
    if receipt['exit_code'] != 0 or receipt['status'] != 'finished':
        return dict(**common, status='TIMEOUT' if receipt['status'] == 'timed_out' else 'FAILED',
                    process_status=receipt['status'], exit_code=receipt['exit_code'])
    if receipt['source_snapshot'] != manifest['code_snapshot'] or receipt['snapshot_after'] != manifest['code_snapshot']:
        raise ValueError('layout run receipt has wrong source fingerprint')
    result = path.parent / 'attempts' / spec['id'] / 'result.json'
    row = load(result)
    expected, inst = read_input(path, manifest, spec)
    prepared = configured_instance(inst, EvaluatorConfig.model_validate(spec['settings']))
    if (row['code_snapshot'] != manifest['code_snapshot'] or row['spec'] != spec
            or row['instance_hash'] != prepared.content_hash() or row['physical_hash'] != expected['physical_hash']
            or row['supervisor_input_hash'] != file_hash(path)):
        raise ValueError('layout result file has wrong provenance')
    for artifact in row.get('evidence', {}).values():
        if file_hash(Path(artifact['path'])) != artifact['sha256']:
            raise ValueError('layout output changed after the attempt')
    return dict(**row, **{k: v for k, v in common.items() if k != 'spec'},
                result_path=str(result), result_sha256=file_hash(result))


def score(row):
    return (row['objective'], row['movement'])


def nominal_interval(rows):
    incumbent = min((row for row in rows if row['status'] == 'FEASIBLE'), key=score, default=None)
    bounds = []
    for row in rows:
        bound = row.get('makespan_lower_bound')
        if bound is None:
            continue
        lower = bound.get('lower_bound_ticks')
        if (bound['scope'] != SCOPE or bound['proof_version'] != PROOF_VERSION
                or bound['instance_hash'] != row['instance_hash']):
            raise ValueError('incomparable proof scope or instance hash')
        if bound['status'] == 'BOUND' and type(lower) is int and lower >= 0:
            bounds.append((lower, row['result_path'], bound['method']))
        elif bound.get('proves_infeasible_within_horizon'):
            raise ValueError('unexpected analytical infeasibility on an established Cell candidate')
    upper = incumbent['objective'] if incumbent else None
    strongest = max(bounds, default=(None, None, None))
    lower = strongest[0]
    if lower is not None and upper is not None and lower > upper:
        raise ValueError('nominal lower bound exceeds an independently validated layout incumbent')
    primary_gap = (upper-lower)/max(1, upper) if upper is not None and lower is not None else None
    return dict(lower=lower, upper=upper, gap=primary_gap, bound_result=strongest[1], bound_method=strongest[2],
                score=list(score(incumbent)) if incumbent else None,
                incumbent_result=(incumbent.get('result_path') or incumbent.get('archive_result')) if incumbent else None,
                bundle=incumbent['evidence']['bundle'] if incumbent else None)


def refinement_selection(rows):
    initial = [row for row in rows if row['spec']['group'] == 'cell'
               and row['spec']['stage'] in {'uniform', 'bound'}]
    if any(not row['launched'] or row['status'] == 'RUNNING' for row in initial):
        raise ValueError('finish the uniform matrix and the bound attempts before selecting refinement')
    intervals = {name: nominal_interval([row for row in initial if row['spec']['candidate'] == name])
                 for name in CELL_NAMES}
    best = min((r['upper'] for r in intervals.values() if r['upper'] is not None), default=None)
    # No secondary-bound source applies to this phase. Keep equality open.
    excluded = [name for name, row in intervals.items()
                if best is not None and row['lower'] is not None and row['lower'] > best]
    return dict(best_primary_upper=best, intervals=intervals,
                selected=[name for name in CELL_NAMES if name not in excluded], strictly_dominated=excluded)


def tiny_scope(rows):
    ref = {row['spec']['candidate']: row for row in rows if row['spec']['group'] == 'tiny'
           and row['spec']['profile'] == 'spatial-reference'}
    optima = {}
    for name, row in ref.items():
        passes = row.get('optimization_passes', [])
        if (row['status'] == 'FEASIBLE' and row['method'] == 'joint_cp_sat' and row['operational_optimal']
                and len(passes) == 2 and all(p['status'] == 'OPTIMAL' and p['solver_invoked']
                                            and p['objective'] == p['best_bound'] for p in passes)
                and tuple(p['objective'] for p in passes) == score(row)):
            optima[name] = list(score(row))
    complete = set(optima) == set(TINY_NAMES)
    best = min(optima.values()) if complete else None
    return dict(scope='design scenario over five positions, CP-SAT finite spatial graph and time grid',
                status='FINITE_SET_LEXICOGRAPHIC_OPTIMA' if complete else 'INCOMPLETE_EXACT_CONTROL',
                optima=optima, best=best,
                winners=[name for name, point in optima.items() if point == best],
                cross_scope_discount='portfolio may use free-space waypoints outside the reference graph')


def independent_tiny_floor(inst):
    """A separate chain proof on the exact speed/tick scope, without graph code."""
    if (len(inst.jobs) != 1 or len(inst.jobs[0].operations) != 1
            or len(inst.jobs[0].operations[0].alternatives) != 1 or len(inst.vehicles) != 1):
        raise ValueError('chain argument expects one job, one operation, one mode and one carrier')
    job = inst.jobs[0]
    alternative = job.operations[0].alternatives[0]
    machine = next(m for m in inst.machines if m.id == alternative.machine_id)
    vehicle = inst.vehicles[0]
    unit = Fraction(str(inst.time_unit.seconds_per_tick))
    rate = Fraction(str(vehicle.profile.speed)) * unit
    docks = {dock.id: tuple(Fraction(str(x)) for x in dock.position) for dock in inst.docks}
    points = [docks[ident] for ident in (inst.layout.source_dock_id, machine.dock, inst.layout.sink_dock_id)]
    if len({p[1] for p in points}) != 1:
        raise ValueError('rational simplification relies on collinear horizontal docks')
    direct = [abs(b[0]-a[0])/rate for a, b in zip(points, points[1:])]
    service = {ceil(Fraction(str(arm.service_duration))/unit) for arm in inst.arms}
    if len(service) != 1:
        raise ValueError('chain argument expects a common integer duration across the eligible service modes')
    handling = 6 * next(iter(service))
    processing = ceil(Fraction(str(alternative.duration))/unit)
    release = ceil(Fraction(str(job.release))/unit)
    travel = [ceil(length) for length in direct]
    return dict(scope='exact speed and endpoints, integer transfer action times',
                handling_ticks=handling, processing_ticks=processing, release_ticks=release,
                mission_travel_floor_ticks=travel, primary_floor=sum(travel)+handling+processing+release,
                translation_floor_ticks=str(sum(direct)))


def at_uniform_cutoff(row):
    cutoff = row['spec']['settings']['routing_seconds']
    event = next((event for event in reversed(row.get('incumbent_history', []))
                  if event['elapsed_seconds'] <= cutoff), None)
    # Only the final plan has a replayable artifact from the integrated
    # evaluator. Record earlier history separately when the final arrives late.
    return event is not None and (event['objective'], event['movement']) == score(row)


def collect(path):
    manifest = checked_manifest(path)
    rows = [accepted_result(path, manifest, spec) for spec in manifest['attempt_specs']]
    historic = manifest['historical_cell']
    for old in historic:
        if file_hash(Path(old['archive_result'])) != old['archive_result_sha256']:
            raise ValueError('historical layout result changed after verification')
        for artifact in old['evidence'].values():
            if file_hash(Path(artifact['path'])) != artifact['sha256']:
                raise ValueError('historical layout evidence changed after verification')
    intervals = {name: nominal_interval([r for r in (rows + historic) if r['spec']['group'] == 'cell'
                                         and r['spec']['candidate'] == name]) for name in CELL_NAMES}
    best = min((row['score'] for row in intervals.values() if row['score'] is not None), default=None)
    winners = [name for name, row in intervals.items() if best is not None and row['score'] == best]
    # Full lexicographic layout certification by strict primary separation needs no
    # movement bound on rivals. It still does not certify the winner's own plan.
    certified_primary_separation = (len(winners) == 1 and all(
        row['lower'] is not None and row['lower'] > best[0]
        for name, row in intervals.items() if name != winners[0]))
    profile_ranks = {}
    uniform_at_cutoff = {}
    for group, stage in (('cell', 'uniform'), ('tiny', 'control')):
        profiles = PROFILES if group == 'cell' else TINY_PROFILES
        profile_ranks[group] = {
            profile: [dict(candidate=r['spec']['candidate'], score=list(score(r))) for r in sorted(
                (row for row in rows if row['spec']['group'] == group and row['spec']['stage'] == stage
                 and row['spec']['profile'] == profile and row['status'] == 'FEASIBLE'),
                key=lambda r: (score(r), r['spec']['candidate']))]
            for profile in profiles
        }
        if group == 'cell':
            uniform_at_cutoff = {
                profile: [dict(candidate=r['spec']['candidate'], score=list(score(r))) for r in sorted(
                    (row for row in rows if row['spec']['stage'] == stage and row['spec']['profile'] == profile
                     and row['status'] == 'FEASIBLE' and at_uniform_cutoff(row)),
                    key=lambda r: (score(r), r['spec']['candidate']))]
                for profile in profiles
            }
    distances = {
        name: independent_tiny_floor(read_input(path, manifest, dict(group='tiny', candidate=name, id=name))[1])
        for name in TINY_NAMES
    }
    tiny = tiny_scope(rows)
    tiny['independent_exact_speed_floor'] = distances
    summary = dict(code_snapshot=manifest['code_snapshot'], attempts=rows, matched_initial_ranks=profile_ranks,
                   uniform_ranks_validated_by_planning_cutoff=uniform_at_cutoff,
                   historical_cell_incumbents=historic,
                   cell=dict(best_validated_score=best, best_found=winners, intervals=intervals,
                             finite_layout_certified_by_strict_primary_separation=certified_primary_separation,
                             gap='(upper - lower) / max(1, upper)'),
                   tiny=tiny,
                   totals={field: sum(row.get(field) or 0 for row in rows) for field in (
                       'phase_wall_seconds', 'phase_user_cpu_seconds', 'phase_system_cpu_seconds',
                       'phase_measured_solver_seconds', 'phase_charged_solver_seconds')})
    atomic_json(path.parent / 'results.json', summary)
    columns = ['group', 'stage', 'candidate', 'profile', 'status', 'objective', 'movement',
               'solver_runtime', 'phase_measured_solver_seconds', 'phase_charged_solver_seconds',
               'phase_wall_seconds', 'phase_max_rss_kib', 'result_path']
    with (path.parent / 'results.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            fields = {**row['spec'], **row}
            writer.writerow({name: fields.get(name) for name in columns})
    return summary


def launch(path, stage, owner):
    manifest = checked_manifest(path)
    attempts = [spec for spec in manifest['attempt_specs'] if spec['stage'] == stage]
    if stage == 'refinement':
        reevaluate = load(path.parent/'refinement.json') if (path.parent/'refinement.json').is_file() else None
        if reevaluate is None:
            rows = collect(path)['attempts']
            reevaluate = refinement_selection(rows)
            atomic_json(path.parent/'refinement.json', reevaluate)
        attempts = [spec for spec in attempts if spec['candidate'] in reevaluate['selected']]
    for spec in attempts:
        runid = f'layout-{manifest["experiment"]}-{spec["id"]}'
        if (PHASE / 'receipts' / f'{runid}.json').is_file():
            continue
        if any(row['id'] == runid for row in load(PHASE/'ledger.json')['commands']):
            # A supervisor record precedes launch. Retain interrupted attempts
            # and continue independently instead of reusing their identifiers.
            continue
        if stage == 'bound':
            timeout = 45
        elif stage == 'control':
            timeout = 45
        else:
            timeout = spec['settings']['routing_seconds'] + 45
        command = [sys.executable, str(PHASE/'phase.py'), 'run', '--id', runid, '--kind', 'layout_evaluation',
                   '--owner', owner, '--cwd', manifest['tree'], '--seconds', str(timeout), '--',
                   sys.executable, str(Path(__file__).resolve()), 'execute', '--manifest', str(path),
                   '--attempt', spec['id']]
        code = subprocess.run(command, check=False).returncode
        if code and not (PHASE/'receipts'/f'{runid}.json').is_file():
            raise RuntimeError(f'phase runner did not record result for {runid}')
    collect(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='action', required=True)
    plan = modes.add_parser('prepare')
    plan.add_argument('--tree', type=Path, required=True)
    plan.add_argument('--out', type=Path, required=True)
    for name in ('launch', 'execute', 'collect'):
        mode = modes.add_parser(name)
        mode.add_argument('--manifest', type=Path, required=True)
        if name == 'launch':
            mode.add_argument('--stage', choices=('uniform', 'bound', 'control', 'refinement'), required=True)
            mode.add_argument('--owner', default='/root')
        if name == 'execute':
            mode.add_argument('--attempt', required=True)
    args = parser.parse_args()
    if args.action == 'prepare':
        print(plan_campaign(args.tree, args.out)['code_snapshot'])
        return
    path = args.manifest.resolve()
    if not path.is_relative_to(HERE):
        raise ValueError('manifest must belong to this layout campaign')
    if args.action == 'launch':
        launch(path, args.stage, args.owner)
    elif args.action == 'execute':
        execute(path, args.attempt)
    else:
        collect(path)


if __name__ == '__main__':
    main()
