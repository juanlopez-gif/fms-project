"""fms compare end to end on cell_d05 with a small budget: accepted / rejected move, determinism (P16-T03)."""
import json
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.layout.compare import METRICS

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'


def compare(args, capsys):
    code = main(['--root', str(ROOT), 'compare', *args])
    return code, capsys.readouterr()


def no_timing(doc):
    return {k: v for k, v in doc.items() if k != 'timing'}


def test_accepted_move_validated_and_deterministic(tmp_path, capsys):
    docs = []
    for name in ('run1', 'run2'):
        out = tmp_path / name
        code, cap = compare(['--a', str(CELL), '--move-machine', 'M0', '--x', '3.5', '--y', '10.0',
                             '--budget-seconds', '1', '--out', str(out)], capsys)
        assert code == 0, cap.err
        assert json.loads(cap.out)['B'] == 'VALIDATED'
        doc = json.loads((out / 'comparison.json').read_text())
        for label in ('A', 'B'):
            side = doc['sides'][label]
            assert side['validated'] is True and side['status'] == 'VALIDATED'
            assert side['plan']['path'] == label + '/plan.json' and (out / side['plan']['path']).exists()
            assert side['plan']['validation_status'] == 'SPATIOTEMPORAL_VALIDATED'
            assert (out / label / 'budget_selection.json').exists()
            assert all(side[m] is not None for m in METRICS)
            assert set(side['dock_waits']) == {d.id for d in load_instance(CELL).docks}
            assert any(b['certified'] is True for b in side['bounds'])
        assert doc['sides']['A']['source'] == 'file' and doc['sides']['A']['move'] is None
        assert doc['sides']['B']['move'] == dict(machine='M0', x=3.5, y=10.0, status='ACCEPTED', reasons=[])
        assert doc['sides']['A']['instance_hash'] != doc['sides']['B']['instance_hash']
        assert str(tmp_path) not in json.dumps(no_timing(doc))
        docs.append(no_timing(doc))
    assert docs[0] == docs[1]


def test_rejected_move_exit_3_null_metrics(tmp_path, capsys):
    out = tmp_path / 'out'
    code, cap = compare(['--a', str(CELL), '--move-machine', 'M2', '--x', '11.0', '--y', '11.0',
                         '--budget-seconds', '1', '--out', str(out)], capsys)
    assert code == 3, cap.err
    doc = json.loads((out / 'comparison.json').read_text())
    assert doc['sides']['A']['status'] == 'VALIDATED'
    b = doc['sides']['B']
    assert b['validated'] is False and b['status'] == 'NO_VALIDATED_PLAN' and b['reasons']
    assert b['plan'] is None and b['instance_hash'] is None and b['bounds'] == []
    assert all(b[m] is None for m in METRICS)
    assert b['move']['status'] == 'REJECTED' and 'ARM_REACH' in {r['code'] for r in b['move']['reasons']}
    assert not (out / 'B').exists()


@pytest.mark.parametrize('extra', [[], ['--b', str(CELL), '--move-machine', 'M0', '--x', '3.5', '--y', '10']])
def test_b_xor_move_machine_exit_2(tmp_path, capsys, extra):
    code, _ = compare(['--a', str(CELL), *extra, '--budget-seconds', '1', '--out', str(tmp_path / 'o')], capsys)
    assert code == 2 and not (tmp_path / 'o').exists()


def test_reused_out_exit_2(tmp_path, capsys):
    (tmp_path / 'old.txt').write_text('x')
    code, _ = compare(['--a', str(CELL), '--b', str(CELL), '--budget-seconds', '1', '--out', str(tmp_path)], capsys)
    assert code == 2 and not (tmp_path / 'comparison.json').exists()
