"""Projection and scope regressions for the ordered-mission lower bound."""

from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.routing import mission_bounds, mission_dock_bounds
from fms.routing.graph import build_graph
from fms.routing.mission_work import minimum_assignment
from fms.routing.parallel_bounds import EXACT_PROOF_VERSION, exact_kinematic_bound
from fms.routing.spacetime_model import solve
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime_enumeration import enumerate_joint


ROOT = Path(__file__).parents[2]


def tiny():
    return load_instance(ROOT / "instances/tiny/p6_joint_d05.json").model_dump()


def test_predecessor_matching_respects_uniqueness_with_a_checkable_dual():
    # Both missions prefer the first root. Either the second root or a
    # predecessor mission must serve one of them.
    costs = [[0, 3, None], [0, 4, 2]]
    minimum, columns, row_dual, column_dual = minimum_assignment(costs)
    assert minimum == 2 and columns == [0, 2]
    assert sum(row_dual) + sum(column_dual) == minimum
    assert all(value <= 0 for value in column_dual)
    assert all(row_dual[i] + column_dual[j] <= cost
               for i, row in enumerate(costs) for j, cost in enumerate(row) if cost is not None)


@pytest.fixture(scope="module")
def initial_approach():
    raw = tiny()
    raw["solver_config"]["max_time_seconds"] = 1.
    raw["parking_slots"][0]["position"] = [2., 1.]
    vehicle = raw["vehicles"][0]
    vehicle.update(initial_position=[2., 1.], initial_location_ref={"kind": "parking", "id": "park0"})
    instance = Instance.model_validate(raw)
    graphs = {vehicle.id: build_graph(instance, vehicle) for vehicle in instance.vehicles}
    plan = solve(instance, graphs=graphs, root=ROOT)
    assert verify_bundle(instance, plan)["report"]["executable"]
    return instance, graphs, plan


def test_initial_approach_closes_the_gap_against_the_finite_oracle(initial_approach):
    instance, graphs, plan = initial_approach
    oracle = enumerate_joint(instance, graphs, max_seconds=8.)
    assert oracle["exhaustive"] and oracle["objective"] == plan.objective == 13
    assert (oracle["secondary_objective"], plan.movement_objective) == (5, 5)
    old = exact_kinematic_bound(instance, max_seconds=0.)
    assert old["lower_bound_ticks"] == 12
    bound = mission_bounds.ordered_mission_bound(instance, root=ROOT, max_seconds=2.)
    assert bound["lower_bound_ticks"] == 13
    assert bound["solver"]["status"] == "OPTIMAL"
    gap = mission_bounds.gap_against_exact_mission_plan(instance, bound, plan)
    assert gap["status"] == "primary_optimum_proven" and gap["gap_ticks"] == 0
    assert gap["exact_mission_witness"]["checked_initial_approaches"] == 1
    assert gap["exact_mission_witness"]["checked_successors"] == 1
    with pytest.raises(ValueError, match="proof scope"):
        mission_bounds.gap_against_exact_mission_plan(instance, dict(bound, proof_version=EXACT_PROOF_VERSION), plan)


def test_empty_speed_violation_within_nominal_tolerance_has_no_exact_gap(initial_approach):
    instance, _, plan = initial_approach
    modified = plan.model_dump()
    route = modified["trajectories"]
    index, segment = next((i, item) for i, item in enumerate(route) if item["type"] == "EMPTY_MOVE")
    first, second = deepcopy(segment), deepcopy(segment)
    mid_tick = (segment["start"] + segment["end"]) / 2
    mid_pos = [(a + b) / 2 for a, b in zip(segment["start_position"], segment["end_position"])]
    mid_pos[0] -= 1e-9
    first.update(end=mid_tick, end_position=mid_pos)
    second.update(start=mid_tick, start_position=mid_pos)
    route[index:index + 1] = [first, second]
    assert verify_bundle(instance, modified)["report"]["executable"]

    bound = mission_bounds.ordered_mission_bound(instance, max_seconds=0.)
    gap = mission_bounds.gap_against_exact_mission_plan(instance, bound, modified)
    witness = gap["exact_mission_witness"]
    assert witness["loaded_witness"]["valid"]
    assert gap["status"] == "scope_unverified" and gap["gap"] is None
    assert "exact translation exceeds speed" in witness["violations"][0]
    closed = mission_dock_bounds.closed_dock_bound(instance, max_seconds=0.)
    comparison = mission_dock_bounds.gap_against_exact_closed_dock_plan(instance, closed, modified)
    assert comparison["status"] == "scope_unverified" and comparison["gap"] is None
    assert comparison["exact_closed_dock_witness"]["ordered_mission_witness"] == witness


