"""D-04 S3 residual model (P13-T07g, amendment P13-T07g of D-04): CP-SAT over the work not yet started,
with the physical prefix of an execution fixed.

``solve_residual(instance, plan, events, tick)`` reads only the given FLEET_SPATIAL plan, the START/END events
of an Engine trace with ``timestamp <= tick`` and the tick (causal by construction: no seed, no realized
duration of an unfinished action, no later trace).

Prefix (physical ids: ``plan['actions']`` ids and EMPTY_MOVE row ids of ``plan['vehicle_timeline']``):
completed = START and END in the events -> constants [START, END]; running = START without END -> fixed
interval [START, max(START + (end - start) of the given plan, tick + 1)]. Their trajectory segments are the
given ones translated by START - planned start (committed routes); a stationary hold covers a longer
realized/estimated interval. Everything else is variable with its nominal duration and start >= tick.

Formulation (minimum alternative of D-04 S3): assignment (machine, AMR, arm, docks), mission order of each AMR
and routes of the work not started are those of the given plan; CP-SAT decides the start ticks under job
precedences, AMR sequences, no-overlap of arms, machines, docks and parkings, buffer capacity, machine
calendars, release and availability, and exact swept-disk separation between the (translated) routes and the
stationary waits of different AMRs, against the committed trajectories and among themselves. The given plan
right-shifted as needed is the solution hint; objective: makespan, then the sum of the free starts.

Deterministic budget: ``max_deterministic_time``, one worker, fixed seed; no wall clock and no randomness.
Statuses are CP-SAT's, never reinterpreted; a solution the validators reject is returned as UNKNOWN with
``plan = None`` and ``diagnostics``.
"""
from copy import deepcopy
from math import dist, isfinite

from ortools.sat.python import cp_model

from fms.domain.units import ticks
from fms.routing.parallel_timing import _boxes_can_meet, _contact_ticks, _disjoint_closed, _ranges, shifted
from fms.routing.reservations import stationary, swept_distance

MOVES = ('MOVE', 'EMPTY_MOVE')
_TOL = 1e-8
_LOADING = ('C', 'C_source', 'MOVE')


class _Item:
    """A physical action (plan action or EMPTY_MOVE row): start S (int or IntVar), end E = S + dur."""

    def __init__(self, ident, key, action, row, vehicle, start, end):
        self.id, self.key, self.action, self.row, self.vehicle = ident, key, action, row, vehicle
        self.given = (start, end)
        self.dur = end - start
        self.state = 'free'
        self.fixed = None            # (start, end) when completed/running
        self.rel = []                # trajectory segments relative to the item start
        self.var = None              # IntVar (a constant one for the prefix)

    @property
    def S(self):
        return self.var

    @property
    def E(self):
        return self.var + (self.fixed[1] - self.fixed[0] if self.fixed else self.dur)

    @property
    def busy(self):
        return (self.fixed[1] > self.fixed[0]) if self.fixed else self.dur > 0

    def bounds(self):
        return (self.fixed[0], self.fixed[0]) if self.fixed else (self.lo, self.hi)


def prefix(events, tick):
    """``(started, ended)``: first START tick and END tick by physical id; validates the event types."""
    started, ended = {}, {}
    for e in events:
        if e.get('type') not in ('START', 'END'):
            raise ValueError(f"residual input supports only START/END events (JOB_CANCELLED/NEW_JOB are out of scope); "
                             f"got {e.get('type')!r}")
        if e['timestamp'] > tick:
            raise ValueError(f"event at {e['timestamp']} after the cut tick {tick}")
        a = e['action']
        if a.get('type') in ('JOB_CANCELLED', 'NEW_JOB'):
            raise ValueError(f"residual input does not support {a['type']} actions")
        if e['type'] == 'START':
            started.setdefault(a['id'], e['timestamp'])
        else:
            ended[a['id']] = e['timestamp']
    if set(ended) - set(started):
        raise ValueError(f'END without START: {sorted(set(ended) - set(started))[:3]}')
    return started, ended


