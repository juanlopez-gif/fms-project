"""Tests de tools/p15_reference/compare.py con resúmenes sintéticos."""
import csv
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'tools' / 'p15_reference' / 'compare.py'
COLS = ['instance_path', 'budget_seconds', 'status_counts', 'first_valid_wall_seconds_median',
        'makespan_best', 'best_bound', 'bound_method', 'peak_rss_kib_max']


def _write(path, rows):
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(COLS)
        for inst, budget, mk, bb in rows:
            w.writerow([inst, budget, 'FEASIBLE=3', '1.000', mk, bb, 'm' if bb else '', '100'])


def _run(tmp_path, base, ref, out='out'):
    b, r = tmp_path / 'b.csv', tmp_path / 'r.csv'
    _write(b, base)
    _write(r, ref)
    p = subprocess.run([sys.executable, str(SCRIPT), '--baseline', str(b), '--reference', str(r),
                        '--out', str(tmp_path / out)], capture_output=True, text=True)
    return p, tmp_path / out


def _rows(out):
    with open(out / 'comparison.csv', newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def test_verdicts(tmp_path):
    # (instancia, presupuesto, makespan, cota)
    base = [('a', '30', '10', '5'), ('b', '30', '10', '5'), ('c', '30', '10', '5'), ('d', '30', '', ''),
            ('e', '30', '10', '5'), ('f', '30', '', ''), ('g', '30', '', '')]
    ref = [('a', '30', '8', '7'), ('b', '30', '12', '3'), ('c', '30', '10', '5'), ('d', '30', '9', '4'),
           ('e', '30', '', ''), ('f', '30', '', ''), ('g', '30', '', '')]
    p, out = _run(tmp_path, base, ref)
    assert p.returncode == 0, p.stderr
    rows = {r['instance_path']: r for r in _rows(out)}
    assert (rows['a']['plan_verdict'], rows['a']['bound_verdict']) == ('REFERENCE_BETTER', 'REFERENCE_BETTER')
    assert (rows['b']['plan_verdict'], rows['b']['bound_verdict']) == ('REFERENCE_WORSE', 'REFERENCE_WORSE')
    assert (rows['c']['plan_verdict'], rows['c']['bound_verdict']) == ('EQUAL', 'EQUAL')
    assert (rows['d']['plan_verdict'], rows['d']['bound_verdict']) == ('REFERENCE_ONLY', 'REFERENCE_ONLY')
    assert (rows['e']['plan_verdict'], rows['e']['bound_verdict']) == ('REFERENCE_NO_PLAN', 'REFERENCE_NO_BOUND')
    assert (rows['f']['plan_verdict'], rows['f']['bound_verdict']) == ('NO_PLAN_BOTH', 'NO_BOUND_BOTH')
    assert 'PARED' in (out / 'comparison.md').read_text(encoding='utf-8')


def test_deterministic(tmp_path):
    base = [('a', '30', '10', '5'), ('b', '30', '', '')]
    ref = [('b', '30', '9', '4'), ('a', '30', '8', '7')]
    p1, o1 = _run(tmp_path, base, ref, 'o1')
    p2, o2 = _run(tmp_path, base, ref, 'o2')
    assert p1.returncode == 0 and p2.returncode == 0
    for f in ('comparison.csv', 'comparison.md'):
        assert (o1 / f).read_bytes() == (o2 / f).read_bytes()
    assert [r['instance_path'] for r in _rows(o1)] == ['b', 'a']


def test_different_cases_fail(tmp_path):
    p, _ = _run(tmp_path, [('a', '30', '10', '5')], [('a', '300', '10', '5')])
    assert p.returncode != 0
    p, _ = _run(tmp_path, [('a', '30', '10', '5'), ('b', '30', '1', '1')], [('a', '30', '10', '5')], 'o2')
    assert p.returncode != 0
