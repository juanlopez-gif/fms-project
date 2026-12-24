"""Exact assignment form of the P15-T07 load relaxations, solved by CP-SAT, SCIP or HiGHS (P15-T08).

The T07 load bounds (``machine_load``, ``vehicle_load``, ``dock_load``) are closed averaging formulas over
subsets of resources. Their exact form is an assignment relaxation: every item goes to one eligible
resource and the maximum (capacity-scaled) load is minimised::

    x[i, r] in {0, 1}   for every item i and eligible resource r
    sum_r x[i, r] = 1
    sum_i w[i, r] * x[i, r] <= cap(r) * C
    C integer >= 0, minimise C

``cap`` is 1 for machines and vehicles and ``dock_capacity[d]`` for docks. The optimum of this model is
>= the T07 bound of the same family and <= the makespan of every valid plan (proof in
``docs/tasks/P15-T08_segundo_solver.md``). ``OPTIMAL`` here is the optimum of the RELAXATION, never an
optimum of the FMS (INV-011). The data come from ``fms.routing.certified_bounds._Data`` (not modified).
"""

import math
import time

from fms.routing.certified_bounds import BoundUnavailable, _Data

FAMILIES = ("machine_load", "vehicle_load", "dock_load")
BACKENDS = ("CP_SAT", "SCIP", "HIGHS")
_BIG = 10 ** 12


def build_items(data, family):
    """Items of one family: list of {resource: weight} (eligible resources only) and the capacity map."""
    items = []
    if family == "machine_load":
        for job in data.jobs:
            for _, usable in job["operations"]:
                items.append({m: 2 * data.arm[m] + p for m, p in usable.items()})
        caps = {m: 1 for item in items for m in item}
    elif family == "vehicle_load":
        for job in data.jobs:
            a = [data.min_arm(usable) for _, usable in job["operations"]]
            if a:
                weights = [data.source + a[0]] + [a[k] + a[k + 1] for k in range(len(a) - 1)] + [a[-1] + data.sink]
            else:
                weights = [data.source + data.sink]
            for w in weights:
                items.append({v: w for v in job["vehicles"]})
        caps = {v: 1 for item in items for v in item}
    elif family == "dock_load":
        for job in data.jobs:
            items.append({data.source_dock: data.source})
            items.append({data.sink_dock: data.sink})
            for _, usable in job["operations"]:
                per_dock = {}
                for m in usable:
                    d = data.machine_dock[m]
                    per_dock[d] = min(per_dock.get(d, _BIG), 2 * data.arm[m])
                items.append(dict(sorted(per_dock.items())))
        caps = {d: data.dock_capacity[d] for item in items for d in item}
    else:
        raise ValueError(f"unknown family {family!r}")
    return items, caps


def _bound_ticks(value):
    """Valid integer lower bound from a dual bound (C is integer): ceil(value - 1e-6)."""
    if value is None or not math.isfinite(value):
        return None
    return int(math.ceil(value - 1e-6))


def _solve_cp_sat(items, caps, resources, upper, budget, seed):
    from ortools.sat.python import cp_model
    model = cp_model.CpModel()
    c = model.NewIntVar(0, upper, "C")
    load = {r: [] for r in resources}
    for i, item in enumerate(items):
        xs = []
        for r, w in sorted(item.items()):
            x = model.NewBoolVar(f"x_{i}_{r}")
            xs.append(x)
            load[r].append(w * x)
        model.AddExactlyOne(xs)
    for r in resources:
        model.Add(sum(load[r]) <= caps[r] * c)
    model.Minimize(c)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = int(seed)
    solver.parameters.max_time_in_seconds = float(budget)
    solver.parameters.log_search_progress = False
    code = solver.Solve(model)
    status = {cp_model.OPTIMAL: "OPTIMAL", cp_model.FEASIBLE: "FEASIBLE", cp_model.INFEASIBLE: "INFEASIBLE",
              cp_model.MODEL_INVALID: "MODEL_INVALID"}.get(code, "UNKNOWN")
    objective = int(round(solver.ObjectiveValue())) if status in ("OPTIMAL", "FEASIBLE") else None
    bound = _bound_ticks(solver.BestObjectiveBound()) if status in ("OPTIMAL", "FEASIBLE", "UNKNOWN") else None
    return status, objective, bound, True