def _fit(segments, start, end, item, pose):
    """Segments covering [start, end]: a longer interval holds the last pose (a stationary service is stretched)."""
    out = [dict(s) for s in segments]
    if end <= start:
        return out
    if not out:
        return [stationary(item.vehicle, pose[0], pose[1], start, end, loaded=item.row['loaded'] or item.row['type'] == 'MOVE',
                           action_id=item.key, job_id=(item.action or {}).get('job_id'), kind='WAIT')]
    last = out[-1]
    if last['end'] < end:
        if last['type'] not in MOVES and last['start_position'] == last['end_position']:
            last['end'] = end
        else:
            out.append(stationary(item.vehicle, last['end_position'], last['end_yaw'], last['end'], end,
                                  loaded=last['loaded'], action_id=item.key, job_id=last.get('job_id'), kind='WAIT'))
    elif last['end'] > end and last['start_position'] == last['end_position'] and last['start'] < end:
        last['end'] = end
    return out


def _items(instance, plan):
    actions = {a['id']: a for a in plan['actions']}
    segments = {}
    for s in plan['trajectories']:
        if s.get('action_id'):
            segments.setdefault(s['action_id'], []).append(s)
    items, chains = {}, {}
    for v in instance.vehicles:
        rows = [(r['start'], r['end'], k, r) for k, r in enumerate(plan['vehicle_timeline'])
                if r['vehicle_id'] == v.id and r['type'] != 'WAIT']
        chain = []
        for _, _, _, r in sorted(rows, key=lambda x: x[:3]):
            if r['type'] == 'EMPTY_MOVE':
                it = _Item(r['id'], 'timeline/' + r['id'], None, r, v.id, r['start'], r['end'])
            else:
                a = actions.get(r['action_id'])
                if a is None:
                    raise ValueError(f"timeline row {r['id']} refers to unknown action {r['action_id']}")
                it = _Item(a['id'], a['id'], a, r, v.id, a['start'], a['end'])
            if it.id in items:
                raise ValueError(f'duplicate physical id {it.id}')
            items[it.id] = it
            chain.append(it)
        chains[v.id] = chain
    for a in plan['actions']:
        if a['id'] not in items:
            if a.get('vehicle_id') is not None:
                raise ValueError(f"action {a['id']} has a vehicle but no timeline row")
            items[a['id']] = _Item(a['id'], a['id'], a, None, None, a['start'], a['end'])
    for it in items.values():
        g = sorted(segments.get(it.key, []), key=lambda s: (s['start'], s['end']))
        it.rel = [shifted(deepcopy(s), -it.given[0]) for s in g]
    return items, chains


