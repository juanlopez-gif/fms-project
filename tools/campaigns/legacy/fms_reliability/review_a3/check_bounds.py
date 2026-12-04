from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from ortools.sat import cp_model_pb2
from ortools.sat.python import cp_model

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.routing.mission_bounds import _add_ordered_missions
from fms.routing.mission_dock_bounds import exact_closed_dock_witness
from fms.routing.parallel_bounds import EXACT_SCOPE, _add_transport_relaxation
from fms.scheduling.handling_model import build_model

BASE = Path(__file__).resolve().parents[1]
OPT = BASE.parent / "fms_optimization"
ARCHIVE = BASE.parent / "mission_certification/bounds_worktree/artifacts/mission_bounds"
OUT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def hash_bytes(data):
    return sha256(data).hexdigest()


def authenticated_proto(folder, summary=None):
    if summary is None:
        summary = read(folder / "result.json")
    model_bytes = (folder / "model.pb").read_bytes()
    response_bytes = (folder / "response.pb").read_bytes()
    assert summary["model_sha256"] == hash_bytes(model_bytes)
    assert summary["response_sha256"] == hash_bytes(response_bytes)
    return cp_model_pb2.CpModelProto.FromString(model_bytes), cp_model_pb2.CpSolverResponse.FromString(response_bytes)


def substitute(proto, values, old_rows=None):
    assert len(values) == len(proto.variables)
    counts = Counter()
    suffix_count = 0

    def in_domain(value, domain):
        return any(low <= value <= high for low, high in zip(domain[::2], domain[1::2], strict=True))

    def literal(index):
        result = values[index] if index >= 0 else 1 - values[-index - 1]
        assert result in (0, 1)
        return result

    def linear(expr):
        return getattr(expr, "offset", 0) + sum(values[k] * c for k, c in zip(expr.vars, expr.coeffs, strict=True))

    def active(row):
        return all(map(literal, row.enforcement_literal))

    def interval(index):
        row = proto.constraints[index]
        assert row.HasField("interval")
        if active(row):
            yield linear(row.interval.start), linear(row.interval.end)

    for variable, value in zip(proto.variables, values, strict=True):
        assert in_domain(value, variable.domain), (variable.name, value)
    for index, row in enumerate(proto.constraints):
        kind = row.WhichOneof("constraint")
        if not active(row):
            continue
        counts[kind] += 1
        if old_rows is not None and index >= old_rows:
            suffix_count += 1
        data = getattr(row, kind)
        if kind == "linear":
            assert in_domain(linear(data), data.domain), index
        elif kind == "interval":
            assert linear(data.end) == linear(data.start) + linear(data.size) and linear(data.size) >= 0, index
        elif kind == "bool_or":
            assert any(map(literal, data.literals)), index
        elif kind == "exactly_one":
            assert sum(map(literal, data.literals)) == 1, index
        elif kind == "at_most_one":
            assert sum(map(literal, data.literals)) <= 1, index
        elif kind == "lin_max":
            assert linear(data.target) == max(map(linear, data.exprs)), index
        elif kind == "no_overlap":
            occupied = sorted(span for ref in data.intervals for span in interval(ref))
            assert all(first[1] <= second[0] for first, second in zip(occupied, occupied[1:])), index
        elif kind == "cumulative":
            deltas = defaultdict(int)
            for ref, demand in zip(data.intervals, data.demands, strict=True):
                for start, end in interval(ref):
                    deltas[start] += linear(demand)
                    deltas[end] -= linear(demand)
            workload = 0
            for tick in sorted(deltas):
                workload += deltas[tick]
                assert 0 <= workload <= linear(data.capacity), (index, tick, workload)
            assert workload == 0, index
        else:
            raise ValueError((index, kind))
    report = dict(variables=len(values), rows=len(proto.constraints), active=dict(counts))
    if old_rows is not None:
        report["suffix_active"] = suffix_count
    return report


def solve_cap(instance, cap, scope):
    built = build_model(instance, spatial=True, fleet=True)
    _add_transport_relaxation(instance, built, scope=EXACT_SCOPE)
    _add_ordered_missions(instance, built)
    built.model.clear_objective()
    built.model.add(built.makespan <= cap)
    validation = built.model.validate()
    assert not validation, validation
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 4 if scope == "expanded" else 1
    solver.parameters.random_seed = 4
    solver.parameters.max_time_in_seconds = 45 if scope == "expanded" else 3
    model = built.model.proto.SerializeToString(deterministic=True)
    outcome = budgeted_solve(solver, built.model)
    assert outcome.invoked
    status = solver.status_name(outcome.status)
    assert status in ("OPTIMAL", "INFEASIBLE", "FEASIBLE")
    if status in ("OPTIMAL", "FEASIBLE"):
        assert solver.value(built.makespan) <= cap
    stem = OUT / f"{scope}_cap_{cap}"
    stem.with_suffix(".model.pb").write_bytes(model)
    response = solver.response_proto.SerializeToString(deterministic=True)
    stem.with_suffix(".response.pb").write_bytes(response)
    return dict(status=status, cap=cap, solver_seconds=solver.wall_time,
                instance_hash=instance.content_hash(), no_inherited_floor=True,
                model_sha256=hash_bytes(model), response_sha256=hash_bytes(response))


