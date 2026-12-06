"""Independent transactional replay of an executed physical history (P13-T05, audit P-18).

The validation layer must not decide that an execution is ``executable`` with the
same transition code that produced it. ``History`` keeps its own physical state,
derived only from the instance rules and the START/END action protocol, and
replays a recorded trace batch by batch (``advance``). Its state is exported in
the plain snapshot format of a trace (timestamp, pieces, vehicles, machines,
arms, buffers, active, completed), so each recorded snapshot is compared with an
independently computed one. The production engine is neither imported nor named.

What a batch at tick ``t`` checks (transactional: on failure the state is left
as before and ``HistoryViolation`` carries a diagnostic):

* clock: integer, monotone, within ``[0, horizon]``; no active action whose end
  was skipped (MISSED_EVENT); a machine owned across ``[old_t, t)`` must not
  cross a calendar window, nor be owned at ``t`` inside one;
* completions at ``t`` (END exactly at the declared end), then zero-duration
  movements, then positive starts (departures first);
* START identity (never twice), ``start == t``, ``end`` within the horizon,
  positive services;
* seeded durations: PROCESS and arm services last nominal ticks (rounded up)
  plus the seeded delay of ``expected_delay`` (draw event: the action id, or under
  ``realization_key='job_sequence'`` job-or-vehicle/type/ordinal counted from the
  replayed STARTs); movements are timed by geometry;
* seeded unavailability windows: no START using a machine or vehicle inside one;
  machine calendar: no load, process or unload overlapping a window;
* piece stage order C_source -> MOVE -> D -> L -> PROCESS -> U -> C -> MOVE ...
  -> D_sink, release/arrival, origin location, operation index, operation id and
  machine alternative, machine continuity within an operation;
* machine ownership L/PROCESS/U, buffer reservations and capacity, presence of
  the piece and its reservation when it leaves a buffer;
* arm: exactly one known arm, permission, reach of every transfer point,
  workspace clear of obstacles, exclusivity;
* vehicle: known, free, available, load class, mission sequence, cargo/mission
  on loading and unloading, position at the dock or move origin, carrier of a
  loaded move, an empty move uses exactly its vehicle;
* exact simultaneous resource set; dock and parking capacity;
* conservation: a piece is at one place (buffer membership both ways, onboard
  cargo both ways, no duplicate buffer entry);
* ``finish``: vehicles that worked end at their terminal parking.

Not checked here: continuous geometry and collisions of trajectories, the
production plan, the adapter lifecycle and the realisation of the scenario
(windows, new and cancelled jobs), which other validators of this package check
or which is read from the scenario definition.
"""
from copy import deepcopy
from fractions import Fraction
from math import dist

STAGE_AFTER = {'C_source': 'MOVE', 'C': 'MOVE', 'D': 'L', 'L': 'PROCESS', 'PROCESS': 'U', 'U': 'C', 'D_sink': 'DONE'}
MOVES = {'MOVE', 'EMPTY_MOVE'}
TRANSPORT = {'C_source', 'C', 'D', 'D_sink', 'MOVE'}
OPERATION_STEPS = {'D', 'L', 'PROCESS', 'U', 'C'}
MACHINE_STEPS = {'L', 'PROCESS', 'U'}
ARM_SERVICES = {'C_source', 'D_sink', 'D', 'C', 'L', 'U'}
KNOWN = MOVES | ARM_SERVICES | {'PROCESS'}
WINDOW_KIND = {'MACHINE_UNAVAILABLE': 'machine', 'AMR_UNAVAILABLE': 'vehicle'}


class HistoryViolation(ValueError):
    """A recorded history that the instance rules forbid."""
    def __init__(self, code, detail, action_id, resource_id, timestamp):
        self.diagnostic = dict(code=code, detail=detail, action_id=action_id, resource_id=resource_id, timestamp=timestamp)
        super().__init__(f'{code}: {detail}')


