"""Independently substitute the archived CP vectors and reconstruct the extra cuts."""
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from math import ceil, isqrt
from pathlib import Path
import json

from ortools.sat import cp_model_pb2

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.snapshot import snapshot
from fms.routing.mission_bounds import _add_ordered_missions
from fms.routing.mission_dock_bounds import exact_closed_dock_witness
from fms.routing.parallel_bounds import EXACT_SCOPE, _add_transport_relaxation
from fms.scheduling.handling_model import build_model
from fms.simulation.spacetime_replay import verify_bundle

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ARTIFACTS = BASE.parent
A121 = BASE / "bounds/expanded_direct_hint"
OLD = ARTIFACTS / "fms_optimization/bounds_worktree/artifacts/certified_floor/run_expanded_c3_121"
C1 = ARTIFACTS / "mission_certification/bounds_worktree/artifacts/mission_bounds/full_objective_expanded"
PHYSICAL = ARTIFACTS / "parallel_planner_upgrade/worktree/artifacts/warm_candidate8/expanded/bundle.json"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def load_pair(folder):
    model = cp_model_pb2.CpModelProto.FromString((folder / "model.pb").read_bytes())
    response = cp_model_pb2.CpSolverResponse.FromString((folder / "response.pb").read_bytes())
    return model, response


def check_assignment(model, values):
    def domain(value, pairs):
        return any(low <= value <= high for low, high in zip(pairs[::2], pairs[1::2], strict=True))

    def var(index):
        return values[index] if index >= 0 else -values[-index - 1]

    def lit(index):
        return values[index] if index >= 0 else 1 - values[-index - 1]

    def expr(e):
        return e.offset + sum(var(i) * weight for i, weight in zip(e.vars, e.coeffs, strict=True))

    assert len(values) == len(model.variables)
    for i, declared in enumerate(model.variables):
        assert domain(values[i], declared.domain), (i, declared.name)
    active = {i for i, c in enumerate(model.constraints) if all(map(lit, c.enforcement_literal))}
    counts = Counter()
    for i in sorted(active):
        constraint = model.constraints[i]
        kind = constraint.WhichOneof("constraint")
        row = getattr(constraint, kind)
        counts[kind] += 1
        if kind == "linear":
            score = sum(var(k) * weight for k, weight in zip(row.vars, row.coeffs, strict=True))
            assert domain(score, row.domain), (i, score, row)
        elif kind == "interval":
            assert expr(row.size) >= 0
            assert expr(row.start) + expr(row.size) == expr(row.end), i
        elif kind in ("exactly_one", "at_most_one", "bool_or"):
            score = sum(map(lit, row.literals))
            assert {"exactly_one": score == 1, "at_most_one": score <= 1, "bool_or": score >= 1}[kind], i
        elif kind == "lin_max":
            assert max(map(expr, row.exprs)) == expr(row.target), i
        elif kind in ("no_overlap", "cumulative"):
            loads = Counter()
            cap = 1 if kind == "no_overlap" else expr(row.capacity)
            for j, demand in enumerate(row.intervals):
                if demand not in active:
                    continue
                span = model.constraints[demand].interval
                amount = 1 if kind == "no_overlap" else expr(row.demands[j])
                loads.update({tick: amount for tick in range(expr(span.start), expr(span.end))})
            assert max(loads.values(), default=0) <= cap, i
        else:
            raise ValueError((i, kind))
    return dict(counts)