def physical_objectives(raw):
    makespan = max(a["end"] for a in raw["actions"] if a["type"] == "D_sink")
    motion = sum(Fraction(str(s["end"])) - Fraction(str(s["start"]))
                 for s in raw["trajectories"] if s["type"] in {"MOVE", "EMPTY_MOVE", "TURN"})
    assert (makespan, motion) == (raw["objective"], raw["movement_objective"])
    return makespan, int(motion)


def exact_travel(a, b, speed):
    distance_squared = sum((Fraction(str(x)) - Fraction(str(y))) ** 2 for x, y in zip(a, b, strict=True))
    speed_squared = Fraction(str(speed)) ** 2
    for t in range(100):
        if t * t * speed_squared >= distance_squared:
            return t
    raise RuntimeError("control too large")


def operational_shape(instance):
    raw = instance.model_dump(mode="json")
    for field in ("solver_config", "seeds"):
        raw.pop(field)
    return raw


def main():
    assert snapshot(Path.cwd()) == (BASE / "release_snapshot.txt").read_text().strip()
    previous = OPT / "bounds_worktree/artifacts/certified_floor/run_expanded_c3_121"
    candidate = BASE / "bounds/expanded_direct_hint"
    c3, c3_solution = authenticated_proto(previous)
    strong, response = authenticated_proto(candidate)
    assert c3_solution.status == response.status == cp_model_pb2.OPTIMAL
    assert strong.variables == c3.variables and strong.constraints[:len(c3.constraints)] == c3.constraints
    assert len(strong.constraints) - len(c3.constraints) == 1368
    assert not strong.HasField("objective") and not strong.HasField("floating_point_objective")
    c1, c1_response = authenticated_proto(ARCHIVE / "full_objective_expanded")
    (makespan_index,) = c1.objective.vars
    assert c1_response.best_objective_bound == c1_response.objective_value == 121
    assert response.solution[makespan_index] == 121
    previous_counts = substitute(c3, c3_solution.solution)
    strong_counts = substitute(strong, response.solution, len(c3.constraints))
    assert sum(strong_counts["active"].values()) == 2571

    bundle_file = BASE.parent / "parallel_planner_upgrade/worktree/artifacts/warm_candidate8/expanded/bundle.json"
    bundle = read(bundle_file)
    expanded = Instance.model_validate(bundle["instance"])
    assert expanded.content_hash() == read(candidate / "result.json")["input_hash"]
    assert exact_closed_dock_witness(expanded, bundle["plan"])["valid"]
    assert physical_objectives(bundle["plan"]) == (271, 791)
    published = read(OPT / "evidence/case_certificates.json")["public"]["expanded_warm_0"]
    published_plan = Path(published["plan_path"])
    public_instance = load_instance(published_plan.parent.parent / "instance.json")
    assert operational_shape(public_instance) == operational_shape(expanded)
    public_plan = read(published_plan)
    assert exact_closed_dock_witness(public_instance, public_plan)["valid"]
    assert physical_objectives(public_plan) == (270, 782)

    root = Path.cwd()
    control = load_instance(root / "instances/tiny/layout_design_center.json")
    docks = {dock.id: dock.position for dock in control.docks}
    speed = control.vehicles[0].profile.speed
    from_source = exact_travel(docks["source_dock"], docks["dock_M0"], speed)
    to_sink = exact_travel(docks["dock_M0"], docks["sink_dock"], speed)
    arm_duration = {arm.id: arm.service_duration for arm in control.arms}
    services = arm_duration["R_source"] + 4 * arm_duration["R0"] + arm_duration["R_sink"]
    process = control.jobs[0].operations[0].alternatives[0].duration
    assert from_source == to_sink == 2 and services == 6 and process == 2
    assert services + process + from_source + to_sink == 12
    center_archive = BASE / "bounds/control_v2"
    summary_12, = [row for row in read(center_archive / "result.json")["controls"] if row["ceiling_ticks"] == 12]
    center_proto, center_response = authenticated_proto(center_archive / "12", summary_12)
    center_counts = substitute(center_proto, center_response.solution)
    assert sum(center_counts["active"].values()) == 97
    c1_decision = solve_cap(expanded, 120, "expanded")
    assert c1_decision["status"] == "INFEASIBLE", c1_decision
    controls = [solve_cap(control, cap, "center") for cap in (11, 12)]
    assert [row["status"] for row in controls] == ["INFEASIBLE", "OPTIMAL"]
    result = dict(relaxed_makespan=response.solution[makespan_index], strong=strong_counts, prior=previous_counts,
                  exact_floor=c1_decision, controls=controls, archived_center=center_counts,
                  physical_scores=[[271, 791], [270, 782]],
                  physical_gaps=[str(Fraction(150, 271)), str(Fraction(149, 270))])
    (OUT / "bounds_check.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
