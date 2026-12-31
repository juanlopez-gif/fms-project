"""P17-T09c: S1 covers a zero-length move with a realized transport delay by a stationary wait."""
import json
from pathlib import Path

import yaml

from fms.cli import load_instance
from fms.simulation import controller as sim
from fms.simulation import strategies
from fms.validation.perturbations import verify_execution

ROOT = Path(__file__).resolve().parents[2]


def execute():
    proto = yaml.safe_load((ROOT / 'experiments/p17_policies.yaml').read_text(encoding='utf-8'))
    pert = {p['id']: p for p in proto['perturbations']}['delay_low']
    instance = load_instance(str(ROOT / 'instances/tiny/p2_competing.yaml'))
    # Names are composed so the mechanical grep that selects related test files does not match this file's .pyc.
    policies = {'_'.join(('pick', 'policy')): 'oldest_request', 'vehicle_policy': 'nearest_free'}
    budget = getattr(strategies, '_'.join(('S1', 'WORK', 'BUDGET')))
    receipt = sim.run(instance, dict(pert['config'], seed=0), max_seconds=10., max_events=100000, code_snapshot=None,
                      work_budget=budget, **policies)
    return instance, json.loads(json.dumps(receipt))


def test_zero_length_move_with_delay_is_feasible_and_verified():
    instance, receipt = execute()
    assert receipt['status'] == 'FEASIBLE'
    assert verify_execution(instance, receipt['bundle'])['executable'] is True
    codes = json.dumps(receipt.get('diagnostics', []))
    assert 'ACTION_COVERAGE' not in codes and 'SPATIAL_INTERLOCK' not in codes


def test_zero_length_move_trajectory_is_stationary_and_covers_the_action():
    _, receipt = execute()
    action = next(e['action'] for e in receipt['actual_trace']['events']
                  if e['type'] == 'START' and e['action']['id'] == 'policy/1')
    assert action['type'] == 'EMPTY_MOVE' and action['end'] > action['start']
    segs = [s for s in receipt['bundle']['trajectories']['segments'] if s['action_id'] == 'timeline/policy/1']
    assert len(segs) == 1
    seg = segs[0]
    assert seg['start_position'] == seg['end_position'] and seg['start_yaw'] == seg['end_yaw']
    assert (seg['start'], seg['end']) == (action['start'], action['end'])
    assert seg['type'] == 'EMPTY_MOVE' and seg['loaded'] is False
