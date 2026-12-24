"""P15-T08: exact assignment form of the T07 load relaxations with CP-SAT, SCIP and HiGHS."""
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from fms.domain.schemas import load_instance
from fms.routing.certified_bounds import _Data, certificate
from fms.routing.relaxation_assignment import (BACKENDS, FAMILIES, _bound_ticks, build_items, solve_family,
                                               solve_items)

ROOT = Path(__file__).resolve().parents[2]
CERTIFIED = ("instances/tiny/p6_joint_d05.json", "instances/tiny/parallel_static_blocker_d05.json",
             "instances/tiny/p2_competing.yaml")
UNSUPPORTED = "instances/tiny/p1_alternatives.yaml"


def _fake_data():
    return SimpleNamespace(
        arm={"m1": 1, "m2": 3, "m3": 2}, source=2, sink=4, source_dock="dS", sink_dock="dT",
        machine_dock={"m1": "dA", "m2": "dA", "m3": "dB"}, dock_capacity={"dS": 1, "dT": 1, "dA": 1, "dB": 2},
        jobs=[dict(id="j1", release=0, vehicles=["v1", "v2"],
                   operations=[("o1", {"m1": 5, "m2": 4}), ("o2", {"m3": 7})]),
              dict(id="j2", release=0, vehicles=["v2"], operations=[])],
        min_arm=lambda usable: min({"m1": 1, "m2": 3, "m3": 2}[m] for m in usable))


@pytest.mark.parametrize("backend", BACKENDS)
def test_assignment_strictly_above_average(backend):
    # 3 items of weight 2 on 2 machines: the average bound is ceil(6/2) = 3, the assignment needs 4.
    result = solve_items([{"a": 2, "b": 2}] * 3, {"a": 1, "b": 1}, backend, 10, 0)
    assert result["status"] == "OPTIMAL"
    assert result["objective_ticks"] == 4 and result["best_bound_ticks"] == 4
    assert result["items"] == 3 and result["seed_applied"] is True


@pytest.mark.parametrize("backend", BACKENDS)
def test_dock_capacity_scales_the_load(backend):
    # one dock of capacity 2: three items of weight 2 give C = ceil(6/2) = 3 (C is an integer).
    result = solve_items([{"d": 2}] * 3, {"d": 2}, backend, 10, 1)
    assert (result["status"], result["objective_ticks"], result["best_bound_ticks"]) == ("OPTIMAL", 3, 3)


def test_items_follow_the_formulation():
    data = _fake_data()
    machine, caps = build_items(data, "machine_load")
    assert machine == [{"m1": 2 * 1 + 5, "m2": 2 * 3 + 4}, {"m3": 2 * 2 + 7}]
    assert caps == {"m1": 1, "m2": 1, "m3": 1}
    vehicle, caps = build_items(data, "vehicle_load")
    # j1: a = [min(1, 3), 2] -> missions [src + 1, 1 + 2, 2 + snk]; j2 without operations: one mission src + snk.
    assert vehicle == [{"v1": 3, "v2": 3}, {"v1": 3, "v2": 3}, {"v1": 6, "v2": 6}, {"v2": 6}]
    assert caps == {"v1": 1, "v2": 1}
    dock, caps = build_items(data, "dock_load")
    # m1 and m2 share dock dA: weight 2 * min(1, 3) = 2.
    assert dock == [{"dS": 2}, {"dT": 4}, {"dA": 2}, {"dB": 4}, {"dS": 2}, {"dT": 4}]
    assert caps == {"dS": 1, "dT": 1, "dA": 1, "dB": 2}
    with pytest.raises(ValueError):
        build_items(data, "job_chain")


@pytest.mark.parametrize("relative", CERTIFIED)
def test_certified_instances_agree_and_dominate_t07(relative):
    instance = load_instance(ROOT / relative)
    lbs = {b["name"]: b["lower_bound_ticks"] for b in certificate(instance)["bounds"]}
    for family in FAMILIES:
        items, _ = build_items(_Data(instance), family)
        results = [solve_family(instance, family, backend, 30, 0) for backend in BACKENDS]
        assert {r["status"] for r in results} == {"OPTIMAL"}
        values = {r["objective_ticks"] for r in results}
        assert len(values) == 1, (relative, family, values)
        assert values.pop() >= lbs[family]
        assert {r["best_bound_ticks"] for r in results} == {results[0]["objective_ticks"]}
        assert {r["items"] for r in results} == {len(items)}


@pytest.mark.parametrize("backend", BACKENDS)
def test_unsupported_without_explicit_docks(backend):
    instance = load_instance(ROOT / UNSUPPORTED)
    for family in FAMILIES:
        result = solve_family(instance, family, backend, 30, 0)
        assert result["status"] == "UNSUPPORTED"
        assert result["objective_ticks"] is None and result["best_bound_ticks"] is None and result["items"] is None


def test_dual_bound_rounding_never_above():
    assert _bound_ticks(3.0) == 3
    assert _bound_ticks(2.9999999) == 3
    assert _bound_ticks(3.0000001) == 3
    assert _bound_ticks(2.5) == 3
    assert _bound_ticks(float("inf")) is None and _bound_ticks(None) is None


def _highs_nodes(seed):
    from ortools.linear_solver import pywraplp
    solver = pywraplp.Solver.CreateSolver("HIGHS")
    solver.SuppressOutput()
    if seed is not None:
        solver.SetSolverSpecificParametersAsString(f"random_seed = {seed}")
    rnd = random.Random(5)
    weights = [rnd.randint(5, 50) for _ in range(40)]
    c = solver.IntVar(0, 10000, "C")
    xs = [[solver.BoolVar("") for _ in range(6)] for _ in weights]
    for row in xs:
        solver.Add(sum(row) == 1)
    for k in range(6):
        solver.Add(sum((weights[i] + k) * xs[i][k] for i in range(len(weights))) <= c)
    solver.Minimize(c)
    solver.SetNumThreads(1)
    solver.SetTimeLimit(60000)
    assert solver.Solve() == pywraplp.Solver.OPTIMAL
    return solver.nodes()


def test_highs_seed_changes_search():
    # The pywraplp call returns False for HiGHS, but the option is applied at Solve(): seed 0 is the HiGHS
    # default and other seeds change the (deterministic) branch-and-bound search. Hence seed_applied=True.
    default = _highs_nodes(None)
    assert _highs_nodes(0) == default
    assert {_highs_nodes(1), _highs_nodes(2)} != {default}
    assert _highs_nodes(1) == _highs_nodes(1)
