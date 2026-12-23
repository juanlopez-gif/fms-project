"""Compact fixed-path repair of a validated complete-job schedule.

The decision variables are integer offsets of existing excursions. All poses,
headings, actions, and resource intervals inside an excursion are preserved.
External waiting intervals are regenerated between the shifted excursions.
"""
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations, groupby
from math import ceil, dist, floor, isfinite

from ortools.sat.python import cp_model

from fms.domain.units import ticks
from fms.orchestration.solver_budget import budgeted_solve
from fms.routing.pathfinding import angle_delta
from fms.routing import stage_profile, work_budget
from fms.routing.reservations import stationary, swept_distance

_TOL = 1e-8
_METHOD = 'fixed_excursion_offsets'


class UnsupportedTemplate(ValueError):
    """A validated input schedule is outside the fixed-excursion neighborhood."""


class BuildTimeExceeded(Exception):
    """The repair model could not be built within its allotted time."""


@dataclass
class Excursion:
    job: str
    vehicle: str
    timeline: list[dict]
    segments: list[dict]

    @property
    def start(self):
        return self.timeline[0]['start']

    @property
    def end(self):
        return self.timeline[-1]['end']


@dataclass
class Layover:
    vehicle: str
    before: Excursion | None
    after: Excursion | None
    location: dict
    position: tuple
    yaw: float


def _same_pose(position, yaw, target, target_yaw):
    return dist(position, target) <= _TOL and abs(angle_delta(yaw, target_yaw)) <= _TOL


def _extract(instance, raw):
    """Partition each generated itinerary at source-load / final-unload pairs."""
    action_jobs = {row['id']: row['job_id'] for row in raw['actions']}
    covered_jobs = set()
    fleet = []
    layovers = []
    for vehicle in instance.vehicles:
        vid = vehicle.id
        itinerary = [row for row in raw['vehicle_timeline'] if row['vehicle_id'] == vid]
        path = [row for row in raw['trajectories'] if row['vehicle_id'] == vid]
        if any(int(r[key]) != r[key] for r in path for key in ('start', 'end')):
            raise UnsupportedTemplate('non-integer motion endpoints')
        sources = [i for i, row in enumerate(itinerary) if row['type'] == 'C_source']
        starts = {}
        for source in sources:
            previous = source-1
            while previous >= 0 and itinerary[previous]['type'] == 'WAIT':
                previous -= 1
            starts[source] = previous if previous >= 0 and itinerary[previous]['type'] == 'EMPTY_MOVE' else source
        for order, source in enumerate(sources):
            job = action_jobs[itinerary[source]['action_id']]
            if job in covered_jobs:
                raise UnsupportedTemplate('multiple source excursions for one job')
            owned = [
                i for i, row in enumerate(itinerary)
                if action_jobs.get(row['action_id']) == job
            ]
            sink = owned[-1]
            if itinerary[sink]['type'] != 'D_sink' or owned[0] != source:
                raise UnsupportedTemplate('job uses more than one vehicle')
            departure = starts[source]
            ret = sink
            next_departure = starts[sources[order+1]] if order+1 < len(sources) else len(itinerary)
            after_sink = sink+1
            while after_sink < next_departure and itinerary[after_sink]['type'] == 'WAIT':
                after_sink += 1
            if after_sink < next_departure and itinerary[after_sink]['type'] == 'EMPTY_MOVE':
                ret = after_sink
            rows = itinerary[departure:ret+1]
            if any(action_jobs.get(row['action_id'], job) != job for row in rows):
                raise UnsupportedTemplate('interleaved excursions on one vehicle')
            start, end = rows[0]['start'], rows[-1]['end']
            motion = [s for s in path if start <= s['start'] < s['end'] <= end]
            if not motion or motion[0]['start'] != start or motion[-1]['end'] != end:
                raise UnsupportedTemplate('partial excursion motion coverage')
            fleet.append(Excursion(job, vid, rows, motion))
            covered_jobs.add(job)
        blocks = [block for block in fleet if block.vehicle == vid]
        if any(a.end > b.start for a, b in zip(blocks, blocks[1:])):
            raise UnsupportedTemplate('overlapping excursions on one vehicle')

        where = vehicle.initial_location_ref.model_dump() if vehicle.initial_location_ref else {
            'kind': 'initial', 'id': vid,
        }
        position, yaw = tuple(vehicle.initial_position), vehicle.initial_yaw
        cursor = 0
        previous = None
        for following in [*blocks, None]:
            until = following.start if following else raw['horizon']
            if following is not None and (
                following.timeline[0]['origin'] != where
                or not _same_pose(position, yaw, following.segments[0]['start_position'],
                                  following.segments[0]['start_yaw'])
            ):
                raise UnsupportedTemplate('excursion boundary breaks pose or location')
            uncovered = [s for s in path if cursor <= s['start'] < until]
            if any(
                s['end'] > until or s['type'] != 'WAIT' or s['loaded'] or s['action_id']
                or not _same_pose(position, yaw, s['end_position'], s['end_yaw'])
                for s in uncovered
            ):
                raise UnsupportedTemplate('unsupported motion between excursions')
            if any(
                row['type'] != 'WAIT' or row['loaded'] or row['origin'] != where
                or row['destination'] != where or row['end'] > until
                for row in itinerary if cursor <= row['start'] < until
            ):
                raise UnsupportedTemplate('only empty waits can bridge job excursions')
            layovers.append(Layover(vid, previous, following, where, position, yaw))
            if following is not None:
                cursor = following.end
                where = following.timeline[-1]['destination']
                position = tuple(following.segments[-1]['end_position'])
                yaw = following.segments[-1]['end_yaw']
                previous = following
    if covered_jobs != {job.id for job in instance.jobs}:
        raise UnsupportedTemplate('job coverage is not expressible as complete excursions')
    return fleet, layovers


