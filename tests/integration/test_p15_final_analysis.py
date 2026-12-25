"""Pruebas de tools/p15_final/analyze.py con filas sintéticas (P15-T12c)."""
import csv
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'tools' / 'p15_final' / 'analyze.py'


def _row(inst, seed, budget, makespan, bound=None, method=None, executable=True, final=False, first=0.5):
    r = {'instance_path': inst, 'seed': seed, 'budget_wall_seconds': budget,
         'run_id': f'{inst}__s{seed}__b{budget}', 'executable': executable,
         'makespan': makespan if executable else None, 'status': 'FEASIBLE' if executable else 'ERROR',
         'best_bound': bound, 'bound_method': method, 'first_valid_wall_seconds': first if executable else None}
    if final:
        r['certified_lower_bound'] = bound
        r['certified_bound_name'] = method
    return r


def _write(path, rows):
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')


def _run(tmp_path, base, final, name='out'):
    b, f, o = tmp_path / 'b.jsonl', tmp_path / 'f.jsonl', tmp_path / name
    _write(b, base)
    _write(f, final)
    subprocess.run([sys.executable, str(SCRIPT), '--baseline', str(b), '--final', str(f), '--out', str(o)],
                   check=True, capture_output=True, text=True)
    return o


def _pairs(out):
    with open(out / 'pairs.csv', newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def test_outcomes_d_and_gaps(tmp_path):
    base = [_row('a', 0, 300, 100, 20, 'rel'), _row('b', 0, 300, 100, 20, 'rel'),
            _row('c', 0, 300, 100, 20, 'rel'), _row('d', 0, 300, 0, executable=False),
            _row('e', 0, 300, 0, executable=False), _row('x', 0, 300, 50, 10, 'rel')]
    final = [_row('a', 0, 300, 80, 40, 'jc', final=True), _row('b', 0, 300, 120, 40, 'jc', final=True),
             _row('c', 0, 300, 100, 40, 'jc', final=True), _row('d', 0, 300, 90, 30, 'jc', final=True),
             _row('e', 0, 300, 0, executable=False, final=True)]
    rows = {r['instance_path']: r for r in _pairs(_run(tmp_path, base, final))}
    assert set(rows) == {'a', 'b', 'c', 'd', 'e'}  # 'x' sin par: no se escribe
    assert [rows[k]['outcome'] for k in 'abcde'] == ['WIN', 'LOSS', 'TIE', 'WIN', 'NO_CASE']
    assert rows['a']['d'] == '0.200000' and rows['b']['d'] == '-0.200000'
    assert rows['a']['baseline_gap'] == '0.800000' and rows['a']['final_gap'] == '0.500000'
    assert rows['a']['gap_diff'] == '0.300000' and rows['a']['baseline_gap_certified'] == '0.600000'
    assert rows['d']['baseline_makespan'] == '' and rows['d']['d'] == '' and rows['d']['gap_diff'] == ''
    assert rows['e']['final_bound'] == '' and rows['e']['final_bound_method'] == ''
    eff = json.loads((tmp_path / 'out' / 'effects.json').read_text(encoding='utf-8'))
    assert eff['pairs'] == 5 and eff['missing_pairs'] == 1


def test_deterministic_bytes(tmp_path):
    base = [_row(f'i{k}', s, 300, 100 + k, 10, 'rel') for k in range(5) for s in range(3)]
    final = [_row(f'i{k}', s, 300, 100 + k - (s % 2), 20, 'jc', final=True) for k in range(5) for s in range(3)]
    o1 = _run(tmp_path, base, final, 'o1')
    o2 = _run(tmp_path, base, final, 'o2')
    for n in ('pairs.csv', 'effects.json', 'analysis.md'):
        assert (o1 / n).read_bytes() == (o2 / n).read_bytes()


def test_verdicts(tmp_path):
    def build(n, wins):
        base = [_row(f'i{k}', 0, 300, 100, 10, 'rel') for k in range(n)]
        final = [_row(f'i{k}', 0, 300, 90 if k < wins else 100, 5, 'jc', final=True) for k in range(n)]
        return base, final
    eff = json.loads((_run(tmp_path, *build(15, 12), 'big') / 'effects.json').read_text(encoding='utf-8'))
    assert eff['H15-1']['cases'] == 15 and eff['H15-1']['wins'] == 12 and eff['H15-1']['verdict'] == 'POSITIVE'
    eff = json.loads((_run(tmp_path, *build(11, 11), 'small') / 'effects.json').read_text(encoding='utf-8'))
    assert eff['H15-1']['cases'] == 11 and eff['H15-1']['verdict'] == 'INCONCLUSIVE'
    assert eff['H15-2']['verdict'] == 'INCONCLUSIVE'