class _Model:
    def __init__(self, instance, plan, items, chains, tick):
        self.instance, self.plan, self.items, self.chains, self.tick = instance, plan, items, chains, tick
        self.m = cp_model.CpModel()
        self.H = instance.horizon
        self.waits = []     # (vehicle, pose(position, yaw), ws, we, location, loaded, job_id, constant)
        self.zero = self.m.new_constant(0)

    # --- variables and bounds ----------------------------------------------------------------------------
    def variables(self):
        unit = self.instance.time_unit.seconds_per_tick
        release = {j.id: ticks(j.release, unit) for j in self.instance.jobs}
        avail = {v.id: ticks(v.availability, unit) for v in self.instance.vehicles}
        for it in sorted(self.items.values(), key=lambda x: x.id):
            if it.fixed:
                it.var = self.m.new_constant(it.fixed[0])
                continue
            lo = self.tick
            if it.vehicle is not None:
                lo = max(lo, avail[it.vehicle])
            if it.action is not None and it.action['type'] == 'C_source':
                lo = max(lo, release[it.action['job_id']])
            it.lo, it.hi = lo, self.H - it.dur
            it.var = self.m.new_int_var(lo, max(lo, it.hi), f's[{it.id}]')
            if it.hi < lo:
                self.m.add(it.var <= it.hi)

    # --- poses and waits -----------------------------------------------------------------------------------
    def build_waits(self):
        for v in self.instance.vehicles:
            where = v.initial_location_ref.model_dump() if v.initial_location_ref else dict(kind='initial', id=v.id)
            pose = (list(v.initial_position), v.initial_yaw)
            loaded, job, ws, const = False, None, self.zero + 0, True
            for it in self.chains[v.id]:
                self.waits.append((v.id, pose, ws, it.S, where, loaded, job, const and bool(it.fixed)))
                if it.rel:
                    pose = (list(it.rel[-1]['end_position']), it.rel[-1]['end_yaw'])
                if it.fixed:
                    it.abs = _fit([shifted(s, it.fixed[0]) for s in it.rel], it.fixed[0], it.fixed[1], it,
                                  self.waits[-1][1])
                    if it.abs:
                        pose = (list(it.abs[-1]['end_position']), it.abs[-1]['end_yaw'])
                where = it.row['destination']
                loaded = it.row['type'] in _LOADING
                job = (it.action or {}).get('job_id') if loaded else None
                ws, const = it.E, bool(it.fixed)
            self.waits.append((v.id, pose, ws, self.zero + self.H, where, loaded, job, const))

    def segs(self, it):
        """Segments relative to the item start (fixed items: their fitted absolute ones, made relative)."""
        if it.fixed:
            return [shifted(s, -it.fixed[0]) for s in it.abs]
        return it.rel

    # --- constraints --------------------------------------------------------------------------------------
    def precedences(self):
        m = self.m
        for chain in self.chains.values():
            for a, b in zip(chain, chain[1:]):
                m.add(b.S >= a.E)
        jobs = {}
        for it in self.items.values():
            if it.action is not None and it.action.get('job_id') is not None:
                jobs.setdefault(it.action['job_id'], []).append(it)
        self.job_chains = []
        for rows in jobs.values():
            rows.sort(key=lambda x: (x.given[0], x.given[1], x.id))
            for a, b in zip(rows, rows[1:]):
                if a.given[1] <= b.given[0]:
                    m.add(b.S >= a.E)
                else:
                    m.add(b.S >= a.S)
                self.job_chains.append((a, b))

    def _interval(self, start, end, name):
        size = self.m.new_int_var(0, self.H, name + '/size')
        self.m.add(size == end - start)
        return self.m.new_interval_var(start, size, end, name)

    def resources(self):
        m, inst = self.m, self.instance
        unary, cumul = {}, {}
        by = {}
        for it in self.items.values():
            a = it.action
            if a is None:
                continue
            by[(a['job_id'], a.get('operation_id'), a['type'])] = it
            for r in a['resources']:
                if r['kind'] == 'arm' and it.busy:
                    unary.setdefault(('arm', r['id']), []).append((it.S, it.E))
        machines = {x.id: x for x in inst.machines}
        self.machine_spans = []
        for job in inst.jobs:
            for op in job.operations:
                L, U = by.get((job.id, op.id, 'L')), by.get((job.id, op.id, 'U'))
                D, C, P = by.get((job.id, op.id, 'D')), by.get((job.id, op.id, 'C')), by.get((job.id, op.id, 'PROCESS'))
                if None in (L, U, D, C, P):
                    raise ValueError(f'operation {op.id} of {job.id} lacks D/L/PROCESS/U/C actions in the plan')
                mac = machines[P.action['machine_id']]
                unary.setdefault(('machine', mac.id), []).append((L.S, U.E))
                self.machine_spans.append((mac, L, U))
                cumul.setdefault(mac.in_buffer, []).append((D.S, L.E))
                cumul.setdefault(mac.out_buffer, []).append((U.S, C.E))
        for chain in self.chains.values():
            for it in chain:
                loc = it.row['origin']
                if it.row['type'] not in MOVES and loc['kind'] in ('dock', 'parking') and it.busy:
                    unary.setdefault((loc['kind'], loc['id']), []).append((it.S, it.E))
        for vid, pose, ws, we, where, loaded, job, _ in self.waits:
            if where['kind'] in ('dock', 'parking'):
                unary.setdefault((where['kind'], where['id']), []).append((ws, we))
        for key, spans in sorted(unary.items()):
            m.add_no_overlap([self._interval(s, e, f'{key}/{k}') for k, (s, e) in enumerate(spans)])
        caps = {b.id: b.capacity for b in inst.buffers}
        for bid, spans in sorted(cumul.items()):
            m.add_cumulative([self._interval(s, e, f'buffer/{bid}/{k}') for k, (s, e) in enumerate(spans)],
                             [1] * len(spans), caps[bid])
        for mac, L, U in self.machine_spans:
            if L.fixed and U.fixed:
                continue
            for w in mac.calendar:
                before = m.new_bool_var('calendar')
                m.add(U.E <= w.start).only_enforce_if(before)
                m.add(L.S >= w.end).only_enforce_if(~before)

    def geometry(self):
        m, inst = self.m, self.instance
        radius = {v.id: v.profile.radius + v.profile.margin for v in inst.vehicles}
        tol = max(_TOL, inst.spatial_config.tolerance)
        moving = [it for it in self.items.values() if it.vehicle is not None and self.segs(it)]
        moving.sort(key=lambda x: x.id)
        self.separations = 0
        for i, a in enumerate(moving):
            for b in moving[i + 1:]:
                if a.vehicle == b.vehicle or (a.fixed and b.fixed):
                    continue
                clearance = radius[a.vehicle] + radius[b.vehicle] + tol
                (la, ua), (lb, ub) = a.bounds(), b.bounds()
                lower, upper = lb - ua, ub - la
                blocked = set()
                for x in self.segs(a):
                    for y in self.segs(b):
                        if not _boxes_can_meet(x, y, clearance):
                            continue
                        first = max(lower, int(x['start'] - y['end']) - 1)
                        last = min(upper, int(x['end'] - y['start']) + 1)
                        for d in range(first, last + 1):
                            if d not in blocked and swept_distance(x, shifted(y, d)) <= clearance:
                                blocked.add(d)
                if blocked:
                    dom = cp_model.Domain.from_intervals(list(_ranges(blocked))).complement()
                    m.add_linear_expression_in_domain(b.S - a.S, dom)
                    self.separations += len(blocked)
        for vid, pose, ws, we, *_, const in self.waits:
            for b in moving:
                if b.vehicle == vid:
                    continue
                if const and b.fixed:
                    continue
                clearance = radius[vid] + radius[b.vehicle] + tol
                for y in self.segs(b):
                    contact = _contact_ticks(y, pose[0], clearance)
                    if contact:
                        _disjoint_closed(m, we, ws, b.S + contact[1], b.S + contact[0])
                        self.separations += 1
        for i, (v, p, ws, we, *_, c1) in enumerate(self.waits):
            for w, q, xs, xe, *_, c2 in self.waits[i + 1:]:
                if v == w or (c1 and c2):
                    continue
                if dist(p[0], q[0]) <= radius[v] + radius[w] + tol:
                    _disjoint_closed(m, we, ws, xe, xs)
                    self.separations += 1

    # --- objective and hint --------------------------------------------------------------------------------
    def objective(self):
        m = self.m
        ends = [it.E for it in self.items.values() if it.action is not None]
        self.makespan = m.new_int_var(0, self.H, 'makespan')
        m.add_max_equality(self.makespan, ends)
        free = sorted((it for it in self.items.values() if not it.fixed), key=lambda x: x.id)
        weight = (len(free) + 1) * (self.H + 1)
        m.minimize(weight * self.makespan + sum(it.var for it in free))

    def hint(self):
        """The given plan right-shifted as needed (vehicle and job chains, given order on each resource)."""
        h = {it.id: (it.fixed[0] if it.fixed else max(it.given[0], it.lo)) for it in self.items.values()}
        end = lambda it: it.fixed[1] if it.fixed else h[it.id] + it.dur
        order = {}
        for it in self.items.values():
            for r in (it.action or {}).get('resources', []):
                order.setdefault((r['kind'], r['id']), []).append(it)
        edges = [(a, b) for c in self.chains.values() for a, b in zip(c, c[1:])] + list(self.job_chains)
        for rows in order.values():
            rows = sorted(rows, key=lambda x: (x.given[0], x.given[1], x.id))
            edges += [(a, b) for a, b in zip(rows, rows[1:]) if a.given[1] <= b.given[0]]
        for _ in range(len(self.items) + 1):
            changed = False
            for a, b in edges:
                if not b.fixed and h[b.id] < end(a):
                    h[b.id] = end(a)
                    changed = True
            if not changed:
                break
        for it in sorted(self.items.values(), key=lambda x: x.id):
            if not it.fixed:
                self.m.add_hint(it.var, min(max(h[it.id], it.lo), max(it.lo, it.hi)))