def _solve_mip(backend, items, caps, resources, upper, budget, seed):
    from ortools.linear_solver import pywraplp
    solver = pywraplp.Solver.CreateSolver(backend)
    if solver is None:
        return "UNKNOWN", None, None, False
    solver.SuppressOutput()
    solver.SetNumThreads(1)
    if backend == "SCIP":
        seed_applied = bool(solver.SetSolverSpecificParametersAsString(f"randomization/randomseedshift = {int(seed)}"))
    else:
        # HiGHS through pywraplp: the call returns False, yet the option string is parsed at Solve() and
        # random_seed changes the search (deterministic node counts per seed; seed 0 = HiGHS default). This
        # is checked by tests/unit/test_relaxation_assignment.py::test_highs_seed_changes_search.
        solver.SetSolverSpecificParametersAsString(f"random_seed = {int(seed)}")
        seed_applied = True
    c = solver.IntVar(0, upper, "C")
    load = {r: [] for r in resources}
    for i, item in enumerate(items):
        xs = []
        for r, w in sorted(item.items()):
            x = solver.BoolVar(f"x_{i}_{r}")
            xs.append(x)
            load[r].append((w, x))
        solver.Add(solver.Sum(xs) == 1)
    for r in resources:
        solver.Add(solver.Sum([w * x for w, x in load[r]]) <= caps[r] * c)
    solver.Minimize(c)
    solver.SetTimeLimit(int(round(float(budget) * 1000)))
    params = pywraplp.MPSolverParameters()
    params.SetDoubleParam(pywraplp.MPSolverParameters.RELATIVE_MIP_GAP, 0.0)  # OPTIMAL = proved, no gap
    code = solver.Solve(params)
    status = {pywraplp.Solver.OPTIMAL: "OPTIMAL", pywraplp.Solver.FEASIBLE: "FEASIBLE",
              pywraplp.Solver.INFEASIBLE: "INFEASIBLE",
              pywraplp.Solver.MODEL_INVALID: "MODEL_INVALID"}.get(code, "UNKNOWN")
    if status in ("OPTIMAL", "FEASIBLE"):
        objective = int(round(solver.Objective().Value()))
        bound = _bound_ticks(solver.Objective().BestBound())
    else:
        objective = bound = None
    return status, objective, bound, seed_applied


def solve_items(items, caps, backend, budget_seconds, seed):
    """Solve the assignment model of ``items`` with ``backend``; statuses are reported as returned."""
    if backend not in BACKENDS:
        raise ValueError(f"unknown backend {backend!r}")
    resources = sorted({r for item in items for r in item})
    upper = sum(max(item.values()) for item in items)
    start = time.perf_counter()
    if backend == "CP_SAT":
        status, objective, bound, seed_applied = _solve_cp_sat(items, caps, resources, upper, budget_seconds, seed)
    else:
        status, objective, bound, seed_applied = _solve_mip(backend, items, caps, resources, upper,
                                                            budget_seconds, seed)
    wall = time.perf_counter() - start
    if status == "OPTIMAL" and bound is not None and objective is not None and bound > objective:
        bound = objective  # the dual bound of a proved optimum never exceeds it (tolerance rounding only)
    return dict(status=status, objective_ticks=objective, best_bound_ticks=bound, wall_seconds=wall,
                items=len(items), seed_applied=seed_applied)


def solve_family(instance, family, backend, budget_seconds, seed):
    """Relaxation of one family on one instance; UNSUPPORTED (not solved) when T07 has no certificate."""
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}")
    try:
        data = _Data(instance)
    except BoundUnavailable as exc:
        return dict(status="UNSUPPORTED", objective_ticks=None, best_bound_ticks=None, wall_seconds=0.0,
                    items=None, seed_applied=False, reason=str(exc))
    items, caps = build_items(data, family)
    return solve_items(items, caps, backend, budget_seconds, seed)
