"""Bound properties on independently checked plans, modes, and horizon failures."""

from copy import deepcopy
from pathlib import Path

import pytest
from ortools.sat.python import cp_model

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.solver_budget import SolverOutcome, budgeted_solve
from fms.routing import parallel_bounds as bounds
from fms.routing.graph import build_graph
from fms.routing.spacetime_model import solve
from fms.scheduling.handling_model import build_model
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime_enumeration import enumerate_joint

ROOT = Path(__file__).parents[2]


def tiny():
    return load_instance(ROOT / "instances/tiny/p6_joint_d05.json")


@pytest.mark.parametrize("with_blocker, expected", [(False, (12, 4)), (True, (14, 6))])
def test_relaxation_accepts_projection_of_two_pass_spatial_oracle(with_blocker, expected):
    raw = tiny().model_dump()
    if with_blocker:
        blocker = deepcopy(raw["vehicles"][0])
        blocker.update(id="blocker", initial_position=[2., 1.], initial_location_ref=None,
                       compatible_load_classes=["other"])
        raw["vehicles"].append(blocker)
    instance = Instance.model_validate(raw)
    graphs = {vehicle.id: build_graph(instance, vehicle) for vehicle in instance.vehicles}
    oracle = enumerate_joint(instance, graphs, max_seconds=8.)
    assert oracle["exhaustive"] and oracle["status"] == "OPTIMAL"
    assert (oracle["objective"], oracle["secondary_objective"]) == expected
    spatial = solve(instance, graphs=graphs, root=ROOT)
    assert spatial.lexicographic_optimal
    assert (spatial.objective, spatial.movement_objective) == expected
    assert verify_bundle(instance, spatial)["report"]["executable"]

    lower = bounds.relaxation_bound(instance, root=ROOT, max_seconds=2.)
    assert lower["solver"]["status"] == "OPTIMAL"  # only the relaxation
    assert lower["solver"]["relaxed_incumbent_ticks"] == lower["lower_bound_ticks"] == 10
    assert bounds.gap_against_validated_makespan(instance, lower, spatial.objective)["gap_ticks"] == expected[0] - 10

    built = build_model(instance, fleet=True, spatial=True)
    bounds._add_transport_relaxation(instance, built)
    for assignment in spatial.assignments:
        built.model.add(built.choices[assignment.operation_id, assignment.machine_id] == 1)
    for action in spatial.actions:
        arms = {resource.id for resource in action.resources if resource.kind == "arm"}
        matching = [
            (present, candidate) for present, candidate in built.exports
            if action.id == candidate["id"] and action.machine_id == candidate.get("machine_id")
            and arms == {resource["id"] for resource in candidate["resources"] if resource["kind"] == "arm"}
        ]
        assert len(matching) == 1
        presence, row = matching[0]
        built.model.add(presence == 1)
        built.model.add(row["start"] == action.start)
        built.model.add(row["end"] == action.end)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 2.
    outcome = budgeted_solve(solver, built.model, root=ROOT)
    assert outcome.status == cp_model.OPTIMAL
    assert solver.value(built.makespan) == spatial.objective


def test_free_machine_modes_can_avoid_a_calendar_without_a_fixed_assignment():
    raw = tiny().model_dump()
    raw["horizon"] = 35
    raw["machines"][0]["calendar"] = [{"start": 0, "end": 18}]
    raw["machines"].append(dict(
        id="M1", position=[4.5, 3.], radius=.3, capacity=1, in_buffer="IN_M1",
        out_buffer="OUT_M1", dock="dock_M1", calendar=[],
    ))
    raw["buffers"] += [
        dict(id=kind + "_M1", position=position, radius=.1, capacity=1, machine_id="M1", kind=kind)
        for kind, position in [("IN", [4., 2.8]), ("OUT", [5., 2.8])]
    ]
    raw["docks"].append(dict(id="dock_M1", position=[4.5, 1.], radius=.2, capacity=1))
    raw["arms"].append(dict(
        id="R1", position=[4.5, 2.3], radius=.1, capacity=1, reach=1.5,
        initial_pose="home", profile="home", service_duration=1., compatible_machines=["M1"],
    ))
    raw["jobs"][0]["operations"][0]["alternatives"].append(dict(machine_id="M1", duration=3.))
    instance = Instance.model_validate(raw)

    # M0 has shorter processing but its occupation cannot start before 18.
    # M1 instead finishes after six handlings, three process, two short trips.
    report = bounds.relaxation_bound(instance, root=ROOT, max_seconds=2.)
    assert report["analytic"]["lower_bound_ticks"] == report["lower_bound_ticks"] == 11
    assert report["solver"]["relaxed_incumbent_ticks"] == 11


