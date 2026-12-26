"""Independent checker of P15-T07 lower-bound certificates.

Deliberately imports neither OR-Tools nor the routing, scheduling or
orchestration packages: it rebuilds every bound and every witness integer from
the instance alone, with exact Fraction/integer arithmetic, and demands exact
equality (types included) with the certificate. The proofs are in
``docs/math/p15-certified-bounds.md`` and, for the travel-aware families
(P16-T00b), ``docs/math/p16-travel-bounds.md``. The travel ticks are rebuilt
from the exact rational values of the floats the spatial validator reads and
its TOL (``fms.validation.spatial``, a validator module, not a solver).
"""

from fractions import Fraction

from fms.validation.spatial import TOL

KIND = "fms-lower-bound-certificate"
SCHEMA_VERSION = 1
SCOPE = "validated_spatial_makespan"
REQUIRED = ("machine_load", "vehicle_load", "dock_load")
KNOWN = ("machine_load", "vehicle_load", "dock_load", "job_chain", "machine_window",
         "job_chain_travel", "machine_window_travel")


class _Unavailable(Exception):
    pass


def _ticks(seconds, unit):
    q = Fraction(str(seconds)) / Fraction(str(unit))
    return q.numerator // q.denominator + (q.numerator % q.denominator != 0)


def _cdiv(a, b):
    return a // b + (a % b != 0)


