"""P15-T06a: plan_hash (metadata included) is reproducible across processes."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fms.routing.decomposed import seed_hash
from fms.validation.spacetime import plan_digest

ROOT = Path(__file__).resolve().parents[2]
CASES = [('spatial-portfolio', 'instances/perturbations/portable_cell_d05.json'),
         ('spatial-decomposed', 'instances/perturbations/portable_cell_d05.json')]


def _digest(profile, instance, out, hashseed):
    env = dict(os.environ, PYTHONHASHSEED=str(hashseed), PYTHONPATH=str(ROOT / 'src'))
    subprocess.run([sys.executable, '-m', 'fms.cli', 'solve', '--profile', profile, '--instance', str(ROOT / instance),
                    '--out', str(out), '--routing-seconds', '10'], cwd=out.parent, env=env,
                   capture_output=True, text=True, check=True)
    return plan_digest(json.loads((out / 'plan.json').read_text()))


@pytest.mark.parametrize('profile,instance', CASES)
def test_plan_hash_equal_across_processes(tmp_path, profile, instance):
    a = _digest(profile, instance, tmp_path / 'a', 0)
    b = _digest(profile, instance, tmp_path / 'b', 1)
    assert a == b


def _seed(runtime, build_runtime, end=5):
    return dict(actions=[dict(id='a', start=0, end=end)], assignments=[],
                metadata=dict(status='FEASIBLE', runtime=runtime, build_runtime=build_runtime))


def test_seed_hash_ignores_wall_time_but_not_content():
    base = _seed(0.1, 0.2)
    assert seed_hash(base) == seed_hash(_seed(9.9, 7.7))
    assert seed_hash(base) != seed_hash(_seed(0.1, 0.2, end=6))
    assert seed_hash(base) == seed_hash(copy.deepcopy(base))
