"""Explicit, validated and serializable dynamic FMS state (P13-T01).

``FMSState`` is a typed view of one engine snapshot (``Engine.state.export()``
or an element of ``SimulationTrace.snapshots``). It does not drive the engine:
it is the representation that freezing, preserving and replanning will use.
Validation is part of the model, so it also applies to ``from_json``.
"""
import json
from copy import deepcopy
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fms.domain.schemas import StrictModel

NonNegInt = Annotated[int, Field(ge=0)]
SNAPSHOT_KEYS = {'timestamp', 'pieces', 'vehicles', 'machines', 'arms', 'buffers', 'active', 'completed'}
MACHINE_ACTIONS = {'L', 'PROCESS', 'U'}


class Loc(StrictModel):
    kind: str
    id: str


class JobState(StrictModel):
    status: Literal['PENDING', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED']
    next_operation_index: NonNegInt
    location: Loc
    ready: int


class OperationState(StrictModel):
    job_id: str
    operation_id: str
    status: Literal['PENDING', 'RUNNING', 'COMPLETED']
    machine_id: str | None = None


class RunningAction(StrictModel):
    action_id: str
    type: str
    job_id: str | None = None
    vehicle_id: str | None = None
    machine_id: str | None = None
    operation_id: str | None = None
    mission_id: str | None = None
    start: int
    planned_end: int
    resources: list[Loc]


class MachineState(StrictModel):
    status: Literal['IDLE', 'BUSY', 'UNAVAILABLE']
    job_id: str | None = None


class ArmState(StrictModel):
    status: Literal['IDLE', 'BUSY']
    action_id: str | None = None


class AmrState(StrictModel):
    location: Loc
    cargo: str | None = None
    mission_id: str | None = None
    active_action: str | None = None
    available_from: int


class BufferState(StrictModel):
    capacity: Annotated[int, Field(ge=1)]
    pieces: list[str]
    reservations: list[str]


class DockState(StrictModel):
    capacity: int
    vehicles: list[str]


class TransportState(StrictModel):
    mission_id: str
    job_id: str
    vehicle_id: str


def _require(cond, msg):
    if not cond:
        raise ValueError(msg)


class FMSState(StrictModel):
    schema_version: Literal['1'] = '1'
    instance_hash: str
    time: NonNegInt
    jobs: dict[str, JobState]
    operations: dict[str, OperationState]
    running: dict[str, RunningAction]
    machines: dict[str, MachineState]
    arms: dict[str, ArmState]
    amrs: dict[str, AmrState]
    buffers: dict[str, BufferState]
    docks: dict[str, DockState]
    transports: dict[str, TransportState]
    completed_actions: list[str]

    # ------------------------------------------------------------ validation
    @model_validator(mode='after')
    def _coherent(self):
        self._check_operations()
        self._check_resources()
        self._check_locations()
        self._check_running()
        self._check_transports()
        return self

    def _check_operations(self):
        for key, op in self.operations.items():
            _require(op.job_id in self.jobs, f'operation {key}: unknown job {op.job_id}')
            _require(key == f'{op.job_id}/{op.operation_id}', f'operation key {key} does not match its job/operation')
            job = self.jobs[op.job_id]
            if op.status == 'RUNNING':
                _require(job.status == 'IN_PROGRESS', f'operation {key} RUNNING but job {op.job_id} is {job.status}')
                _require(op.machine_id in self.machines, f'operation {key} RUNNING on unknown machine {op.machine_id}')
            elif op.machine_id is not None:
                _require(op.machine_id in self.machines, f'operation {key}: unknown machine {op.machine_id}')
            if job.status == 'COMPLETED':
                _require(op.status == 'COMPLETED', f'job {op.job_id} COMPLETED with operation {key} {op.status}')
            if job.status == 'PENDING':
                _require(op.status == 'PENDING', f'job {op.job_id} PENDING with operation {key} {op.status}')

    def _check_resources(self):
        for mid, m in self.machines.items():
            if m.status == 'BUSY':
                _require(m.job_id in self.jobs, f'machine {mid} BUSY without a known job')
            else:
                _require(m.job_id is None, f'machine {mid} {m.status} with job {m.job_id}')
        for rid, r in self.arms.items():
            _require((r.status == 'BUSY') == (r.action_id is not None), f'arm {rid} status/action mismatch')
            _require(r.action_id is None or r.action_id in self.running, f'arm {rid} action {r.action_id} not running')

    def _check_locations(self):
        seen = {}
        for bid, b in self.buffers.items():
            _require(len(b.pieces) <= b.capacity, f'buffer {bid} pieces exceed capacity')
            _require(len(b.reservations) <= b.capacity, f'buffer {bid} reservations exceed capacity')
            for jid in b.reservations:
                _require(jid in self.jobs, f'buffer {bid}: unknown reserved job {jid}')
            for jid in b.pieces:
                _require(jid not in seen, f'piece {jid} listed twice in buffers')
                seen[jid] = bid
                _require(jid in self.jobs and self.jobs[jid].location == Loc(kind='buffer', id=bid),
                         f'buffer {bid} lists piece {jid} located elsewhere')
        for jid, job in self.jobs.items():
            at = job.location
            if at.kind == 'vehicle':
                _require(at.id in self.amrs and self.amrs[at.id].cargo == jid, f'piece {jid} on vehicle {at.id} which does not carry it')
            elif at.kind == 'buffer':
                _require(seen.get(jid) == at.id, f'piece {jid} located in buffer {at.id} but not listed there')
            elif at.kind == 'machine':
                _require(at.id in self.machines, f'piece {jid} on unknown machine {at.id}')
            elif at.kind == 'dock':
                _require(at.id in self.docks, f'piece {jid} at unknown dock {at.id}')
            elif at.kind == 'transfer':
                _require(at.id in self.running, f'piece {jid} in transfer by non-running action {at.id}')
        occupants = {d: [] for d in self.docks}
        for vid, v in self.amrs.items():
            if v.cargo is not None:
                _require(v.cargo in self.jobs and self.jobs[v.cargo].location == Loc(kind='vehicle', id=vid),
                         f'vehicle {vid} carries {v.cargo} located elsewhere')
            if v.location.kind == 'dock':
                _require(v.location.id in self.docks, f'vehicle {vid} at unknown dock {v.location.id}')
                occupants[v.location.id].append(vid)
            if v.location.kind == 'in_transit':
                _require(v.location.id in self.running, f'vehicle {vid} in transit by non-running action')
            _require(v.active_action is None or v.active_action in self.running, f'vehicle {vid} active action {v.active_action} not running')
        for did, d in self.docks.items():
            _require(len(d.vehicles) == len(set(d.vehicles)), f'dock {did} lists a vehicle twice')
            _require(len(d.vehicles) <= d.capacity, f'dock {did} exceeds capacity')
            _require(set(d.vehicles) == set(occupants[did]), f'dock {did} vehicles differ from AMR locations')

    def _check_running(self):
        _require(len(self.completed_actions) == len(set(self.completed_actions)), 'duplicated completed action')
        done = set(self.completed_actions)
        known = {'vehicle': self.amrs, 'machine': self.machines, 'arm': self.arms, 'dock': self.docks, 'buffer': self.buffers}
        for aid, a in self.running.items():
            _require(aid == a.action_id, f'running key {aid} differs from action_id')
            _require(aid not in done, f'action {aid} both running and completed')
            _require(a.start <= self.time <= a.planned_end, f'action {aid}: time {self.time} outside [{a.start}, {a.planned_end}]')
            _require(a.job_id is None or a.job_id in self.jobs, f'action {aid}: unknown job {a.job_id}')
            _require(a.vehicle_id is None or a.vehicle_id in self.amrs, f'action {aid}: unknown vehicle {a.vehicle_id}')
            _require(a.machine_id is None or a.machine_id in self.machines, f'action {aid}: unknown machine {a.machine_id}')
            if a.operation_id is not None:
                _require(f'{a.job_id}/{a.operation_id}' in self.operations, f'action {aid}: unknown operation {a.operation_id}')
            for r in a.resources:
                _require(r.kind in known and r.id in known[r.kind], f'action {aid}: unknown resource {r.kind}/{r.id}')
            if a.type in MACHINE_ACTIONS:
                m = self.machines.get(a.machine_id)
                _require(m is not None and m.status == 'BUSY' and m.job_id == a.job_id, f'action {aid}: machine {a.machine_id} not BUSY with {a.job_id}')
                op = self.operations.get(f'{a.job_id}/{a.operation_id}')
                _require(op is not None and op.status == 'RUNNING', f'action {aid}: operation {a.operation_id} not RUNNING')

    def _check_transports(self):
        for mid, t in self.transports.items():
            _require(mid == t.mission_id, f'transport key {mid} differs from mission_id')
            _require(t.job_id in self.jobs, f'transport {mid}: unknown job {t.job_id}')
            _require(t.vehicle_id in self.amrs and self.amrs[t.vehicle_id].mission_id == mid, f'transport {mid}: vehicle {t.vehicle_id} not on it')
        for vid, v in self.amrs.items():
            if v.mission_id is not None:
                _require(v.mission_id in self.transports, f'vehicle {vid}: mission {v.mission_id} without transport')

    # --------------------------------------------------------- construction
    @classmethod
    def from_engine_snapshot(cls, instance, snapshot: dict) -> 'FMSState':
        """Build the state of one engine snapshot; never mutates ``snapshot``.

        Raises ``ValueError`` (including ``pydantic.ValidationError``) when the
        snapshot is malformed or incoherent with the instance or itself."""
        try:
            return cls._build(instance, deepcopy(snapshot))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f'malformed engine snapshot: {exc!r}') from exc

    @classmethod
    def _build(cls, instance, s):
        _require(isinstance(s, dict) and set(s) == SNAPSHOT_KEYS, 'snapshot keys differ from the engine state')
        expected = {
            'pieces': {j.id for j in instance.jobs}, 'vehicles': {v.id for v in instance.vehicles},
            'machines': {m.id for m in instance.machines}, 'arms': {r.id for r in instance.arms},
            'buffers': {b.id for b in instance.buffers},
        }
        for key, ids in expected.items():
            _require(set(s[key]) == ids, f'snapshot {key} {sorted(s[key])} differ from instance {sorted(ids)}')
        t = s['timestamp']
        jobs, operations = {}, {}
        for j in instance.jobs:
            p = s['pieces'][j.id]
            if p['stage'] == 'DONE':
                status = 'COMPLETED'
            elif p['stage'] == 'C_source' and p['location']['kind'] == 'source':
                status = 'PENDING'
            else:
                status = 'IN_PROGRESS'
            jobs[j.id] = JobState(status=status, next_operation_index=p['index'], location=Loc(**p['location']), ready=p['ready'])
            for k, o in enumerate(j.operations):
                if status == 'COMPLETED' or k < p['index']:
                    op = OperationState(job_id=j.id, operation_id=o.id, status='COMPLETED')
                elif k == p['index'] and p['stage'] in MACHINE_ACTIONS:
                    op = OperationState(job_id=j.id, operation_id=o.id, status='RUNNING', machine_id=p['machine'])
                else:
                    op = OperationState(job_id=j.id, operation_id=o.id, status='PENDING')
                operations[f'{j.id}/{o.id}'] = op
        running = {aid: RunningAction(
            action_id=a['id'], type=a['type'], job_id=a.get('job_id'), vehicle_id=a.get('vehicle_id'),
            machine_id=a.get('machine_id'), operation_id=a.get('operation_id'), mission_id=a.get('mission_id'),
            start=a['start'], planned_end=a['end'], resources=[Loc(**r) for r in a['resources']],
        ) for aid, a in s['active'].items()}
        machines = {}
        for m in instance.machines:
            owner = s['machines'][m.id]
            if owner is not None:
                machines[m.id] = MachineState(status='BUSY', job_id=owner)
            elif isinstance(t, int) and any(w.start <= t < w.end for w in m.calendar):
                machines[m.id] = MachineState(status='UNAVAILABLE')
            else:
                machines[m.id] = MachineState(status='IDLE')
        arms = {r.id: ArmState(status='IDLE' if s['arms'][r.id] is None else 'BUSY', action_id=s['arms'][r.id]) for r in instance.arms}
        amrs, transports = {}, {}
        for v in instance.vehicles:
            w = s['vehicles'][v.id]
            amrs[v.id] = AmrState(location=Loc(**w['location']), cargo=w['cargo'], mission_id=w['mission'],
                                  active_action=w['active'], available_from=w['ready'])
            if w['mission'] is not None:
                job = w['cargo']
                if job is None and w['active'] in s['active']:
                    job = s['active'][w['active']].get('job_id')
                _require(job is not None, f'vehicle {v.id}: mission {w["mission"]} without job')
                transports[w['mission']] = TransportState(mission_id=w['mission'], job_id=job, vehicle_id=v.id)
        docks = {d.id: DockState(capacity=d.capacity, vehicles=[
            vid for vid, w in s['vehicles'].items() if w['location'] == {'kind': 'dock', 'id': d.id}]) for d in instance.docks}
        buffers = {b.id: BufferState(capacity=b.capacity, pieces=s['buffers'][b.id]['pieces'],
                                     reservations=s['buffers'][b.id]['reservations']) for b in instance.buffers}
        return cls(instance_hash=instance.content_hash(), time=t, jobs=jobs, operations=operations, running=running,
                   machines=machines, arms=arms, amrs=amrs, buffers=buffers, docks=docks, transports=transports,
                   completed_actions=list(s['completed']))

    # -------------------------------------------------------- serialization
    def to_json(self) -> str:
        return json.dumps(self.model_dump(mode='json'), sort_keys=True, separators=(',', ':'))

    @classmethod
    def from_json(cls, s: str) -> 'FMSState':
        return cls.model_validate_json(s)
