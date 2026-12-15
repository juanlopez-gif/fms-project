from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from fms.routing.work_budget import now as work_now
from fms.domain.schemas import Instance, load_instance
from fms.routing import decomposed, parallel
from fms.routing.parallel import solve
from fms.routing.parallel_timing import _contact_ticks, _forbidden_differences
from fms.simulation.spacetime_replay import verify_bundle

FIXTURE = Path(__file__).parents[2] / 'instances/tiny/parallel_two_jobs_d05.json'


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
        block, SimpleNamespace(segments=[crossing]), 0.2, -1, 1, work_now()+2,
    ) == {0}
    assert 1 in _forbidden_differences(
        block, SimpleNamespace(segments=[contact]), 0.2, -1, 1, work_now()+2,
    )
    assert _contact_ticks(first, (1, 1), 0.2) == (1, 0)


def test_zero_budget_is_unknown_without_fabricating_spatial_data():
    plan = solve(fixture(), max_seconds=0)
    assert plan.status == 'UNKNOWN'
    assert plan.best_bound is None and plan.objective is None and plan.gap is None
    assert not plan.actions and not plan.trajectories


@pytest.fixture(scope='module')
def cell_serial_seed():
    instance = load_instance(Path(__file__).parents[2] / 'instances/demo/cell_d05.yaml')
    serial = decomposed.solve(instance, max_seconds=30)
    assert serial.status == 'FEASIBLE'
    seed = {
        'actions': serial.metadata['iterations'][0]['candidate_actions'],
        'assignments': [assignment.model_dump(mode='json') for assignment in serial.assignments],
    }
    return instance, serial, seed


def _score_from_operations(plan):
    return (
        max(a.end for a in plan.actions if a.type == 'D_sink'),
        sum(s.end-s.start for s in plan.trajectories if s.type in {'MOVE', 'EMPTY_MOVE', 'TURN'}),
    )


def test_alternate_is_retained_when_deadline_expires_during_replay(cell_serial_seed, monkeypatch):
    instance, serial, seed = cell_serial_seed
    events = []
    now = [work_now()]
    monkeypatch.setattr(parallel, 'now', lambda: now[0])
    search = parallel._Search(instance, serial.code_snapshot, 100, events.append)
    assert search.evaluate(serial, 'cold_serial_seed', {})
    replayed = []

    def validate_and_expire(*args, **kwargs):
        replayed.append(args[1])
        certificate = verify_bundle(*args, **kwargs)
        now[0] = search.deadline
        return certificate

    def unexpected_repair(*args, **kwargs):
        pytest.fail('expired deadline must not start new repair')

    monkeypatch.setattr(parallel, 'verify_bundle', validate_and_expire)
    monkeypatch.setattr(search, 'repair', unexpected_repair)
    # Generate an actual rotated route. Only the time boundary is injected.
    search.try_template(None, 'rotated_vehicle_priority', seed, 3)
    assert search.available() == 0
    assert len(replayed) == 1
    assert _score_from_operations(replayed[0]) == (478, 356)
    assert _score_from_operations(serial) == (483, 358)
    result = search.finish('SEARCH_BUDGET_EXHAUSTED')
    assert _score_from_operations(result) == (478, 356)
    assert result.metadata['search_attempts'][-1]['retained'] is True
    assert result.metadata['search_attempts'][-1]['validation'] == 'SPATIOTEMPORAL_VALIDATED'
    assert [(event['objective'], event['movement']) for event in events] == [(483, 358), (478, 356)]
    assert result.metadata['incumbent_history'] == events
    assert verify_bundle(instance, result)['report']['executable']


def test_only_valid_alternates_seed_repair_without_replacing_better_incumbent(cell_serial_seed, monkeypatch):
    instance, serial, seed = cell_serial_seed
    data = decomposed._serial_refinement(instance, seed, work_now()+30, priority_offset=3)
    search = parallel._Search(instance, serial.code_snapshot, 100, None)
    best = search.to_plan({key: value for key, value in data.items() if key != 'graph_keys'})
    assert search.evaluate(best, 'initial', {})
    assert _score_from_operations(best) < _score_from_operations(serial)
    replay_scores = []
    repair_scores = []

    def recording_replay(*args, **kwargs):
        replay_scores.append(_score_from_operations(args[1]))
        return verify_bundle(*args, **kwargs)

    monkeypatch.setattr(parallel, 'verify_bundle', recording_replay)
    monkeypatch.setattr(search, 'repair', lambda plan, *args, **kwargs: repair_scores.append(_score_from_operations(plan)))
    search.try_template(None, 'valid_worse', seed, 0)
    search.try_template(None, 'valid_tie', seed, 3)
    assert replay_scores == [_score_from_operations(serial), _score_from_operations(best)]
    assert repair_scores == replay_scores
    assert search.incumbent is best
    assert all(attempt['retained'] is False for attempt in search.attempts[1:])

    damaged = deepcopy(data)
    movement = next(segment for segment in damaged['trajectories'] if segment['type'] == 'MOVE')
    movement['start_position'] = [0.0, 0.0]
    monkeypatch.setattr(decomposed, '_serial_refinement', lambda *args, **kwargs: damaged)
    search.try_template(None, 'corrupt_route', seed, 3)
    assert len(replay_scores) == 3
    assert len(repair_scores) == 2
    assert search.incumbent is best
    attempt = search.attempts[-1]
    assert attempt['validation'] == 'SPATIAL_INVALID'
    assert attempt['retained'] is False
    assert attempt['diagnostics']
