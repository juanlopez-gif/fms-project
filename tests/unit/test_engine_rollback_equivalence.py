"""P15-T05b (INV-005): Engine.advance rolls back exactly and saved evidence is not aliased.

A failing batch must leave state.export(), trace.events, trace.snapshots and intervals as
they were before the call, in replay and policy mode, and the engine must then continue
exactly like an engine that never saw the failing batch.
"""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.simulation.engine import Engine, Violation

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def case():
    instance = load_instance(ROOT / 'instances/tiny/p3_single.yaml')
    plan = json.loads((ROOT / 'instances/regression/p4_fleet_plan.json').read_text())
    actions = deepcopy(plan['actions']) + [
        dict(e, id='timeline/' + e['id'], resources=[dict(kind='vehicle', id=e['vehicle_id'])])
        for e in plan['vehicle_timeline'] if e['type'] == 'EMPTY_MOVE']
    return instance, actions


def _times(instance, actions):
    return sorted({0, instance.horizon, *[a[x] for a in actions for x in ('start', 'end')],
                   *[w.start for m in instance.machines for w in m.calendar]})


def _starts(actions, t):
    return [deepcopy(a) for a in actions if a['start'] == t]


def _step_until(engine, instance, actions, stop):
    for t in _times(instance, actions):
        if t >= stop:
            break
        engine.advance(t, _starts(actions, t))


def _finish(engine, instance, actions, start):
    for t in _times(instance, actions):
        if t >= start:
            engine.advance(t, _starts(actions, t))


def _view(engine):
    return (engine.state.export(), deepcopy(engine.trace.events), deepcopy(engine.trace.snapshots),
            deepcopy(engine.intervals))


def _batch_with_completion_and_start(instance, actions):
    ends = {a['end'] for a in actions if a['end'] != a['start']}
    return next(t for t in _times(instance, actions)
                if t in ends and any(a['start'] == t and a['end'] != t for a in actions))


def _zero_time(actions):
    return next(a['start'] for a in actions if a['type'] == 'EMPTY_MOVE' and a['start'] == a['end'])


def _clock(instance, actions):
    t = _batch_with_completion_and_start(instance, actions)
    # One tick before the engine clock: non-monotone event time.
    return t, lambda engine: (engine.state.timestamp - 1, [])


def _mid_batch(instance, actions):
    # Completions at t and every valid start run (and mutate the state) before the
    # unknown-piece start, which sorts last among positive starts.
    t = _batch_with_completion_and_start(instance, actions)
    template = next(a for a in actions if a['start'] == t and a['end'] != t)
    bad = dict(deepcopy(template), id='zzz-bad', type='PROCESS', job_id='ghost')
    return t, lambda engine: (t, _starts(actions, t) + [bad])


def _zero_move(instance, actions):
    # The valid zero move succeeds inside the `while zero` loop; the bad one never can.
    t = _zero_time(actions)
    zero = next(a for a in actions if a['type'] == 'EMPTY_MOVE' and a['start'] == a['end'])
    bad = dict(deepcopy(zero), id='zzz-zero', origin={'kind': 'dock', 'id': 'nowhere'},
               destination={'kind': 'dock', 'id': 'nowhere'})
    return t, lambda engine: (t, _starts(actions, t) + [bad])


VIOLATIONS = {'CLOCK': _clock, 'PIECE': _mid_batch, 'ZERO_MOVE': _zero_move}


@pytest.mark.parametrize('mode', ['replay', 'policy'])
@pytest.mark.parametrize('name', sorted(VIOLATIONS))
def test_failed_advance_restores_everything_and_engine_continues_identically(case, mode, name):
    instance, actions = case
    stop, batch = VIOLATIONS[name](instance, actions)
    engine = Engine(instance, mode=mode)
    reference = Engine(instance, mode=mode)
    _step_until(engine, instance, actions, stop)
    _step_until(reference, instance, actions, stop)
    assert engine.trace.snapshots, 'the failure must happen after some progress'
    before = _view(engine)
    n_events, n_snapshots, n_intervals = len(engine.trace.events), len(engine.trace.snapshots), len(engine.intervals)
    assert engine.state.timestamp > 0
    t, starts = batch(engine)
    with pytest.raises(Violation) as raised:
        engine.advance(t, starts)
    if name == 'CLOCK':
        assert raised.value.diagnostic['code'] == 'CLOCK'
    elif name == 'PIECE':
        assert raised.value.diagnostic['code'] == 'PIECE'
    else:
        assert raised.value.diagnostic['action_id'] == 'zzz-zero'
    assert _view(engine) == before
    assert (len(engine.trace.events), len(engine.trace.snapshots), len(engine.intervals)) == (n_events, n_snapshots, n_intervals)
    assert engine.state.export() == reference.state.export()
    # The same engine keeps advancing after the rollback (policy/controller usage).
    _finish(engine, instance, actions, stop)
    _finish(reference, instance, actions, stop)
    assert _view(engine) == _view(reference)
    assert all(p['stage'] == 'DONE' for p in engine.state.pieces.values())


def test_saved_snapshots_events_and_intervals_share_nothing_with_live_state(case):
    instance, actions = case
    engine = Engine(instance)
    initial = deepcopy(engine.trace.initial_state)
    times = _times(instance, actions)
    half = times[len(times) // 2]
    inputs = []
    for t in times:
        if t > half:
            break
        starts = _starts(actions, t)
        inputs += starts
        engine.advance(t, starts)
    saved = deepcopy(engine.trace.snapshots)
    events = deepcopy(engine.trace.events)
    intervals = deepcopy(engine.intervals)
    assert saved and intervals
    # Mutate every mutable container of the live state and every input action in place.
    s = engine.state
    for p in s.pieces.values():
        p['location']['id'] = 'mutated'
        p['ready'] = -1
    for v in s.vehicles.values():
        v['location']['id'] = 'mutated'
    for b in s.buffers.values():
        b['pieces'].append('mutated')
        b['reservations'].append('mutated')
    for a in s.active.values():
        a['resources'].append(dict(kind='mutated', id='mutated'))
        a['destination']['id'] = 'mutated'
    s.completed.append('mutated')
    for a in inputs:
        a['resources'].append(dict(kind='mutated', id='mutated'))
        a['destination']['id'] = 'mutated'
    assert engine.trace.snapshots == saved
    assert engine.trace.events == events
    assert engine.intervals == intervals
    assert engine.trace.initial_state == initial
    # Exports are independent copies too.
    exported = engine.state.export()
    exported['pieces'][next(iter(exported['pieces']))]['location']['id'] = 'other'
    assert engine.state.export() != exported


def test_export_and_clone_match_the_generic_deep_copies(case):
    from dataclasses import asdict
    instance, actions = case
    engine = Engine(instance)
    _step_until(engine, instance, actions, _batch_with_completion_and_start(instance, actions) + 1)
    state = engine.state
    state.vehicles['extra'] = dict(location=('tuple', ['inner']), nested={(1, 2): [{'x': 1.5}]})
    assert state.export() == asdict(state)
    clone = state.clone()
    assert type(clone) is type(state) and clone == deepcopy(state)
    clone.vehicles['extra']['location'][1].append('changed')
    assert state.vehicles['extra']['location'][1] == ['inner']