def _decode(instance, plan, model, solver, tick, cp_status):
    items, chains = model.items, model.chains
    start = {i: (it.fixed[0] if it.fixed else solver.value(it.var)) for i, it in items.items()}
    end = {i: (it.fixed[1] if it.fixed else start[i] + it.dur) for i, it in items.items()}
    actions = [dict(deepcopy(a), start=start[a['id']], end=end[a['id']]) for a in plan['actions']]
    timeline, paths = [], []
    waits = iter(model.waits)
    for v in instance.vehicles:
        for k, it in enumerate(chains[v.id] + [None]):
            vid, pose, ws, we, where, loaded, job, _ = next(waits)
            s = end[chains[v.id][k - 1].id] if k else 0
            e = start[it.id] if it is not None else instance.horizon
            if e > s:
                timeline.append(dict(id=f'residual/wait/{vid}/{k}', type='WAIT', vehicle_id=vid, mission_id=None,
                                     action_id=None, start=s, end=e, origin=deepcopy(where), destination=deepcopy(where),
                                     loaded=loaded))
                paths.append(stationary(vid, pose[0], pose[1], s, e, loaded=loaded, job_id=job))
            if it is None:
                break
            timeline.append(dict(deepcopy(it.row), start=start[it.id], end=end[it.id]))
            paths += [shifted(deepcopy(x), start[it.id]) for x in model.segs(it)]
    derived = {'actions', 'assignments', 'resource_reservations', 'terminal_states', 'vehicle_sequences',
               'vehicle_timeline', 'vehicle_reservations', 'vehicle_terminal_states', 'trajectories',
               'movement_objective', 'validation_report', 'execution_profile', 'optimization_passes'}
    result = {k: deepcopy(x) for k, x in plan.items() if k not in derived}
    heuristic = plan['method'] != 'joint_cp_sat'
    result.update(status='FEASIBLE', objective=max(a['end'] for a in actions if a['type'] == 'D_sink'),
                  best_bound=0.0, gap=1.0, solver_invoked=False, lexicographic_optimal=False,
                  method=plan['method'] if heuristic else 'local_dispatch',
                  metadata=dict(deepcopy(plan.get('metadata', {})), bound_kind='trivial_nonnegative',
                                residual=dict(tick=tick, cp_sat_status=cp_status,
                                              given_plan_method=plan['method'])))
    from fms.domain.spatial_solution import SpatialSolution
    from fms.routing.spatial_export import assemble
    out = assemble(instance, actions, deepcopy(plan['assignments']), deepcopy(plan['vehicle_sequences']),
                   sorted(timeline, key=lambda x: (x['vehicle_id'], x['start'], x['end'])),
                   sorted(paths, key=lambda x: (x['vehicle_id'], x['start'], x['end'])), **result)
    return SpatialSolution.model_validate(out.model_dump()).model_dump(mode='json')


