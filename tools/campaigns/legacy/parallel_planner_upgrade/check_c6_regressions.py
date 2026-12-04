"""Exercise the archived C6 witnesses through the installed candidate."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.parallel import solve
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spatial import verify as verify_geometry
from fms.visualization.spatial import png_snapshot, pose_at


def read(path):
    return json.loads(path.read_text())


def invoke(case, command, out):
    arguments = [sys.executable, '-m', 'fms.cli', command,
                 '--instance', str(case/'instance.json'), '--plan', str(case/'plan.json')]
    if command == 'spatial-replay':
        arguments.extend(['--out', str(out/'cli')])
    result = subprocess.run(arguments, capture_output=True, text=True, check=False)
    atomic_json(out/f'{command}.json', dict(code=result.returncode,
                                            stdout=result.stdout, stderr=result.stderr))
    return result.returncode


def dock_controls(archive, target, code):
    rows = {}
    for name, valid in [('zero_dock_tolerance', False), ('sub_ulp_dock_tolerance', False),
                        ('within_dock', True), ('outside_dock', False)]:
        case, out = archive/name, target/name
        instance = Instance.model_validate(read(case/'instance.json'))
        plan = read(case/'plan.json')
        report = verify_bundle(instance, plan, code_snapshot=code)['report']
        atomic_json(out/'report.json',report)
        assert report['executable'] == valid
        if not valid:
            assert any(row['code']=='SERVICE_YAW' and row['resource_id']=='sink_dock'
                       for row in report['diagnostics'])
        cli = invoke(case, 'verify', out)
        assert cli == (0 if valid else 4)
        try:
            warm = solve(instance, code_snapshot=code, warm_start=plan, max_seconds=.001,
                         max_iterations=1, neighborhoods=False)
        except ValueError as exc:
            assert str(exc)=='warm start failed independent replay' and not valid
            warm_status = 'refused'
        else:
            assert valid and warm.metadata['incumbent_history'][0]['stage']=='explicit_warm_start'
            warm_status = 'accepted'
        rows[name] = dict(executable=valid, cli_exit=cli, warm=warm_status)
    return rows


def collision_controls(archive, target, code):
    rows = {}
    collision_time = read(archive/'summary.json')['interior_collision_tick']
    for name in ('idle_first','carrier_first'):
        raw = read(archive/f'{name}_bundle.json')
        instance = Instance.model_validate(raw['instance'])
        checks = dict(geometry=verify_geometry(instance, raw['trajectories']),
                      replay=verify_bundle(instance,raw['plan'],code_snapshot=code)['report'])
        atomic_json(target/f'{name}.json', checks)
        assert not checks['geometry']['valid'] and not checks['replay']['executable']
        for report in checks.values():
            assert any(row['code']=='VEHICLE_COLLISION'
                       and abs(row['timestamp']-collision_time)<1e-10
                       and row['separation']<1e-5 for row in report['diagnostics'])
        rows[name] = dict(geometry_rejected=True,replay_rejected=True,witness_tick=collision_time)
    return rows


def visual_control(case, target, code, tick, expected):
    instance = Instance.model_validate(read(case/'instance.json'))
    bundle = verify_bundle(instance, read(case/'plan.json'), code_snapshot=code)
    assert bundle['report']['executable']
    assert invoke(case,'spatial-replay',target)==0
    for name in ('animation.html','snapshot.png','gantt.svg'):
        assert (target/'cli'/name).stat().st_size>0
    output = pose_at(bundle['trajectories'], instance.vehicles[0], tick)
    error = abs(math.atan2(math.sin(output['yaw']-expected), math.cos(output['yaw']-expected)))
    assert math.isfinite(output['yaw']) and error<1e-12
    png = png_snapshot(instance,bundle['trajectories'],bundle['trace'],bundle['report'],timestamp=tick)
    assert png.startswith(b'\x89PNG')
    (target/'timed.png').write_bytes(png)
    return dict(executable=True,cli_exit=0,tick=tick,expected_yaw=expected,
                python_yaw=output['yaw'],error=error,png_sha256=sha256(png).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-a',type=Path,required=True)
    parser.add_argument('--source-b',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    code = snapshot(Path.cwd())
    visual = args.source_a/'visual_evidence'
    results = dict(snapshot=code,
                   docks=dock_controls(args.source_a/'angular_evidence',args.out/'docks',code),
                   collisions=collision_controls(args.source_b/'collision_order_v1',args.out/'collisions',code),
                   visuals={
                       'initial_turn':visual_control(visual/'turn_at_initial_time',args.out/'initial_turn',code,2,math.pi),
                       'mid_plan_turn':visual_control(visual/'opposite_finite_maxima',args.out/'mid_plan_turn',code,6,math.pi),
                       'bounded_cut':visual_control(visual/'bounded_cut_control',args.out/'bounded_cut',code,6,math.pi-.05),
                   })
    silent = read(args.source_b/'physics_v1/silent/bundle.json')
    case = args.out/'silent_input'
    for key in ('instance','plan'):
        atomic_json(case/f'{key}.json',silent[key])
    results['visuals']['silent']=visual_control(case,args.out/'silent',code,5.5,0.4999999999549034)
    atomic_json(args.out/'summary.json',results)
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    main()