def test_decimal_ceiling_release_availability_and_machine_calendar():
    raw = tiny().model_dump()
    raw["horizon"] = 60
    raw["time_unit"]["seconds_per_tick"] = .1
    raw["jobs"][0]["release"] = .10000000000000002
    raw["vehicles"][0]["availability"] = .4000000000000001
    raw["jobs"][0]["operations"][0]["alternatives"][0]["duration"] = .30000000000000004
    for arm in raw["arms"]:
        arm["service_duration"] = .30000000000000004
    raw["machines"][0]["calendar"] = [{"start": 20, "end": 26}]
    report = bounds.analytic_bound(Instance.model_validate(raw))

    # Release=2, availability=5; source C takes4, move1, D4. L cannot
    # occupy [14,26), so L/P/U take [26,38). C4, move1 and D_sink4.
    assert report["components"]["earliest_sink_completion_by_job"] == {"J0": 47}
    assert report["lower_bound_ticks"] == 47


def test_compatible_fleet_capacity_proves_more_than_independent_chains():
    raw = tiny().model_dump()
    raw["horizon"] = 11
    other = deepcopy(raw["jobs"][0])
    other.update(id="J1")
    other["operations"][0]["id"] = "J1_O0"
    raw["jobs"].append(other)
    instance = Instance.model_validate(raw)
    report = bounds.relaxation_bound(instance, root=ROOT, max_seconds=2.)
    assert report["analytic"]["lower_bound_ticks"] == 10
    assert not report["analytic"]["proves_infeasible_within_horizon"]
    # Job-specific capacity sees four three-tick loaded missions on one
    # compatible vehicle in an 11-tick horizon, regardless of routes.
    assert report["solver"]["status"] == "INFEASIBLE"
    assert report["proves_infeasible_within_horizon"]
    assert report["solver"]["relaxed_incumbent_ticks"] is None
    with pytest.raises(ValueError, match="infeasibility"):
        bounds.gap_against_validated_makespan(instance, report, 11)


def test_no_search_and_budget_denial_keep_analytic_bound(monkeypatch):
    instance = tiny()
    skipped = bounds.relaxation_bound(instance, max_seconds=0)
    assert skipped["solver"]["status"] == "NOT_RUN"
    monkeypatch.setattr(bounds, "budgeted_solve", lambda *args, **kwargs: SolverOutcome(
        cp_model.UNKNOWN, False, "test budget exhausted", 0.
    ))
    denied = bounds.relaxation_bound(instance, max_seconds=2.)
    assert denied["solver"]["status"] == "UNKNOWN"
    assert not denied["solver"]["invoked"] and not denied["proves_infeasible_within_horizon"]
    assert denied["lower_bound_ticks"] == skipped["lower_bound_ticks"] == 10
    assert denied["solver"]["raw_best_objective_bound_ticks"] is None
    assert denied["solver"]["relaxed_incumbent_ticks"] is None


def test_any_optimum_label_is_primary_and_requires_matching_validated_objective():
    instance = tiny()
    report = bounds.analytic_bound(instance)
    assert bounds.gap_against_validated_makespan(instance, report, 10)["status"] == "primary_optimum_proven"
    gap = bounds.gap_against_validated_makespan(instance, report, 12)
    assert gap["status"] == "bounded_incumbent" and gap["gap"] == pytest.approx(2 / 12)
    with pytest.raises(ValueError, match="contradiction"):
        bounds.gap_against_validated_makespan(instance, report, 9)
    with pytest.raises(ValueError, match="different instance or proof scope"):
        bounds.gap_against_validated_makespan(instance, dict(report, scope="retiming_subproblem"), 12)


