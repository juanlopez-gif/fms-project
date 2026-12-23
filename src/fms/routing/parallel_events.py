"""Bounded repair by individual fleet movements, services and process events."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from math import dist, isfinite

from ortools.sat.python import cp_model

from fms.domain.spatial_solution import MISSION_SEARCH_METHOD, PORTFOLIO_SEARCH_METHOD
from fms.domain.units import ticks
from fms.orchestration.solver_budget import budgeted_solve
from fms.routing.parallel_collision_cache import CollisionCache
from fms.routing.parallel_timing import (
    BuildTimeExceeded,
    UnsupportedTemplate,
    _contact_ticks,
    _deadline,
    _disjoint_closed,
    _extract,
    _forbidden_differences,
    _ranges,
    _same_pose,
    shifted,
)
from fms.routing import stage_profile, work_budget
from fms.routing.reservations import stationary

_TOL = 1e-8
_METHOD = 'local_event_repair'


@dataclass
class Event:
    row: dict
    segments: list[dict]
    bounds: tuple
    offset: object

    @property
    def start(self):
        return self.row['start'] + self.offset

    @property
    def end(self):
        return self.row['end'] + self.offset

    @property
    def fixed(self):
        return self.bounds == (0, 0)


@dataclass
class Gap:
    vehicle: str
    before: Event | None
    after: Event | None
    location: dict
    position: tuple
    yaw: float
    cargo: str | None

    @property
    def fixed(self):
        return (self.before is None or self.before.fixed) and (self.after is None or self.after.fixed)

    def times(self, horizon):
        return self.before.end if self.before else 0, self.after.start if self.after else horizon


class _Model:
    def __init__(self, instance, raw, free_jobs, ceiling, deadline, *, mission_pattern=False,
                 collision_cache: CollisionCache | None = None, max_shift: int | None = None):
        self.instance = instance
        self.raw = raw
        self.free_jobs = set(free_jobs)
        self.ceiling = ceiling
        self.deadline = deadline
        self.mission_pattern = mission_pattern
        self.collision_cache = collision_cache
        self.max_shift = max_shift
        self.model = cp_model.CpModel()
        self.actions = {}
        self.moves = []
        self.gaps = []
        self.intervals = defaultdict(list)
        self.separations = 0

    def event(self, row, owner, *, segments=None, earliest=0, latest=None):
        latest = self.instance.horizon if latest is None else latest
        lo, hi = earliest-row['start'], latest-row['end']
        if self.max_shift is not None:
            lo, hi = max(lo, -self.max_shift), min(hi, self.max_shift)
        if lo > hi:
            raise UnsupportedTemplate('empty local event domain')
        segments = segments or []
        if owner not in self.free_jobs or lo == hi == 0:
            if lo > 0 or hi < 0:
                raise UnsupportedTemplate('frozen event breaks repair horizon')
            return Event(row, segments, (0, 0), 0)
        offset = self.model.new_int_var(lo, hi, 'offset_'+row['id'])
        if lo <= 0 <= hi:
            self.model.add_hint(offset, 0)
        return Event(row, segments, (lo, hi), offset)

    def resource(self, kind, ident, start, end):
        key = kind, ident
        span = self.model.new_int_var(0, self.instance.horizon, 'occupation_duration')
        self.model.add(span == end-start)
        self.intervals[key].append(self.model.new_interval_var(start, span, end, str(key)))

    def build_actions(self):
        using = {job.id: [] for job in self.instance.jobs}
        jobs = {job.id: job for job in self.instance.jobs}
        vehicles = {vehicle.id: vehicle for vehicle in self.instance.vehicles}
        unit = self.instance.time_unit.seconds_per_tick
        for row in self.raw['actions']:
            _deadline(self.deadline)
            vid = row['vehicle_id']
            earliest = ticks(vehicles[vid].availability, unit) if vid else 0
            job = jobs[row['job_id']]
            if row['type'] == 'C_source':
                earliest = max(earliest, ticks(job.release, unit))
            event = self.event(row, job.id, earliest=earliest, latest=self.ceiling)
            self.actions[row['id']] = event
            using[job.id].append(event)
            duration = row['end']-row['start']
            for resource in row['resources']:
                if resource['kind'] == 'arm':
                    key = 'arm', resource['id']
                    self.intervals[key].append(self.model.new_fixed_size_interval_var(
                        event.start, duration, str(key),
                    ))
        machines = {machine.id: machine for machine in self.instance.machines}
        sinks = []
        for job in self.instance.jobs:
            rows = using[job.id]
            service = {(a.row['operation_id'], a.row['type']): a for a in rows}
            missions = {a.row['mission_id']: a for a in rows if a.row['type'] == 'MOVE'}
            chain = [service[None, 'C_source']]
            for op in job.operations:
                chain.append(missions[chain[-1].row['mission_id']])
                d, l, p, u, c = (service[op.id, kind] for kind in ('D','L','PROCESS','U','C'))
                chain.extend([d, l, p, u, c])
                machine = machines[p.row['machine_id']]
                self.resource('machine', machine.id, l.start, u.end)
                self.resource('buffer', machine.in_buffer, d.start, l.end)
                self.resource('buffer', machine.out_buffer, u.start, c.end)
                for window in machine.calendar:
                    before = self.model.new_bool_var('machine_calendar_side')
                    self.model.add(u.end <= window.start).only_enforce_if(before)
                    self.model.add(l.start >= window.end).only_enforce_if(~before)
            chain.append(missions[chain[-1].row['mission_id']])
            chain.append(service[None, 'D_sink'])
            sinks.append(chain[-1].end)
            for left, right in zip(chain, chain[1:]):
                self.model.add(left.end <= right.start)
        self.objective = self.model.new_int_var(0, self.ceiling, 'final_unload_makespan')
        self.model.add_max_equality(self.objective, sinks)
        self.model.minimize(self.objective)

    def build_fleet(self):
        if self.mission_pattern:
            ownership = _mission_owners(self.raw)
        else:
            blocks, _ = _extract(self.instance, self.raw)
            ownership = {row['id']: block.job for block in blocks for row in block.timeline}
        groups = defaultdict(list)
        for s in self.raw['trajectories']:
            if s['action_id']:
                groups[s['action_id']].append(s)
        unit = self.instance.time_unit.seconds_per_tick
        for vehicle in self.instance.vehicles:
            _deadline(self.deadline)
            events = []
            for row in self.raw['vehicle_timeline']:
                if row['vehicle_id'] != vehicle.id or row['type'] == 'WAIT':
                    continue
                action_id = row['action_id']
                link = action_id or 'timeline/'+row['id']
                segments = groups[link]
                if row['end'] > row['start'] and not segments:
                    raise UnsupportedTemplate('mobile event lacks labeled segments')
                if row['type'] == 'EMPTY_MOVE':
                    latest = self.ceiling if self.mission_pattern and row.get('mission_id') is not None else None
                    event = self.event(row, ownership.get(row['id']), segments=segments,
                                       earliest=ticks(vehicle.availability, unit), latest=latest)
                else:
                    action = self.actions[action_id]
                    event = Event(row, segments, action.bounds, action.offset)
                events.append(event)
                self.moves.append(event)
                # A movement envelope with a WAIT/TURN near an endpoint still
                # stays inside its reserved continuous shape. Dock capacity
                # follows explicit fleet timeline rows, as in the export.
                where = row['origin']
                if row['type'] not in {'MOVE', 'EMPTY_MOVE'} and where['kind'] in {'dock','parking'}:
                    key = where['kind'], where['id']
                    self.intervals[key].append(self.model.new_fixed_size_interval_var(
                        event.start, row['end']-row['start'], str(key),
                    ))
            previous = None
            position, yaw = tuple(vehicle.initial_position), vehicle.initial_yaw
            location = vehicle.initial_location_ref.model_dump() if vehicle.initial_location_ref else {
                'kind':'initial', 'id':vehicle.id,
            }
            cargo = None
            for event in [*events, None]:
                if event is not None and event.segments and not _same_pose(
                    position, yaw, event.segments[0]['start_position'],
                    event.segments[0]['start_yaw'],
                ):
                    raise UnsupportedTemplate('fleet repair loses pose continuity')
                gap = Gap(vehicle.id, previous, event, location, position, yaw, cargo)
                start, end = gap.times(self.instance.horizon)
                self.model.add(start <= end)
                self.gaps.append(gap)
                if location['kind'] in {'dock','parking'}:
                    self.resource(location['kind'], location['id'], start, end)
                if event is None:
                    break
                row = event.row
                if row['type'] in {'C_source','C','MOVE'}:
                    cargo = self.actions[row['action_id']].row['job_id']
                elif row['type'] in {'D','D_sink'}:
                    cargo = None
                location = row['destination']
                if event.segments:
                    position, yaw = tuple(event.segments[-1]['end_position']), event.segments[-1]['end_yaw']
                previous = event

        capacities = {buffer.id: buffer.capacity for buffer in self.instance.buffers}
        for (kind, ident), intervals in self.intervals.items():
            if kind == 'buffer':
                self.model.add_cumulative(intervals, [1]*len(intervals), capacities[ident])
            else:
                self.model.add_no_overlap(intervals)

    def build_collisions(self):
        radii = {v.id: v.profile.radius+v.profile.margin for v in self.instance.vehicles}
        tolerance = max(_TOL, self.instance.spatial_config.tolerance)
        forbidden_differences = (_forbidden_differences if self.collision_cache is None
                                 else self.collision_cache.forbidden_differences)
        for a, b in combinations(self.moves, 2):
            _deadline(self.deadline)
            if a.fixed and b.fixed or not a.segments or not b.segments:
                continue
            av, bv = a.row['vehicle_id'], b.row['vehicle_id']
            if av == bv:
                continue
            clearance = radii[av]+radii[bv]+tolerance
            la, ua = a.bounds
            lb, ub = b.bounds
            lower, upper = lb-ua, ub-la
            if a.row['end']-b.row['start'] < lower or a.row['start']-b.row['end'] > upper:
                continue
            forbidden = forbidden_differences(a, b, clearance, lower, upper, self.deadline)
            if not forbidden:
                continue
            difference = self.model.new_int_var(lower, upper, 'relative_offset')
            self.model.add(difference == b.offset-a.offset)
            restricted = cp_model.Domain.from_intervals(list(_ranges(forbidden)))
            self.model.add_linear_expression_in_domain(difference, restricted.complement())
            self.separations += len(forbidden)

        for gap in self.gaps:
            _deadline(self.deadline)
            start, end = gap.times(self.instance.horizon)
            earliest = 0 if gap.before is None else gap.before.row['end']+gap.before.bounds[0]
            latest = self.instance.horizon if gap.after is None else gap.after.row['start']+gap.after.bounds[1]
            for event in self.moves:
                if event.fixed and gap.fixed or event.row['vehicle_id'] == gap.vehicle:
                    continue
                lower, upper = event.bounds
                if event.row['end']+upper < earliest or event.row['start']+lower > latest:
                    continue
                clearance = radii[gap.vehicle]+radii[event.row['vehicle_id']]+tolerance
                for s in event.segments:
                    contact = (_contact_ticks(s, gap.position, clearance) if self.collision_cache is None
                               else self.collision_cache.contact_ticks(s, gap.position, clearance, self.deadline))
                    if contact is not None:
                        first, last = contact
                        _disjoint_closed(self.model, end, start, event.offset+last, event.offset+first)
                        self.separations += 1

        for a, b in combinations(self.gaps, 2):
            _deadline(self.deadline)
            if a.vehicle == b.vehicle or a.fixed and b.fixed:
                continue
            if dist(a.position, b.position) <= radii[a.vehicle]+radii[b.vehicle]+tolerance:
                a_start, a_end = a.times(self.instance.horizon)
                b_start, b_end = b.times(self.instance.horizon)
                _disjoint_closed(self.model, a_end, a_start, b_end, b_start)
                self.separations += 1

    def decode(self, solver):
        def value(expr):
            return expr if isinstance(expr, int) else solver.value(expr)

        actions = [shifted(event.row, value(event.offset)) for event in self.actions.values()]
        timeline = [shifted(event.row, value(event.offset)) for event in self.moves]
        segments = [
            shifted(s, value(event.offset)) for event in self.moves for s in event.segments
        ]
        occupied_ids = {r['id'] for r in timeline}
        for index, gap in enumerate(self.gaps):
            start, end = map(value, gap.times(self.instance.horizon))
            if start == end:
                continue
            ident = f'parallel/layover/{index}'
            while ident in occupied_ids:
                ident += '/wait'
            occupied_ids.add(ident)
            timeline.append(dict(id=ident, vehicle_id=gap.vehicle, type='WAIT',
                                 start=start, end=end, origin=gap.location, destination=gap.location,
                                 loaded=gap.cargo is not None))
            segments.append(stationary(gap.vehicle, gap.position, gap.yaw, start, end,
                                       loaded=gap.cargo is not None, job_id=gap.cargo))
        timeline.sort(key=lambda r: (r['vehicle_id'], r['start'], r['end']))
        segments.sort(key=lambda r: (r['vehicle_id'], r['start'], r['end']))
        return dict(actions=actions, assignments=self.raw['assignments'],
                    vehicle_sequences=self.raw['vehicle_sequences'],
                    vehicle_timeline=timeline, trajectories=segments)


def _mission_owners(raw):
    """An access leg belongs to the next mission, a return to the last delivery."""
    jobs = {a['mission_id']: a['job_id'] for a in raw['actions'] if a['type'] == 'MOVE'}
    ownership, next_load = {}, {}
    for row in reversed(raw['vehicle_timeline']):
        if row['type'] in {'C', 'C_source'}:
            next_load[row['vehicle_id']] = jobs[row['mission_id']]
        elif row['type'] == 'EMPTY_MOVE' and row['vehicle_id'] in next_load:
            ownership[row['id']] = next_load[row['vehicle_id']]
    last_delivery = {}
    for row in raw['vehicle_timeline']:
        mid = row.get('mission_id')
        vid = row['vehicle_id']
        if row['type'] in {'D', 'D_sink'}:
            last_delivery[vid] = jobs[mid]
        elif row['type'] == 'EMPTY_MOVE':
            if mid is not None:
                ownership[row['id']] = jobs[mid]
            elif row['id'] not in ownership:
                if vid not in last_delivery:
                    raise UnsupportedTemplate('unowned access or return leg in mission pattern')
                ownership[row['id']] = last_delivery[vid]
    return ownership


def repair(instance, plan, deadline, *, root=None, max_objective=None, jobs,
           collision_cache: CollisionCache | None = None):
    """Free selected jobs' events while preserving the remaining reservations."""
    ceiling = plan.objective if max_objective is None else max_objective
    return _repair(instance, plan.model_dump(mode='json'), deadline, root, ceiling, jobs,
                   mission_pattern=plan.method in {MISSION_SEARCH_METHOD, PORTFOLIO_SEARCH_METHOD},
                   collision_cache=collision_cache)


