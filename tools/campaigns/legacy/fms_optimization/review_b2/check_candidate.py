"""Exercise the frozen candidate with independent continuous and CLI controls."""
from collections import Counter, defaultdict
import copy
from fractions import Fraction as F
from hashlib import sha256
import json
from math import atan2, cos, dist, sin
from pathlib import Path
import re
import subprocess
import sys

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.snapshot import snapshot
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spatial import verify as geometry_verify
from fms.visualization.spatial import export_spatial

OUT = Path(__file__).resolve().parent
PHASE = OUT.parent
TREE = PHASE/'final_candidate'
SOURCE = PHASE/'evidence/public_final_v1/public_final_v1_cell_cold_0_portfolio'
ARCHIVE = PHASE/'animation_worktree/artifacts/optimization_animation/port-v1/fixtures'
SNAPSHOT = '90136edd76fc44a016c427e79cc49f081e0a3de02c51da5b2479be3d0d9f9e22'


def read(path):
    return json.loads(path.read_text())


def save(path, payload):
    path.write_text(json.dumps(payload, indent=2) + '\n')


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def segment(vehicle, kind, start, end, p, q, yaw=0, action=None):
    return dict(vehicle_id=vehicle, type=kind, start=start, end=end, start_position=p,
                end_position=q, start_yaw=yaw, end_yaw=yaw, loaded=False, action_id=action, job_id=None)


def dot(x, y):
    return sum(a*b for a, b in zip(x, y))


def vector(segment, column):
    return tuple(F(str(value)) for value in segment[column])


def closest(left, right):
    """Exact minimum squared separation using relative velocity in tick units."""
    begin = max(F(str(left['start'])), F(str(right['start'])))
    end = min(F(str(left['end'])), F(str(right['end'])))
    if begin > end:
        return None
    starts = []
    velocities = []
    for row in (left, right):
        t0, t1 = F(str(row['start'])), F(str(row['end']))
        p, q = vector(row, 'start_position'), vector(row, 'end_position')
        v = tuple((y-x)/(t1-t0) for x, y in zip(p, q))
        starts.append(tuple(x+rate*(begin-t0) for x, rate in zip(p, v)))
        velocities.append(v)
    origin = tuple(a-b for a, b in zip(*starts))
    relative_velocity = tuple(a-b for a, b in zip(*velocities))
    square_rate = dot(relative_velocity, relative_velocity)
    delay = min(end-begin, max(0, -dot(origin, relative_velocity)/square_rate)) if square_rate else 0
    relative_position = tuple(x+v*delay for x, v in zip(origin, relative_velocity))
    return dot(relative_position, relative_position), begin+delay


def geometry_cases():
    raw = read(PHASE/'controls/prepared_v2/static_blocker.json')
    raw['vehicles'][0].update(initial_position=[2.0, 0.7], initial_location_ref=None, terminal_parking_id='park0')
    raw['parking_slots'][0].update(position=[2.0, 0.7], yaw=0.0, yaw_tolerance=0.02)
    # The schema requires an explicit reference when an initial pose is at parking.
    raw['vehicles'][0]['initial_location_ref'] = {'kind': 'parking', 'id': 'park0'}
    a = [segment('AMR0', 'EMPTY_MOVE', 0, 1, [2., .7], [3., .7], action='to'),
         segment('AMR0', 'EMPTY_MOVE', 1, 2, [3., .7], [2., .7], action='back'),
         segment('AMR0', 'WAIT', 2, 3, [2., .7], [2., .7])]

    def run(name, lower_path, upper_path, *, expected, terminal=True):
        fixture = copy.deepcopy(raw)
        fixture['vehicles'][1].update(initial_position=upper_path[0]['start_position'], initial_location_ref=None)
        instance = Instance.model_validate(fixture)
        payload = dict(horizon=3, instance_hash=instance.content_hash(),
                       code_snapshot=SNAPSHOT, segments=[*upper_path, *lower_path])
        result = geometry_verify(instance, payload, check_terminal=terminal)
        witnesses = [metric for left in lower_path for right in upper_path if (metric := closest(left, right)) is not None]
        minimum, timestamp = min(witnesses)
        diagnosed = Counter(row['code'] for row in result['diagnostics'])
        assert set(diagnosed) == expected, (name, result)
        assert result['valid'] == (not expected)
        if 'VEHICLE_COLLISION' in expected:
            collision_times = {F(str(row['timestamp'])) for row in result['diagnostics']}
            assert timestamp in collision_times, (name, timestamp, collision_times)
        return dict(name=name, valid=result['valid'], codes=diagnosed, exact_minimum_squared=str(minimum),
                    exact_minimum_time=str(timestamp), diagnostics=result['diagnostics'])

    def waiting(y):
        return [segment('blocker', 'WAIT', 0, 1, [3., y], [3., y]),
                segment('blocker', 'WAIT', 1, 3, [3., y], [3., y])]

    crossing = [segment('blocker', 'EMPTY_MOVE', 0, 1, [3., .7], [2., .7], action='cross'),
                segment('blocker', 'EMPTY_MOVE', 1, 2, [2., .7], [3., .7], action='return'),
                segment('blocker', 'WAIT', 2, 3, [3., .7], [3., .7])]
    continuity = copy.deepcopy(a)
    continuity[1]['start_yaw'] = continuity[1]['end_yaw'] = 0.07
    continuity[2]['start_yaw'] = continuity[2]['end_yaw'] = 0.07
    early_stop = [a[0], segment('AMR0', 'WAIT', 1, 3, [3., .7], [3., .7])]
    gap = copy.deepcopy(a)
    gap[-1]['start'] = 2.00002
    return [run('closed_safe_clearance', a, waiting(.94001), expected=set()),
            run('closed_exact_tangency_at_shared_boundary', a, waiting(.94), expected={'VEHICLE_COLLISION'}),
            run('collision_between_integer_ticks', a, crossing, expected={'VEHICLE_COLLISION'}),
            run('yaw_boundary_teleport_and_terminal_yaw', continuity, waiting(.94001), expected={'CONTINUITY', 'TERMINAL_YAW'}),
            run('fractional_gap_at_boundary', gap, waiting(.94001), expected={'CONTINUITY'}),
            run('early_stop_outside_terminal_parking', early_stop, waiting(.94001), expected={'TERMINAL_PARKING'}),
            run('same_prefix_with_explicit_terminal_deferral', early_stop, waiting(.94001), expected=set(), terminal=False)]


