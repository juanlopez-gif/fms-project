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
"""

from fractions import Fraction

from fms.domain.schemas import Instance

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
}
ORDER = ("machine_load", "vehicle_load", "dock_load", "job_chain", "machine_window")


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
        self.jobs = []
        for job in instance.jobs:
            pool = sorted(v.id for v in instance.vehicles if job.load_class in v.compatible_load_classes)
            if not pool:
                raise BoundUnavailable("INFEASIBLE", f"no compatible vehicle for job {job.id}")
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


_BOUNDS = dict(machine_load=_machine_load, vehicle_load=_vehicle_load, dock_load=_dock_load,
               job_chain=_job_chain, machine_window=_machine_window)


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
