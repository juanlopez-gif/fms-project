"""Certified relaxation lower bounds of the validated spatial makespan (P15-T07).

Each bound keeps one family of constraints of the independent spatial validator
(``fms.validation.spacetime.verify``) and relaxes the rest. Every quantity is an
integer number of ticks; the certificate contains no floating-point number. The
proofs are in ``docs/math/p15-certified-bounds.md``; the independent checker is
``fms.validation.bound_certificate``.

Common minimal durations (all exact integer ceilings of decimal seconds):

* ``source``: minimum service ticks of an arm with ``serves_source`` (C_source);
* ``sink``: minimum service ticks of an arm with ``serves_sink`` (D_sink);
* ``arm[m]``: minimum service ticks of an arm whose ``compatible_machines``
  contains machine ``m`` (each of D, L, U, C on ``m``);
* ``process[o, m]``: processing ticks of operation ``o`` on machine ``m``.

An alternative is *usable* when its machine has at least one permitted arm.

The travel-aware families (P16-T00b, ``job_chain_travel`` and
``machine_window_travel``; proof in ``docs/math/p16-travel-bounds.md``) add the
minimal number of ticks of the loaded MOVE between consecutive docks of a piece,
derived from the validator's exact TRAVEL_DISTANCE test with the exact rational
values of the floats it reads (speed, seconds_per_tick, dock coordinates, TOL).
"""

from fractions import Fraction
from math import isqrt

from fms.domain.schemas import Instance
from fms.validation.spatial import TOL

KIND = "fms-lower-bound-certificate"
SCHEMA_VERSION = 1
SCOPE = "validated_spatial_makespan"
PROOF = "docs/math/p15-certified-bounds.md"
REQUIRED = ("machine_load", "vehicle_load", "dock_load")
RELAXES = {
    "machine_load": [
        "job precedence, release dates and travel",
        "arm, dock, buffer and vehicle capacities",
        "machine calendars",
        "arm reach and obstacles (only the logical arm permission is kept)",
    ],
    "vehicle_load": [
        "job precedence and release dates",
        "loaded and empty travel time (MOVE counted as zero ticks)",
        "vehicle availability",
        "machine, arm, dock and buffer capacities",
        "arm reach and obstacles (only the logical arm permission is kept)",
    ],
    "dock_load": [
        "job precedence and release dates",
        "travel and vehicle capacity",
        "machine, arm and buffer capacities",
        "arm reach and obstacles (only the logical arm permission is kept)",
    ],
    "job_chain": [
        "every capacity (machine, arm, dock, buffer, vehicle)",
        "travel time (MOVE counted as zero ticks)",
        "vehicle availability and machine calendars",
        "arm reach and obstacles (only the logical arm permission is kept)",
    ],
    "machine_window": [
        "arm, dock, buffer and vehicle capacities",
        "travel time (MOVE counted as zero ticks)",
        "vehicle availability and machine calendars",
        "arm reach and obstacles (only the logical arm permission is kept)",
    ],
    "job_chain_travel": [
        "every capacity (machine, arm, dock, buffer, vehicle)",
        "loaded travel beyond the straight line between docks at the fastest compatible vehicle speed "
        "(obstacles, routing and turns ignored); empty travel",
        "vehicle availability and machine calendars",
        "arm reach and obstacles (only the logical arm permission is kept)",
    ],
    "machine_window_travel": [
        "arm, dock, buffer and vehicle capacities",
        "loaded travel beyond the straight line between docks at the fastest compatible vehicle speed "
        "(obstacles, routing and turns ignored); empty travel",
        "vehicle availability and machine calendars",
        "arm reach and obstacles (only the logical arm permission is kept)",
    ],
}
ORDER = ("machine_load", "vehicle_load", "dock_load", "job_chain", "machine_window",
         "job_chain_travel", "machine_window_travel")


class BoundUnavailable(ValueError):
    """No certificate: unsupported instance or infeasibility proved by the analysis."""

    def __init__(self, status: str, reason: str):
        super().__init__(f"{status}: {reason}")
        self.status = status
        self.reason = reason


