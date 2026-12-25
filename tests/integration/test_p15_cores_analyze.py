"""P15-T11: tools/p15_cores/analyze.py sobre brazos sintéticos."""
import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / 'tools' / 'p15_cores' / 'analyze.py'
ARMS = {'p1w4': 1, 'p2w2': 2, 'p4w1': 4}
STEMS = ('a', 'b')


def _write(base, arm, d, rows, wall):
    dd = base / arm / d
    dd.mkdir(parents=True)
    (dd / 'runs.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    (dd / 'manifest.json').write_text(json.dumps({
        'processes': ARMS[arm], 'started': '2026-12-25T10:00:00',
        'finished': f'2026-12-25T10:{wall // 60:02d}:{wall % 60:02d}'}))


def _row(stem, makespan):
    return {'run_id': f'{stem}__s0__b30', 'status': 'FEASIBLE', 'executable': True, 'makespan': makespan,
            'budget_used_units': 100, 'peak_rss_kib': 1000}


def _build(base, walls, spans=None, nondet=()):
    spans = spans or {}
    for arm in ARMS:
        rows = [_row(s, spans.get(arm, 10)) for s in STEMS]
        _write(base, arm, 'main', rows, walls[arm])
        rep = [dict(r, makespan=r['makespan'] + 1) if arm in nondet else r for r in rows]
        _write(base, arm, 'repeat_s0', rep, walls[arm])


def _run(res, out):
    return subprocess.run([sys.executable, '-I', str(TOOL), '--results', str(res), '--out', str(out)],
                          capture_output=True, text=True)


def test_nondeterministic_arm_is_not_eligible(tmp_path):
    res = tmp_path / 'res'
    _build(res, {'p1w4': 60, 'p2w2': 90, 'p4w1': 120}, nondet=('p1w4',))
    assert _run(res, tmp_path / 'out').returncode == 0
    s = json.loads((tmp_path / 'out' / 'summary.json').read_text())
    assert s['arms']['p1w4']['deterministic'] is False and s['arms']['p1w4']['eligible'] is False
    assert s['recommended'] == 'p2w2' and s['verdict'] == 'NEGATIVE'
    md = (tmp_path / 'out' / 'summary.md').read_text()
    assert 'recommended: p2w2' in md and 'H-T11: NEGATIVE' in md


def test_positive_when_reference_is_fastest_and_bytes_are_stable(tmp_path):
    res = tmp_path / 'res'
    _build(res, {'p1w4': 120, 'p2w2': 90, 'p4w1': 60}, spans={'p1w4': 12})
    assert _run(res, tmp_path / 'o1').returncode == 0 and _run(res, tmp_path / 'o2').returncode == 0
    for n in ('summary.json', 'summary.md'):
        assert (tmp_path / 'o1' / n).read_bytes() == (tmp_path / 'o2' / n).read_bytes()
    s = json.loads((tmp_path / 'o1' / 'summary.json').read_text())
    assert s['recommended'] == 'p4w1' and s['verdict'] == 'POSITIVE'
    assert s['arms']['p1w4']['eligible'] is False  # +20 % de makespan > 0,02


def test_missing_arm_fails(tmp_path):
    res = tmp_path / 'res'
    _build(res, {'p1w4': 60, 'p2w2': 90, 'p4w1': 120})
    (res / 'p2w2' / 'main' / 'manifest.json').unlink()
    done = _run(res, tmp_path / 'out')
    assert done.returncode != 0