def test_closed_dock_profile_matches_tiny_exact_witness(initial_approach):
    instance, _, plan = initial_approach
    closed = mission_dock_bounds.closed_dock_bound(instance, root=ROOT, max_seconds=1.5)
    result = mission_dock_bounds.gap_against_exact_closed_dock_plan(instance, closed, plan)
    assert closed["lower_bound_ticks"] == plan.objective == 13
    assert closed["components"]["closed_docks"]["minimum_separation_ticks"] == 1
    assert result["status"] == "primary_optimum_proven"
    assert result["exact_closed_dock_witness"]["checked_service_endpoints"] == 8
    assert result["exact_closed_dock_witness"]["plan_hash"]
    with pytest.raises(ValueError, match="proof scope"):
        mission_bounds.gap_against_exact_mission_plan(instance, closed, plan)


def test_closed_dock_witness_checks_the_exact_end_pose_without_rounding(initial_approach):
    instance, _, plan = initial_approach
    raw = plan.model_dump()
    paths = {vehicle.id: chain for vehicle, chain in mission_bounds._exact_paths(instance, raw["trajectories"])}
    source = next(action for action in raw["actions"] if action["type"] == "C_source")
    vehicle = source["vehicle_id"]
    chain = paths[vehicle]
    index = next(i for i, segment in enumerate(chain) if segment[1] == source["end"])
    start, end, before, after = chain[index]
    delta = Fraction(1, 10**9)
    chain[index] = (start, end, before, (after[0] + delta, after[1]))
    assert mission_bounds._position_at(chain, [segment[1] for segment in chain], start) == before
    with pytest.raises(ValueError, match=rf"center differs from dock .* at exact tick {end}"):
        mission_dock_bounds._service_anchors(instance, raw, paths)


def test_exact_disk_sweep_detects_collision_between_integer_ticks():
    raw = tiny()
    left = raw["vehicles"][0]
    right = deepcopy(left)
    right["id"] = "second"
    raw["vehicles"].append(right)
    instance = Instance.model_validate(raw)
    paths = {
        left["id"]: [(Fraction(0), Fraction(3), (Fraction(1), Fraction(3)), (Fraction(4), Fraction(3)))],
        right["id"]: [(Fraction(0), Fraction(3), (Fraction(5, 2), Fraction(3, 2)), (Fraction(5, 2), Fraction(9, 2)))],
    }
    with pytest.raises(ValueError, match=r"closed disks intersect at tick 3/2"):
        mission_dock_bounds._check_disks(instance, paths)


def test_two_jobs_pay_the_minimum_empty_successor_work():
    raw = tiny()
    raw["horizon"] = 30
    second = deepcopy(raw["jobs"][0])
    second["id"] = "second"
    second["operations"][0]["id"] = "second-operation"
    raw["jobs"].append(second)
    instance = Instance.model_validate(raw)
    matching = mission_bounds.ordered_mission_bound(instance, max_seconds=0.)
    assert matching["components"]["fleet_matching"]["makespan_floor"] == 20
    assert matching["lower_bound_ticks"] == 20 and not matching["solver"]["invoked"]
    old = exact_kinematic_bound(instance, root=ROOT, max_seconds=1.5)
    bound = mission_bounds.ordered_mission_bound(instance, root=ROOT, max_seconds=1.5)
    assert old["solver"]["status"] == bound["solver"]["status"] == "OPTIMAL"
    # Four missions have sixteen occupied ticks. The loaded translations
    # advance a total of eight metres with a net four metres from initial
    # position to final unload. Empty translations use at least four ticks.
    assert old["lower_bound_ticks"] < 20 <= bound["lower_bound_ticks"]


def test_mixed_speeds_keep_real_initial_approaches_and_allow_a_handoff():
    raw = tiny()
    fast = deepcopy(raw["vehicles"][0])
    fast.update(id="fast", initial_position=[1., 3.],
                initial_location_ref={"kind": "parking", "id": "park0"})
    fast["profile"]["speed"] = 2.
    raw["vehicles"].append(fast)
    instance = Instance.model_validate(raw)
    old = exact_kinematic_bound(instance, max_seconds=0.)
    bound = mission_bounds.ordered_mission_bound(instance, root=ROOT, max_seconds=1.5)
    # Slow can start immediately but the approach and faster loaded trip of
    # the other vehicle also cost two ticks in total on the first mission.
    # The fast vehicle then completes the second mission in one travel tick.
    assert old["lower_bound_ticks"] == 10
    assert bound["lower_bound_ticks"] == 11
    assert bound["components"]["ordered_missions"]["vehicle_group_sizes"] == [1, 1]
