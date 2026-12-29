"""P17-T09a: S1 on an instance without explicit source/sink docks is UNSUPPORTED, not a TypeError."""
from pathlib import Path

import pytest
from fms.cli import load_instance
from fms.simulation.controller import run
from fms.simulation.strategies import S1_WORK_BUDGET

ROOT = Path(__file__).resolve().parents[2]
DIAG = 'explicit source and sink docks required'


def _run(instance, pick, vehicle):
    return run(instance, work_budget=S1_WORK_BUDGET, pick_policy=pick, vehicle_policy=vehicle)


@pytest.mark.parametrize('pick,vehicle', [('oldest_request', 'nearest_free'), ('blocking_buffer_first', 'nearest_free'),
                                          ('oldest_request', 'earliest_completion')])
def test_p1_alternatives_is_unsupported(pick, vehicle):
    instance = load_instance(ROOT / 'instances/tiny/p1_alternatives.yaml')
    assert instance.layout.source_dock_id is None
    receipt = _run(instance, pick, vehicle)
    assert receipt['status'] == 'UNSUPPORTED'
    assert receipt['executable'] is False
    assert DIAG in receipt['diagnostics']
    assert _run(instance, pick, vehicle)['status'] == 'UNSUPPORTED'


def test_only_sink_dock_missing_is_also_unsupported():
    instance = load_instance(ROOT / 'instances/tiny/p1_alternatives.yaml')
    instance = instance.model_copy(update=dict(layout=instance.layout.model_copy(update=dict(source_dock_id=instance.docks[0].id))))
    assert instance.layout.sink_dock_id is None
    receipt = _run(instance, 'oldest_request', 'nearest_free')
    assert receipt['status'] == 'UNSUPPORTED' and DIAG in receipt['diagnostics']
