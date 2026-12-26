"""fms.layout.compare: side shape without plan, dock waits, single preset, timing isolation (P16-T03)."""
import json
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.layout import compare as cmp

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'


def test_side_without_plan_has_null_metrics_never_zero():
    side = cmp.empty_side('move', dict(machine='M2', x=11.0, y=11.0, status='REJECTED', reasons=[]),
                          ['move REJECTED: ARM_REACH'])
    assert side['validated'] is False and side['status'] == 'NO_VALIDATED_PLAN'
    assert side['plan'] is None and side['instance_hash'] is None and side['bounds'] == []
    assert side['reasons'] == ['move REJECTED: ARM_REACH']
    for name in cmp.METRICS:
        assert name in side and side[name] is None


def test_side_without_plan_needs_a_reason():
    with pytest.raises(ValueError):
        cmp.empty_side('file', None, [])


def test_dock_waits_lists_every_dock_and_sums_exact_wait_segments():
    instance = load_instance(CELL)
    docks = {d.id: list(d.position) for d in instance.docks}
    segments = [dict(type='WAIT', start_position=docks['dock_M0'], start=10, end=14),
                dict(type='WAIT', start_position=docks['dock_M0'], start=20, end=21),
                dict(type='WAIT', start_position=[docks['dock_M1'][0] + 0.01, docks['dock_M1'][1]], start=0, end=9),
                dict(type='MOVE', start_position=docks['sink_dock'], start=0, end=50)]
    waits = cmp.dock_waits(instance, dict(segments=segments))
    assert set(waits) == set(docks)
    assert waits['dock_M0'] == 5
    assert all(waits[d] == 0 for d in docks if d != 'dock_M0')


def test_bounds_from_selection_keeps_only_bound_stages():
    selection = dict(stages=[
        dict(kind='plan', name='plan'),
        dict(kind='bound', name='machine_window', bound_name='machine_window', lower_bound_ticks=100,
             certified=True, status='DONE'),
        dict(kind='bound', name='analytic', bound_name='analytic_route_mode_dp', lower_bound_ticks=90,
             certified=False, status='DONE')])
    assert cmp.bounds_from_selection(selection) == [
        dict(name='machine_window', stage='machine_window', lower_bound_ticks=100, certified=True, status='DONE'),
        dict(name='analytic_route_mode_dp', stage='analytic', lower_bound_ticks=90, certified=False, status='DONE')]
    assert cmp.bounds_from_selection(dict(stages=[])) == []


def test_different_preset_rejected_without_comparison(tmp_path):
    cell = load_instance(CELL)
    data = cell.model_dump(mode='json')
    data['seeds']['solver'] = 7
    data['solver_config']['random_seed'] = 7
    other = tmp_path / 'seed7.json'
    other.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='preset'):
        cmp.check_same_preset(cell, load_instance(other))
    out = tmp_path / 'out'
    with pytest.raises(ValueError, match='preset'):
        cmp.compare(CELL, out, 1.0, b_path=other)
    assert not (out / 'comparison.json').exists()


@pytest.mark.parametrize('kwargs', [dict(), dict(b_path=CELL, move_machine_id='M0', x=1.0, y=1.0),
                                    dict(move_machine_id='M0'), dict(b_path=CELL, x=1.0, y=1.0)])
def test_b_and_move_machine_exclusive(tmp_path, kwargs):
    with pytest.raises(ValueError):
        cmp.compare(CELL, tmp_path / 'out', 1.0, **kwargs)
    assert not (tmp_path / 'out').exists()


def test_non_empty_out_rejected(tmp_path):
    (tmp_path / 'keep.txt').write_text('x')
    with pytest.raises(ValueError, match='--out'):
        cmp.compare(CELL, tmp_path, 1.0, b_path=CELL)
    assert sorted(p.name for p in tmp_path.iterdir()) == ['keep.txt']


@pytest.mark.parametrize('budget', [0.0, -1.0, float('inf'), float('nan')])
def test_bad_budget_rejected(tmp_path, budget):
    with pytest.raises(ValueError, match='budget'):
        cmp.compare(CELL, tmp_path / 'out', budget, b_path=CELL)


def test_timing_only_under_timing_key(tmp_path, monkeypatch):
    """Rejected move plus a stubbed side A: no absolute path or clock value outside `timing`."""
    calls = []

    def fake_solve_side(label, instance, source, move, out, budget_seconds, root, timing):
        calls.append(label)
        timing['%s_solve_seconds' % label] = 1.5
        return cmp.empty_side(source, move, ['solve exit 4'], instance.content_hash())

    monkeypatch.setattr(cmp, 'solve_side', fake_solve_side)
    out = tmp_path / 'out'
    document, code = cmp.compare(CELL, out, 1.0, move_machine_id='M2', x=11.0, y=11.0)
    assert code == 3 and calls == ['A']
    stored = json.loads((out / 'comparison.json').read_text())
    assert stored == json.loads(json.dumps(document))
    assert set(stored) == {'schema_version', 'preset', 'sides', 'timing', 'verdict'}
    assert set(stored['timing']) == {'A_solve_seconds', 'wall_seconds'}
    text = json.dumps({k: v for k, v in stored.items() if k != 'timing'})
    assert str(tmp_path) not in text and '"/' not in text
    b = stored['sides']['B']
    assert b['status'] == 'NO_VALIDATED_PLAN' and b['instance_hash'] is None and b['bounds'] == []
    assert b['move']['status'] == 'REJECTED' and b['reasons']
    assert all(b[name] is None for name in cmp.METRICS)
    assert stored['preset']['budget_seconds'] == 1.0 and stored['preset']['decision'] == 'both'