def shifted(row, offset):
    return {**row, 'start': row['start']+offset, 'end': row['end']+offset}


def _layover_times(hold, offsets, horizon):
    start = hold.before.end+offsets[hold.before.job] if hold.before else 0
    end = hold.after.start+offsets[hold.after.job] if hold.after else horizon
    return start, end


def _decode(instance, raw, blocks, layovers, offsets):
    actions = [shifted(row, offsets[row['job_id']]) for row in raw['actions']]
    timeline = [
        shifted(row, offsets[block.job]) for block in blocks for row in block.timeline
    ]
    segments = [
        shifted(row, offsets[block.job]) for block in blocks for row in block.segments
    ]
    occupied_ids = {row['id'] for row in timeline}
    for index, hold in enumerate(layovers):
        start, end = _layover_times(hold, offsets, instance.horizon)
        if start == end:
            continue
        ident = f'parallel/wait/{index}'
        while ident in occupied_ids:
            ident += '/wait'
        occupied_ids.add(ident)
        timeline.append({
            'id': ident, 'type': 'WAIT', 'vehicle_id': hold.vehicle,
            'start': start, 'end': end, 'origin': hold.location,
            'destination': hold.location, 'loaded': False,
        })
        segments.append(stationary(hold.vehicle, hold.position, hold.yaw, start, end))

    # Zero-duration repositioning stays in its original order within the block.
    timeline.sort(key=lambda row: (row['vehicle_id'], row['start'], row['end']))
    segments.sort(key=lambda row: (row['vehicle_id'], row['start'], row['end']))
    return dict(actions=actions, assignments=raw['assignments'],
                vehicle_sequences=raw['vehicle_sequences'],
                vehicle_timeline=timeline, trajectories=segments)


def _boxes_can_meet(a, b, clearance):
    return all(
        min(a['start_position'][axis], a['end_position'][axis])
            <= max(b['start_position'][axis], b['end_position'][axis])+clearance
        and min(b['start_position'][axis], b['end_position'][axis])
            <= max(a['start_position'][axis], a['end_position'][axis])+clearance
        for axis in (0, 1)
    )


def _ranges(values):
    for _, entries in groupby(enumerate(sorted(values)), key=lambda item: item[1]-item[0]):
        run = [entry[1] for entry in entries]
        yield [run[0], run[-1]]


def _deadline(deadline):
    if work_budget.now() >= deadline:
        raise BuildTimeExceeded()


def _forbidden_differences(left, right, clearance, lower, upper, deadline):
    """Find closed swept-disk conflicts for every integer relative offset."""
    blocked = set()
    for a in left.segments:
        _deadline(deadline)
        for b in right.segments:
            if not _boxes_can_meet(a, b, clearance):
                continue
            first = max(lower, ceil(a['start']-b['end']))
            last = min(upper, floor(a['end']-b['start']))
            for offset in range(first, last+1):
                if offset % 128 == 0:
                    _deadline(deadline)
                if offset not in blocked and swept_distance(a, shifted(b, offset)) <= clearance:
                    blocked.add(offset)
    return blocked