def travel(origin, dest, compatible, unit):
    speed = max(Fraction(str(v.profile.speed)) for v in compatible)
    squared = sum((Fraction(str(x)) - Fraction(str(y))) ** 2 for x, y in zip(origin, dest, strict=True))
    ratio = squared / (speed * unit) ** 2
    result = isqrt(ratio.numerator // ratio.denominator)
    return result + int(result * result < ratio)


def free_assignment_analysis(instance, built, model, solution):
    horizon = 121
    unit = Fraction(str(instance.time_unit.seconds_per_tick))
    job_by_id = {job.id: job for job in instance.jobs}
    durations = {(op.id, alt.machine_id): ceil(Fraction(str(alt.duration)) / unit)
                 for job in instance.jobs for op in job.operations for alt in op.alternatives}
    arms = {arm.id: ceil(Fraction(str(arm.service_duration)) / unit) for arm in instance.arms}
    docks = {dock.id: dock for dock in instance.docks}
    jobs = defaultdict(lambda: defaultdict(list))
    for presence, action in built.exports:
        kind = action["type"]
        job = job_by_id[action["job_id"]]
        resources = {entry["kind"]: entry["id"] for entry in action["resources"]}
        group = [v for v in instance.vehicles if job.load_class in v.compatible_load_classes]
        arrival = 0
        if kind == "MOVE":
            p = travel(docks[action["origin_dock_id"]].position, docks[action["destination_dock_id"]].position, group, unit)
            chain_index = 1 + 6 * int(action["mission_id"].rsplit("/", 1)[1])
        elif kind == "C_source":
            p = arms[resources["arm"]]
            chain_index = 0
        elif kind == "D_sink":
            p = arms[resources["arm"]]
            chain_index = 6 * len(job.operations) + 2
        else:
            index = [op.id for op in job.operations].index(action["operation_id"])
            chain_index = 2 + 6 * index + ("D", "L", "PROCESS", "U", "C").index(kind)
            p = durations[action["operation_id"], action["machine_id"]] if kind == "PROCESS" else arms[resources["arm"]]
        if kind in ("C", "C_source"):
            arrival = min(ceil(Fraction(str(v.availability)) / unit) +
                          travel(v.initial_position, docks[resources["dock"]].position, [v], unit) for v in group)
        jobs[job.id][chain_index].append((p, arrival, presence.index, resources, action))
    services = defaultdict(list)
    visits = defaultdict(list)
    optional_visits = defaultdict(list)
    endpoint_rows = []
    never = windows = 0
    for job in instance.jobs:
        indexed = jobs[job.id]
        assert set(indexed) == set(range(6 * len(job.operations) + 3)), (job.id, sorted(indexed))
        head = ceil(Fraction(str(job.release)) / unit)
        for j, options in sorted(indexed.items()):
            head = max(head, min(arrival for _, arrival, *_ in options))
            tail = sum(min(p for p, *_ in later) for k, later in indexed.items() if k > j)
            selected, = [(p, r, a) for p, _, literal, r, a in options if solution[literal]]
            p, resources, action = selected
            start, end = (solution[action[name].index] for name in ("start", "end"))
            assert head <= start <= end - p and end <= horizon - tail
            for label in ("arm", "dock"):
                if label in resources:
                    services[label].append((head, tail, [(q, r[label]) for q, _, _, r, _ in options]))
            endpoint_rows.append((action["start"].index, action["end"].index, head, tail))
            if "dock" in resources:
                visits[resources["dock"]].append((start, end, action["type"], action["mission_id"]))
                for _, _, literal, loc, optional in options:
                    optional_visits[loc["dock"]].append((literal, optional))
            if "arm" in resources:
                never += sum(head + q > horizon - tail for q, *_ in options)
            head += min(p for p, *_ in options)
            windows += 1

    floors = {}
    emitted = {}
    for typ, tasks in services.items():
        alphabet = sorted({r for _, _, modes in tasks for _, r in modes})
        best = (0, {})
        for amount in range(1, len(alphabet) + 1):
            for pool in combinations(alphabet, amount):
                mandatory = [(head, tail, min(p for p, _ in modes)) for head, tail, modes in tasks
                             if set(r for _, r in modes) <= set(pool)]
                if mandatory:
                    head = min(h for h, _, _ in mandatory)
                    tail = min(t for _, t, _ in mandatory)
                    work = sum(p for _, _, p in mandatory)
                    cap = amount if typ == "arm" else sum(docks[dock].capacity for dock in pool)
                    floor = head + (work + cap - 1) // cap + tail
                    if floor > best[0]:
                        best = floor, dict(pool=pool, head=head, tail=tail, work=work, capacity=cap)
        floors[typ] = (best[0], best[1])
        rows = 0
        for resource in alphabet:
            data = [(head, horizon-tail, p) for head, tail, modes in tasks for p, res in modes
                    if res == resource and head + p <= horizon-tail]
            points = {0, horizon}
            for h, d, p in data:
                points.update((h, h+p, d-p, d))
            cap = 1 if typ == "arm" else docks[resource].capacity
            for a, b in combinations(sorted(points), 2):
                work = sum(min(max(0, min(s+p, b) - max(s, a)) for s in range(h, d-p+1))
                           for h, d, p in data)
                rows += work > cap * (b-a)
        emitted[typ] = rows

    mission_ids = [mission["id"] for mission in built.missions]
    arcs = defaultdict(list)
    for i, variable in enumerate(model.variables):
        if variable.name.startswith("successor:"):
            _, _, before, after = variable.name.split(":")
            arcs[mission_ids[int(before)], mission_ids[int(after)]].append(i)
    contacts = []
    for dock, intervals in visits.items():
        for first, second in combinations(sorted(intervals), 2):
            assert first[1] <= second[0]
            if first[1] == second[0]:
                left_load = first[2] in ("C", "C_source")
                right_load = second[2] in ("C", "C_source")
                assert left_load != right_load
                if left_load:
                    assert first[3] == second[3]
                else:
                    assert any(solution[i] for i in arcs[first[3], second[3]])
                contacts.append([dock, first[1], first[3], second[3]])
    return dict(floors=floors, energy_windows=emitted, precedence_activities=windows,
                infeasible_service_modes=never, accepted_dock_ties=sorted(contacts)), endpoint_rows, optional_visits, arcs


def check_added_rows(rows, endpoints, built, visits, arcs):
    """Reconstruct each linear row independently, ignoring term/constraint order."""
    infinity = (1 << 63) - 1
    expected = Counter()

    def add(literals, terms, low_high):
        expected[tuple(sorted(literals)), tuple(sorted(terms)), low_high] += 1

    for start, end, head, tail in endpoints:
        add((), ((start, 1),), (head, infinity))
        add((), ((end, 1), (built.makespan.index, -1)), (-infinity - 1, -tail))

    for at_dock in visits.values():
        for (lit_a, a), (lit_b, b) in combinations(at_dock, 2):
            if (a["type"] in ("C", "C_source")) == (b["type"] in ("C", "C_source")):
                continue
            for x, y in ((a, b), (b, a)):
                earlier_load = x["type"] in ("C", "C_source")
                if earlier_load and x["mission_id"] == y["mission_id"]:
                    continue
                conditions = [lit_a, lit_b]
                if not earlier_load:
                    conditions.extend(-i-1 for i in arcs[x["mission_id"], y["mission_id"]])
                add(conditions, ((x["end"].index, 1), (y["start"].index, -1)),
                    (-infinity-1, -1, 1, infinity))

    actual = Counter()
    for row in rows:
        assert row.WhichOneof("constraint") == "linear"
        sig = (tuple(sorted(row.enforcement_literal)),
               tuple(sorted(zip(row.linear.vars, row.linear.coeffs, strict=True))),
               tuple(row.linear.domain))
        actual[sig] += 1
    assert actual == expected, (len(actual), len(expected), list((actual - expected).items())[:2],
                                list((expected - actual).items())[:2])
    return dict(row_count=sum(expected.values()), added_endpoint_rows=2*len(endpoints),
                added_mixed_contact_rows=sum(expected.values())-2*len(endpoints))


def main():
    frozen = (BASE / "candidate_snapshot.txt").read_text().strip()
    assert snapshot(Path.cwd()) == frozen
    metadata = read(A121 / "result.json")
    assert sha(A121 / "model.pb") == metadata["model_sha256"]
    assert sha(A121 / "response.pb") == metadata["response_sha256"]
    model, answer = load_pair(A121)
    old_model, old_answer = load_pair(OLD)
    c1_model, c1_answer = load_pair(C1)
    assert answer.status == old_answer.status == c1_answer.status == cp_model_pb2.OPTIMAL
    assert not model.HasField("objective") and not old_model.HasField("objective")
    assert c1_answer.objective_value == c1_answer.best_objective_bound == 121
    assert len(model.variables) == len(old_model.variables) == len(c1_model.variables)
    assert model.variables == old_model.variables == c1_model.variables
    assert not model.assumptions
    assert list(model.solution_hint.values) == list(old_answer.solution)
    assert model.solution_hint.vars == list(range(len(model.variables)))
    c3_count = len(old_model.constraints)
    assert model.constraints[:c3_count] == old_model.constraints
    count = check_assignment(model, answer.solution)
    assert check_assignment(old_model, old_answer.solution)
    assert check_assignment(c1_model, c1_answer.solution)
    physical = read(PHYSICAL)
    instance = Instance.model_validate(physical["instance"])
    assert instance.content_hash() == metadata["input_hash"] and physical["plan"]["objective"] == 271
    assert verify_bundle(instance, physical["plan"])["report"]["executable"]
    witness = exact_closed_dock_witness(instance, physical["plan"])
    assert witness["valid"], witness
    built = build_model(instance, fleet=True, spatial=True)
    _add_transport_relaxation(instance, built, scope=EXACT_SCOPE)
    inherited = read(C1 / "result.json")["inherited_lower_ticks"]
    built.model.add(built.makespan >= inherited)
    built.model.add(built.makespan <= physical["plan"]["objective"])
    _add_ordered_missions(instance, built, hint_plan=physical["plan"])
    assert built.model.proto.SerializeToString(deterministic=True) == (C1 / "model.pb").read_bytes()
    assert answer.solution[built.makespan.index] == 121
    assert answer.solution[built.makespan.index] == old_answer.solution[built.makespan.index]
    energy, endpoints, visits, arcs = free_assignment_analysis(instance, built, model, answer.solution)
    added = check_added_rows(model.constraints[c3_count:], endpoints, built, visits, arcs)
    assert energy["precedence_activities"] == 252
    assert energy["floors"]["arm"][0] == 74 and energy["floors"]["dock"][0] == 71
    assert energy["energy_windows"] == {"arm": 0, "dock": 0}
    assert energy["infeasible_service_modes"] == 0
    changes = sum(a != b for a, b in zip(answer.solution, old_answer.solution, strict=True))
    altered_choices = sum(a != b and v.name.startswith(("x:", "group:", "first:", "successor:"))
                          for a, b, v in zip(answer.solution, old_answer.solution, model.variables, strict=True))
    assert changes and altered_choices
    controls = BASE / "bounds/control_v2"
    control_11, control_response_11 = load_pair(controls / "11")
    control_12, control_response_12 = load_pair(controls / "12")
    assert control_response_11.status == cp_model_pb2.INFEASIBLE
    assert control_response_12.status == cp_model_pb2.OPTIMAL
    control_count = check_assignment(control_12, control_response_12.solution)
    tiny = load_instance(Path("instances/tiny/layout_design_center.json"))
    arm = min(ceil(Fraction(str(a.service_duration))) for a in tiny.arms)
    job, = tiny.jobs
    operation, = job.operations
    alt, = operation.alternatives
    machine = next(m for m in tiny.machines if m.id == alt.machine_id)
    source, middle, sink = (next(d.position for d in tiny.docks if d.id == dock)
                           for dock in (tiny.layout.source_dock_id, machine.dock, tiny.layout.sink_dock_id))
    vehicles = [v for v in tiny.vehicles if job.load_class in v.compatible_load_classes]
    transit = travel(source, middle, vehicles, 1) + travel(middle, sink, vehicles, 1)
    hand = 6 * arm
    process = ceil(Fraction(str(alt.duration)))
    assert hand + process + transit == 12
    result = dict(snapshot=frozen, assigned_variables=len(answer.solution), active_constraints=count,
                  archived_prefix_constraints=c3_count, witness_makespan=121, differing_values=changes,
                  independently_reconstructed_rows=added,
                  differing_machine_or_vehicle_choices=altered_choices, independently_calculated=energy,
                  production_snapshot_c1_rebuild_matches=True, physical_witness=witness,
                  center_control={"chain_minimum": 12, "handling": hand, "process": process,
                                  "travel": transit, "active_constraints_at_12": control_count},
                  inputs_sha256={str(p): sha(p) for p in (A121/"model.pb", A121/"response.pb",
                                 OLD/"model.pb", OLD/"response.pb", PHYSICAL)})
    (HERE / "bounds_check.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
