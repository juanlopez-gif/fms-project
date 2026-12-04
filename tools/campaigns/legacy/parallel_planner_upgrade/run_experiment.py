"""Execute one paired operational or exact-reference experiment and save raw evidence."""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import resource
import time

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.graph import build_graph
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest
from fms.visualization.metrics import bundle_metrics
from fms.visualization.spatial import export_spatial

BASE = Path(__file__).absolute().parent
METRIC_SCRIPT = BASE.parent/'concurrency_detour_audit/implementer/metrics.py'


def measurement():
    spec = importlib.util.spec_from_file_location('audited_metric_sweep', METRIC_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.measure


def run(args):
    root = Path.cwd()
    code = snapshot(root)
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    original = load_instance(args.instance)
    data = original.model_dump(mode='json')
    if args.seed is not None:
        data['solver_config']['random_seed'] = args.seed
        data['seeds']['solver'] = args.seed
    if args.solver_seconds is not None:
        data['solver_config']['max_time_seconds'] = args.solver_seconds
    instance = Instance.model_validate(data)
    atomic_json(out/'instance.json', data)
    metadata = {
        'source_snapshot': code, 'profile': args.profile, 'original_instance_hash': original.content_hash(),
        'original_instance_sha256': sha256(args.instance.read_bytes()).hexdigest(),
        'instance_hash': instance.content_hash(), 'requested_wall_seconds': args.seconds,
        'requested_bound_cp_seconds': args.bound_seconds, 'iterations': args.iterations,
        'requested_exact_bound_cp_seconds': args.exact_bound_seconds,
        'solver_config': instance.solver_config.model_dump(),
        'metric_instrument_sha256': sha256(METRIC_SCRIPT.read_bytes()).hexdigest(),
    }
    atomic_json(out/'configuration.json', metadata)
    stages = {}
    case_started = time.perf_counter()

    def stage(name, task):
        start, cpu = time.perf_counter(), time.process_time()
        result = task()
        stages[name] = dict(wall_seconds=time.perf_counter()-start, cpu_seconds=time.process_time()-cpu,
                            peak_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return result

    progress = []
    def record(event):
        progress.append(event)
        atomic_json(out/'progress.json', progress)

    if args.profile in {'parallel','retiming'}:
        from fms.routing.parallel import solve
        plan = stage('plan', lambda: solve(instance, code_snapshot=code, root=root, max_seconds=args.seconds,
                     max_iterations=args.iterations, neighborhoods=args.profile=='parallel', progress=record))
    elif args.profile == 'serial':
        from fms.routing.decomposed import solve
        plan = stage('plan', lambda: solve(instance, code_snapshot=code, root=root, max_seconds=args.seconds,
                     max_iterations=args.iterations))
    else:
        from fms.routing.spacetime_model import solve
        graphs = stage('graph', lambda: json.loads(args.graphs.read_text()) if args.graphs else
                       {v.id:build_graph(instance,v) for v in instance.vehicles})
        atomic_json(out/'graphs.json', graphs)
        plan = stage('joint_plan_with_prebuilt_graphs', lambda: solve(
            instance, code_snapshot=code, root=root, max_build_seconds=args.seconds, graphs=graphs,
        ))
        if args.enumerate:
            from fms.validation.spacetime_enumeration import enumerate_joint
            oracle = stage('independent_finite_enumeration', lambda: enumerate_joint(
                instance, graphs, max_seconds=args.enumeration_seconds,
            ))
            atomic_json(out/'enumeration.json', oracle)
    atomic_json(out/'plan.json', plan.model_dump(mode='json'))
    executable = False
    measured = None
    full_replay_completed_at = None
    if plan.status in ('FEASIBLE','OPTIMAL'):
        bundle = stage('independent_bundle_replay', lambda: verify_bundle(instance, plan, code_snapshot=code))
        atomic_json(out/'bundle.json', dict(instance=data, **bundle))
        executable = bundle['report']['executable']
        if executable:
            full_replay_completed_at = time.perf_counter()-case_started
            metrics = stage('activity_measurement', lambda: measurement()(bundle['plan'],bundle['trace']))
            assert metrics['makespan']==plan.objective and metrics['computed_movement']==plan.movement_objective
            assert metrics['replay_action_identity']
            atomic_json(out/'concurrency.json', metrics)
            atomic_json(out/'metrics.json', bundle_metrics(bundle))
            measured = {c: {k:v[k] for k in ('max_count','duration_ge2','percent_ge2')}
                        for c,v in metrics['productive']['categories'].items()}
        if args.visuals:
            stage('visuals', lambda: export_spatial(instance,bundle['trajectories'],bundle['trace'],bundle['report'],out))
    from fms.routing.parallel_bounds import analytic_bound, gap_against_validated_makespan, relaxation_bound
    bound = stage('bound', lambda: relaxation_bound(instance, root=root, max_seconds=args.bound_seconds,
                  code_snapshot=code) if args.bound_seconds else analytic_bound(instance, code_snapshot=code))
    atomic_json(out/'lower_bound.json', bound)
    gap = gap_against_validated_makespan(instance, bound, plan.objective) if executable else None
    exact_gap = None
    if args.exact_bound_seconds is not None:
        from fms.routing.parallel_bounds import exact_kinematic_bound, gap_against_validated_exact_plan
        exact_bound = stage('exact_kinematic_bound', lambda: exact_kinematic_bound(
            instance, root=root, max_seconds=args.exact_bound_seconds, code_snapshot=code,
        ))
        exact_gap = gap_against_validated_exact_plan(instance, exact_bound, plan) if executable else None
        atomic_json(out/'exact_bound.json', {'bound':exact_bound, 'gap':exact_gap})
    first = plan.metadata.get('first_validated_seconds', full_replay_completed_at)
    result = {**metadata, 'status':plan.status, 'executable':executable,
              'objective':plan.objective, 'movement':plan.movement_objective, 'common_scope_gap':gap,
              'exact_scope_gap':exact_gap,
              'optimization_passes':[p.model_dump() for p in plan.optimization_passes],
              'first_validated_seconds':first, 'case_replay_completed_seconds':full_replay_completed_at,
              'activity':measured, 'stages':stages, 'plan_hash':digest(plan)}
    atomic_json(out/'result.json', result)
    print(json.dumps(result, indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--profile', choices=['serial','retiming','parallel','joint'], required=True)
    parser.add_argument('--seconds', type=float, required=True)
    parser.add_argument('--solver-seconds', type=float)
    parser.add_argument('--bound-seconds', type=float, default=0.0)
    parser.add_argument('--exact-bound-seconds', type=float)
    parser.add_argument('--iterations', type=int, default=4)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--graphs', type=Path)
    parser.add_argument('--enumerate', action='store_true')
    parser.add_argument('--enumeration-seconds', type=float, default=60.0)
    parser.add_argument('--visuals', action='store_true')
    run(parser.parse_args())


if __name__ == '__main__':
    main()
