"""P13-T07f1: affected set of S2 (D-04 §S2 rules 1-2, enmienda P13-T07f1)."""
import json
from copy import deepcopy
from pathlib import Path

import pytest

from fms.cli import main
from fms.simulation.repair import affected_set

ROOT = Path(__file__).resolve().parents[2]

# Synthetic plan: s:a and s:b belong to the same piece without a common resource (only the piece chain
# links them); s:c follows s:b on VS and starts exactly when s:b ends.
SYNTH = dict(actions=[
    dict(id='s:a', type='PROCESS', job_id='JS', start=0, end=2, resources=[dict(kind='machine', id='MS')]),
    dict(id='s:b', type='MOVE', job_id='JS', start=2, end=4, resources=[dict(kind='vehicle', id='VS')]),
    dict(id='s:c', type='MOVE', job_id='JT', start=4, end=6, resources=[dict(kind='vehicle', id='VS')])])


def _synth():
    return deepcopy(SYNTH)


def test_machine_window_closes_over_piece_chain_and_resource():
    got = affected_set(_synth(), dict(kind='MACHINE_UNAVAILABLE', resource_id='MS', start=0, end=5))
    assert got == {'seeds': ['s:a'], 'affected': ['s:a', 's:b', 's:c'],
                   'estimated_start': {'s:a': 5, 's:b': 7, 's:c': 9}}


def test_job_cancelled_strict_inequality():
    got = affected_set(_synth(), dict(kind='JOB_CANCELLED', job_id='JS'))
    # s:c starts at 4 == est_end(s:b): 4 < 4 is false, so it is not affected.
    assert got == {'seeds': ['s:a', 's:b'], 'affected': ['s:a', 's:b'],
                   'estimated_start': {'s:a': 0, 's:b': 2}}


def test_amr_window_and_window_not_reaching_the_action():
    got = affected_set(_synth(), dict(kind='AMR_UNAVAILABLE', resource_id='VS', start=0, end=3))
    assert got['seeds'] == ['s:b'] and got['affected'] == ['s:b', 's:c']
    assert got['estimated_start'] == {'s:b': 3, 's:c': 5}
    # A window ending exactly at the planned start of s:a does not seed it (strict).
    plan = _synth()
    plan['actions'][0].update(start=5, end=7)
    assert affected_set(plan, dict(kind='MACHINE_UNAVAILABLE', resource_id='MS', start=0, end=5))['affected'] == []


def test_several_affected_predecessors_take_the_maximum():
    plan = dict(actions=[
        dict(id='p1', job_id='J1', start=0, end=2, resources=[dict(kind='machine', id='M1')]),
        dict(id='p2', job_id='J2', start=0, end=3, resources=[dict(kind='vehicle', id='V1')]),
        dict(id='y', job_id='J1', start=3, end=4, resources=[dict(kind='vehicle', id='V1')])])
    got = affected_set(plan, dict(kind='JOB_CANCELLED', job_id='J2'))
    assert got['affected'] == ['p2'] and got['estimated_start'] == {'p2': 0}
    got = affected_set(plan, dict(kind='MACHINE_UNAVAILABLE', resource_id='M1', start=0, end=10))
    assert got['affected'] == ['p1', 'y'] and got['estimated_start'] == {'p1': 10, 'y': 12}
    got = affected_set(plan, dict(kind='AMR_UNAVAILABLE', resource_id='V1', start=0, end=6))
    # y is a seed (bound 6) and follows p2 (est_end 9) on V1: estimated start = max(6, 9).
    assert got['seeds'] == ['p2', 'y'] and got['estimated_start'] == {'p2': 6, 'y': 9}


def test_started_actions_never_seed_affect_or_propagate():
    got = affected_set(_synth(), dict(kind='MACHINE_UNAVAILABLE', resource_id='MS', start=0, end=5), started=['s:a'])
    assert got == {'seeds': [], 'affected': [], 'estimated_start': {}}
    got = affected_set(_synth(), dict(kind='JOB_CANCELLED', job_id='JS'), started=['s:a', 's:b'])
    assert got['affected'] == []


def test_deviation_and_new_job():
    got = affected_set(_synth(), dict(kind='DEVIATION', action_id='s:b', estimated_end=6), started=['s:a', 's:b'])
    assert got == {'seeds': ['s:c'], 'affected': ['s:c'], 'estimated_start': {'s:c': 6}}
    on_time = affected_set(_synth(), dict(kind='DEVIATION', action_id='s:b', estimated_end=4), started=['s:a', 's:b'])
    assert on_time['affected'] == []
    assert affected_set(_synth(), dict(kind='NEW_JOB', job_id='JX'))['affected'] == []