def _ceil_ticks(seconds, unit) -> int:
    value = Fraction(str(seconds)) / Fraction(str(unit))
    return -(-value.numerator // value.denominator)


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def _travel_ticks(origin, destination, speed: Fraction, unit: Fraction) -> int:
    """Lower bound of the integer ticks of one loaded MOVE between two dock positions.

    Exact rationals only (squares are compared, no square root): 0 when the
    distance d satisfies d <= 2*TOL (a zero-duration MOVE may pass the float
    ZERO_TRAVEL test), otherwise the least integer t with t*(speed*unit + TOL) >= d.
    """
    square = sum((a - b) ** 2 for a, b in zip(origin, destination))
    tol = Fraction(TOL)
    if square <= 4 * tol * tol:
        return 0
    ratio = square / (speed * unit + tol) ** 2
    ticks = isqrt(ratio.numerator // ratio.denominator)
    while ticks * ticks * ratio.denominator < ratio.numerator:
        ticks += 1
    return ticks


class _Data:
    """Integer minimal durations and usable alternatives of one instance."""

    def __init__(self, instance: Instance):
        layout = instance.layout
        if layout.source_dock_id is None or layout.sink_dock_id is None:
            raise BoundUnavailable("UNSUPPORTED", "explicit source and sink docks required")
        unit = instance.time_unit.seconds_per_tick
        arm_ticks = {a.id: _ceil_ticks(a.service_duration, unit) for a in instance.arms}
        self.source_dock = layout.source_dock_id
        self.sink_dock = layout.sink_dock_id
        source = [arm_ticks[a.id] for a in instance.arms if a.serves_source]
        sink = [arm_ticks[a.id] for a in instance.arms if a.serves_sink]
        if not source or not sink:
            raise BoundUnavailable("INFEASIBLE", "no arm serves the source or the sink")
        self.source, self.sink = min(source), min(sink)
        self.arm = {}
        for machine in instance.machines:
            permitted = [arm_ticks[a.id] for a in instance.arms if machine.id in a.compatible_machines]
            if permitted:
                self.arm[machine.id] = min(permitted)
        self.machine_dock = {m.id: m.dock for m in instance.machines}
        self.dock_capacity = {d.id: d.capacity for d in instance.docks}
        self.unit_exact = Fraction(unit)
        self.dock_position = {d.id: tuple(Fraction(c) for c in d.position) for d in instance.docks}
        self.job_speed = {}
        self.jobs = []
        for job in instance.jobs:
            pool = sorted(v.id for v in instance.vehicles if job.load_class in v.compatible_load_classes)
            if not pool:
                raise BoundUnavailable("INFEASIBLE", f"no compatible vehicle for job {job.id}")
            self.job_speed[job.id] = max(Fraction(v.profile.speed) for v in instance.vehicles if v.id in pool)
            operations = []
            for op in job.operations:
                usable = {a.machine_id: _ceil_ticks(a.duration, unit)
                          for a in op.alternatives if a.machine_id in self.arm}
                if not usable:
                    raise BoundUnavailable("INFEASIBLE", f"no machine with a permitted arm for {job.id}/{op.id}")
                operations.append((op.id, dict(sorted(usable.items()))))
            self.jobs.append(dict(id=job.id, release=_ceil_ticks(job.release, unit),
                                  vehicles=pool, operations=operations))

    def min_arm(self, usable):
        return min(self.arm[m] for m in usable)

    def chain(self, usable):
        """Minimal D+L+PROCESS+U+C ticks of one operation."""
        return min(4 * self.arm[m] + p for m, p in usable.items())

    def occupancy(self, usable):
        """Minimal machine occupancy L+PROCESS+U of one operation."""
        return min(2 * self.arm[m] + p for m, p in usable.items())


def _subset_key(subset):
    return (len(subset), sorted(subset))


def _machine_load(data):
    operations = [(job["id"], op_id, frozenset(usable), data.occupancy(usable))
                  for job in data.jobs for op_id, usable in job["operations"]]
    subsets = {machines for _, _, machines, _ in operations}
    subsets.add(frozenset().union(*subsets))
    rows = []
    for subset in sorted(subsets, key=_subset_key):
        work = sum(w for _, _, machines, w in operations if machines <= subset)
        rows.append(dict(machines=sorted(subset), capacity=len(subset), work_ticks=work,
                         lower_bound_ticks=_ceil_div(work, len(subset))))
    witness = dict(
        arm_ticks_by_machine=dict(sorted(data.arm.items())),
        operations=[dict(job=j, operation=o, machines=sorted(m), min_occupancy_ticks=w)
                    for j, o, m, w in operations],
        subsets=rows,
    )
    return max(r["lower_bound_ticks"] for r in rows), witness


def _vehicle_load(data):
    jobs = []
    for job in data.jobs:
        ops = [usable for _, usable in job["operations"]]
        work = data.source + data.sink + sum(2 * data.min_arm(usable) for usable in ops)
        jobs.append(dict(job=job["id"], vehicles=job["vehicles"], missions=len(ops) + 1, work_ticks=work))
    pools = {frozenset(j["vehicles"]) for j in jobs}
    pools.add(frozenset().union(*pools))
    rows = []
    for pool in sorted(pools, key=_subset_key):
        work = sum(j["work_ticks"] for j in jobs if frozenset(j["vehicles"]) <= pool)
        rows.append(dict(vehicles=sorted(pool), capacity=len(pool), work_ticks=work,
                         lower_bound_ticks=_ceil_div(work, len(pool))))
    witness = dict(source_ticks=data.source, sink_ticks=data.sink, jobs=jobs, pools=rows)
    return max(r["lower_bound_ticks"] for r in rows), witness


def _dock_load(data):
    services = []  # (frozenset of possible docks, count, minimal work)
    n = len(data.jobs)
    services.append((frozenset([data.source_dock]), n, n * data.source))
    services.append((frozenset([data.sink_dock]), n, n * data.sink))
    for job in data.jobs:
        for _, usable in job["operations"]:
            docks = frozenset(data.machine_dock[m] for m in usable)
            services.append((docks, 2, 2 * data.min_arm(usable)))
    subsets = {docks for docks, _, _ in services}
    subsets.add(frozenset().union(*subsets))
    rows = []
    for subset in sorted(subsets, key=_subset_key):
        chosen = [(c, w) for docks, c, w in services if docks <= subset]
        capacity = sum(data.dock_capacity[d] for d in subset)
        work = sum(w for _, w in chosen)
        rows.append(dict(docks=sorted(subset), capacity=capacity, services=sum(c for c, _ in chosen),
                         work_ticks=work, lower_bound_ticks=_ceil_div(work, capacity)))
    witness = dict(source_dock_service_ticks=data.source, sink_dock_service_ticks=data.sink, subsets=rows)
    return max(r["lower_bound_ticks"] for r in rows), witness


def _job_chain(data):
    rows = []
    for job in data.jobs:
        operations = sum(data.chain(usable) for _, usable in job["operations"])
        rows.append(dict(job=job["id"], release_ticks=job["release"], source_ticks=data.source,
                         operations_ticks=operations, sink_ticks=data.sink,
                         lower_bound_ticks=job["release"] + data.source + operations + data.sink))
    return max(r["lower_bound_ticks"] for r in rows), dict(jobs=rows)


def _machine_window(data):
    operations = []
    for job in data.jobs:
        chains = [data.chain(usable) for _, usable in job["operations"]]
        total = sum(chains)
        before = 0
        for (op_id, usable), chain in zip(job["operations"], chains):
            after = total - before - chain
            operations.append(dict(
                job=job["id"], operation=op_id, machines=sorted(usable),
                head_ticks=job["release"] + data.source + before + data.min_arm(usable),
                min_occupancy_ticks=data.occupancy(usable),
                tail_ticks=data.min_arm(usable) + after + data.sink,
            ))
            before += chain
    subsets = {frozenset(o["machines"]) for o in operations}
    subsets.add(frozenset().union(*subsets))
    rows = []
    for subset in sorted(subsets, key=_subset_key):
        chosen = [o for o in operations if set(o["machines"]) <= subset]
        work = sum(o["min_occupancy_ticks"] for o in chosen)
        head = min(o["head_ticks"] for o in chosen)
        tail = min(o["tail_ticks"] for o in chosen)
        rows.append(dict(machines=sorted(subset), capacity=len(subset), work_ticks=work,
                         min_head_ticks=head, min_tail_ticks=tail,
                         lower_bound_ticks=head + _ceil_div(work, len(subset)) + tail))
    witness = dict(operations=operations, subsets=rows)
    return max(r["lower_bound_ticks"] for r in rows), witness


class _Travel:
    """Minimal loaded travel ticks between consecutive docks of each job (P16-T00b)."""

    def __init__(self, data):
        self.data = data
        self.table = {}  # (vehicles, origin, destination) -> ticks, origin != destination

    def ticks(self, job, origin, destination):
        if origin == destination:
            return 0
        key = (tuple(job["vehicles"]), origin, destination)
        if key not in self.table:
            d = self.data
            self.table[key] = _travel_ticks(d.dock_position[origin], d.dock_position[destination],
                                            d.job_speed[job["id"]], d.unit_exact)
        return self.table[key]

    def layers(self, job):
        """Per operation: [(machine, chain ticks on that machine, its dock)] over usable alternatives."""
        d = self.data
        return [[(m, 4 * d.arm[m] + p, d.machine_dock[m]) for m, p in usable.items()]
                for _, usable in job["operations"]]

    def prefix(self, job):
        """P[k][m] = (min ticks of chains of operations < k plus travel up to dock(m), lexicographic path)."""
        d = self.data
        layers = self.layers(job)
        result = []
        previous = [(0, [], d.source_dock, 0)]  # (cost, path, dock, chain of the last chosen machine)
        for layer in layers:
            row = {}
            for m, chain, dock in layer:
                row[m] = min((c + last + self.ticks(job, at, dock), path + [m])
                             for c, path, at, last in previous)
            result.append(row)
            previous = [(row[m][0], row[m][1], dock, chain) for m, chain, dock in layer]
        best = min((c + last + self.ticks(job, at, d.sink_dock), path) for c, path, at, last in previous)
        return result, best

    def suffix(self, job):
        """S[k][m] = min ticks after operation k on m: travel and chains of later operations to the sink."""
        d = self.data
        layers = self.layers(job)
        result = [None] * len(layers)
        following = [(0, d.sink_dock)]  # (cost from this dock onward, dock)
        for k in range(len(layers) - 1, -1, -1):
            result[k] = {m: min(c + self.ticks(job, dock, at) for c, at in following) for m, _, dock in layers[k]}
            following = [(chain + result[k][m], dock) for m, chain, dock in layers[k]]
        return result

    def rows(self):
        """Every leg between consecutive candidate docks (prefix() evaluates all of them)."""
        return [dict(vehicles=list(v), origin=o, destination=t, travel_ticks=ticks)
                for (v, o, t), ticks in sorted(self.table.items())]


def _job_chain_travel(data):
    travel = _Travel(data)
    rows = []
    for job in data.jobs:
        _, (total, path) = travel.prefix(job)
        layers = travel.layers(job)
        operations = sum(next(c for m, c, _ in layer if m == chosen) for layer, chosen in zip(layers, path))
        rows.append(dict(job=job["id"], release_ticks=job["release"], source_ticks=data.source,
                         machines=path, operations_ticks=operations, travel_ticks=total - operations,
                         sink_ticks=data.sink,
                         lower_bound_ticks=job["release"] + data.source + total + data.sink))
    return max(r["lower_bound_ticks"] for r in rows), dict(travel=travel.rows(), jobs=rows)


def _machine_window_travel(data):
    travel = _Travel(data)
    operations = []
    for job in data.jobs:
        prefix, _ = travel.prefix(job)
        suffix = travel.suffix(job)
        for k, (op_id, usable) in enumerate(job["operations"]):
            operations.append(dict(
                job=job["id"], operation=op_id, machines=sorted(usable),
                head_ticks=job["release"] + data.source + min(prefix[k][m][0] + data.arm[m] for m in usable),
                min_occupancy_ticks=data.occupancy(usable),
                tail_ticks=min(data.arm[m] + suffix[k][m] for m in usable) + data.sink,
            ))
    subsets = {frozenset(o["machines"]) for o in operations}
    subsets.add(frozenset().union(*subsets))
    rows = []
    for subset in sorted(subsets, key=_subset_key):
        chosen = [o for o in operations if set(o["machines"]) <= subset]
        work = sum(o["min_occupancy_ticks"] for o in chosen)
        head = min(o["head_ticks"] for o in chosen)
        tail = min(o["tail_ticks"] for o in chosen)
        rows.append(dict(machines=sorted(subset), capacity=len(subset), work_ticks=work,
                         min_head_ticks=head, min_tail_ticks=tail,
                         lower_bound_ticks=head + _ceil_div(work, len(subset)) + tail))
    witness = dict(travel=travel.rows(), operations=operations, subsets=rows)
    return max(r["lower_bound_ticks"] for r in rows), witness


_BOUNDS = dict(machine_load=_machine_load, vehicle_load=_vehicle_load, dock_load=_dock_load,
               job_chain=_job_chain, machine_window=_machine_window,
               job_chain_travel=_job_chain_travel, machine_window_travel=_machine_window_travel)


def certificate(instance: Instance) -> dict:
    """Integer lower-bound certificate, or BoundUnavailable (no bound is invented)."""
    data = _Data(instance)
    bounds = []
    for name in ORDER:
        value, witness = _BOUNDS[name](data)
        bounds.append(dict(name=name, relaxes=list(RELAXES[name]), lower_bound_ticks=value, witness=witness))
    lower = max(b["lower_bound_ticks"] for b in bounds)
    if lower > instance.horizon:
        raise BoundUnavailable("INFEASIBLE", f"lower bound {lower} exceeds the horizon {instance.horizon}")
    return dict(
        kind=KIND, schema_version=SCHEMA_VERSION, scope=SCOPE, proof=PROOF,
        instance_id=instance.instance_id, instance_hash=instance.content_hash(),
        horizon=instance.horizon,
        lower_bound_ticks=lower,
        bound_name=next(b["name"] for b in bounds if b["lower_bound_ticks"] == lower),
        bounds=bounds,
    )