def test_exact_translational_bound_closes_both_tiny_objectives():
    instance = tiny()
    spatial = solve(instance, root=ROOT)
    assert verify_bundle(instance, spatial)["report"]["executable"]
    bound = bounds.exact_kinematic_bound(instance, root=ROOT, max_seconds=2.)
    assert bound["scope"] == bounds.EXACT_SCOPE
    assert bound["lower_bound_ticks"] == bound["analytic"]["lower_bound_ticks"] == 12
    assert bound["motion_bound"]["lower_bound_ticks"] == 4
    report = bounds.gap_against_validated_exact_plan(instance, bound, spatial)
    assert report["exact_speed_witness"]["checked_loaded_moves"] == 2
    assert report["status"] == "primary_optimum_proven" and report["gap"] == 0
    assert report["secondary_gap"]["status"] == "lexicographic_optimum_proven"
    assert report["secondary_gap"]["gap"] == 0
    with pytest.raises(ValueError, match="different instance or proof scope"):
        bounds.gap_against_validated_makespan(instance, bound, spatial.objective)


def test_fractional_loaded_distance_is_rounded_only_after_the_motion_sum():
    raw = load_instance(ROOT / "instances/tiny/p6_joint.json").model_dump()
    machine_dock = next(dock for dock in raw["docks"] if dock["id"] == "dock_M0")
    machine_dock["position"] = [2.6, 1.]
    instance = Instance.model_validate(raw)
    report = bounds.exact_kinematic_bound(instance, max_seconds=0.)
    # Integer movement *action envelopes* need 2+3 ticks. The motion
    # durations can be fractional, so the two exact distances give 4 ticks.
    assert report["lower_bound_ticks"] == 6 + 2 + 2 + 3
    assert report["motion_bound"]["lower_bound_ticks"] == 4


@pytest.mark.parametrize("fault", ["speed", "dock", "joint"])
def test_nominal_tolerance_does_not_prove_exact_motion_scope(fault):
    instance = tiny()
    spatial = solve(instance, root=ROOT)
    mutated = spatial.model_dump()
    loaded = next(s for s in mutated["trajectories"] if s["type"] == "MOVE")
    original = deepcopy(loaded)
    first, second = deepcopy(original), deepcopy(original)
    mid_tick = (first["start"] + first["end"]) / 2
    mid_position = [(a + b) / 2 for a, b in zip(first["start_position"], first["end_position"])]
    first.update(end=mid_tick, end_position=list(mid_position))
    second.update(start=mid_tick, start_position=list(mid_position))
    delta = 1e-9
    if fault == "speed":
        # Two contiguous fractions retain the endpoints. The first is
        # slightly faster than the nominal rate, within checker tolerance.
        first["end_position"][0] += delta
        second["start_position"][0] += delta
    elif fault == "dock":
        # The dock difference is within tolerance; exact projection fails
        # even though the speed was shortened by moving toward the middle.
        first["start_position"][0] += delta
    else:
        second["start_position"][0] += delta
    i = mutated["trajectories"].index(loaded)
    mutated["trajectories"][i:i + 1] = [first, second]
    assert verify_bundle(instance, mutated)["report"]["executable"]
    witness = bounds.exact_speed_witness(instance, mutated)
    assert not witness["valid"] and witness["violations"]
    report = bounds.exact_kinematic_bound(instance, max_seconds=0.)
    gap = bounds.gap_against_validated_exact_plan(instance, report, mutated)
    assert gap["status"] == "scope_unverified"
    assert gap["gap"] is None and gap["secondary_gap"] is None


def test_direct_bound_uses_fastest_compatible_vehicle_only():
    raw = tiny().model_dump()
    fast = deepcopy(raw["vehicles"][0])
    fast.update(id="fast", initial_position=[1., 3.],
                initial_location_ref={"kind": "parking", "id": "park0"},
                compatible_load_classes=["other"])
    fast["profile"]["speed"] = 2.
    raw["vehicles"].append(fast)
    incompatible = bounds.exact_kinematic_bound(Instance.model_validate(raw), max_seconds=0.)
    assert incompatible["lower_bound_ticks"] == 12
    assert incompatible["motion_bound"]["lower_bound_ticks"] == 4

    fast["compatible_load_classes"] = ["general"]
    compatible = bounds.exact_kinematic_bound(Instance.model_validate(raw), max_seconds=0.)
    assert compatible["lower_bound_ticks"] == 10
    assert compatible["motion_bound"]["lower_bound_ticks"] == 2