def _contact_ticks(segment, position, clearance):
    """Outward rounded contact limits for an integer-endpoint layover.

    Limits may cross when contact happens strictly inside one tick. For
    example [2.2, 2.8] collides with a layover iff it covers [2, 3].
    """
    a, b = segment['start_position'], segment['end_position']
    delta = [v-u for u, v in zip(a, b)]
    norm = sum(d*d for d in delta)
    if norm == 0:
        if dist(a, position) <= clearance:
            return ceil(segment['start']), floor(segment['end'])
        return None
    center = sum((p-u)*d for p, u, d in zip(position, a, delta))/norm
    closest = [u+center*d for u, d in zip(a, delta)]
    clearance_sq = clearance*clearance - dist(position, closest)**2
    if clearance_sq < -1e-12:
        return None
    radius = (max(0.0, clearance_sq)/norm)**0.5
    lo = max(0.0, center-radius)
    hi = min(1.0, center+radius)
    if lo > hi:
        return None
    length = segment['end']-segment['start']
    return (
        ceil(segment['start']+lo*length-1e-9),
        floor(segment['start']+hi*length+1e-9),
    )


def _disjoint_closed(model, end, start, other_end, other_start):
    earlier = model.new_bool_var('closed_separation')
    model.add(end < other_start).only_enforce_if(earlier)
    model.add(other_end < start).only_enforce_if(~earlier)


def _build_model(instance, raw, blocks, layovers, max_objective, deadline):
    model = cp_model.CpModel()
    jobs = {job.id: job for job in instance.jobs}
    vehicles = {vehicle.id: vehicle for vehicle in instance.vehicles}
    source_times = {a['job_id']: a['start'] for a in raw['actions'] if a['type'] == 'C_source'}
    sink_times = {a['job_id']: a['end'] for a in raw['actions'] if a['type'] == 'D_sink'}
    unit = instance.time_unit.seconds_per_tick
    offsets = {}
    bounds = {}
    for block in blocks:
        release = ticks(jobs[block.job].release, unit)
        availability = ticks(vehicles[block.vehicle].availability, unit)
        first_use = next(s['start'] for s in block.segments if s['type'] != 'WAIT')
        lo = max(-block.start, release-source_times[block.job], availability-first_use)
        hi = min(instance.horizon-block.end, max_objective-sink_times[block.job])
        if lo > hi:
            raise UnsupportedTemplate('no offsets in objective and horizon limits')
        bounds[block.job] = lo, hi
        offset = model.new_int_var(lo, hi, f'offset_{block.job}')
        offsets[block.job] = offset
        if lo <= 0 <= hi:
            model.add_hint(offset, 0)

    calendars = defaultdict(list)
    for machine in instance.machines:
        # Calendar entries can overlap each other. Use individual disjunctions
        # against machine reservations instead of forcing them mutually disjoint.
        for window in machine.calendar:
            for reservation in raw['resource_reservations']:
                if reservation['kind'] == 'machine' and reservation['resource_id'] == machine.id:
                    offset = offsets[reservation['job_id']]
                    before = model.new_bool_var('machine_calendar_side')
                    model.add(offset+reservation['end'] <= window.start).only_enforce_if(before)
                    model.add(offset+reservation['start'] >= window.end).only_enforce_if(~before)

    def add_interval(key, job, start, end):
        if end > start:
            interval = model.new_fixed_size_interval_var(offsets[job]+start, end-start, str(key))
            calendars[key].append(interval)

    for action in raw['actions']:
        for resource in action['resources']:
            if resource['kind'] == 'arm':
                add_interval(('arm', resource['id']), action['job_id'], action['start'], action['end'])
    for reservation in raw['resource_reservations']:
        add_interval((reservation['kind'], reservation['resource_id']), reservation['job_id'],
                     reservation['start'], reservation['end'])

    for block in blocks:
        for row in block.timeline:
            location = row['origin']
            if row['type'] not in {'MOVE', 'EMPTY_MOVE'} and location['kind'] in {'parking', 'dock'}:
                add_interval((location['kind'], location['id']), block.job, row['start'], row['end'])

    waits = []
    for hold in layovers:
        start, end = _layover_times(hold, offsets, instance.horizon)
        model.add(start <= end)
        waits.append((hold, start, end))
        location = hold.location
        if location['kind'] in {'dock', 'parking'}:
            # Interval APIs require affine expressions with at most one variable.
            duration = model.new_int_var(0, instance.horizon, 'layover_duration')
            model.add(duration == end-start)
            key = location['kind'], location['id']
            calendars[key].append(model.new_interval_var(start, duration, end, str(key)))

    capacities = {buffer.id: buffer.capacity for buffer in instance.buffers}
    for (kind, ident), intervals in calendars.items():
        if kind == 'buffer':
            model.add_cumulative(intervals, [1]*len(intervals), capacities[ident])
        else:
            model.add_no_overlap(intervals)

    radii = {vehicle.id: vehicle.profile.radius+vehicle.profile.margin for vehicle in instance.vehicles}
    tolerance = max(_TOL, instance.spatial_config.tolerance)
    count = 0
    for a, b in combinations(blocks, 2):
        if a.vehicle == b.vehicle:
            continue
        clearance = radii[a.vehicle]+radii[b.vehicle]+tolerance
        la, ua = bounds[a.job]
        lb, ub = bounds[b.job]
        lower, upper = lb-ua, ub-la
        differences = _forbidden_differences(a, b, clearance, lower, upper, deadline)
        if differences:
            difference = model.new_int_var(lower, upper, 'relative_offset')
            model.add(difference == offsets[b.job]-offsets[a.job])
            blocked = cp_model.Domain.from_intervals(list(_ranges(differences)))
            model.add_linear_expression_in_domain(difference, blocked.complement())
            count += len(differences)

    for hold, start, end in waits:
        _deadline(deadline)
        for block in blocks:
            if hold.vehicle == block.vehicle:
                continue
            clearance = radii[hold.vehicle]+radii[block.vehicle]+tolerance
            offset = offsets[block.job]
            for segment in block.segments:
                contact = _contact_ticks(segment, hold.position, clearance)
                if contact:
                    first, last = contact
                    _disjoint_closed(model, end, start, offset+last, offset+first)

    for (a, start, end), (b, other_start, other_end) in combinations(waits, 2):
        _deadline(deadline)
        if a.vehicle != b.vehicle and dist(a.position, b.position) <= radii[a.vehicle]+radii[b.vehicle]+tolerance:
            _disjoint_closed(model, end, start, other_end, other_start)

    objective = model.new_int_var(0, max_objective, 'final_unload_makespan')
    model.add_max_equality(objective, [offsets[j]+t for j, t in sink_times.items()])
    model.minimize(objective)
    return model, offsets, objective, count