@pytest.mark.parametrize('trigger,started,exc', [
    (dict(kind='DEVIATION', action_id='nope', estimated_end=5), [], ValueError),
    (dict(kind='DEVIATION', action_id='s:a', estimated_end=5), [], ValueError),
    (dict(kind='BOGUS'), [], ValueError),
])
def test_errors(trigger, started, exc):
    with pytest.raises(exc):
        affected_set(_synth(), trigger, started=started)


def test_path_blocked_is_computed():
    # P13-T07f2: PATH_BLOCKED no longer raises; the synthetic plan has no trajectories, so nothing is seeded.
    got = affected_set(_synth(), dict(kind='PATH_BLOCKED', center=[0, 0], radius=1.0, start=0, end=5))
    assert got == {'seeds': [], 'affected': [], 'estimated_start': {}}


def test_pure_and_independent_of_started_order():
    plan, trigger = _synth(), dict(kind='DEVIATION', action_id='s:a', estimated_end=9)
    frozen_plan, frozen_trigger = deepcopy(plan), deepcopy(trigger)
    first = affected_set(plan, trigger, started=['s:a', 's:b'])
    assert affected_set(plan, trigger, started=('s:b', 's:a')) == first
    assert plan == frozen_plan and trigger == frozen_trigger


@pytest.fixture(scope='module')
def portfolio_plan(tmp_path_factory):
    out = tmp_path_factory.mktemp('repair') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / 'instances/tiny/parallel_two_jobs_d05.json'), '--out', str(out)]) == 0
    return json.loads((out / 'plan.json').read_text())


def _uses(action, kind, rid):
    return any(r['kind'] == kind and r['id'] == rid for r in action['resources'])


def test_machine_window_on_real_plan(portfolio_plan):
    plan = portfolio_plan
    frozen = deepcopy(plan)
    process = min((a for a in plan['actions'] if a['type'] == 'PROCESS'), key=lambda a: (a['start'], a['id']))
    machine = next(r['id'] for r in process['resources'] if r['kind'] == 'machine')
    end = process['start'] + 3
    got = affected_set(plan, dict(kind='MACHINE_UNAVAILABLE', resource_id=machine, start=0, end=end))
    by_id = {a['id']: a for a in plan['actions']}
    assert got['seeds'] == sorted(a['id'] for a in plan['actions'] if _uses(a, 'machine', machine) and a['start'] < end)
    assert process['id'] in got['seeds'] and set(got['seeds']) <= set(got['affected'])
    assert all(got['estimated_start'][s] >= end for s in got['seeds'])
    assert all(got['estimated_start'][i] >= by_id[i]['start'] for i in got['affected'])
    # The delay propagates along the piece: every later action of that job is affected.
    later = [a['id'] for a in plan['actions'] if a['job_id'] == process['job_id'] and a['start'] >= process['start']]
    assert set(later) <= set(got['affected'])
    assert plan == frozen
    # Window after the whole plan: nothing affected.
    last = max(a['end'] for a in plan['actions'])
    assert affected_set(plan, dict(kind='MACHINE_UNAVAILABLE', resource_id=machine, start=last, end=last + 5),
                        started=[a['id'] for a in plan['actions']])['affected'] == []


def test_deviation_on_real_plan(portfolio_plan):
    plan = portfolio_plan
    process = min((a for a in plan['actions'] if a['type'] == 'PROCESS'), key=lambda a: (a['start'], a['id']))
    started = sorted(a['id'] for a in plan['actions'] if a['start'] < process['start'] or a['id'] == process['id'])
    on_time = affected_set(plan, dict(kind='DEVIATION', action_id=process['id'], estimated_end=process['end']),
                           started=started)
    assert on_time['affected'] == []
    late = process['end'] + 10
    got = affected_set(plan, dict(kind='DEVIATION', action_id=process['id'], estimated_end=late), started=started)
    machine = next(r['id'] for r in process['resources'] if r['kind'] == 'machine')
    expected_seeds = sorted(a['id'] for a in plan['actions']
                            if a['id'] not in started and _uses(a, 'machine', machine) and a['start'] < late)
    assert expected_seeds and got['seeds'] == expected_seeds
    assert not set(got['affected']) & set(started)
    assert all(got['estimated_start'][s] >= late for s in got['seeds'])