def independent_path(instance, plan):
    vehicles = {v.id:v for v in instance.vehicles}
    parks = {p.id:p for p in instance.parking_slots}
    grouped = defaultdict(list)
    for movement in plan['trajectories']:
        grouped[movement['vehicle_id']].append(movement)
    clearance = []
    for ident, rows in grouped.items():
        rows.sort(key=lambda row: row['start'])
        vehicle = vehicles[ident]
        assert rows[0]['start'] == 0 and rows[-1]['end'] == instance.horizon
        assert tuple(rows[0]['start_position']) == tuple(vehicle.initial_position)
        for left, right in zip(rows, rows[1:]):
            assert left['end'] == right['start'] and left['end_position'] == right['start_position']
            dif = left['end_yaw']-right['start_yaw']
            assert abs(atan2(sin(dif), cos(dif))) < 1e-9
        if vehicle.terminal_parking_id and any(row['action_id'] for row in rows):
            park = parks[vehicle.terminal_parking_id]
            assert tuple(rows[-1]['end_position']) == tuple(park.position) and rows[-1]['type']=='WAIT'
    for index, va in enumerate(sorted(grouped)):
        for vb in sorted(grouped)[index+1:]:
            pair = [result for left in grouped[va] for right in grouped[vb] if (result:=closest(left,right)) is not None]
            smallest, t = min(pair)
            required = sum(F(str(value)) for ident in (va, vb) for value in
                           (vehicles[ident].profile.radius, vehicles[ident].profile.margin)) + F('0.00000001')
            assert smallest > required**2, (va, vb, smallest, t)
            clearance.append(dict(pair=[va, vb], minimum_squared=str(smallest), tick=str(t), threshold=str(required)))
    assert plan['objective'] == max(row['end'] for row in plan['actions'] if row['type']=='D_sink')
    movement = Counter()
    for row in plan['trajectories']:
        if row['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'}:
            movement['loaded' if row['loaded'] else 'empty'] += row['end'] - row['start']
    assert plan['movement_objective'] == sum(movement.values())
    return dict(objective=plan['objective'], movement=dict(movement), clearances=clearance,
                parking={row['vehicle_id']: [row['location']['id'], row['start']] for row in plan['vehicle_terminal_states']})


def cli(*argv, status=0):
    command = [sys.executable, '-m', 'fms.cli', '--root', str(TREE), *map(str, argv)]
    result = subprocess.run(command, cwd=TREE, capture_output=True, text=True, check=False)
    if result.returncode != status:
        raise AssertionError((command, status, result.returncode, result.stderr, result.stdout[:1000]))
    return json.loads(result.stdout if status == 0 else result.stderr)


