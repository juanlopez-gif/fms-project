"""Ordered mission lower bounds with conservative closed dock boundaries."""

from collections import defaultdict
from itertools import combinations
from pathlib import Path

from fms.domain.schemas import Instance
from fms.domain.units import ticks
from fms.routing import mission_bounds
from fms.routing.parallel_bounds import _fraction, _position
from fms.validation.spacetime import raw


SCOPE = "exact_ordered_mission_swept_disk_service_boundary_makespan"
PROOF_VERSION = "exact-ordered-missions-closed-docks-v1"
HYPOTHESES = mission_bounds.HYPOTHESES + (
    "distinct vehicles have strictly disjoint closed disks using their exact represented radii and margins",
    "each service starts and ends at its exact dock center on the exact trajectory",
)
SERVICE_CATEGORIES = {"C_source": "load", "C": "load", "D": "unload", "D_sink": "unload"}


def _add_closed_docks(instance, built):
    model = built.model
    arms = {arm.id: arm for arm in instance.arms}
    unit = instance.time_unit.seconds_per_tick
    groups = defaultdict(list)
    for present, action in built.exports:
        category = SERVICE_CATEGORIES.get(action["type"])
        if category is None:
            continue
        resources = {resource["kind"]: resource["id"] for resource in action["resources"]}
        dock, arm = resources["dock"], resources["arm"]
        duration = ticks(arms[arm].service_duration, unit)
        name = f"closed_dock:{dock}:{category}:{action['id']}:{arm}"
        interval = model.new_optional_fixed_size_interval_var(action["start"], duration + 1, present, name)
        groups[dock, category].append(interval)
    for intervals in groups.values():
        model.add_no_overlap(intervals)
    return {"closed_docks": {"groups": len(groups), "service_modes": sum(map(len, groups.values())),
                             "minimum_separation_ticks": 1}}


def closed_dock_bound(
    instance: Instance, *, root: Path | None = None, max_seconds: float | None = None,
    baseline_seconds: float | None = None, code_snapshot: str | None = None, warm_start=None,
) -> dict:
    """Bound the makespan in the exact ordered-mission and closed-disks scope."""
    report = mission_bounds._ordered_mission_bound(
        instance, root=root, max_seconds=max_seconds, baseline_seconds=baseline_seconds,
        code_snapshot=code_snapshot, warm_start=warm_start, add_constraints=_add_closed_docks,
    )
    report.update(scope=SCOPE, proof_version=PROOF_VERSION, hypotheses=list(HYPOTHESES),
                  method="cp_sat_ordered_mission_closed_dock_timing_relaxation")
    report["proof"] += (
        " Two consecutive services of the same category at a dock require at least one tick after "
        "the previous service ends. For different carriers, a shared boundary implies disk overlap "
        "at the exact dock center. A single carrier must complete an intervening positive-duration "
        "service of the opposite category. Extending each optional interval by one tick expresses "
        "this clearance without altering the makespan or restricting routes or assignments."
    )
    report["omitted_constraints"][0] = "continuous traffic beyond same-category dock separation, geometry, headings and turns"
    return report


def _service_anchors(instance, plan, paths):
    docks = {dock.id: _position(dock.position) for dock in instance.docks}
    ends = {vehicle: [segment[1] for segment in chain] for vehicle, chain in paths.items()}
    checked = 0
    for action in plan["actions"]:
        if action["type"] not in SERVICE_CATEGORIES:
            continue
        (dock,) = [resource["id"] for resource in action["resources"] if resource["kind"] == "dock"]
        start, end = action["start"], action["end"]
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= instance.horizon:
            raise ValueError(f"{action['id']}: service boundaries require positive integer intervals")
        vehicle = action["vehicle_id"]
        for tick in (start, end):
            if mission_bounds._position_at(paths[vehicle], ends[vehicle], tick) != docks[dock]:
                raise ValueError(f"{action['id']}: center differs from dock {dock} at exact tick {tick}")
            checked += 1
    return checked


def _closest_squared(left, right, lo, hi):
    def relative(at):
        a = mission_bounds._position_on_segment(left, at)
        b = mission_bounds._position_on_segment(right, at)
        return tuple(x - y for x, y in zip(a, b, strict=True))

    origin, end = relative(lo), relative(hi)
    step = tuple(b - a for a, b in zip(origin, end, strict=True))
    norm = sum(value ** 2 for value in step)
    fraction = min(1, max(0, -sum(a * b for a, b in zip(origin, step, strict=True)) / norm)) if norm else 0
    return sum((a + fraction * b) ** 2 for a, b in zip(origin, step, strict=True)), lo + fraction * (hi - lo)


def _check_disks(instance, paths):
    radius = {vehicle.id: _fraction(vehicle.profile.radius) + _fraction(vehicle.profile.margin)
              for vehicle in instance.vehicles}
    checked = 0
    for a, b in combinations(paths, 2):
        first, second = paths[a], paths[b]
        threshold = (radius[a] + radius[b]) ** 2
        i = j = 0
        while i < len(first) and j < len(second):
            left, right = first[i], second[j]
            lo, hi = max(left[0], right[0]), min(left[1], right[1])
            distance, tick = _closest_squared(left, right, lo, hi)
            checked += 1
            if distance <= threshold:
                raise ValueError(f"{a}/{b}: exact closed disks intersect at tick {tick}")
            # The witness has no trajectory gaps. At a shared boundary the
            # positions match across each join, so each such instant is checked.
            i += left[1] <= right[1]
            j += right[1] <= left[1]
    return checked


def exact_closed_dock_witness(instance: Instance, plan) -> dict:
    """Check exact disk separation and service poses on a nominally replayed plan."""
    plan = raw(plan)
    c1 = mission_bounds.exact_mission_witness(instance, plan)
    witness = {"scope": SCOPE, "proof_version": PROOF_VERSION, "instance_hash": c1["instance_hash"],
               "plan_hash": c1["plan_hash"], "valid": False, "ordered_mission_witness": c1,
               "checked_service_endpoints": 0, "checked_disk_spans": 0, "violations": list(c1["violations"])}
    if not c1["valid"]:
        return witness
    try:
        paths = {vehicle.id: chain for vehicle, chain in mission_bounds._exact_paths(instance, plan["trajectories"])}
        witness["checked_service_endpoints"] = _service_anchors(instance, plan, paths)
        witness["checked_disk_spans"] = _check_disks(instance, paths)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError) as exc:
        witness["violations"].append(str(exc))
    witness["valid"] = not witness["violations"]
    return witness


def gap_against_exact_closed_dock_plan(instance: Instance, bound: dict, plan) -> dict:
    """Compare a replayed incumbent only after verifying its exact dock scope."""
    return mission_bounds._compare_witness(instance, bound, plan, scope=SCOPE, proof_version=PROOF_VERSION,
                                           name="exact_closed_dock_witness", check=exact_closed_dock_witness)
