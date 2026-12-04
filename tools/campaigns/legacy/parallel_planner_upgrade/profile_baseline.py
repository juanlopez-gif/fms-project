"""Measure the frozen predecessor using its installed package and archived CP seeds.

Run from any directory with the final3 Python. Every measured phase runs without
a CP search. Recorded search times come from the separately identified archives.
"""
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import resource
import sys
import time
from unittest.mock import patch

from ortools.sat.python import cp_model

from fms.domain.schemas import load_instance
from fms.layout import cache, candidates, geometry
from fms.layout.config import load_config
from fms.layout.evaluator import configured_instance
from fms.orchestration.snapshot import snapshot
from fms.routing import decomposed, graph, reservations, spacetime_model
from fms.simulation import spacetime_replay
from fms.simulation.replay import replay
from fms.validation.spacetime import verify

BASE = Path(__file__).absolute().parent
ROOT = BASE.parents[1]
ORIGINAL = ROOT / 'artifacts/p10/final3'
AUDIT = ROOT / 'artifacts/concurrency_detour_audit/implementer'
FROZEN = 'c9bc137477b1fde423fe1576e2322d30016346e069847ec11a5e83055c918d78'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rss_kib():
    for line in Path('/proc/self/status').read_text().splitlines():
        if line.startswith('VmRSS:'):
            return int(line.split()[1])
    raise RuntimeError('VmRSS missing')


class Profile:
    def __init__(self):
        self.stages = {}

    def run(self, label, operation, **details):
        before = rss_kib()
        wall = time.perf_counter()
        cpu = time.process_time()
        result = operation()
        self.stages[label] = {
            'wall_seconds': time.perf_counter() - wall,
            'cpu_seconds': time.process_time() - cpu,
            'rss_kib_before': before,
            'rss_kib_after': rss_kib(),
            'process_high_water_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            **details,
        }
        return result


def no_search(*args, **kwargs):
    raise AssertionError('Baseline profiling must not call CP-SAT search')


def graph_profile(profile, instance):
    graph.clear_cache()
    cold = profile.run('graph_cold', lambda: {
        vehicle.id: graph.build_graph(instance, vehicle) for vehicle in instance.vehicles
    })
    assert all(item['status'] == 'OK' for item in cold.values())
    warm = profile.run('graph_warm', lambda: {
        vehicle.id: graph.build_graph(instance, vehicle) for vehicle in instance.vehicles
    })
    assert warm == cold
    return cold


def demo(name):
    profile = Profile()
    path = ROOT / f'instances/demo/{name}.yaml'
    artifact = ORIGINAL / name / 'spatial_bundle.json'
    archived = read(artifact)
    instance = load_instance(path)
    assert archived['instance'] == instance.model_dump()
    plan = archived['plan']
    graphs = graph_profile(profile, instance)
    # Exact actions exported by the archived relaxation, before route scheduling.
    seed = {
        'actions': plan['metadata']['iterations'][0]['candidate_actions'],
        'assignments': plan['assignments'],
    }
    counters = Counter()
    original_route = reservations.route
    original_swept = reservations.swept_distance
    original_conflicts = reservations.ReservationTable.conflicts

    def count_route(*args, **kwargs):
        counters['route_calls'] += 1
        result = original_route(*args, **kwargs)
        counters['route_expanded_states'] += result['expanded_states']
        counters['route_reservation_conflicts'] += result['reservation_conflicts']
        return result

    def count_swept(candidate, other):
        counters['pair_checks'] += 1
        if max(candidate['start'], other['start']) > min(candidate['end'], other['end']):
            counters['disjoint_time_pair_checks'] += 1
        return original_swept(candidate, other)

    def count_conflicts(table, candidate):
        counters['index_queries'] += 1
        return original_conflicts(table, candidate)

    reconstructed = profile.run('serial_refinement_from_archived_seed', lambda: (
        decomposed._serial_refinement(instance, seed, time.monotonic() + 45)
    ))
    with ExitStack() as stack:
        stack.enter_context(patch.object(decomposed, 'route', count_route))
        stack.enter_context(patch.object(reservations, 'swept_distance', count_swept))
        stack.enter_context(patch.object(reservations.ReservationTable, 'conflicts', count_conflicts))
        counted = profile.run('serial_refinement_instrumented', lambda: (
            decomposed._serial_refinement(instance, seed, time.monotonic() + 70)
        ))
    assert counted == reconstructed
    cmax = max(action['end'] for action in reconstructed['actions'] if action['type'] == 'D_sink')
    assert cmax == plan['objective']
    temporal = profile.run('event_replay', lambda: replay(instance, plan, code_snapshot=FROZEN))
    assert temporal.status == 'COMPLETED'
    checked = profile.run('full_checker', lambda: verify(instance, plan, archived['trajectories'], trace=temporal))
    assert checked['valid']
    regenerated = profile.run('verify_bundle', lambda: spacetime_replay.verify_bundle(instance, plan))
    assert regenerated['report']['executable'] and regenerated['trace'] == archived['trace']
    return {
        'instance_file': str(path.relative_to(ROOT)), 'instance_sha256': sha(path),
        'instance_hash': instance.content_hash(), 'bundle_sha256': sha(artifact),
        'makespan': cmax, 'movement': plan['movement_objective'],
        'graph_sizes': {vid: [len(g['nodes']), sum(map(len,g['edges'].values()))] for vid,g in graphs.items()},
        'archived_production_seed': plan['metadata']['production_seed'],
        'archived_planner_wall_seconds': plan['runtime'],
        'route_counters': dict(counters), 'stages': profile.stages,
    }


