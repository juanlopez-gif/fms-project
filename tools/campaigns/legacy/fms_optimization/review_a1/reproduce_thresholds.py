"""Audit CP-SAT response arithmetic and reproduce thresholds independently."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json

from ortools.sat import cp_model_pb2
from ortools.sat.python import cp_model

from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json


HERE = Path(__file__).resolve().parent
PHASE = HERE.parent
BASELINE = PHASE.parent / "mission_certification/bounds_worktree/artifacts/mission_bounds"
CLOSED = PHASE / "bounds_worktree/artifacts/certified_floor"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def in_domain(value, domain):
    return any(lo <= value <= hi for lo, hi in zip(domain[::2], domain[1::2], strict=True))


def check_assignment(model, values):
    """Interpret all CP rows used by these artifacts with exact Python ints."""
    if len(model.variables) != len(values):
        raise ValueError("missing variables")

    def literal(i):
        return values[i] == 1 if i >= 0 else values[-i - 1] == 0

    def affine(e):
        return e.offset + sum(values[i] * c for i, c in zip(e.vars, e.coeffs, strict=True))

    def interval(ref):
        con = model.constraints[ref]
        assert con.HasField("interval")
        if not all(literal(i) for i in con.enforcement_literal):
            return None
        return affine(con.interval.start), affine(con.interval.end)

    for i, var in enumerate(model.variables):
        if not in_domain(values[i], var.domain):
            raise ValueError(f"violated domain {i} {var.name}")
    counts = Counter()
    for i, con in enumerate(model.constraints):
        if not all(literal(i) for i in con.enforcement_literal):
            continue
        kind = con.WhichOneof("constraint")
        row = getattr(con, kind)
        counts[kind] += 1
        if kind == "linear":
            expr = sum(values[j] * c for j, c in zip(row.vars, row.coeffs, strict=True))
            okay = in_domain(expr, row.domain)
        elif kind == "interval":
            size = affine(row.size)
            okay = size >= 0 and affine(row.start) + size == affine(row.end)
        elif kind in {"exactly_one", "at_most_one"}:
            count = sum(literal(x) for x in row.literals)
            okay = count == 1 if kind == "exactly_one" else count <= 1
        elif kind == "lin_max":
            okay = max(map(affine, row.exprs)) == affine(row.target)
        elif kind in {"no_overlap", "cumulative"}:
            if kind == "cumulative":
                demands, capacity = list(map(affine, row.demands)), affine(row.capacity)
            else:
                demands, capacity = [1] * len(row.intervals), 1
            changes = Counter()
            for ref, demand in zip(row.intervals, demands, strict=True):
                limits = interval(ref)
                if limits:
                    begin, end = limits
                    changes[begin] += demand
                    changes[end] -= demand
            ongoing = 0
            okay = True
            for tick in sorted(changes):
                ongoing += changes[tick]
                okay &= ongoing <= capacity
        else:
            raise ValueError(f"unreviewed constraint {i} {kind}")
        if not okay:
            raise ValueError(f"violated constraint {i} {con.name} {kind}")
    assert all(literal(x) for x in model.assumptions)
    return dict(variables=len(values), active_constraints=dict(counts))


def archive(path):
    meta = json.loads((path / "result.json").read_text())
    model_path, result_path = path / "model.pb", path / "response.pb"
    assert digest(model_path) == meta["model_sha256"]
    assert digest(result_path) == meta["response_sha256"]
    return (
        cp_model_pb2.CpModelProto.FromString(model_path.read_bytes()),
        cp_model_pb2.CpSolverResponse.FromString(result_path.read_bytes()),
        meta,
    )


def assignment(m, response):
    audited = check_assignment(m, response.solution)
    index = next(i for i, v in enumerate(m.variables) if v.name == "sink_makespan")
    makespan = response.solution[index]
    if m.HasField("objective"):
        assert list(m.objective.vars) == [index] and list(m.objective.coeffs) == [1]
        assert response.objective_value == makespan
    return {**audited, "makespan": makespan, "raw_solver_status": int(response.status),
            "objective_is_present": m.HasField("objective")}


def neutralize_floor(m):
    """Keep all CP row indices while dropping the archived inherited scalar floor."""
    idx = next(i for i, v in enumerate(m.variables) if v.name == "sink_makespan")
    rows = []
    for row in m.constraints:
        if (row.HasField("linear") and not row.enforcement_literal
                and list(row.linear.vars) == [idx] and list(row.linear.coeffs) == [1]
                and row.linear.domain[-1] == 2**63-1):
            assert len(row.linear.domain) == 2
            rows.append(row.linear.domain[0])
            row.linear.domain[0] = -2**63
    assert len(rows) == 1
    m.ClearField("solution_hint")
    return rows[0]


def pairwise_closed_docks(cp, instance):
    """Use conditional disjunctions instead of expanded optional intervals."""
    by_machine = {machine["id"]: machine["dock"] for machine in instance["machines"]}
    groups = defaultdict(list)
    for row in cp.proto.constraints:
        if not row.name.startswith("handling:"):
            continue
        _, _, _, action, machine, _ = row.name.split(":", 5)
        if action == "C_source":
            dock = instance["layout"]["source_dock_id"]
        elif action == "D_sink":
            dock = instance["layout"]["sink_dock_id"]
        elif action in ("C", "D"):
            dock = by_machine[machine]
        else:
            continue
        assert len(row.enforcement_literal) == 1 and row.enforcement_literal[0] >= 0
        assert list(row.interval.start.coeffs) == list(row.interval.end.coeffs) == [1]
        group = ("load" if action.startswith("C") else "unload", dock)
        groups[group].append((row.enforcement_literal[0], row.interval.start.vars[0], row.interval.end.vars[0]))

    count = 0
    for (category, dock), services in groups.items():
        for (a, as_, ae), (b, bs, be) in combinations(services, 2):
            presence = [cp.get_bool_var_from_proto_index(a), cp.get_bool_var_from_proto_index(b)]
            first_a = cp.new_bool_var(f"order_{category}_{dock}_{count}")
            variables = {i: cp.get_int_var_from_proto_index(i) for i in (as_, ae, bs, be)}
            cp.add(variables[ae] + 1 <= variables[bs]).only_enforce_if(*presence, first_a)
            cp.add(variables[be] + 1 <= variables[as_]).only_enforce_if(*presence, ~first_a)
            count += 1
    return dict(groups=len(groups), optional_services=sum(map(len, groups.values())), pair_disjunctions=count)


def solve(label, proto, seconds, workers, seed, *, alternative=None):
    model = cp_model.CpModel()
    model.proto.ParseFromString(proto.SerializeToString(deterministic=True))
    model.rebuild_var_and_constant_map()
    addition = alternative(model) if alternative else None
    assert not model.validate(), model.validate()
    raw = model.proto.SerializeToString(deterministic=True)
    (HERE / f"{label}_model.pb").write_bytes(raw)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = seed
    outcome = budgeted_solve(solver, model, root=Path.cwd())
    status = solver.status_name(outcome.status)
    assert outcome.invoked, outcome.reason
    (HERE / f"{label}_response.pb").write_bytes(solver.response_proto.SerializeToString(deterministic=True))
    observed = dict(status=status, budget_s=seconds, worker_count=workers, seed=seed,
                    consumed_solver_s=solver.wall_time, objective=solver.objective_value,
                    best_bound=solver.best_objective_bound, independent_dock_disjunctions=addition,
                    model_sha256=sha256(raw).hexdigest())
    print(label, observed, flush=True)
    return observed


def main():
    cell, cell_r, _ = archive(BASELINE / "full_objective_cell")
    expanded, expanded_r, _ = archive(BASELINE / "full_objective_expanded")
    cell_c3, _, _ = archive(CLOSED / "run_cell_c3_92")
    cell_strong, cell_strong_r, _ = archive(CLOSED / "run_cell_loaded_c3_full")
    exp_c3, exp_c3_r, _ = archive(CLOSED / "run_expanded_c3_121")
    records = {
        "archive_cell_C1": assignment(cell, cell_r),
        "archive_expanded_C1": assignment(expanded, expanded_r),
        "archive_cell_combined": assignment(cell_strong, cell_strong_r),
        "archive_expanded_only_closed_docks": assignment(exp_c3, exp_c3_r),
    }
    # Check the stronger witness directly against the dock-only rows, replacing
    # the explicitly named 92 test ceiling with 93. No other row changes.
    idx = next(i for i, v in enumerate(cell_c3.variables) if v.name == "sink_makespan")
    matches = [r for r in cell_c3.constraints if r.HasField("linear")
               and list(r.linear.vars) == [idx] and list(r.linear.coeffs) == [1]
               and list(r.linear.domain) == [-2**63, 92]]
    assert len(matches) == 1
    matches[0].linear.domain[1] = 93
    reduced = cp_model_pb2.CpSolverResponse()
    reduced.solution.extend(cell_strong_r.solution[:len(cell_c3.variables)])
    records["archive_cell_only_closed_docks_at_93"] = assignment(cell_c3, reduced)
    # Cell reconstructions omit hints and the inherited floor at 86. Keeping
    # the actual horizon and relaxing the UB of 155 would not introduce a
    # better solution, so we retain that transparent cap.
    records["cell_inherited_floor_removed"] = neutralize_floor(cell)
    records["cell_C1"] = solve("cell_c1", cell, 13.0, 4, 1)
    atomic_json(HERE / "thresholds.json", records)
    bundle = json.loads((PHASE / "evidence/baseline_cell_cold_missions/bundle.json").read_text())
    records["cell_C3_disjunction"] = solve(
        "cell_c3_disj", cell, 23.0, 1, 5, alternative=lambda cp: pairwise_closed_docks(cp, bundle["instance"]),
    )
    atomic_json(HERE / "thresholds.json", records)
    records["expanded_C1"] = solve("expanded_c1", expanded, 62.0, 4, 1)
    atomic_json(HERE / "thresholds.json", records)


if __name__ == "__main__":
    main()
