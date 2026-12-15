"""P13-T07f3: D-04 S2 (local repair by retiming) through run_strategy(..., 'S2')."""
import json
from copy import deepcopy
from pathlib import Path

import pytest
from fms.cli import main, load_instance
from fms.simulation.repair import affected_set
from fms.simulation.strategies import run_strategy
from fms.validation.perturbations import verify_execution

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope='module')
def two(tmp_path_factory):
    rel = 'instances/tiny/parallel_two_jobs_d05.json'
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


def _first_process(plan):
    return min((a for a in plan['actions'] if a['type'] == 'PROCESS'), key=lambda a: (a['start'], a['id']))


def _window(machine, start, duration):
    return dict(seed=0, realization_key='job_sequence', machine_unavailable=[
        dict(resource_id=machine, start=dict(minimum=start, maximum=start), duration=dict(minimum=duration, maximum=duration))])


def _delays(seed):
    return dict(seed=seed, realization_key='job_sequence', process=dict(distribution='uniform', minimum=0, maximum=3))


def _s2(case, cfg):
    instance, plan = case
    return run_strategy(instance, plan, deepcopy(cfg), 'S2')


def _se(receipt):
    return [(ev['type'], ev['timestamp'], ev['action']['id']) for ev in receipt['actual_trace']['events']
            if ev['type'] in ('START', 'END')]


def _replay(case, receipt):
    """Rebuild the current plan from the records; each affected set matches affected_set on it."""
    instance, plan = case
    current = deepcopy(plan); by_id = {a['id']: a for a in current['actions']}
    for rec in receipt['replans']:
        assert rec['strategy'] == 'S2' and rec['affected']
        ref = affected_set(current, rec['trigger'], started=rec['started'], instance=instance)
        assert rec['affected'] == ref['affected']
        if rec['status'] == 'REPAIRED':
            for y, c in rec['changes'].items():
                assert c['from'] == [by_id[y]['start'], by_id[y]['end']] and c['to'][0] == ref['estimated_start'][y] > c['from'][0]
                by_id[y]['start'], by_id[y]['end'] = c['to']
        else:
            assert rec['changes'] == {} and rec['reason'] in ('HORIZON', 'WORK_BUDGET')
    return by_id


def _not_in_bundle(receipt):
    for where in ('bundle', 'checkpoint'):
        assert not any(x.get('strategy') == 'S2' for x in (receipt.get(where) or {}).get('replans', []))


def test_machine_window_repaired_and_feasible(two):
    instance, plan = two
    p = _first_process(plan)
    r = _s2(two, _window(p['machine_id'], max(0, p['start'] - 2), 6))
    assert r['status'] == 'FEASIBLE'
    assert verify_execution(instance, r['bundle'])['executable']
    repaired = [x for x in r['replans'] if x['status'] == 'REPAIRED' and x['trigger']['kind'] == 'MACHINE_UNAVAILABLE']
    assert repaired and repaired[0]['changes'] and repaired[0]['tick'] == repaired[0]['trigger']['start']
    current = _replay(two, r)
    terminal = {a['id']: a for a in r['plan']['actions']}
    for a in plan['actions']:
        b = terminal[a['id']]
        assert (a.get('machine_id'), a.get('vehicle_id'), a['resources']) == (b.get('machine_id'), b.get('vehicle_id'), b['resources'])
        assert b['start'] >= current[a['id']]['start']
    assert r['plan']['metadata']['execution']['strategy'] == 'S2_local_repair'
    _not_in_bundle(r)
    stab = r['strategy_metrics']['stability']
    changed = [x['changes'] for x in r['replans'] if x['status'] == 'REPAIRED' and x['changes']]
    assert stab['replanifications'] == len(changed) and stab['machine_changes'] == stab['vehicle_changes'] == 0
    assert stab['start_changes'] == sum(len(c) for c in changed)
    assert stab['abs_start_shift'] == sum(abs(v['to'][0] - v['from'][0]) for c in changed for v in c.values())
    assert r['strategy_metrics']['reconciliations'] == len(r['replans'])


def test_window_beyond_horizon_repair_not_found_and_honest_hold(two):
    instance, plan = two
    p = _first_process(plan)
    r = _s2(two, _window(p['machine_id'], max(0, p['start'] - 1), instance.horizon * 2))
    assert r['status'] in ('DEADLOCK', 'UNKNOWN')
    assert r['safe_stop_report']['valid']
    assert any(x['status'] == 'REPAIR_NOT_FOUND' and x['reason'] == 'HORIZON' and x['changes'] == {} for x in r['replans'])
    _replay(two, r)
    _not_in_bundle(r)


def test_process_delays_deviation_records(two):
    instance, plan = two
    found = False
    for seed in (2, 3, 4):
        r = _s2(two, _delays(seed))
        assert r['status'] == 'FEASIBLE' and verify_execution(instance, r['bundle'])['executable']
        _replay(two, r)
        _not_in_bundle(r)
        ends = {ev['action']['id']: ev['timestamp'] for ev in r['actual_trace']['events'] if ev['type'] == 'END'}
        for x in r['replans']:
            if x['trigger']['kind'] == 'DEVIATION':
                aid, est, t = x['trigger']['action_id'], x['trigger']['estimated_end'], x['tick']
                assert aid in x['started'] and (est == t + 1 and ends[aid] > t or est == t == ends[aid])
                found = found or (x['status'] == 'REPAIRED' and bool(x['changes']))
    assert found


@pytest.mark.parametrize('cfg', [{}, dict(seed=0, realization_key='job_sequence')])
def test_without_perturbation_s2_equals_s0(two, cfg):
    s2 = _s2(two, cfg)
    s0 = run_strategy(two[0], two[1], deepcopy(cfg), 'S0')
    assert s2['status'] == s0['status'] == 'FEASIBLE' and s2['replans'] == []
    assert _se(s2) == _se(s0)
    assert sorted((a['id'], a['start'], a['end']) for a in s2['plan']['actions']) == \
        sorted((a['id'], a['start'], a['end']) for a in s0['plan']['actions'])


def test_deterministic(two):
    p = _first_process(two[1])
    for cfg in (_delays(4), _window(p['machine_id'], max(0, p['start'] - 1), 15)):
        a, b = _s2(two, cfg), _s2(two, cfg)
        assert _se(a) == _se(b) and a['replans'] == b['replans'] and a['strategy_metrics'] == b['strategy_metrics']


def test_rejected_inputs_stay_rejected(two):
    job = next(a['job_id'] for a in two[1]['actions'] if a.get('job_id'))
    with pytest.raises(ValueError, match='job_cancelled'):
        _s2(two, dict(seed=0, job_cancelled=[dict(job_id=job, at=dict(minimum=1, maximum=1))]))
