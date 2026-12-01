from pathlib import Path
from time import monotonic
from types import SimpleNamespace

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.routing.parallel import solve
from fms.routing.parallel_timing import _contact_ticks, _forbidden_differences
from fms.simulation.spacetime_replay import verify_bundle

FIXTURE = Path(__file__).parents[1] / 'fixtures' / 'parallel_two_jobs.json'


def fixture(horizon=100):
    instance = load_instance(FIXTURE)
    return Instance.model_validate({**instance.model_dump(), 'horizon': horizon})


def test_extended_template_never_publishes_a_longer_horizon():
    instance = fixture(horizon=50)
    # Two 20-tick processes and twelve mutually chained one-tick transfers
    # already need 52 ticks if the two jobs never overlap.
    plan = solve(instance, max_seconds=30, neighborhoods=False)
    assert plan.status == 'FEASIBLE'
    assert plan.objective <= 50
    assert plan.horizon == 50
    assert plan.instance_hash == instance.content_hash()
    assert verify_bundle(instance, plan)['report']['executable']
    assert plan.metadata['incumbent_history'][0]['stage'] == 'retime_extended_template_to_original_horizon'
    assert plan.metadata['search_attempts'][1]['original_horizon'] == 50
    assert plan.metadata['search_attempts'][1]['template_horizon'] > 50
    processes = [a for a in plan.actions if a.type == 'PROCESS']
    assert max(a.start for a in processes) < min(a.end for a in processes)
    assert not plan.lexicographic_optimal and plan.best_bound == 0


def test_local_event_repair_never_loses_validated_incumbent():
    instance = fixture()
    events = []
    plan = solve(instance, max_seconds=30, max_iterations=2, progress=events.append)
    assert plan.status == 'FEASIBLE'
    scores = [(event['objective'], event['movement']) for event in events]
    assert all(a > b for a, b in zip(scores, scores[1:]))
    assert scores[-1] == (plan.objective, plan.movement_objective)
    assert any(a['stage'] == 'local_event_repair' for a in plan.metadata['search_attempts'])
    assert verify_bundle(instance, plan)['report']['executable']
    retained = solve(instance, max_seconds=1, warm_start=plan, neighborhoods=False)
    assert (retained.objective, retained.movement_objective) <= scores[-1]
    with pytest.raises(ValueError, match='exact instance'):
        solve(fixture(horizon=51), max_seconds=2, warm_start=plan)


def test_block_collision_filter_keeps_between_tick_and_closed_boundary():
    first = {'start': 0, 'end': 1, 'start_position': (0, 1), 'end_position': (2, 1)}
    crossing = {'start': 0, 'end': 1, 'start_position': (1, 0), 'end_position': (1, 2)}
    contact = {'start': 0, 'end': 1, 'start_position': (2, 1), 'end_position': (3, 2)}
    block = SimpleNamespace(segments=[first])
    assert _forbidden_differences(
        block, SimpleNamespace(segments=[crossing]), 0.2, -1, 1, monotonic()+2,
    ) == {0}
    assert 1 in _forbidden_differences(
        block, SimpleNamespace(segments=[contact]), 0.2, -1, 1, monotonic()+2,
    )
    assert _contact_ticks(first, (1, 1), 0.2) == (1, 0)


def test_zero_budget_is_unknown_without_fabricating_spatial_data():
    plan = solve(fixture(), max_seconds=0)
    assert plan.status == 'UNKNOWN'
    assert plan.best_bound is None and plan.objective is None and plan.gap is None
    assert not plan.actions and not plan.trajectories
