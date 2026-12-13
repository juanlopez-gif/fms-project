"""P12-T03: the spatial-portfolio budget is a work clock, so equal inputs give equal plans."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.routing import portfolio, work_budget


ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'
# Small enough to stop in the middle of the portfolio search on cell.
BUDGET = 2.0
EXCLUDED = {'runtime', 'build_runtime', 'metadata'}
_SOLVE = """
import json, sys
from pathlib import Path
from fms.domain.schemas import load_instance
from fms.routing import portfolio
plan = portfolio.solve(load_instance(Path(sys.argv[1])), root=Path(sys.argv[2]), max_seconds=float(sys.argv[3]),
                       max_iterations=3)
print(json.dumps(plan.model_dump(mode='json')))
"""


def _projection(plan):
    data = plan if isinstance(plan, dict) else plan.model_dump(mode='json')
    return {key: value for key, value in data.items() if key not in EXCLUDED}, data['metadata']


def _subprocess_plan(tmp_path, hashseed):
    env = dict(os.environ, PYTHONHASHSEED=str(hashseed), PYTHONPATH=str(ROOT / 'src'))
    out = subprocess.run([sys.executable, '-c', _SOLVE, str(CELL), str(tmp_path), str(BUDGET)],
                         cwd=tmp_path, env=env, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.fixture(scope='module')
def cell():
    return load_instance(CELL)


def test_budget_exhausted_mid_search_stops_at_the_same_point_in_process(cell, tmp_path):
    plans = [portfolio.solve(cell, root=tmp_path, max_seconds=BUDGET, max_iterations=3) for _ in range(2)]
    (first, meta), (second, other) = map(_projection, plans)
    assert plans[0].status == 'FEASIBLE'
    assert meta['stop_reason'] == other['stop_reason'] == 'BUDGET_EXHAUSTED'
    # More than one validated incumbent: the cut happens inside the search.
    assert len(meta['incumbent_history']) > 1
    assert first == second
    assert meta['budget_used_units'] == other['budget_used_units']
    assert meta['budget_type'] == 'deterministic' and meta['budget_unit'] == 'work_units'
    assert meta['wall_safety_cap_hit'] is False
    assert meta['budget_limit_units'] == BUDGET * work_budget.UNITS_PER_SECOND
    stages = [[row['stage'] for row in m['search_attempts']] for m in (meta, other)]
    assert stages[0] == stages[1]


def test_hash_seed_and_process_do_not_change_the_plan(cell, tmp_path):
    local, meta = _projection(portfolio.solve(cell, root=tmp_path, max_seconds=BUDGET, max_iterations=3))
    for hashseed in (1, 2):
        remote, other = _projection(_subprocess_plan(tmp_path, hashseed))
        assert remote == local
        assert other['stop_reason'] == meta['stop_reason']
        assert other['budget_used_units'] == meta['budget_used_units']


def test_zero_budget_is_deterministically_exhausted_without_search(cell, tmp_path):
    plans = [portfolio.solve(cell, root=tmp_path, max_seconds=0, max_iterations=3) for _ in range(2)]
    for plan in plans:
        assert plan.status == 'UNKNOWN'
        assert plan.metadata['stop_reason'] == 'BUDGET_EXHAUSTED'
        assert plan.metadata['search_attempts'] == [] and plan.metadata['incumbent_history'] == []
        assert plan.metadata['budget_type'] == 'deterministic'
        assert plan.metadata['budget_limit_units'] == 0
    assert _projection(plans[0])[0] == _projection(plans[1])[0]
    assert plans[0].metadata['budget_used_units'] == plans[1].metadata['budget_used_units']
