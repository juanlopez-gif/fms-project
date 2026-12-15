"""P13-T07g: D-04 S3 residual CP-SAT model with a fixed physical prefix (solve_residual)."""
import json
from copy import deepcopy
from pathlib import Path

import pytest
from fms.cli import main, load_instance
from fms.scheduling.residual import solve_residual
from fms.simulation.strategies import run_strategy
from fms.validation.fleet import verify as fleet_verify
from fms.validation.spacetime import plan_digest
from fms.validation.spatial import verify as spatial_verify

ROOT = Path(__file__).resolve().parents[2]
MOVES = ('MOVE', 'EMPTY_MOVE')


@pytest.fixture(scope='module')
def two(tmp_path_factory):
    rel = 'instances/tiny/parallel_two_jobs_d05.json'
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / rel), '--out', str(out)]) == 0
    return load_instance(ROOT / rel), json.loads((out / 'plan.json').read_text())


def _events(case, cfg):
    instance, plan = case
    receipt = run_strategy(instance, plan, cfg, 'S0')
    assert receipt['status'] == 'FEASIBLE'
    return receipt['actual_trace']['events']


@pytest.fixture(scope='module')
def nominal(two):
    return _events(two, dict(seed=0, realization_key='job_sequence'))


@pytest.fixture(scope='module')
def delayed(two):
    return _events(two, dict(seed=1, realization_key='job_sequence',
                             process=dict(distribution='uniform', minimum=0, maximum=6)))


def _prefix(events):
    st, en = {}, {}
    for e in events:
        if e['type'] == 'START':
            st.setdefault(e['action']['id'], e['timestamp'])
        elif e['type'] == 'END':
            en[e['action']['id']] = e['timestamp']
    return st, en


def _cut(events):
    """A tick with completed and running actions (the middle such START tick) and the events up to it."""
    ticks = []
    for t in sorted({e['timestamp'] for e in events if e['type'] == 'START'}):
        st, en = _prefix([e for e in events if e['timestamp'] <= t])
        if any(a in en for a in st) and any(a not in en for a in st):
            ticks.append(t)
    t = ticks[len(ticks) // 2]
    return t, [e for e in events if e['timestamp'] <= t]


def _rows(plan):
    out = {a['id']: a for a in plan['actions']}
    out.update({r['id']: r for r in plan['vehicle_timeline'] if r['type'] == 'EMPTY_MOVE'})
    return out


def _segments(plan, aid):
    return [s for s in plan['trajectories'] if s.get('action_id') in (aid, 'timeline/' + aid) and s['type'] in MOVES]


def _makespan(plan):
    return max(a['end'] for a in plan['actions'])


def test_delayed_cut_keeps_prefix_and_passes_validators(two, delayed):
    instance, plan = two
    t, events = _cut(delayed)
    out = solve_residual(instance, deepcopy(plan), deepcopy(events), t)
    assert out['status'] in ('OPTIMAL', 'FEASIBLE') and isinstance(out['plan'], dict)
    assert out['scope'] and out['budget']['workers'] == 1 and out['budget']['max_deterministic_time'] > 0
    st, en = _prefix(events)
    assert out['fixed'] == {'completed': sorted(a for a in st if a in en), 'running': sorted(a for a in st if a not in en)}
    assert out['fixed']['completed'] and out['fixed']['running']
    given, got = _rows(plan), _rows(out['plan'])
    for aid in st:
        g, r = given[aid], got[aid]
        end = en[aid] if aid in en else max(st[aid] + g['end'] - g['start'], t + 1)
        assert (r['start'], r['end']) == (st[aid], end)
        assert all(r.get(k) == g.get(k) for k in ('type', 'job_id', 'vehicle_id', 'machine_id', 'resources'))
        if g['type'] in MOVES:
            d = st[aid] - g['start']
            assert _segments(out['plan'], aid) == [dict(s, start=s['start'] + d, end=s['end'] + d) for s in _segments(plan, aid)]
    assert {a['id'] for a in out['plan']['actions']} == {a['id'] for a in plan['actions']}
    assert all(a['start'] >= t for a in out['plan']['actions'] if a['id'] not in st)
    report = fleet_verify(instance, out['plan'], spatial=True)
    assert all(v['code'] == 'DURATION' and v['action_id'] in st for v in report['violations'])
    residual = out['plan']
    assert spatial_verify(instance, dict(segments=residual['trajectories'], horizon=instance.horizon,
                                         instance_hash=instance.content_hash(), code_snapshot=residual['code_snapshot']),
                          plan=residual)['valid']


def test_unperturbed_cut_does_not_worsen_makespan(two, nominal):
    instance, plan = two
    t, events = _cut(nominal)
    out = solve_residual(instance, plan, events, t)
    assert out['status'] in ('OPTIMAL', 'FEASIBLE')
    assert _makespan(out['plan']) <= _makespan(plan)


def test_deterministic_and_inputs_untouched(two, delayed):
    instance, plan = two
    t, events = _cut(delayed)
    plan_copy, events_copy = deepcopy(plan), deepcopy(events)
    first = solve_residual(instance, plan, events, t)
    second = solve_residual(instance, plan, events, t)
    assert plan == plan_copy and events == events_copy
    assert (first['status'], first['fixed']) == (second['status'], second['fixed'])
    assert plan_digest(first['plan']) == plan_digest(second['plan'])


def test_unknown_action_raises(two, nominal):
    instance, plan = two
    t, events = _cut(nominal)
    extra = dict(deepcopy(events[0]), timestamp=t)
    extra['action']['id'] = 'not-in-plan'
    bad = deepcopy(events) + [extra]
    with pytest.raises(ValueError, match='not in the given plan'):
        solve_residual(instance, plan, bad, t)


def test_out_of_scope_event_raises(two, nominal):
    instance, plan = two
    t, events = _cut(nominal)
    with pytest.raises(ValueError):
        solve_residual(instance, plan, events + [dict(type='JOB_CANCELLED', timestamp=t, action=dict(id='J0'))], t)


def test_no_solution_gives_no_plan(two, nominal):
    """Remaining work cannot fit before the horizon: status is not OPTIMAL/FEASIBLE and the plan is None."""
    instance, plan = two
    _, events = _cut(nominal)
    out = solve_residual(instance, plan, events, instance.horizon - 1)
    assert out['status'] not in ('OPTIMAL', 'FEASIBLE')
    assert out['status'] in ('INFEASIBLE', 'UNKNOWN', 'MODEL_INVALID')
    assert out['plan'] is None and out['diagnostics']


def test_exhausted_budget_is_unknown_never_infeasible(two, nominal):
    instance, plan = two
    t, events = _cut(nominal)
    out = solve_residual(instance, plan, events, t, max_deterministic_time=1e-9)
    assert out['status'] == 'UNKNOWN' and out['plan'] is None
    assert out['budget']['max_deterministic_time'] == 1e-9 and out['budget']['workers'] == 1
