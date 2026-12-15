"""P13-T03a: the residual controller decides from delivered observations, not Engine state."""
import json
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.simulation.controller import run
from fms.validation.perturbations import verify_execution

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances/perturbations/portable_cell_d05.json'


def _latency(value):
    return {'seed': 1, 'observation': {'distribution': 'constant', 'minimum': value, 'maximum': value}}


SCENARIOS = {
    'lat0': _latency(0),
    'lat8': _latency(8),
    'mixed': json.loads((ROOT / 'instances/perturbations/delays.json').read_text()),
}


@pytest.fixture(scope='module')
def results():
    instance = load_instance(INSTANCE)
    return instance, {name: run(instance, config, max_seconds=10, code_snapshot='0' * 64)
                      for name, config in SCENARIOS.items()}


def _decisions(result):
    return [(c['kind'], c['payload'].get('job_id'), c['payload'].get('vehicle_id'), c['issued_at'])
            for c in result['commands']]


def _unobserved_uses(result):
    """Orders that share a job or resource with a positive action ended at E <= t
    without a delivered observation (received_at <= t) captured at or after E."""
    observations = [row['observation'] for row in result['observations']]
    ends = [e['action'] for e in result['actual_trace']['events']
            if e['type'] == 'END' and e['action']['end'] > e['action']['start']]
    bad = []
    for c in result['commands']:
        t = c['issued_at']
        job = c['payload'].get('job_id')
        keys = set(c['resource_ids']) | ({'job:' + job} if job else set())
        relevant = [a['end'] for a in ends if a['end'] <= t and keys & (
            {r['kind'] + ':' + r['id'] for r in a['resources']}
            | ({'job:' + a['job_id']} if a.get('job_id') else set()))]
        if relevant and not any(o['captured_at'] >= max(relevant) and o['received_at'] <= t
                                for o in observations):
            bad.append((c['order_id'], t, max(relevant)))
    return bad


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_bundle_is_feasible_and_independently_executable(results, name):
    instance, runs = results
    result = runs[name]
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert result['executable'] is True
    assert verify_execution(instance, result['bundle'])['executable']


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_no_order_uses_an_unobserved_completion(results, name):
    _, runs = results
    assert runs[name]['commands']
    assert _unobserved_uses(runs[name]) == []


def test_latency_changes_the_decisions(results):
    _, runs = results
    lat0, lat8 = _decisions(runs['lat0']), _decisions(runs['lat8'])
    assert lat0 != lat8
    # Same orders in the same sequence, but each one waits for its evidence.
    assert [d[:3] for d in lat0] == [d[:3] for d in lat8]
    assert all(b[3] >= a[3] for a, b in zip(lat0, lat8))
    assert runs['lat8']['metrics']['makespan'] > runs['lat0']['metrics']['makespan']


def test_one_capture_per_tick_after_completions(results):
    _, runs = results
    for result in runs.values():
        captured = [row['observation']['captured_at'] for row in result['observations']]
        captured += [o['captured_at'] for o in result['pending_observations']]
        assert len(captured) == len(set(captured))
        ends = {e['action']['end'] for e in result['actual_trace']['events']
                if e['type'] == 'END' and e['action']['end'] > e['action']['start']}
        assert ends <= set(captured)


def test_terminal_parking_waits_for_the_last_unload():
    # portable_cell has no terminal parking; mission_wait requires it.
    instance = load_instance(ROOT / 'instances/tiny/mission_wait_d05.json')
    result = run(instance, _latency(8), max_seconds=10, code_snapshot='0' * 64)
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    assert _unobserved_uses(result) == []
    last_unload_end = max(e['action']['end'] for e in result['actual_trace']['events']
                          if e['type'] == 'END' and e['action']['type'] == 'D_sink')
    parking = [c for c in result['commands'] if c['kind'] == 'EMPTY_MOVE' and c['issued_at'] >= last_unload_end]
    assert parking
    assert all(c['issued_at'] >= last_unload_end + 8 for c in parking)


def test_execution_is_deterministic(results):
    instance, runs = results
    again = run(instance, SCENARIOS['lat8'], max_seconds=10, code_snapshot='0' * 64)
    for key in ('commands', 'observations', 'actual_trace', 'metrics'):
        assert json.dumps(again[key], sort_keys=True) == json.dumps(runs['lat8'][key], sort_keys=True)
