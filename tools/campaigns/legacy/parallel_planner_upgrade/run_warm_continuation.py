"""Check one bounded continuation from an explicitly validated original-demo plan."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import resource
import time

from fms.domain.schemas import load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.parallel import solve
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import bundle_metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', type=Path, required=True)
    parser.add_argument('--seed-plan', type=Path, required=True)
    parser.add_argument('--seconds', type=float, required=True)
    parser.add_argument('--iterations', type=int, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd()
    code = snapshot(root)
    instance = load_instance(args.instance)
    seed_bytes = args.seed_plan.read_bytes()
    seed = json.loads(seed_bytes)
    assert seed['code_snapshot']==code and seed['instance_hash']==instance.content_hash()
    start_replay = time.perf_counter()
    initial = verify_bundle(instance, seed, code_snapshot=code)
    assert initial['report']['executable']
    seed_replay_wall = time.perf_counter()-start_replay
    args.out.mkdir(parents=True, exist_ok=False)
    progress = []

    def checkpoint(event):
        progress.append(event)
        atomic_json(args.out/'progress.json',progress)

    wall_start, cpu_start = time.perf_counter(), time.process_time()
    plan = solve(instance, code_snapshot=code, root=root, warm_start=seed,
                 max_seconds=args.seconds, max_iterations=args.iterations, progress=checkpoint)
    wall, cpu = time.perf_counter()-wall_start, time.process_time()-cpu_start
    replay_start = time.perf_counter()
    bundle = verify_bundle(instance, plan, code_snapshot=code)
    replay_wall = time.perf_counter()-replay_start
    pair = plan.objective, plan.movement_objective
    seed_pair = seed['objective'], seed['movement_objective']
    assert bundle['report']['executable'] and pair<=seed_pair
    assert [(event['objective'],event['movement']) for event in progress][0]==seed_pair
    atomic_json(args.out/'plan.json',plan.model_dump(mode='json'))
    atomic_json(args.out/'bundle.json',dict(instance=instance.model_dump(mode='json'),**bundle))
    atomic_json(args.out/'metrics.json',bundle_metrics(bundle))
    result = dict(snapshot=code, experiment='bounded warm continuation', cold_cost_included=False,
                  instance_hash=instance.content_hash(), seed_plan_file_sha256=sha256(seed_bytes).hexdigest(),
                  seed_pair=seed_pair, pair=pair, improved=pair<seed_pair, stop_reason=plan.metadata['stop_reason'],
                  requested_wall_seconds=args.seconds, max_iterations=args.iterations,
                  planning_wall_seconds=wall, planning_cpu_seconds=cpu, seed_replay_wall_seconds=seed_replay_wall,
                  result_replay_wall_seconds=replay_wall, cp_seconds=plan.metadata['cp_seconds'],
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  executable=True, plan_hash=bundle['report']['plan_hash'])
    atomic_json(args.out/'result.json',result)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
