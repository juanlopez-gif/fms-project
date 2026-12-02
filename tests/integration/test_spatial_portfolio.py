"""Portfolio resume semantics, route evidence and certificate boundaries."""

from pathlib import Path

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.domain.spatial_solution import PORTFOLIO_SEARCH_METHOD, SpatialSolution
from fms.routing import portfolio
from fms.simulation.spacetime_replay import verify_bundle


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope='module')
def blocked_problem():
    instance = load_instance(ROOT / 'instances/tiny/parallel_static_blocker.json')
    plan = portfolio.solve(instance, root=ROOT, max_seconds=8, max_iterations=3)
    assert plan.status == 'FEASIBLE'
    assert verify_bundle(instance, plan)['report']['executable']
    return instance, plan


def test_static_blocker_stays_occupied_and_route_detours(blocked_problem):
    instance, plan = blocked_problem
    assert plan.method == PORTFOLIO_SEARCH_METHOD
    assert (plan.objective, plan.movement_objective) == (14, 6)
    move = next(a for a in plan.actions if a.type == 'MOVE')
    data = [s for s in plan.trajectories if s.action_id == move.id]
    assert len(data) > 1
    idle = next(v for v in instance.vehicles if v.id != move.vehicle_id)
    keepout = [s for s in plan.trajectories if s.vehicle_id == idle.id]
    assert len(keepout) == 1 and keepout[0].start == 0 and keepout[0].end == instance.horizon
    assert list(keepout[0].start_position) == list(keepout[0].end_position) == list(idle.initial_position)
    assert not plan.lexicographic_optimal and plan.best_bound == 0


def test_zero_improvement_budget_retains_authenticated_checkpoint(blocked_problem):
    instance, saved = blocked_problem
    progress = []
    resumed = portfolio.solve(instance, root=ROOT, max_seconds=0, warm_start=saved, progress=progress.append)
    assert (resumed.objective, resumed.movement_objective) == (saved.objective, saved.movement_objective)
    assert progress[0]['stage'] == 'explicit_warm_start'
    assert verify_bundle(instance, resumed)['report']['executable']
    changed = Instance.model_validate({**instance.model_dump(), 'horizon': instance.horizon+1})
    with pytest.raises(ValueError, match='exact instance'):
        portfolio.solve(changed, root=ROOT, max_seconds=0, warm_start=saved)
    with pytest.raises(ValueError, match='cannot inherit optimization certificates'):
        SpatialSolution.model_validate({**resumed.model_dump(), 'status': 'OPTIMAL',
                                        'best_bound': resumed.objective, 'gap': 0})
