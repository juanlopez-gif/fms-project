"""P13-T07f2: PATH_BLOCKED trigger and geometric rule 3 of the S2 affected set (D-04, enmienda P13-T07f2)."""
import json
import math
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.simulation.repair import affected_set

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances/tiny/parallel_two_jobs_d05.json'

# AMR VA moves (0,0)->(4,0) in [2,6]; AMR VB moves (2,-2)->(2,2) in [8,12]: no conflict nominally, but VA's
# move shifted to [8,12] crosses VB's at (2,0) at tick 10. y:d (VB) starts at 14 where y:b ends; y:c is far.
SYN = dict(actions=[
    dict(id='y:p', type='PROCESS', job_id='JA', start=0, end=2, resources=[dict(kind='machine', id='MA')]),
    dict(id='y:a', type='MOVE', job_id='JA', start=2, end=6, resources=[dict(kind='vehicle', id='VA')]),
    dict(id='y:b', type='MOVE', job_id='JB', start=8, end=12, resources=[dict(kind='vehicle', id='VB')]),
    dict(id='y:c', type='MOVE', job_id='JC', start=20, end=24, resources=[dict(kind='vehicle', id='VB')]),
    dict(id='y:d', type='MOVE', job_id='JD', start=14, end=16, resources=[dict(kind='vehicle', id='VB')])],
    trajectories=[
    dict(action_id='y:a', vehicle_id='VA', type='MOVE', start=2, end=6, start_position=[0, 0], end_position=[4, 0]),
    dict(action_id='y:b', vehicle_id='VB', type='MOVE', start=8, end=12, start_position=[2, -2], end_position=[2, 2]),
    dict(action_id='y:c', vehicle_id='VB', type='MOVE', start=20, end=24, start_position=[9, 9], end_position=[9, 12]),
    dict(action_id='y:d', vehicle_id='VB', type='MOVE', start=14, end=16, start_position=[2, 2], end_position=[2, 5]),
    dict(action_id=None, vehicle_id='VB', type='WAIT', start=0, end=8, start_position=[2, -2],
         end_position=[2, -2])])
SYN_INST = NS(vehicles=[NS(id='VA', profile=NS(radius=0.1, margin=0.02)),
                        NS(id='VB', profile=NS(radius=0.1, margin=0.02))], spatial_config=NS(tolerance=1e-8))


def _syn():
    return deepcopy(SYN)


def _pb(center, radius, start, end):
    return dict(kind='PATH_BLOCKED', index=0, center=center, radius=radius, start=start, end=end)


def test_path_blocked_seeds_by_radius_and_strict_end():
    # (1, 0.3) is 0.3 away from y:a's line (0,0)->(4,0).
    assert affected_set(_syn(), _pb([1, 0.3], 0.1, 0, 5))['affected'] == []
    got = affected_set(_syn(), _pb([1, 0.3], 0.3, 0, 5))
    assert got == {'seeds': ['y:a'], 'affected': ['y:a'], 'estimated_start': {'y:a': 5}}
    # A block ending exactly at the planned start (2) does not seed it; one tick later it does.
    assert affected_set(_syn(), _pb([1, 0], 0.2, 0, 2))['seeds'] == []
    assert affected_set(_syn(), _pb([1, 0], 0.2, 0, 3))['seeds'] == ['y:a']
    # Far block: nothing affected, with or without instance.
    assert affected_set(_syn(), _pb([1e6, 1e6], 0.5, 0, 100), instance=SYN_INST)['affected'] == []


def test_path_blocked_only_moves_are_seeds():
    plan = _syn()
    plan['actions'].append(dict(id='y:s', type='SERVICE', job_id='JS', start=1, end=3,
                                resources=[dict(kind='vehicle', id='VS')]))
    plan['trajectories'].append(dict(action_id='y:s', vehicle_id='VS', type='SERVICE', start=1, end=3,
                                     start_position=[1, 0], end_position=[1, 0]))
    assert affected_set(plan, _pb([1, 0], 0.2, 0, 3))['seeds'] == ['y:a']


def test_path_blocked_propagates_by_rule_2():
    # y:b blocked until 13 (centre 1.5 away from y:a's line): y:d follows it on VB (13+4 > 14), rule 2.
    got = affected_set(_syn(), _pb([2, 1.5], 0.1, 0, 13))
    assert got == {'seeds': ['y:b'], 'affected': ['y:b', 'y:d'], 'estimated_start': {'y:b': 13, 'y:d': 17}}


def test_rule3_adds_crossing_move_only_with_instance():
    window = dict(kind='MACHINE_UNAVAILABLE', resource_id='MA', start=0, end=6)
    assert affected_set(_syn(), window, instance=SYN_INST) == {
        'seeds': ['y:p'], 'affected': ['y:a', 'y:b', 'y:p'], 'estimated_start': {'y:a': 8, 'y:b': 8, 'y:p': 6}}
    assert affected_set(_syn(), window) == {
        'seeds': ['y:p'], 'affected': ['y:a', 'y:p'], 'estimated_start': {'y:a': 8, 'y:p': 6}}
    # A longer window shifts y:a to [10,14]: VB is at (2,2) from 12 on, far from VA's path.
    longer = dict(window, end=8)
    assert affected_set(_syn(), longer, instance=SYN_INST)['affected'] == ['y:a', 'y:p']