def to_ticks(value, unit):
    """Duration in ticks, rounded up (exact decimal arithmetic)."""
    q = Fraction(str(value)) / Fraction(str(unit))
    return -((-q.numerator) // q.denominator)


def place(kind, ident):
    return {'kind': kind, 'id': ident}


class PhysicalState:
    """Plain physical state; ``export`` gives the snapshot dictionary."""
    FIELDS = ('timestamp', 'pieces', 'vehicles', 'machines', 'arms', 'buffers', 'active', 'completed')

    def __init__(self, **values):
        for name in self.FIELDS:
            setattr(self, name, values[name])

    def export(self):
        return {name: deepcopy(getattr(self, name)) for name in self.FIELDS}

    def copy(self):
        return PhysicalState(**self.export())


class Record:
    """Identity and records of the replayed trace."""
    def __init__(self, **identity):
        self.__dict__.update(identity)
        self.events = []
        self.snapshots = []


class History:
    def __init__(self, instance, *, config=None, mode='replay', code_snapshot='unversioned', spatial=True):
        from fms.simulation.perturbations import PerturbationConfig, realize_unavailability
        self.instance = instance
        self.spatial = spatial
        self.unit = instance.time_unit.seconds_per_tick
        self.config = None if config is None else PerturbationConfig.model_validate(config).model_dump(mode='json')
        self.windows = [] if config is None else realize_unavailability(self.config)
        self.jobs = {j.id: j for j in instance.jobs}
        self.machines = {m.id: m for m in instance.machines}
        self.buffers = {b.id: b for b in instance.buffers}
        self.arms = {r.id: r for r in instance.arms}
        self.vehicles = {v.id: v for v in instance.vehicles}
        self.docks = {d.id: d for d in instance.docks}
        self.capacity = {('dock', d.id): d.capacity for d in instance.docks}
        self.capacity.update({('parking', p.id): p.capacity for p in instance.parking_slots})
        self.state = PhysicalState(
            timestamp=0,
            pieces={j.id: {'location': place('source', 'source'), 'stage': 'C_source', 'index': 0,
                           'machine': None, 'ready': to_ticks(j.release, self.unit)} for j in instance.jobs},
            vehicles={v.id: {'location': (v.initial_location_ref.model_dump() if v.initial_location_ref
                                          else place('initial', v.id)),
                             'cargo': None, 'mission': None, 'active': None,
                             'ready': to_ticks(v.availability, self.unit)} for v in instance.vehicles},
            machines={m.id: None for m in instance.machines},
            arms={r.id: None for r in instance.arms},
            buffers={b.id: {'pieces': [], 'reservations': []} for b in instance.buffers},
            active={}, completed=[])
        self.trace = Record(code_snapshot=code_snapshot, instance_hash=instance.content_hash(), mode=mode,
                            time_unit=instance.time_unit.model_dump(mode='json'), seed=instance.seeds.scenario,
                            initial_state=self.state.export())
        self.intervals = []
        self._conservation('initial_state')

    # ----------------------------------------------------------------- helpers
    def _fail(self, code, detail, action, resource=None, timestamp=None):
        action = action or {}
        raise HistoryViolation(code, detail, action.get('id', 'history'),
                               resource or action.get('vehicle_id') or action.get('machine_id') or action.get('job_id') or 'history',
                               self.state.timestamp if timestamp is None else timestamp)

    def _emit(self, kind, action):
        self.trace.events.append({'event_index': len(self.trace.events), 'timestamp': self.state.timestamp,
                                  'type': kind, 'action': deepcopy(action)})

    def _delay(self, action):
        if self.config is None:
            return 0
        from fms.validation.perturbations import expected_delay, realization_event
        if self.config.get('realization_key', 'action') == 'action':
            return expected_delay(self.config, action['type'], action['id'])
        # job_sequence: ordinal = replayed STARTs of the same job (or vehicle) and type.
        owner = realization_event(action, 0)
        k = sum(1 for ev in self.trace.events if ev['type'] == 'START' and ev['action']['id'] != action['id']
                and realization_event(ev['action'], 0) == owner)
        return expected_delay(self.config, action['type'], action['id'], realization_event(action, k))

    # ------------------------------------------------------------------ batches
    def advance(self, t, starts):
        """Replay the batch at tick ``t``: completions, instantaneous moves, starts."""
        before = self.state.copy()
        n_events, n_intervals = len(self.trace.events), len(self.intervals)
        try:
            try:
                self._batch(t, list(starts))
            except (KeyError, TypeError, IndexError, AttributeError) as exc:
                raise HistoryViolation('MALFORMED', f'malformed action or state: {exc!r}', 'history', 'history', t) from exc
        except HistoryViolation:
            self.state = before
            del self.trace.events[n_events:]
            del self.intervals[n_intervals:]
            raise

    def _batch(self, t, starts):
        old = self.state.timestamp
        if type(t) is not int or t < old or t > self.instance.horizon:
            raise HistoryViolation('CLOCK', 'tick must be an integer, monotone and within the horizon', 'clock', 'clock', t)
        for mid, owner in self.state.machines.items():
            for w in self.machines[mid].calendar if owner is not None else ():
                if old < w.end and w.start < t:
                    raise HistoryViolation('CALENDAR', f'machine {mid} owned by {owner} across [{w.start},{w.end})',
                                           f'machine/{mid}', mid, max(old, w.start))
        self.state.timestamp = t
        for aid in sorted(self.state.active):
            a = self.state.active[aid]
            if a['end'] < t:
                self._fail('MISSED_EVENT', f'end {a["end"]} skipped by tick {t}', a)
            if a['end'] == t:
                self._finish(a)
        instantaneous = sorted((a for a in starts if a['end'] == a['start']), key=lambda a: a['id'])
        positive = [a for a in starts if a['end'] != a['start']]
        while instantaneous:
            # Each round may enable another instantaneous move; order-independent.
            errors, left = [], []
            for a in instantaneous:
                trial = self.state.copy(); n = len(self.trace.events); m = len(self.intervals)
                try:
                    self._start(a); self._finish(a)
                except HistoryViolation as exc:
                    self.state = trial; del self.trace.events[n:]; del self.intervals[m:]
                    errors.append(exc); left.append(a)
            if len(left) == len(instantaneous):
                if len(left) == 1:
                    raise errors[0]
                self._fail('INSTANTANEOUS_CYCLE', str(errors[0]), left[0], left[0].get('vehicle_id'))
            instantaneous = left
        for a in sorted(positive, key=lambda a: (a['type'] not in MOVES, a['id'])):
            self._start(a)
        for mid, owner in self.state.machines.items():
            if owner is not None and any(w.start <= t < w.end for w in self.machines[mid].calendar):
                self._fail('CALENDAR', f'machine {mid} owned by {owner} inside a calendar window',
                           {'id': f'machine/{mid}'}, mid)
        self._conservation('batch')
        self.trace.snapshots.append(self.state.export())

    # ------------------------------------------------------------------ START
    def _start(self, a):
        s = self.state; t = s.timestamp; kind = a.get('type'); aid = a.get('id')
        if kind not in KNOWN:
            self._fail('ACTION_TYPE', f'unknown action type {kind}', a)
        if aid in s.active or aid in s.completed:
            self._fail('ACTION_ID', 'action started twice', a)
        used = [(r['kind'], r['id']) for r in a['resources']]
        for w in self.windows:
            if w['start'] <= t < w['end'] and (WINDOW_KIND[w['kind']], w['resource_id']) in used:
                self._fail('UNAVAILABLE', f"{w['kind']} {w['resource_id']} in [{w['start']},{w['end']})", a, w['resource_id'])
        if a['start'] != t or a['end'] < t or a['end'] > self.instance.horizon:
            self._fail('TIME', f"interval [{a['start']},{a['end']}] at tick {t}", a)
        if kind not in MOVES and a['end'] == t:
            self._fail('DURATION', 'service of zero duration', a)
        if kind == 'EMPTY_MOVE':
            self._start_empty(a, used)
        else:
            self._start_piece(a, used)
        s.active[aid] = deepcopy(a)
        self._emit('START', a)

    def _start_empty(self, a, used):
        vid = a.get('vehicle_id'); v = self.state.vehicles.get(vid)
        if v is None:
            self._fail('VEHICLE', f'unknown vehicle {vid}', a)
        if a['resources'] != [place('vehicle', vid)]:
            self._fail('RESOURCES', 'an empty move uses exactly its vehicle', a, vid)
        if v['active'] is not None or v['cargo'] is not None or v['mission'] is not None:
            self._fail('VEHICLE_BUSY', 'empty move of an occupied vehicle', a, vid)
        if self.state.timestamp < v['ready'] or v['location'] != a['origin']:
            self._fail('POSITION', 'empty move origin or availability', a, vid)
        v['active'] = a['id']; v['location'] = place('in_transit', a['id'])

    def _start_piece(self, a, used):
        s = self.state; t = s.timestamp; kind = a['type']; jid = a.get('job_id')
        if jid not in self.jobs:
            self._fail('PIECE', f'unknown piece {jid}', a)
        p = s.pieces[jid]; job = self.jobs[jid]; idx = p['index']
        if p['stage'] != kind or p['location']['kind'] == 'transfer':
            self._fail('PRECONDITION', f"piece at stage {p['stage']} cannot start {kind}", a, jid)
        if t < p['ready']:
            self._fail('RELEASE', f"piece ready at {p['ready']}", a, jid)
        if a['origin'] != p['location']:
            self._fail('PIECE_LOCATION', 'origin differs from the piece location', a, jid)
        need = set()
        machine = None
        if kind in OPERATION_STEPS:
            op_index = idx - 1 if kind == 'C' else idx
            if not 0 <= op_index < len(job.operations):
                self._fail('OPERATION', 'operation index out of range', a, jid)
            operation = job.operations[op_index]
            machine = self.machines.get(a.get('machine_id'))
            if (a.get('operation_id') != operation.id or machine is None
                    or machine.id not in {x.machine_id for x in operation.alternatives}):
                self._fail('OPERATION', 'operation or machine alternative', a)
            if kind != 'D' and p['machine'] != machine.id:
                self._fail('MACHINE_LINK', 'machine changed within an operation', a, machine.id)
        elif a.get('operation_id') is not None or a.get('machine_id') is not None:
            self._fail('ACTION_LINK', 'operation or machine on a non-machine step', a)
        vid = a.get('vehicle_id'); v = s.vehicles.get(vid)
        if kind in TRANSPORT:
            if v is None:
                self._fail('VEHICLE', f'unknown vehicle {vid}', a)
            if job.load_class not in self.vehicles[vid].compatible_load_classes:
                self._fail('LOAD_COMPATIBILITY', 'load class not carried by the vehicle', a, vid)
            if v['active'] is not None or t < v['ready']:
                self._fail('VEHICLE_BUSY', 'vehicle busy or not yet available', a, vid)
            mission = f'{jid}/mission/{idx}'
            if a.get('mission_id') != mission:
                self._fail('MISSION', f'expected mission {mission}', a, vid)
            if kind in {'C_source', 'C'}:
                if v['cargo'] is not None or v['mission'] is not None:
                    self._fail('VEHICLE_CAPACITY', 'loading an occupied vehicle', a, vid)
            elif v['cargo'] != jid or v['mission'] != mission:
                self._fail('CARGO', 'vehicle does not carry this piece on this mission', a, vid)
            need.add(('vehicle', vid))
        elif vid is not None or a.get('mission_id') is not None:
            self._fail('ACTION_LINK', 'vehicle or mission on a non-transport step', a)
        arm = None
        if kind == 'MOVE':
            origin = place('dock', a.get('origin_dock_id'))
            if v['location'] != origin:
                self._fail('POSITION', 'loaded move does not leave from the vehicle dock', a, vid)
            if a['destination'] != place('vehicle', vid):
                self._fail('PIECE_LOCATION', 'a loaded move keeps the piece on its carrier', a, vid)
            v['location'] = place('in_transit', a['id'])
        elif kind == 'PROCESS':
            nominal = to_ticks(next(x.duration for x in operation.alternatives if x.machine_id == machine.id), self.unit)
            if a['end'] - t != nominal + self._delay(a):
                self._fail('DURATION', f'process lasts {a["end"] - t}, expected {nominal}+{self._delay(a)}', a, machine.id)
            if a['destination'] != place('machine', machine.id):
                self._fail('PIECE_LOCATION', 'process destination', a, machine.id)
            need.add(('machine', machine.id))
        else:
            arm = self._arm_service(a, kind, machine, v, need)
        if set(used) != need or len(used) != len(need):
            self._fail('RESOURCES', f'resources {sorted(used)} differ from {sorted(need)}', a)
        if kind in MACHINE_STEPS:
            owner = s.machines[machine.id]
            if (owner is not None) if kind == 'L' else (owner != jid):
                self._fail('MACHINE_CAPACITY', f'machine owned by {owner}', a, machine.id)
            if any(t < w.end and w.start < a['end'] for w in machine.calendar):
                self._fail('CALENDAR', 'step overlaps a machine calendar window', a, machine.id)
            s.machines[machine.id] = jid
        if kind in {'D', 'U'}:
            bid = machine.in_buffer if kind == 'D' else machine.out_buffer; b = s.buffers[bid]
            if len(b['reservations']) >= self.buffers[bid].capacity:
                self._fail('BUFFER_CAPACITY', 'no free slot to reserve', a, bid)
            b['reservations'].append(jid)
        if kind in {'L', 'C'}:
            bid = machine.in_buffer if kind == 'L' else machine.out_buffer; b = s.buffers[bid]
            if jid not in b['pieces'] or jid not in b['reservations']:
                self._fail('BUFFER_STATE', 'piece or reservation missing in the buffer', a, bid)
            b['pieces'].remove(jid)
        if arm is not None:
            s.arms[arm] = a['id']; p['location'] = place('transfer', a['id'])
        if v is not None:
            v['active'] = a['id']
            if kind in {'C_source', 'C'}:
                v['mission'] = a['mission_id']
            if kind in {'D', 'D_sink'}:
                v['cargo'] = None
        p['ready'] = a['end']

    def _arm_service(self, a, kind, machine, v, need):
        lay = self.instance.layout
        if kind == 'C_source':
            dock = lay.source_dock_id; dest = place('vehicle', a.get('vehicle_id')); points = [lay.source, self.docks[dock].position]
        elif kind == 'D_sink':
            dock = lay.sink_dock_id; dest = place('sink', 'sink'); points = [self.docks[dock].position, lay.sink]
        elif kind == 'D':
            dock = machine.dock; dest = place('buffer', machine.in_buffer)
            points = [self.docks[dock].position, self.buffers[machine.in_buffer].position]
        elif kind == 'C':
            dock = machine.dock; dest = place('vehicle', a.get('vehicle_id'))
            points = [self.buffers[machine.out_buffer].position, self.docks[dock].position]
        elif kind == 'L':
            dock = None; dest = place('machine', machine.id); points = [self.buffers[machine.in_buffer].position, machine.position]
        else:
            dock = None; dest = place('buffer', machine.out_buffer); points = [machine.position, self.buffers[machine.out_buffer].position]
        if a['destination'] != dest:
            self._fail('PIECE_LOCATION', 'service destination', a)
        if dock is not None:
            if v['location'] != place('dock', dock):
                self._fail('POSITION', f'vehicle not at dock {dock}', a, dock)
            need.add(('dock', dock))
        else:
            need.add(('machine', machine.id))
        arms = [r['id'] for r in a['resources'] if r['kind'] == 'arm']
        if len(arms) != 1 or arms[0] not in self.arms:
            self._fail('ARM', 'exactly one known arm', a)
        arm = self.arms[arms[0]]; need.add(('arm', arm.id))
        allowed = arm.serves_source if kind == 'C_source' else arm.serves_sink if kind == 'D_sink' else machine.id in arm.compatible_machines
        if not allowed or any(dist(arm.position, q) > arm.reach + 1e-9 for q in points):
            self._fail('ARM_COMPATIBILITY', 'arm permission or reach', a, arm.id)
        if self.spatial:
            for box in self.instance.obstacles:
                dx = max(box.minimum[0] - arm.position[0], 0, arm.position[0] - box.maximum[0])
                dy = max(box.minimum[1] - arm.position[1], 0, arm.position[1] - box.maximum[1])
                if dx * dx + dy * dy <= (arm.reach + self.instance.spatial_config.tolerance) ** 2:
                    self._fail('ARM_OBSTACLE', f'arm workspace meets obstacle {box.id}', a, arm.id)
        expected = to_ticks(arm.service_duration, self.unit) + self._delay(a)
        if a['end'] - a['start'] != expected:
            self._fail('DURATION', f'service lasts {a["end"] - a["start"]}, expected {expected}', a, arm.id)
        if self.state.arms[arm.id] is not None:
            self._fail('ARM_BUSY', f'arm busy with {self.state.arms[arm.id]}', a, arm.id)
        return arm.id

    # -------------------------------------------------------------------- END
    def _finish(self, a):
        s = self.state; kind = a['type']; aid = a['id']
        if aid not in s.active:
            self._fail('COMPLETION', 'action not active', a)
        v = s.vehicles.get(a.get('vehicle_id'))
        if kind == 'EMPTY_MOVE':
            v['location'] = deepcopy(a['destination']); v['active'] = None
        else:
            jid = a['job_id']; p = s.pieces[jid]
            p['location'] = deepcopy(a['destination']); p['ready'] = s.timestamp
            for r in a['resources']:
                if r['kind'] == 'arm':
                    s.arms[r['id']] = None
            if kind in {'D', 'U'}:
                s.buffers[a['destination']['id']]['pieces'].append(jid)
            if kind in {'L', 'C'}:
                s.buffers[a['origin']['id']]['reservations'].remove(jid)
            if kind == 'D':
                p['machine'] = a['machine_id']
            if kind == 'U':
                s.machines[a['machine_id']] = None; p['index'] += 1
            if v is not None:
                v['active'] = None
                if kind in {'C_source', 'C'}:
                    v['cargo'] = jid
                if kind in {'D', 'D_sink'}:
                    v['mission'] = None
                if kind == 'MOVE':
                    v['location'] = place('dock', a['destination_dock_id'])
            if kind == 'MOVE':
                p['stage'] = 'D' if p['index'] < len(self.jobs[jid].operations) else 'D_sink'
            else:
                p['stage'] = STAGE_AFTER[kind]
        del s.active[aid]
        s.completed.append(aid)
        self.intervals.append(deepcopy(a))
        self._emit('END', a)

    # ----------------------------------------------------------- invariants
    def _conservation(self, where):
        s = self.state; ref = {'id': where, 'job_id': 'all'}
        for jid, p in s.pieces.items():
            kind, ident = p['location']['kind'], p['location']['id']
            if kind == 'buffer' and jid not in s.buffers[ident]['pieces']:
                self._fail('CONSERVATION', f'piece {jid} not listed in buffer {ident}', ref, ident)
            if kind == 'vehicle' and s.vehicles[ident]['cargo'] != jid:
                self._fail('CONSERVATION', f'piece {jid} not carried by {ident}', ref, ident)
        for bid, b in s.buffers.items():
            if len(b['reservations']) > self.buffers[bid].capacity:
                self._fail('BUFFER_CAPACITY', 'reservations exceed capacity', ref, bid)
            if len(set(b['pieces'])) != len(b['pieces']):
                self._fail('CONSERVATION', 'piece listed twice in a buffer', ref, bid)
            for jid in b['pieces']:
                if s.pieces[jid]['location'] != place('buffer', bid):
                    self._fail('CONSERVATION', f'buffer {bid} lists {jid} located elsewhere', ref, bid)
        count = {}
        for vid, v in s.vehicles.items():
            if v['cargo'] is not None and s.pieces[v['cargo']]['location'] != place('vehicle', vid):
                self._fail('CONSERVATION', f'{vid} carries {v["cargo"]} located elsewhere', ref, vid)
            key = (v['location']['kind'], v['location']['id'])
            if key[0] in {'dock', 'parking'}:
                count[key] = count.get(key, 0) + 1
        for key, n in count.items():
            if n > self.capacity.get(key, 0):
                self._fail('LOCATION_CAPACITY', f'{key[0]} {key[1]} holds {n} vehicles', ref, key[1])

    def finish(self, exempt=()):
        """Terminal obligation once every piece (but ``exempt`` ones) is done and nothing is active."""
        s = self.state
        if s.active or any(p['stage'] != 'DONE' and jid not in exempt for jid, p in s.pieces.items()):
            return
        for vid, vehicle in self.vehicles.items():
            worked = [a for a in self.intervals if a.get('vehicle_id') == vid]
            if worked and vehicle.terminal_parking_id is not None and s.vehicles[vid]['location'] != place('parking', vehicle.terminal_parking_id):
                self._fail('TERMINAL_PARKING', f'{vid} does not end at parking {vehicle.terminal_parking_id}', worked[-1], vehicle.terminal_parking_id)


def extend(replayer, trace):
    """Accept only an identical replayed prefix, then replay the new batches of ``trace``.

    Works on any replayer with ``state``, ``trace.events``, ``trace.snapshots`` and a
    transactional ``advance``; every new snapshot must equal the replayed state and the
    replayed events must equal the recorded ones."""
    n_events, n_snapshots = len(replayer.trace.events), len(replayer.trace.snapshots)
    if trace['events'][:n_events] != replayer.trace.events or trace['snapshots'][:n_snapshots] != replayer.trace.snapshots:
        raise HistoryViolation('PREFIX', 'verified event or snapshot prefix rewritten', 'trace', 'trace', replayer.state.timestamp)
    events, snapshots = trace['events'][n_events:], trace['snapshots'][n_snapshots:]
    starts = [e['action'] for e in events if e['type'] == 'START']
    if (any(type(a[k]) is not int for a in starts for k in ('start', 'end'))
            or any(type(x['timestamp']) is not int for x in snapshots + events)):
        raise HistoryViolation('TICKS', 'history requires integer ticks', 'trace', 'trace', replayer.state.timestamp)
    by_id = {a['id']: (i, a) for i, a in enumerate(starts)}
    known = set(replayer.state.completed) | set(replayer.state.active)
    if len(by_id) != len(starts) or known & set(by_id):
        raise HistoryViolation('ACTION_ID', 'duplicate physical start', 'trace', 'trace', replayer.state.timestamp)
    for snapshot in snapshots:
        present = set(snapshot['active']) | set(snapshot['completed'])
        missing = present - known - set(by_id)
        if missing:
            raise HistoryViolation('SNAPSHOT', f'snapshot holds actions never started: {sorted(missing)[:3]}', 'trace', 'trace', snapshot['timestamp'])
        replayer.advance(snapshot['timestamp'], [a for _, a in sorted(by_id[x] for x in present - known)])
        if replayer.state.export() != snapshot:
            raise HistoryViolation('SNAPSHOT', 'snapshot differs from the replayed custody, reservations or time', 'trace', 'trace', snapshot['timestamp'])
        known = present
    if replayer.trace.events[n_events:] != events:
        raise HistoryViolation('EVENTS', 'event history rewritten or omitted', 'trace', 'trace', replayer.state.timestamp)
    return replayer
