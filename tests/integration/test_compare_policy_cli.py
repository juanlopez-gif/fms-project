"""fms compare --policy-a/--policy-b end to end (P17-T07a): same layout, another operation policy."""
import json
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.layout.compare import METRICS
from fms.layout.verdict import verdict

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/perturbations/portable_cell_d05.json'
TINY = ROOT / 'instances/tiny/parallel_two_jobs_d05.json'
WHY = ['BOUND_DOES_NOT_COVER_POLICY']


def compare(args, capsys):
    code = main(['--root', str(ROOT), 'compare', *args, '--budget-seconds', '1'])
    return code, capsys.readouterr()


def load(out):
    return json.loads((out / 'comparison.json').read_text())


def assert_policy_side(side, instance, pick, vehicle):
    assert side['source'] == 'policy' and side['move'] is None and side['plan'] is None and side['bounds'] == []
    assert side['policy'] == {'pick': {'name': pick, 'version': 1}, 'vehicle': {'name': vehicle, 'version': 1}}
    assert side['instance_hash'] == instance.content_hash()
    assert side['execution']['strategy'] == 'S1' and side['execution']['config'] == {}
    assert all(name in side for name in METRICS)


def test_plan_against_policy(tmp_path, capsys):
    out = tmp_path / 'out'
    code, cap = compare(['--a', str(CELL), '--policy-b', 'blocking_buffer_first:earliest_completion',
                         '--out', str(out), '--html'], capsys)
    assert code == 0, cap.err
    assert json.loads(cap.out) == dict(comparison=str(out / 'comparison.json'), A='VALIDATED', B='VALIDATED',
                                       verdict=load(out)['verdict']['verdict'])
    doc = load(out)
    a, b = doc['sides']['A'], doc['sides']['B']
    assert a['source'] == 'file' and a['policy'] is None and isinstance(a['operation_metrics'], dict)
    assert_policy_side(b, load_instance(CELL), 'blocking_buffer_first', 'earliest_completion')
    assert b['validated'] is True and b['execution']['executable'] is True
    assert b['execution']['validation_status'] == 'SPATIOTEMPORAL_VALIDATED' and b['last_delivery_ticks'] == 12
    assert isinstance(b['operation_metrics'], dict)
    assert (a['order_hash'], a['model_hash']) == (b['order_hash'], b['model_hash'])
    assert not (out / 'B').exists()
    v = doc['verdict']
    assert v == verdict(doc) and v['why_not_proven'] == WHY and v['missing'] == []
    assert v['verdict'] in ('BEST_KNOWN_BETTER', 'BEST_KNOWN_EQUAL', 'BEST_KNOWN_WORSE')
    page = (out / 'comparison.html').read_text(encoding='utf-8')
    assert 'blocking_buffer_first' in page and 'earliest_completion' in page and 'data-why=' in page


def test_policy_against_policy_deterministic(tmp_path, capsys):
    docs = []
    for name in ('run1', 'run2'):
        out = tmp_path / name
        code, cap = compare(['--a', str(CELL), '--policy-a', 'oldest_request:nearest_free',
                             '--policy-b', 'blocking_buffer_first:nearest_free', '--out', str(out)], capsys)
        assert code == 0, cap.err
        assert not (out / 'A').exists() and not (out / 'B').exists()
        doc = load(out)
        doc.pop('timing')
        docs.append(doc)
    assert docs[0] == docs[1]
    doc = docs[0]
    assert_policy_side(doc['sides']['A'], load_instance(CELL), 'oldest_request', 'nearest_free')
    assert_policy_side(doc['sides']['B'], load_instance(CELL), 'blocking_buffer_first', 'nearest_free')
    assert doc['verdict']['verdict'] == 'BEST_KNOWN_EQUAL' and doc['verdict']['delta_ticks'] == 0
    assert str(tmp_path) not in json.dumps(doc)


def test_deadlock_is_not_validated(tmp_path, capsys):
    out = tmp_path / 'out'
    code, cap = compare(['--a', str(TINY), '--policy-a', 'oldest_request:nearest_free',
                         '--policy-b', 'blocking_buffer_first:nearest_free', '--out', str(out), '--html'], capsys)
    assert code == 3, cap.err
    doc = load(out)
    for side in doc['sides'].values():
        assert side['validated'] is False and side['status'] == 'NO_VALIDATED_PLAN'
        assert side['execution']['status'] == 'DEADLOCK' and side['execution']['executable'] is not True
        assert any('DEADLOCK' in reason for reason in side['reasons']) and side['last_delivery_ticks'] is None
    assert doc['verdict']['verdict'] == 'NOT_COMPARABLE'
    assert doc['verdict']['missing'] == ['A_NO_VALIDATED_PLAN', 'B_NO_VALIDATED_PLAN']
    assert 'DEADLOCK' in (out / 'comparison.html').read_text(encoding='utf-8')


@pytest.mark.parametrize('extra', [
    ['--policy-b', 'oldest_request:nearest_free', '--b', str(CELL)],
    ['--policy-b', 'oldest_request:nearest_free', '--move-machine', 'M0', '--x', '1', '--y', '1'],
    ['--policy-a', 'oldest_request:nearest_free'],
    ['--policy-a', 'oldest_request:nearest_free', '--b', str(CELL)],
    ['--policy-b', 'nope:nearest_free'],
    ['--policy-b', 'oldest_request:nope'],
    ['--policy-b', 'oldest_request'],
    ['--policy-b', 'oldest_request:nearest_free:x'],
    ['--policy-b', 'nearest_free:oldest_request'],
    ['--policy-a', 'nearest_free:nearest_free', '--policy-b', 'oldest_request:nearest_free'],
    [],
])
def test_usage_errors_exit_2_without_out(tmp_path, capsys, extra):
    out = tmp_path / 'out'
    code, _ = compare(['--a', str(CELL), *extra, '--out', str(out)], capsys)
    assert code == 2 and not out.exists()