def _violations(instance, residual, prefix_ids):
    from fms.validation.fleet import verify as timing
    from fms.validation.spatial import verify as geometry
    v = timing(instance, residual, spatial=True)
    bad = [(x.get('code'), x.get('action_id'), x.get('detail')) for x in v['violations']
           if not (x.get('code') == 'DURATION' and x.get('action_id') in prefix_ids)]
    g = geometry(instance, dict(segments=residual['trajectories'], horizon=instance.horizon,
                                instance_hash=instance.content_hash(), code_snapshot=residual['code_snapshot']),
                 plan=residual)
    if not g['valid']:
        bad += [(x.get('code'), x.get('action_id'), x.get('detail')) for x in g['violations']]
    return bad


def _solve(m, max_deterministic_time, seed, presolve):
    """``(solver, status name)``; ``(exception text, None)`` if CP-SAT raises its internal IndexError."""
    solver = cp_model.CpSolver()
    solver.parameters.max_deterministic_time = float(max_deterministic_time)
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = int(seed)
    if not presolve:
        solver.parameters.cp_model_presolve = False
    try:
        return solver, solver.status_name(solver.solve(m))
    except IndexError as exc:
        return f'IndexError: {exc}', None


def solve_residual(instance, plan, events, tick, *, max_deterministic_time=10.0, seed=0):
    """Residual CP-SAT plan at ``tick`` (D-04 S3, amendment P13-T07g). Returns
    ``{'status', 'plan', 'scope', 'budget', 'fixed', 'diagnostics'}``; ``plan`` only for OPTIMAL/FEASIBLE."""
    if type(plan) is not dict or plan.get('model_profile') != 'FLEET_SPATIAL':
        raise ValueError('solve_residual requires a FLEET_SPATIAL plan')
    if not isinstance(tick, int) or isinstance(tick, bool) or not 0 <= tick <= instance.horizon:
        raise ValueError(f'tick must be an integer in [0, horizon], got {tick!r}')
    if not max_deterministic_time > 0:
        raise ValueError('max_deterministic_time must be positive')
    plan = deepcopy(plan)
    started, ended = prefix(events, tick)
    items, chains = _items(instance, plan)
    unknown = sorted(set(started) - set(items))
    if unknown:
        raise ValueError(f'events refer to actions not in the given plan: {unknown[:3]}')
    for i in started:
        it = items[i]
        it.state = 'completed' if i in ended else 'running'
        it.fixed = (started[i], ended[i]) if i in ended else (started[i], max(started[i] + it.dur, tick + 1))
    fixed = dict(completed=sorted(i for i in started if i in ended), running=sorted(i for i in started if i not in ended))
    budget = dict(max_deterministic_time=max_deterministic_time, deterministic_time=0.0, workers=1, seed=seed)
    scope = (f'modelo residual en t={tick}, horizonte de la instancia, duraciones nominales del residuo; '
             'prefijo fijado (completadas con su intervalo real, en curso con inicio real y fin estimado); '
             'asignación (máquina, AMR, brazo, docks), orden de misiones de cada AMR y rutas fijas del plan dado; '
             'CP-SAT decide solo los ticks de inicio de lo no iniciado')
    out = dict(status=None, plan=None, scope=scope, budget=budget, fixed=fixed, diagnostics=[])

    model = _Model(instance, plan, items, chains, tick)
    model.variables()
    model.build_waits()
    model.precedences()
    model.resources()
    model.geometry()
    model.objective()
    model.hint()
    out['model'] = dict(free=sum(1 for it in items.values() if not it.fixed), separations=model.separations,
                        variables=len(model.m.proto.variables), constraints=len(model.m.proto.constraints))
    solver, status = _solve(model.m, max_deterministic_time, seed, presolve=True)
    if status is None:
        # P17-T06c-NF2: OR-Tools 9.15 presolve can raise its internal IndexError (raw_hash_map<>::at) after it
        # proves the model infeasible in DetectDuplicateConstraints. Declared recovery, only on this path: the
        # same model, hint, budget and seed without presolve.
        out['diagnostics'].append(f'CP-SAT raised {solver} with presolve; solved again without presolve '
                                  '(cp_model_presolve=False), same model, hint, budget and seed')
        solver, status = _solve(model.m, max_deterministic_time, seed, presolve=False)
        if status is None:
            out['status'] = 'UNKNOWN'
            out['diagnostics'].append(f'CP-SAT raised {solver} without presolve too: no residual plan')
            return out
    budget['deterministic_time'] = solver.deterministic_time
    out['status'] = status
    if status not in ('OPTIMAL', 'FEASIBLE'):
        out['diagnostics'].append(f'CP-SAT {status}: no residual plan within the scope and budget (not an '
                                  'infeasibility proof unless INFEASIBLE, and then only for this scope)')
        return out
    out['makespan'] = solver.value(model.makespan)
    bound = solver.best_objective_bound
    out['objective_bound'] = bound if isfinite(bound) else None
    try:
        residual = _decode(instance, plan, model, solver, tick, status)
        bad = _violations(instance, residual, set(started))
    except (ValueError, TypeError, KeyError) as exc:
        residual, bad = None, [('DECODE', None, f'{type(exc).__name__}: {exc}')]
    if bad:
        out.update(status='UNKNOWN', plan=None)
        out['diagnostics'].append(f'CP-SAT {status} solution rejected by the validators: {bad[:5]}')
        return out
    out['plan'] = residual
    return out
