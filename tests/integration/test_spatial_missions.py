from pathlib import Path
from time import monotonic

import pytest

from fms.domain.schemas import load_instance
from fms.routing.mission_patterns import MissionPatterns
from fms.routing.parallel_missions import _IncumbentItineraries, _RouteTemplates, _itinerary, _nearby_orders, solve
from fms.simulation.spacetime_replay import verify_bundle


ROOT = Path(__file__).parents[2]


@pytest.fixture(scope='module')
def planner_cases():
    results = {}
    for name in ('interleaving', 'handoff', 'wait', 'bounded_buffer', 'interleaving_detour'):
        instance = load_instance(ROOT / 'instances/tiny' / f'mission_{name}.json')
        plan = solve(instance, root=ROOT, max_seconds=8, max_iterations=10)
        bundle = verify_bundle(instance, plan)
        assert bundle['report']['executable'], bundle['report']['diagnostics']
        assert plan.status == 'FEASIBLE' and plan.best_bound == 0
        assert not plan.lexicographic_optimal
        results[name] = instance, plan
    return results


def _interleaving(plan):
    missions = plan.vehicle_sequences[0].mission_ids
    assert missions[:3] == ['J0/mission/0', 'J1/mission/0', 'J0/mission/1']
    delivered = next(a for a in plan.actions if a.type == 'D' and a.job_id == 'J0')
    process = next(a for a in plan.actions if a.type == 'PROCESS' and a.job_id == 'J0')
    carries_b = next(a for a in plan.actions if a.type == 'MOVE' and a.mission_id == 'J1/mission/0')
    picks_a = next(a for a in plan.actions if a.type == 'C' and a.job_id == 'J0')
    assert delivered.vehicle_id == carries_b.vehicle_id == picks_a.vehicle_id == 'AMR0'
    assert delivered.end <= carries_b.start < carries_b.end <= picks_a.start
    assert max(process.start, carries_b.start) < min(process.end, carries_b.end)


def test_one_carrier_interleaves_during_processing_and_resumes_incumbent(planner_cases):
    instance, plan = planner_cases['interleaving']
    _interleaving(plan)
    assert plan.objective == 42
    resumed = solve(instance, root=ROOT, max_seconds=0, warm_start=plan)
    assert (resumed.objective, resumed.movement_objective) == (plan.objective, plan.movement_objective)
    assert verify_bundle(instance, resumed)['report']['executable']


def test_one_piece_is_delivered_by_two_carriers(planner_cases):
    instance, plan = planner_cases['handoff']
    assert [s.mission_ids for s in plan.vehicle_sequences] == [['J0/mission/0'], ['J0/mission/1']]
    first_unload = next(a for a in plan.actions if a.type == 'D')
    process = next(a for a in plan.actions if a.type == 'PROCESS')
    second_pickup = next(a for a in plan.actions if a.type == 'C')
    assert first_unload.vehicle_id == 'AMR0' and second_pickup.vehicle_id == 'AMR1'
    assert first_unload.end <= process.start < process.end <= second_pickup.start
    assert plan.objective == 31
    corrupted = plan.model_dump(mode='json')
    load = next(a for a in corrupted['actions'] if a['id'] == second_pickup.id)
    load['vehicle_id'] = 'AMR0'
    assert not verify_bundle(instance, corrupted)['report']['executable']


def test_vehicle_waits_when_handoff_costs_more(planner_cases):
    _, plan = planner_cases['wait']
    assert (plan.objective, plan.movement_objective) == (10, 6)
    assert [s.mission_ids for s in plan.vehicle_sequences] == [['J0/mission/0', 'J0/mission/1'], []]
    process = next(a for a in plan.actions if a.type == 'PROCESS')
    assert any(v.type == 'WAIT' and v.vehicle_id == 'AMR0' and v.start <= process.start and v.end >= process.end
               for v in plan.vehicle_timeline)


def test_interleaving_keeps_single_capacity_buffer_reservations(planner_cases):
    instance, plan = planner_cases['bounded_buffer']
    _interleaving(plan)
    for buffer in instance.buffers:
        stays = [r for r in plan.resource_reservations if r.kind == 'buffer' and r.resource_id == buffer.id]
        assert all(sum(s.start <= point < s.end for s in stays) <= buffer.capacity
                   for point in {r.start for r in stays})


def test_interleaving_detours_around_permanently_idle_vehicle(planner_cases):
    instance, plan = planner_cases['interleaving_detour']
    _interleaving(plan)
    load = next(a for a in plan.actions if a.type == 'MOVE' and a.mission_id == 'J0/mission/0')
    translation = [s for s in plan.trajectories if s.action_id == load.id and s.type == 'MOVE']
    assert len(translation) >= 2
    assert any(s.end_position[1] != 1.0 for s in translation)
    holds = [s for s in plan.trajectories if s.vehicle_id == 'blocker']
    assert len(holds) == 1 and holds[0].type == 'WAIT' and holds[0].end == instance.horizon
    assert holds[0].start_position == holds[0].end_position == [2.0, 1.0]


def test_nearby_mission_insertion_preserves_idle_trajectory_and_reuses_paths(planner_cases):
    instance, plan = planner_cases['interleaving_detour']
    raw = plan.model_dump(mode='json')
    patterns = MissionPatterns(instance, raw['actions'])
    start = patterns.from_plan(plan)
    old = _IncumbentItineraries(raw, patterns)
    deadline = monotonic() + 3.0
    choices = _nearby_orders(patterns, start, deadline, 4)
    assert choices and all(choice[2] == 'insertion' for choice in choices)
    template = _itinerary(patterns, choices[0][0], raw['actions'], raw['assignments'],
                          _RouteTemplates(instance), deadline, incumbent=old)
    untouched = [segment for segment in raw['trajectories'] if segment['vehicle_id'] == 'blocker']
    assert [segment for segment in template['trajectories'] if segment['vehicle_id'] == 'blocker'] == untouched
    assert old.hits > 0
    assert len({row['id'] for row in template['vehicle_timeline']}) == len(template['vehicle_timeline'])
