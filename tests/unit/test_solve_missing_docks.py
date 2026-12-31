import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_solve_spatial_portfolio_p1_alternatives_declara_unsupported(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    out = tmp_path / 'out'
    r = subprocess.run([sys.executable, '-m', 'fms.cli', '--root', str(tmp_path), 'solve', '--profile', 'spatial-portfolio',
                        '--portfolio-strategy', 'portfolio', '--instance', str(ROOT / 'instances/tiny/p1_alternatives.yaml'),
                        '--out', str(out)], capture_output=True, text=True, env=env, cwd=str(ROOT))
    text = r.stdout + r.stderr
    assert 'KeyError' not in text
    assert 'UNSUPPORTED' in text
    assert 'source' in text and 'sink' in text
    assert r.returncode != 0
    assert not list(tmp_path.rglob('plan.json'))
