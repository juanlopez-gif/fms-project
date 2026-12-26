"""fms compare --html end to end on cell_d05 (P16-T05)."""
import json
import re
from pathlib import Path

from fms.cli import main

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'


def run(out, move, capsys, html=True):
    machine, x, y = move
    args = ['--root', str(ROOT), 'compare', '--a', str(CELL), '--move-machine', machine, '--x', x, '--y', y,
            '--budget-seconds', '1', '--out', str(out)] + (['--html'] if html else [])
    code = main(args)
    return code, capsys.readouterr()


def files(out):
    return {str(p.relative_to(out)) for p in out.rglob('*') if p.is_file()}


def test_accepted_move_writes_html_and_json_unchanged(tmp_path, capsys):
    code, _ = run(tmp_path / 'plain', ('M0', '3.5', '10.0'), capsys, html=False)
    assert code == 0 and not (tmp_path / 'plain' / 'comparison.html').exists()
    code, cap = run(tmp_path / 'html', ('M0', '3.5', '10.0'), capsys)
    assert code == 0, cap.err
    out = tmp_path / 'html'
    assert files(out) - files(tmp_path / 'plain') == {'comparison.html'}
    strip = lambda p: {k: v for k, v in json.loads((p / 'comparison.json').read_text()).items() if k != 'timing'}
    assert strip(out) == strip(tmp_path / 'plain')
    doc = json.loads((out / 'comparison.json').read_text())
    page = (out / 'comparison.html').read_text(encoding='utf-8')
    assert 'data-verdict="%s"' % doc['verdict']['verdict'] in page
    a, b = page.index('data-animation="A"'), page.index('data-animation="B"')
    for label, seg, other in (('A', page[a:b], page[b:]), ('B', page[b:], page[a:b])):
        plan_hash = doc['sides'][label]['plan']['plan_hash']
        assert plan_hash in seg and plan_hash not in other
    assert not re.search(r'(src|href)="(?!#|data:)', page)


def test_rejected_move_exit_3_html_without_numbers(tmp_path, capsys):
    code, cap = run(tmp_path / 'out', ('M2', '11.0', '11.0'), capsys)
    assert code == 3, cap.err
    page = (tmp_path / 'out' / 'comparison.html').read_text(encoding='utf-8')
    doc = json.loads((tmp_path / 'out' / 'comparison.json').read_text())
    assert 'data-verdict="NOT_COMPARABLE"' in page
    assert doc['sides']['B']['reasons'][0].split(':')[0] in page
    assert page.count('<iframe') == 1
    assert re.search(r'data-side="B" data-metric="last_delivery_ticks">n/a<', page)