def repair_mission_pattern(instance, pattern, deadline, *, root=None, max_objective=None, jobs=None,
                           collision_cache: CollisionCache | None = None, max_shift: int | None = None):
    """Schedule a mission order and keep the times of any explicitly frozen jobs."""
    if max_shift is not None and (type(max_shift) is not int or max_shift < 0):
        raise ValueError('max_shift must be a nonnegative integer or None')
    ceiling = instance.horizon if max_objective is None else max_objective
    jobs = [job.id for job in instance.jobs] if jobs is None else jobs
    return _repair(instance, pattern, deadline, root, ceiling, jobs,
                   mission_pattern=True, collision_cache=collision_cache, max_shift=max_shift)


def _repair(instance, raw, deadline, root, ceiling, jobs, *, mission_pattern, collision_cache=None, max_shift=None):
    started = work_budget.wall()
    telemetry = {
        'stage': 'fixed_mission_order_timing' if mission_pattern else _METHOD,
        'bound_scope': ('fixed routes, vehicle assignments and order; non-neighbor jobs may be frozen'
                        if mission_pattern else 'fixed routes and vehicle order, with frozen non-neighbor jobs'),
        'free_jobs': list(jobs),
    }
    if max_shift is not None:
        telemetry.update(max_shift_ticks=max_shift, bound_scope=telemetry['bound_scope'] +
                         '; all event displacements are capped')
    try:
        with stage_profile.stage('model_build'):
            model = _Model(instance, raw, jobs, ceiling, deadline, mission_pattern=mission_pattern,
                           collision_cache=collision_cache, max_shift=max_shift)
            model.build_actions()
            model.build_fleet()
            model.build_collisions()
            _deadline(deadline)
            stage_profile.count('model_build', models=1, variables=len(model.model.proto.variables),
                                constraints=len(model.model.proto.constraints))
    except (UnsupportedTemplate, BuildTimeExceeded) as exc:
        telemetry.update(status='BUDGET_EXHAUSTED' if isinstance(exc, BuildTimeExceeded) else 'UNSUPPORTED_TEMPLATE',
                         reason=str(exc), build_seconds=work_budget.wall()-started, solver_seconds=0.0)
        return None, telemetry
    finally:
        if collision_cache is not None:
            telemetry['collision_cache'] = collision_cache.statistics()
    telemetry.update(build_seconds=work_budget.wall()-started, separations=model.separations,
                     variables=len(model.model.proto.variables), constraints=len(model.model.proto.constraints))
    solver = cp_model.CpSolver()
    # The work clock sets the deterministic limit; wall time is a loose safety cap.
    solver.parameters.max_deterministic_time, solver.parameters.max_time_in_seconds = work_budget.cp_limits(
        deadline, instance.solver_config.max_time_seconds)
    solver.parameters.num_search_workers = instance.solver_config.workers
    solver.parameters.random_seed = instance.solver_config.random_seed
    outcome = budgeted_solve(solver, model.model, root=root)
    work_budget.settle_cp(solver, outcome.invoked)
    status = solver.status_name(outcome.status)
    telemetry.update(status=status, solver_seconds=solver.wall_time if outcome.invoked else 0.0,
                     allowance_seconds=outcome.allowance_seconds,
                     local_bound=solver.best_objective_bound if outcome.invoked and
                     isfinite(solver.best_objective_bound) and status in {'FEASIBLE', 'OPTIMAL', 'UNKNOWN'} else None)
    if status not in {'FEASIBLE', 'OPTIMAL'}:
        telemetry['reason'] = outcome.reason if not outcome.invoked else None
        return None, telemetry
    telemetry.update(objective=solver.value(model.objective))
    return model.decode(solver), telemetry
