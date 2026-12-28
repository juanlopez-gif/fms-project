"""P17-T04: S3 decision cost (decision_ticks) and event/periodic triggers (rule v1 of reoptimization.py)."""
import json
from copy import deepcopy
from pathlib import Path

import pytest
from fms.cli import main, load_instance
from fms.simulation.reoptimization import run_reoptimization
from fms.simulation.strategies import run_strategy
from fms.validation.perturbations import verify_execution

ROOT = Path(__file__).resolve().parents[2]
ADOPTABLE = ('OPTIMAL', 'FEASIBLE')
# Seeded scenario fixed for these tests: process/transport delays 0..3, handling 0..2, seed 3.
DELAYS = dict(seed=3, realization_key='job_sequence', process=dict(distribution='uniform', minimum=0, maximum=3),
              handling=dict(distribution='uniform', minimum=0, maximum=2),
              transport=dict(distribution='uniform', minimum=0, maximum=3))


@pytest.fixture(scope='module')
def two(tmp_path_factory):
    rel = 'instances/tiny/parallel_two_jobs_d05.json'
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


def _s3(case, replan=None, config=DELAYS):
    instance, plan = case
    kw = {} if replan is None else dict(replan=replan)
    return run_strategy(instance, deepcopy(plan), deepcopy(config), 'S3', **kw)


def _se(receipt):
    return [(ev['type'], ev['timestamp'], ev['action']['id']) for ev in receipt['actual_trace']['events']
            if ev['type'] in ('START', 'END')]


def _feasible(case, receipt):
    assert receipt['status'] == 'FEASIBLE' and verify_execution(case[0], receipt['bundle'])['executable']


def test_default_unchanged(two):
    default = _s3(two)
    assert 'replan_config' not in default
    assert all('decided_at' not in x and 'effective_at' not in x and 'started_during' not in x
               for x in default['replans'])
    instant = _s3(two, {'decision_ticks': 0})
    assert instant['replan_config'] == dict(trigger='all', threshold=None, period=None, decision_ticks=0)
    assert _se(instant) == _se(default)
    keys = ('tick', 'status', 'adopted', 'changes', 'triggers', 'started', 'prefix_events', 'reason')
    assert [{k: x.get(k) for k in keys} for x in instant['replans']] == \
        [{k: x.get(k) for k in keys} for x in default['replans']]
    for x in instant['replans']:
        assert x['decided_at'] == x['tick']
        assert x['effective_at'] == (x['tick'] if x['status'] in ADOPTABLE else None)


def test_slow_replan_differs_from_instant(two):
    instant = _s3(two, {'decision_ticks': 0})
    assert any(x['adopted'] and x['changes'] for x in instant['replans'])
    D = 2
    slow = _s3(two, {'decision_ticks': D})
    _feasible(two, slow)
    assert _se(slow) != _se(instant)
    solved = [x for x in slow['replans'] if x['status'] in ADOPTABLE]
    assert solved
    for x in slow['replans']:
        assert x['decided_at'] == x['tick']
        assert x['effective_at'] == (x['tick'] + D if x['status'] in ADOPTABLE else None)
    events = slow['actual_trace']['events']
    windows = [(x['decided_at'], x['effective_at']) for x in solved]
    for x in solved:
        before = {e['action']['id'] for e in events if e['type'] == 'START' and e['timestamp'] < x['effective_at']}
        if x['adopted']:
            assert x['started_during'] == sorted(before - set(x['started']))
            assert not set(x['changes']) & before          # started actions are never retimed
        else:
            assert x['reason'] == 'ENDED_BEFORE_EFFECT' and x['changes'] == {}
    for x in slow['replans']:
        inside = any(a < x['tick'] < b for a, b in windows)
        assert inside == (x.get('reason') == 'DECISION_IN_PROGRESS')
        if inside:
            assert x['status'] == 'SKIPPED' and not x['adopted'] and x['changes'] == {}
    # Nothing of the first decision takes effect before effective_at: same prefix as a decision that never does.
    never = _s3(two, {'decision_ticks': 10 ** 6})
    _feasible(two, never)
    first = [x for x in never['replans'] if x['status'] in ADOPTABLE][0]
    assert not first['adopted'] and first['reason'] == 'ENDED_BEFORE_EFFECT' and first['changes'] == {}
    e1 = solved[0]['effective_at']
    assert [s for s in _se(slow) if s[1] < e1] == [s for s in _se(never) if s[1] < e1]
    again = _s3(two, {'decision_ticks': D})
    assert _se(again) == _se(slow) and again['replans'] == slow['replans']


