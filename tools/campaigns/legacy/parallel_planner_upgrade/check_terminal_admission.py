"""Exercise replay, warm admission and a coherently sealed stale certificate."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from fms.domain.schemas import Instance
from fms.layout import cache
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.parallel import solve
from fms.simulation.spacetime_replay import reproduce_executable_bundle, verify_bundle
from fms.validation.spacetime import digest
from fms.visualization.metrics import bundle_metrics


def read(path):
    return json.loads(path.read_text())


def reseal(bundle, code):
    """Build linked, well-shaped current-snapshot bytes from an invalid policy trace."""
    new = deepcopy(bundle)
    new['plan']['code_snapshot'] = code
    plan_hash = digest(new['plan'])
    for field in ('trace','trajectories','report'):
        new[field].update(code_snapshot=code, plan_hash=plan_hash)
    trace_hash = digest(new['trace'])
    for field in ('trajectories','report'):
        new[field]['trace_hash'] = trace_hash
    return new


def cached_rejection(instance, bundle, code, out):
    sealed = reseal(bundle, code)
    key = cache.digest(dict(character='terminal-policy-test', plan=sealed['plan']))
    folder = out/'evidence'/key
    evidence = {}
    for name, value in [('plan',sealed['plan']),('bundle',sealed),('metrics',bundle_metrics(sealed))]:
        path = folder/(name+'.json')
        atomic_json(path, value)
        evidence[name] = dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())
    cache.save(out,key,dict(bundle=sealed,receipt=dict(evidence=evidence)))
    with patch.object(cache,'reproduce_executable_bundle', wraps=reproduce_executable_bundle) as attempted:
        hit = cache.load(out,key,instance,code,expected_method=sealed['plan']['method'])
    assert hit is None and attempted.call_count==1
    return dict(key=key, current_snapshot=code, replay_attempts=attempted.call_count, refused=True)


def verify_cli(root, instance, plan, out):
    atomic_json(out/'instance.json',instance.model_dump(mode='json'))
    atomic_json(out/'plan.json',plan)
    result = subprocess.run([sys.executable,'-m','fms.cli','--root',str(root),'verify',
                             '--instance',str(out/'instance.json'),'--plan',str(out/'plan.json')],
                            capture_output=True,text=True,check=False)
    report = json.loads(result.stdout)
    atomic_json(out/'report.json',report)
    assert result.returncode==4 and not report['valid']
    return dict(exit_code=result.returncode, diagnostics=report['diagnostics'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    root = Path.cwd()
    code = snapshot(root)
    args.out.mkdir(parents=True,exist_ok=False)
    entries = [
        ('used_no_parking','terminal_policy_probe/altered_no_parking_bundle.json',False),
        ('idle_one_way','idle_policy_probe/relocated.json',False),
        ('idle_round_trip','idle_policy_probe/returned_to_initial.json',False),
        ('stationary_used','terminal_policy_probe/original_bundle.json',True),
        ('configured_parking','terminal_policy_probe/configured_parking_control_bundle.json',True),
        ('stationary_idle','idle_policy_probe/original.json',True),
    ]
    findings = {}
    for name,relative,expected in entries:
        source = args.archive/relative
        raw = read(source)
        instance = Instance.model_validate(raw['instance'])
        plan = raw['plan']
        folder = args.out/name
        assert raw['report']['executable'], 'the archive must retain the original C4 positive'
        bundle = verify_bundle(instance, plan, code_snapshot=code)
        report = bundle['report']
        atomic_json(folder/'report.json',report)
        assert report['executable'] is expected, (name, report['diagnostics'])
        data = dict(input_sha256=sha256(source.read_bytes()).hexdigest(), import_valid=expected,
                    diagnostics=report['diagnostics'])
        if not expected:
            data['cli'] = verify_cli(root, instance, plan, folder/'cli')
            data['cache'] = cached_rejection(instance, raw, code, folder/'cache')
        if expected:
            warm = solve(instance,code_snapshot=code,root=root,warm_start=plan,
                         neighborhoods=False,max_seconds=3,max_iterations=1)
            resumed = verify_bundle(instance,warm,code_snapshot=code)
            assert resumed['report']['executable']
            assert (warm.objective,warm.movement_objective)<=(plan['objective'],plan['movement_objective'])
            data['warm_valid'] = True
        else:
            try:
                solve(instance,code_snapshot=code,root=root,warm_start=plan,
                      neighborhoods=False,max_seconds=3,max_iterations=1)
            except ValueError as exc:
                assert 'warm start failed independent replay' in str(exc)
                data['warm_valid'] = False
            else:
                raise AssertionError(f'Invalid inherited warm plan escaped: {name}')
        findings[name] = data
    summary = dict(snapshot=code,entries=findings)
    atomic_json(args.out/'summary.json',summary)
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