def _same(a, b):
    """Exact structural equality; bool never equals int, float never equals int."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def _floats(value, path="$"):
    if isinstance(value, float):
        yield path
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _floats(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _floats(item, f"{path}[{index}]")


def _families(instance):
    """Recompute the integer data of each bound family from the instance."""
    src_dock, snk_dock = instance.layout.source_dock_id, instance.layout.sink_dock_id
    if src_dock is None or snk_dock is None:
        raise _Unavailable("UNSUPPORTED: explicit source and sink docks required")
    unit = instance.time_unit.seconds_per_tick
    arms = [(a, _ticks(a.service_duration, unit)) for a in instance.arms]
    src = [t for a, t in arms if a.serves_source]
    snk = [t for a, t in arms if a.serves_sink]
    if not src or not snk:
        raise _Unavailable("INFEASIBLE: no arm serves the source or the sink")
    src, snk = min(src), min(snk)
    arm = {}
    for m in instance.machines:
        times = [t for a, t in arms if m.id in a.compatible_machines]
        if times:
            arm[m.id] = min(times)
    dock_of = {m.id: m.dock for m in instance.machines}
    cap = {d.id: d.capacity for d in instance.docks}
    where = {d.id: [Fraction(d.position[0]), Fraction(d.position[1])] for d in instance.docks}
    jobs = []
    for job in instance.jobs:
        vehicles = sorted(v.id for v in instance.vehicles if job.load_class in v.compatible_load_classes)
        if not vehicles:
            raise _Unavailable(f"INFEASIBLE: no compatible vehicle for job {job.id}")
        speed = max(Fraction(v.profile.speed) for v in instance.vehicles if v.id in vehicles)
        ops = []
        for op in job.operations:
            alts = sorted((a.machine_id, _ticks(a.duration, unit)) for a in op.alternatives if a.machine_id in arm)
            if not alts:
                raise _Unavailable(f"INFEASIBLE: no machine with a permitted arm for {job.id}/{op.id}")
            ops.append(dict(
                id=op.id, machines=[m for m, _ in alts],
                arm=min(arm[m] for m, _ in alts),
                occ=min(arm[m] + p + arm[m] for m, p in alts),
                chain=min(arm[m] * 4 + p for m, p in alts),
                docks=sorted({dock_of[m] for m, _ in alts}),
                alts=[(m, arm[m], arm[m] * 4 + p, dock_of[m]) for m, p in alts],
            ))
        jobs.append(dict(id=job.id, release=_ticks(job.release, unit), vehicles=vehicles, ops=ops, speed=speed))
    return dict(src=src, snk=snk, arm=arm, cap=cap, jobs=jobs, src_dock=src_dock, snk_dock=snk_dock,
                where=where, unit=Fraction(unit))


def _groups(items, key):
    """Distinct id-sets of the items plus their union, in (size, ids) order."""
    sets = {tuple(key(i)) for i in items}
    sets.add(tuple(sorted({x for s in sets for x in s})))
    return sorted(sets, key=lambda s: (len(s), list(s)))


def _expected_machine_load(f):
    ops = [(j["id"], o) for j in f["jobs"] for o in j["ops"]]
    subsets = []
    for s in _groups([o for _, o in ops], lambda o: o["machines"]):
        work = sum(o["occ"] for _, o in ops if set(o["machines"]).issubset(s))
        subsets.append({"machines": list(s), "capacity": len(s), "work_ticks": work,
                        "lower_bound_ticks": _cdiv(work, len(s))})
    witness = {
        "arm_ticks_by_machine": {m: f["arm"][m] for m in sorted(f["arm"])},
        "operations": [{"job": j, "operation": o["id"], "machines": o["machines"], "min_occupancy_ticks": o["occ"]}
                       for j, o in ops],
        "subsets": subsets,
    }
    return max(x["lower_bound_ticks"] for x in subsets), witness


def _expected_vehicle_load(f):
    jobs = [{"job": j["id"], "vehicles": j["vehicles"], "missions": len(j["ops"]) + 1,
             "work_ticks": f["src"] + sum(2 * o["arm"] for o in j["ops"]) + f["snk"]} for j in f["jobs"]]
    pools = []
    for s in _groups(jobs, lambda j: j["vehicles"]):
        work = sum(j["work_ticks"] for j in jobs if set(j["vehicles"]).issubset(s))
        pools.append({"vehicles": list(s), "capacity": len(s), "work_ticks": work,
                      "lower_bound_ticks": _cdiv(work, len(s))})
    witness = {"source_ticks": f["src"], "sink_ticks": f["snk"], "jobs": jobs, "pools": pools}
    return max(x["lower_bound_ticks"] for x in pools), witness


def _expected_dock_load(f):
    n = len(f["jobs"])
    services = [([f["src_dock"]], n, n * f["src"]), ([f["snk_dock"]], n, n * f["snk"])]
    services += [(o["docks"], 2, 2 * o["arm"]) for j in f["jobs"] for o in j["ops"]]
    subsets = []
    for s in _groups(services, lambda x: sorted(set(x[0]))):
        inside = [x for x in services if set(x[0]).issubset(s)]
        capacity = sum(f["cap"][d] for d in s)
        work = sum(x[2] for x in inside)
        subsets.append({"docks": list(s), "capacity": capacity, "services": sum(x[1] for x in inside),
                        "work_ticks": work, "lower_bound_ticks": _cdiv(work, capacity)})
    witness = {"source_dock_service_ticks": f["src"], "sink_dock_service_ticks": f["snk"], "subsets": subsets}
    return max(x["lower_bound_ticks"] for x in subsets), witness


def _expected_job_chain(f):
    rows = []
    for j in f["jobs"]:
        ops = sum(o["chain"] for o in j["ops"])
        rows.append({"job": j["id"], "release_ticks": j["release"], "source_ticks": f["src"],
                     "operations_ticks": ops, "sink_ticks": f["snk"],
                     "lower_bound_ticks": j["release"] + f["src"] + ops + f["snk"]})
    return max(r["lower_bound_ticks"] for r in rows), {"jobs": rows}


def _expected_machine_window(f):
    ops = []
    for j in f["jobs"]:
        for k, o in enumerate(j["ops"]):
            before = sum(x["chain"] for x in j["ops"][:k])
            after = sum(x["chain"] for x in j["ops"][k + 1:])
            ops.append({"job": j["id"], "operation": o["id"], "machines": o["machines"],
                        "head_ticks": j["release"] + f["src"] + before + o["arm"],
                        "min_occupancy_ticks": o["occ"],
                        "tail_ticks": o["arm"] + after + f["snk"]})
    subsets = []
    for s in _groups(ops, lambda o: o["machines"]):
        inside = [o for o in ops if set(o["machines"]).issubset(s)]
        work = sum(o["min_occupancy_ticks"] for o in inside)
        head = min(o["head_ticks"] for o in inside)
        tail = min(o["tail_ticks"] for o in inside)
        subsets.append({"machines": list(s), "capacity": len(s), "work_ticks": work,
                        "min_head_ticks": head, "min_tail_ticks": tail,
                        "lower_bound_ticks": head + _cdiv(work, len(s)) + tail})
    return max(x["lower_bound_ticks"] for x in subsets), {"operations": ops, "subsets": subsets}


def _leg(f, j, a, b, legs):
    """Minimal ticks of one loaded MOVE from dock a to dock b for job j (recorded in legs)."""
    if a == b:
        return 0
    key = (tuple(j["vehicles"]), a, b)
    if key in legs:
        return legs[key]
    d2 = (f["where"][a][0] - f["where"][b][0]) ** 2 + (f["where"][a][1] - f["where"][b][1]) ** 2
    tol = Fraction(TOL)
    t = 0
    if d2 > (2 * tol) ** 2:
        # least t >= 1 with (t * (speed * unit + TOL))^2 >= d^2: doubling, then bisection
        step = j["speed"] * f["unit"] + tol
        hi = 1
        while (hi * step) ** 2 < d2:
            hi *= 2
        lo = hi // 2  # (lo * step)^2 < d^2, or lo == 0
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if (mid * step) ** 2 < d2:
                lo = mid
            else:
                hi = mid
        t = hi
    legs[key] = t
    return t


def _travel_dp(f, j, legs):
    """Backward values S[k][m] and forward values P[k][m] of the job's dock chain (exact integers)."""
    ops = j["ops"]
    n = len(ops)
    after = [dict() for _ in range(n)]
    for k in range(n - 1, -1, -1):
        for m, _, _, dock in ops[k]["alts"]:
            if k == n - 1:
                after[k][m] = _leg(f, j, dock, f["snk_dock"], legs)
            else:
                after[k][m] = min(_leg(f, j, dock, d2, legs) + c2 + after[k + 1][m2]
                                  for m2, _, c2, d2 in ops[k + 1]["alts"])
    before = [dict() for _ in range(n)]
    for k in range(n):
        for m, _, _, dock in ops[k]["alts"]:
            if k == 0:
                before[k][m] = _leg(f, j, f["src_dock"], dock, legs)
            else:
                before[k][m] = min(before[k - 1][m1] + c1 + _leg(f, j, d1, dock, legs)
                                   for m1, _, c1, d1 in ops[k - 1]["alts"])
    return before, after