def test_event_trigger_threshold(two):
    TH = 2
    default = _s3(two)
    ev = _s3(two, {'trigger': 'event', 'threshold': TH})
    _feasible(two, ev)
    assert ev['replan_config'] == dict(trigger='event', threshold=TH, period=None, decision_ticks=0)
    events = ev['actual_trace']['events']
    first_start = {}
    for e in events:
        if e['type'] == 'START':
            first_start.setdefault(e['action']['id'], e['timestamp'])
    duration = {a['id']: a['end'] - a['start'] for a in two[1]['actions']}
    fired = []
    for x in ev['replans']:
        for trig in x['triggers']:
            if trig.get('kind') != 'DEVIATION':
                assert trig.get('kind') in ('MACHINE_UNAVAILABLE', 'AMR_UNAVAILABLE', 'PATH_BLOCKED')
                continue
            aid = trig['action_id']
            fired.append(aid)
            assert trig['estimated_end'] == x['tick'] + 1          # overruns only, never early ends
            assert trig['lateness'] == trig['estimated_end'] - (first_start[aid] + duration[aid]) >= TH
    assert fired and len(fired) == len(set(fired))                # once per action
    assert len(ev['replans']) < len(default['replans'])
    quiet = _s3(two, {'trigger': 'event', 'threshold': 10 ** 6})
    assert quiet['replans'] == []
    _feasible(two, quiet)


def test_periodic_trigger(two):
    P, D = 10, 3
    per = _s3(two, {'trigger': 'periodic', 'period': P, 'decision_ticks': D})
    _feasible(two, per)
    assert per['replan_config'] == dict(trigger='periodic', threshold=None, period=P, decision_ticks=D)
    ticks = [x['tick'] for x in per['replans']]
    assert ticks and all(t > 0 and t % P == 0 for t in ticks)
    assert all(x['triggers'] == [{'kind': 'PERIODIC', 'tick': x['tick']}] for x in per['replans'])
    last_start = max(e['timestamp'] for e in per['actual_trace']['events'] if e['type'] == 'START')
    assert set(range(P, last_start, P)) <= set(ticks)
    assert all(x['effective_at'] == x['tick'] + D for x in per['replans'] if x['status'] in ADOPTABLE)


@pytest.mark.parametrize('bad', [
    {'trigger': 'x'}, {'decision_ticks': -1}, {'decision_ticks': 1.5}, {'decision_ticks': True},
    {'decision_ticks': '1'}, {'trigger': 'event'}, {'trigger': 'event', 'threshold': 0},
    {'trigger': 'event', 'threshold': True}, {'trigger': 'periodic'}, {'trigger': 'periodic', 'period': 0},
    {'trigger': 'periodic', 'period': -1}, {'trigger': 'periodic', 'period': 5, 'threshold': 2}, {'foo': 1},
    {'trigger': 'all', 'threshold': 2}, {'trigger': 'all', 'period': 2},
    {'trigger': 'event', 'threshold': 2, 'period': 5}, 'event', ['event'], 1])
def test_invalid_replan_raises(two, bad):
    instance, plan = two
    with pytest.raises(ValueError):
        run_reoptimization(instance, deepcopy(plan), deepcopy(DELAYS), replan=bad)
    with pytest.raises(ValueError):
        run_strategy(instance, deepcopy(plan), deepcopy(DELAYS), 'S3', replan=bad)
    for strategy in ('S0', 'S1', 'S2'):
        with pytest.raises(ValueError):
            run_strategy(instance, deepcopy(plan), deepcopy(DELAYS), strategy, replan={'decision_ticks': 1})