def run_resume():
    instance = load_instance(SOURCE/'instance.json')
    incumbent = read(SOURCE/'incumbent.json')
    assert instance.solver_config.workers == 1
    assert incumbent['code_snapshot'] == SNAPSHOT
    original = independent_path(instance, incumbent)
    out = OUT/'resumed_cell'
    cli('solve', '--profile', 'spatial-portfolio', '--instance', SOURCE/'instance.json',
        '--routing-seconds', 0, '--warm-start', SOURCE/'incumbent.json', '--out', out)
    resumed = read(out/'plan.json')
    continued = independent_path(instance, resumed)
    assert continued == original
    for key in ('actions', 'trajectories', 'vehicle_terminal_states', 'objective', 'movement_objective'):
        assert incumbent[key] == resumed[key], key
    assert resumed['metadata']['stop_reason'] == 'BUDGET_EXHAUSTED'
    assert [event['stage'] for event in resumed['metadata']['incumbent_history']] == ['explicit_warm_start']
    assert read(out/'incumbent.json') == incumbent
    assert cli('verify', '--instance', SOURCE/'instance.json', '--plan', out/'plan.json')['valid']
    wrong = read(SOURCE/'instance.json')
    wrong['instance_id'] += '-same-physical-data-different-id'
    save(OUT/'other_instance.json', wrong)
    wrong_id = cli('solve','--profile','spatial-portfolio','--instance',OUT/'other_instance.json',
                   '--routing-seconds',0,'--warm-start',SOURCE/'incumbent.json','--out',OUT/'wrong_id',status=2)
    assert 'exact instance' in wrong_id['detail']
    forged = copy.deepcopy(incumbent)
    target = next(row for row in forged['trajectories'] if row['vehicle_id']=='AMR0' and row['type']=='WAIT'
                  and row['end']==instance.horizon)
    target['start_yaw'] = target['end_yaw'] = 0.1
    save(OUT/'forged_incumbent.json', forged)
    invalid = verify_bundle(instance, forged, code_snapshot=SNAPSHOT)['report']
    assert {'CONTINUITY'} <= {item['code'] for item in invalid['diagnostics']}
    rejected = cli('solve','--profile','spatial-portfolio','--instance',SOURCE/'instance.json',
                   '--routing-seconds',0,'--warm-start',OUT/'forged_incumbent.json','--out',OUT/'wrong_geometry',status=2)
    assert 'independent replay' in rejected['detail']
    edited_parking = copy.deepcopy(incumbent)
    item = next(row for row in edited_parking['vehicle_terminal_states'] if row['vehicle_id']=='AMR0')
    item['location']['id'] = 'park1'
    park_attack = verify_bundle(instance, edited_parking, code_snapshot=SNAPSHOT)['report']
    assert 'TERMINAL_STATE' in {item['code'] for item in park_attack['diagnostics']}
    return dict(original=original, continuation=continued, wrong_instance=wrong_id, forged_geometry=rejected,
                forged_parking_diagnostics=park_attack['diagnostics'], source_incumbent_sha256=sha(SOURCE/'incumbent.json'),
                resumed_plan_sha256=sha(out/'plan.json'))


def archive_data(name):
    html = (ARCHIVE/name/'animation.html').read_text()
    data = json.loads(re.search('<script id="fms-data" type="application/json">(.*?)</script>', html, re.S)[1])
    assert data['trace'] == read(ARCHIVE/name/'actual_trace.json')
    return data


def browser_inputs():
    base = OUT/'views'
    data_source = read(OUT/'resumed_cell/spatial_bundle.json')
    data = {key:data_source[key] for key in ('instance','trace','trajectories','report')}
    trial = base/'cell'
    export_spatial(data['instance'], data['trajectories'], data['trace'], data['report'], trial)
    save(trial/'expected.json', dict(data, observed_intervals=[], terminal_poses={}))
    quarter_path = ARCHIVE/'quarter_tick/perturbation_bundle.json'
    cli('visualize', '--trace', quarter_path, '--out', base/'quarter_tick')
    from fms.validation.perturbations import verify_execution
    quarter = read(quarter_path)
    quarter['report'] = verify_execution(Instance.model_validate(quarter['instance']), quarter)
    assert quarter['report']['executable'] and quarter['trace'] == read(ARCHIVE/'quarter_tick/actual_trace.json')
    save(base/'quarter_tick/expected.json', {key:quarter[key] for key in ('instance','trace','trajectories','report')}
         | dict(observed_intervals=[], terminal_poses={}))
    for name in ('failure', 'no_activity'):
        data = archive_data(name)
        assert data['trace']['status'] != 'COMPLETED' and not data['report']['executable']
        observed = data['render'].get('observed_intervals', [])
        poses = data['render'].get('terminal_poses', {})
        arcs = data['render'].get('recorded_turn_arcs', {})
        export_spatial(data['instance'], data['trajectories'], data['trace'], data['report'], base/name,
                       terminal_poses=poses, observed_intervals=observed,
                       recorded_turn_arcs={int(k):v for k,v in arcs.items()})
        save(base/name/'expected.json', {key:data[key] for key in ('instance','trace','trajectories','report')}
             | dict(observed_intervals=observed, terminal_poses=poses))


def main():
    assert snapshot(TREE) == SNAPSHOT
    geometry = geometry_cases()
    save(OUT/'geometry.json', geometry)
    print('continuous geometric checks:', len(geometry), flush=True)
    continuation = run_resume()
    save(OUT/'resume.json', continuation)
    print('resumed score:', continuation['original']['objective'], continuation['original']['movement'], flush=True)
    browser_inputs()
    print('four browser fixtures exported by frozen candidate', flush=True)


if __name__ == '__main__':
    main()