def repair(instance, plan, deadline, *, root=None, max_objective=None):
    """Return a candidate and telemetry. CP bounds have fixed-route scope."""
    started = work_budget.wall()
    raw = plan.model_dump(mode='json')
    if max_objective is None:
        max_objective = plan.objective
    telemetry = {'stage': _METHOD, 'bound_scope': 'fixed vehicle, route and complete-job template'}
    try:
        with stage_profile.stage('model_build'):
            blocks, layovers = _extract(instance, raw)
            model, offsets, objective, conflicts = _build_model(
                instance, raw, blocks, layovers, max_objective, deadline,
            )
            _deadline(deadline)
            stage_profile.count('model_build', models=1, variables=len(model.proto.variables),
                                constraints=len(model.proto.constraints))
    except (UnsupportedTemplate, BuildTimeExceeded) as exc:
        telemetry.update(status='BUDGET_EXHAUSTED' if isinstance(exc, BuildTimeExceeded) else 'UNSUPPORTED_TEMPLATE',
                         reason=str(exc), build_seconds=work_budget.wall()-started, solver_seconds=0.0)
        return None, telemetry
    telemetry.update(build_seconds=work_budget.wall()-started, excursions=len(blocks),
                     separations=conflicts, variables=len(model.proto.variables),
                     constraints=len(model.proto.constraints))
    solver = cp_model.CpSolver()
    # The work clock sets the deterministic limit; wall time is a loose safety cap.
    solver.parameters.max_deterministic_time, solver.parameters.max_time_in_seconds = work_budget.cp_limits(
        deadline, instance.solver_config.max_time_seconds)
    solver.parameters.num_search_workers = instance.solver_config.workers
    solver.parameters.random_seed = instance.solver_config.random_seed
    outcome = budgeted_solve(solver, model, root=root)
    work_budget.settle_cp(solver, outcome.invoked)
    status = solver.status_name(outcome.status)
    telemetry.update(status=status, solver_seconds=solver.wall_time if outcome.invoked else 0.0,
                     allowance_seconds=outcome.allowance_seconds,
                     local_bound=solver.best_objective_bound if outcome.invoked and
                     isfinite(solver.best_objective_bound) and status in {'FEASIBLE', 'OPTIMAL', 'UNKNOWN'} else None)
    if status not in {'FEASIBLE', 'OPTIMAL'}:
        telemetry['reason'] = outcome.reason if not outcome.invoked else None
        return None, telemetry
    values = {job: solver.value(variable) for job, variable in offsets.items()}
    telemetry.update(objective=solver.value(objective), offsets=values)
    return _decode(instance, raw, blocks, layovers, values), telemetry