def joint():
    profile = Profile()
    path = AUDIT / 'configs/parallel_v1.json'
    instance = load_instance(path)
    graphs = graph_profile(profile, instance)
    built = profile.run('joint_build_with_prebuilt_graphs', lambda: (
        spacetime_model.build_model(instance, graphs, max_build_seconds=20)
    ))
    plan = read(AUDIT/'experiments/e1_reference_v1/plan.json')
    return {
        'instance_sha256': sha(path), 'instance_hash': instance.content_hash(),
        'model_variables': len(built.model.proto.variables), 'model_constraints': len(built.model.proto.constraints),
        'archived_joint_optimization_passes': plan['optimization_passes'],
        'archived_joint_build_seconds': plan['build_runtime'], 'stages': profile.stages,
        'archived_scale_attempts': {
            name: read(AUDIT/'receipts'/name/'receipt.json')
            for name in ('e4_cell_v1', 'e4_cell_v2', 'e4_expanded_v2', 'e4_tiny_control')
        },
    }


def layout():
    profile = Profile()
    config = load_config(ROOT/'experiments/layout.yaml')
    output = ORIGINAL/'layout'
    receipts = read(output/'design_results.json')
    preflight = []
    for row in receipts:
        suffix = row['candidate_id'] + '/' + row['scenario_id']
        scenario = next(s for s in config.scenarios if s.id == row['scenario_id'])
        candidate = next(c for c in config.candidates if c.id == row['candidate_id'])
        instance = profile.run('apply_candidate/'+suffix, lambda: (
            candidates.apply_candidate(load_instance(ROOT/scenario.instance), candidate)
        ))
        key = cache.cache_key(instance, config.evaluator, FROZEN)
        configured = configured_instance(instance, config.evaluator)
        assert key == row['cache_key']
        checked = profile.run('layout_geometry/'+suffix, lambda: geometry.validate_layout(configured))
        assert checked['valid']
        hits = []
        original = spacetime_replay.verify_bundle

        def recording_bundle(*args, **kwargs):
            hits.append('full_regeneration')
            return original(*args, **kwargs)

        with patch.object(cache, 'verify_bundle', recording_bundle), patch.object(
            spacetime_replay, 'verify_bundle', recording_bundle
        ):
            hit = profile.run('layout_disk_hit/'+suffix, lambda: cache.load(output/'cache', key, configured, FROZEN))
        assert hit
        profile.run('layout_disk_miss/'+suffix, lambda: cache.load(output/'cache', '0'*64, configured, FROZEN))
        preflight.append({
            'candidate': row['candidate_id'], 'scenario': row['scenario_id'],
            'cache_key': key, 'full_replay_calls_per_hit': len(hits),
            'archived_receipt': {f: row.get(f) for f in ('elapsed','solver_runtime','build_runtime','geometry_runtime','verification_runtime')},
        })
    return {
        'config_sha256': sha(ROOT/'experiments/layout.yaml'), 'candidate_observations': preflight,
        'archived_design_seconds': sum(r['elapsed'] for r in receipts),
        'stages': profile.stages,
    }


def main():
    name, target = sys.argv[1:]
    target = Path(target)
    assert snapshot(ROOT) == FROZEN
    assert not target.exists()
    with patch.object(cp_model.CpSolver, 'solve', no_search):
        result = {'joint': joint, 'layout': layout}.get(name, lambda: demo(name))()
    result.update(
        case=name, code_snapshot=FROZEN, python=sys.executable, new_cp_searches=0,
        cp_time_scope='Archived optimization receipts only',
        memory_scope='Linux process RSS before/after and cumulative process high-water mark, in KiB',
    )
    target.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'case':name, 'stages':result['stages'], 'route_counters':result.get('route_counters')}, indent=2))


if __name__ == '__main__':
    main()