def test_rule3_touch_in_a_single_instant_is_a_conflict():
    # y:a shifted to [12,16] meets y:b only at tick 12; place y:b's end on y:a's start point.
    plan = _syn()
    plan['trajectories'][1].update(start_position=[0, -2], end_position=[0, 0])
    got = affected_set(plan, dict(kind='MACHINE_UNAVAILABLE', resource_id='MA', start=0, end=10), instance=SYN_INST)
    assert got['estimated_start']['y:a'] == 12 and 'y:b' in got['affected']
    assert got['estimated_start']['y:b'] == 8


def test_rule3_same_vehicle_is_never_added():
    got = affected_set(_syn(), dict(kind='AMR_UNAVAILABLE', resource_id='VB', start=0, end=10), instance=SYN_INST)
    assert got == {'seeds': ['y:b'], 'affected': ['y:b'], 'estimated_start': {'y:b': 10}}


def test_rule3_skips_started_actions_and_does_not_propagate():
    window = dict(kind='MACHINE_UNAVAILABLE', resource_id='MA', start=0, end=6)
    assert affected_set(_syn(), window, started=['y:b'], instance=SYN_INST)['affected'] == ['y:a', 'y:p']
    # y:b added by rule 3 is not shifted: y:d (same AMR, after it) is not affected.
    assert 'y:d' not in affected_set(_syn(), window, instance=SYN_INST)['affected']


def test_pure_deterministic_and_compatible():
    plan, inst = _syn(), deepcopy(SYN_INST)
    frozen_plan, frozen_inst = deepcopy(plan), deepcopy(inst)
    trigger = dict(kind='AMR_UNAVAILABLE', resource_id='VA', start=0, end=8)
    first = affected_set(plan, trigger, started=['y:p', 'y:c'], instance=inst)
    assert affected_set(plan, trigger, started=('y:c', 'y:p'), instance=inst) == first
    assert plan == frozen_plan and inst == frozen_inst
    assert first['affected'] == ['y:a', 'y:b']
    # Without geometric conflicts, instance changes nothing.
    job = dict(kind='JOB_CANCELLED', job_id='JC')
    assert affected_set(plan, job, instance=inst) == affected_set(plan, job)
    with pytest.raises(ValueError):
        affected_set(plan, dict(kind='BOGUS'), instance=inst)


def _segments(plan, aid):
    return [s for s in plan['trajectories'] if s.get('action_id') == aid]


def _sampled_conflict(s, u, threshold, steps=400):
    """Independent check: sampled separation on the closed common interval."""
    lo, hi = max(s['start'], u['start']), min(s['end'], u['end'])
    if lo > hi:
        return False

    def at(seg, t):
        if seg['end'] == seg['start']:
            return seg['start_position']
        f = (t - seg['start']) / (seg['end'] - seg['start'])
        return [(1 - f) * a + f * b for a, b in zip(seg['start_position'], seg['end_position'])]
    return any(math.dist(at(s, t), at(u, t)) <= threshold + 1e-6
               for t in (lo + k * (hi - lo) / steps for k in range(steps + 1)))


@pytest.fixture(scope='module')
def real(tmp_path_factory):
    out = tmp_path_factory.mktemp('geometric') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(INSTANCE), '--out', str(out)]) == 0
    return json.loads((out / 'plan.json').read_text()), load_instance(INSTANCE)


def test_real_plan_rule3_and_path_blocked(real):
    plan, inst = real
    frozen = deepcopy(plan)
    reach = {v.id: v.profile.radius + v.profile.margin for v in inst.vehicles}
    by_id = {a['id']: a for a in plan['actions']}
    moves = sorted((a for a in plan['actions'] if a['type'] in ('MOVE', 'EMPTY_MOVE')),
                   key=lambda a: (a['start'], a['id']))
    fired = 0
    for move in moves:
        for seg in _segments(plan, move['id']):
            center = [(p + q) / 2 for p, q in zip(seg['start_position'], seg['end_position'])]
            for start, duration in ((t, d) for t in sorted({0, max(0, move['start'] - 1), move['start']})
                                    for d in (1, 4, 30)):
                started = sorted(a['id'] for a in plan['actions'] if a['start'] < start)
                trigger = _pb(center, 0.6, start, start + duration)
                if move['id'] in started or move['start'] >= start + duration:
                    continue
                plain = affected_set(plan, trigger, started=started)
                got = affected_set(plan, trigger, started=started, instance=inst)
                assert move['id'] in got['seeds'] and got['seeds'] == plain['seeds']
                assert all(by_id[s]['type'] in ('MOVE', 'EMPTY_MOVE') for s in got['seeds'])
                assert set(plain['affected']) <= set(got['affected'])
                assert {k: got['estimated_start'][k] for k in plain['affected']} == plain['estimated_start']
                shifted = [dict(s, start=s['start'] + d, end=s['end'] + d) for y in plain['affected']
                           for d in [plain['estimated_start'][y] - by_id[y]['start']] if d > 0
                           for s in _segments(plan, y)]
                for x in set(got['affected']) - set(plain['affected']):
                    fired += 1
                    assert by_id[x]['type'] in ('MOVE', 'EMPTY_MOVE')
                    assert got['estimated_start'][x] == by_id[x]['start'] and x not in got['seeds']
                    assert any(s['vehicle_id'] != u['vehicle_id'] and _sampled_conflict(
                        s, u, reach[s['vehicle_id']] + reach[u['vehicle_id']]) for s in shifted for u in
                        _segments(plan, x))
    assert fired > 0
    assert plan == frozen
    # A block after the whole plan affects nothing.
    last = max(a['end'] for a in plan['actions'])
    assert affected_set(plan, _pb(plan['trajectories'][0]['start_position'], 0.5, last, last + 5),
                        started=[a['id'] for a in plan['actions']], instance=inst)['affected'] == []
