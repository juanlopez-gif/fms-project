"""Pruebas de tools/p15_baseline/summarize.py con datos sintéticos."""
import csv
import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / 'tools' / 'p15_baseline' / 'summarize.py'
INST = 'instances/x.yaml'


def _row(run_id, seed, status, executable, makespan, curve, **kw):
    row = {'run_id': run_id, 'instance_path': INST, 'seed': seed, 'budget_wall_seconds': 30,
           'status': status, 'executable': executable, 'makespan': makespan,
           'first_valid_wall_seconds': curve[0]['wall_seconds'] if curve else None,
           'best_bound': 8, 'bound_method': 'm', 'budget_used_units': 100, 'budget_limit_units': 1000,
           'peak_rss_kib': 5, 'curve': curve}
    row.update(kw)
    return row


def _write(tmp_path, rows):
    p = tmp_path / 'runs.jsonl'
    p.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    return p


def _run(runs, out):
    subprocess.run([sys.executable, str(TOOL), '--runs', str(runs), '--out', str(out)], check=True)


def _rows():
    return [
        _row('a', 0, 'FEASIBLE', True, 10, [{'wall_seconds': 0.5, 'makespan': 12}, {'wall_seconds': 1.5, 'makespan': 10}]),
        _row('b', 1, 'FEASIBLE', True, 11, [{'wall_seconds': 0.25, 'makespan': 11}]),
        _row('c', 2, 'ERROR', False, None, [], best_bound=None, bound_method=None,
             budget_used_units=None, budget_limit_units=None, first_valid_wall_seconds=None),
    ]


def test_summary_error_row_and_even_median(tmp_path):
    out = tmp_path / 'out'
    _run(_write(tmp_path, _rows()), out)
    with open(out / 'summary.csv', newline='') as fh:
        data = list(csv.DictReader(fh))
    assert len(data) == 1
    r = data[0]
    assert r['status_counts'] == 'ERROR=1;FEASIBLE=2'
    assert (r['runs'], r['executable_runs']) == ('3', '2')
    assert r['makespan_median'] == '10.500'
    assert (r['makespan_best'], r['makespan_worst']) == ('10', '11')
    assert r['first_valid_wall_seconds_median'] == '0.375'
    assert r['best_bound'] == '8' and r['bound_method'] == 'm'
    assert r['gap_best'] == '0.2000'
    assert r['budget_used_units_median'] == '100.000' and r['budget_limit_units'] == '1000'


def test_deterministic_bytes(tmp_path):
    runs = _write(tmp_path, _rows())
    _run(runs, tmp_path / 'o1')
    _run(runs, tmp_path / 'o2')
    for name in ('summary.csv', 'curves.csv', 'summary.md'):
        assert (tmp_path / 'o1' / name).read_bytes() == (tmp_path / 'o2' / name).read_bytes()


def test_curves_one_row_per_point(tmp_path):
    out = tmp_path / 'out'
    _run(_write(tmp_path, _rows()), out)
    with open(out / 'curves.csv', newline='') as fh:
        data = list(csv.DictReader(fh))
    assert [(d['run_id'], d['point']) for d in data] == [('a', '0'), ('a', '1'), ('b', '0')]
    assert data[0]['wall_seconds'] == '0.5' and data[1]['makespan'] == '10'