def _legs_rows(legs):
    return [{"vehicles": list(v), "origin": a, "destination": b, "travel_ticks": t}
            for (v, a, b), t in sorted((k, t) for k, t in legs.items() if k[1] != k[2])]


def _expected_job_chain_travel(f):
    legs, rows = {}, []
    for j in f["jobs"]:
        before, after = _travel_dp(f, j, legs)
        ops = j["ops"]
        if ops:
            total = min(before[0][m] + c + after[0][m] for m, _, c, _ in ops[0]["alts"])
        else:
            total = _leg(f, j, f["src_dock"], f["snk_dock"], legs)
        # lexicographically smallest machine sequence attaining the minimum, rebuilt greedily
        path, chains, remaining, at = [], 0, total, f["src_dock"]
        for k, o in enumerate(ops):
            for m, _, c, dock in o["alts"]:  # alts are sorted by machine id
                if _leg(f, j, at, dock, legs) + c + after[k][m] == remaining:
                    path.append(m)
                    chains += c
                    remaining = after[k][m]
                    at = dock
                    break
        rows.append({"job": j["id"], "release_ticks": j["release"], "source_ticks": f["src"],
                     "machines": path, "operations_ticks": chains, "travel_ticks": total - chains,
                     "sink_ticks": f["snk"],
                     "lower_bound_ticks": j["release"] + f["src"] + total + f["snk"]})
    return max(r["lower_bound_ticks"] for r in rows), {"travel": _legs_rows(legs), "jobs": rows}


def _expected_machine_window_travel(f):
    legs, ops = {}, []
    for j in f["jobs"]:
        before, after = _travel_dp(f, j, legs)
        for k, o in enumerate(j["ops"]):
            ops.append({"job": j["id"], "operation": o["id"], "machines": o["machines"],
                        "head_ticks": j["release"] + f["src"] + min(before[k][m] + a for m, a, _, _ in o["alts"]),
                        "min_occupancy_ticks": o["occ"],
                        "tail_ticks": min(a + after[k][m] for m, a, _, _ in o["alts"]) + f["snk"]})
    subsets = []
    for s in _groups(ops, lambda o: o["machines"]):
        inside = [o for o in ops if set(o["machines"]).issubset(s)]
        work = sum(o["min_occupancy_ticks"] for o in inside)
        head = min(o["head_ticks"] for o in inside)
        tail = min(o["tail_ticks"] for o in inside)
        subsets.append({"machines": list(s), "capacity": len(s), "work_ticks": work,
                        "min_head_ticks": head, "min_tail_ticks": tail,
                        "lower_bound_ticks": head + _cdiv(work, len(s)) + tail})
    return max(x["lower_bound_ticks"] for x in subsets), {"travel": _legs_rows(legs), "operations": ops,
                                                          "subsets": subsets}


_EXPECTED = {
    "machine_load": _expected_machine_load, "vehicle_load": _expected_vehicle_load,
    "dock_load": _expected_dock_load, "job_chain": _expected_job_chain,
    "machine_window": _expected_machine_window,
    "job_chain_travel": _expected_job_chain_travel,
    "machine_window_travel": _expected_machine_window_travel,
}


def _is_int(value):
    return type(value) is int


def verify_certificate(instance, certificate) -> dict:
    """Return {valid, errors}. Every integer is recomputed from the instance."""
    errors = []
    if type(certificate) is not dict:
        return {"valid": False, "errors": ["certificate must be a JSON object"]}
    for path in _floats(certificate):
        errors.append(f"floating-point number at {path}")
    if certificate.get("kind") != KIND:
        errors.append(f"kind must be {KIND}")
    if not _same(certificate.get("schema_version"), SCHEMA_VERSION):
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    if certificate.get("scope") != SCOPE:
        errors.append(f"scope must be {SCOPE}")
    if certificate.get("instance_hash") != instance.content_hash():
        errors.append("instance_hash differs from Instance.content_hash()")
    if certificate.get("instance_id") != instance.instance_id:
        errors.append("instance_id differs from the instance")
    if not _same(certificate.get("horizon"), instance.horizon):
        errors.append("horizon differs from the instance")
    try:
        families = _families(instance)
    except _Unavailable as exc:
        return {"valid": False, "errors": errors + [f"no bound is certifiable for this instance: {exc}"]}
    bounds = certificate.get("bounds")
    if type(bounds) is not list or not bounds:
        return {"valid": False, "errors": errors + ["bounds must be a non-empty list"]}
    names = [b.get("name") if type(b) is dict else None for b in bounds]
    for name in REQUIRED:
        if names.count(name) != 1:
            errors.append(f"bound {name} must appear exactly once")
    values = []
    for index, bound in enumerate(bounds):
        if type(bound) is not dict:
            errors.append(f"bounds[{index}] must be an object")
            continue
        name = bound.get("name")
        if name not in KNOWN:
            errors.append(f"bounds[{index}]: unknown bound name {name!r}")
            continue
        if names.count(name) != 1:
            if name not in REQUIRED:
                errors.append(f"bound {name} must appear at most once")
            continue
        if set(bound) != {"name", "relaxes", "lower_bound_ticks", "witness"}:
            errors.append(f"{name}: fields must be name, relaxes, lower_bound_ticks, witness")
        relaxes = bound.get("relaxes")
        if type(relaxes) is not list or not relaxes or not all(type(r) is str and r for r in relaxes):
            errors.append(f"{name}: relaxes must be a non-empty list of non-empty strings")
        value, witness = _EXPECTED[name](families)
        claimed = bound.get("lower_bound_ticks")
        if not _same(claimed, value):
            errors.append(f"{name}: lower_bound_ticks {claimed!r} differs from recomputed {value}")
        if not _same(bound.get("witness"), witness):
            errors.append(f"{name}: witness differs from the integers recomputed from the instance")
        if _is_int(claimed):
            values.append((name, claimed))
    lower = certificate.get("lower_bound_ticks")
    if not _is_int(lower) or lower < 0:
        errors.append("lower_bound_ticks must be a nonnegative integer")
    elif values and lower != max(v for _, v in values):
        errors.append(f"lower_bound_ticks {lower} is not the maximum of the named bounds")
    if certificate.get("bound_name") not in [n for n, v in values if v == lower]:
        errors.append("bound_name does not name a bound that attains lower_bound_ticks")
    if _is_int(lower) and lower > instance.horizon:
        errors.append("lower_bound_ticks exceeds the horizon: no bound is published for an infeasible instance")
    return {"valid": not errors, "errors": errors}


def gap(makespan: int, lower_bound: int, bound_name: str) -> dict:
    """AGENTS.md section 6: gap = (Cmax - LB) / Cmax naming the bound."""
    if type(makespan) is not int or makespan <= 0:
        raise ValueError("makespan must be a positive integer number of ticks")
    return {
        "makespan_ticks": makespan, "lower_bound_ticks": lower_bound, "bound_name": bound_name,
        "numerator": makespan - lower_bound, "denominator": makespan,
        "value": (makespan - lower_bound) / makespan,
        "makespan_respects_bound": makespan >= lower_bound,
    }
