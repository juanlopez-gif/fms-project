"""Versioned base instance contract. No physical feasibility is implied by parsing."""
from pathlib import Path
from typing import Annotated, Literal
import hashlib
import json

from fms.domain.structured_input import read_document
from pydantic import BaseModel, ConfigDict, Field, model_validator

Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Identifier = Annotated[str, Field(min_length=1)]
Position = Annotated[list[Annotated[float, Field(allow_inf_nan=False)]], Field(min_length=2, max_length=2)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_assignment=True)


class TimeUnit(StrictModel):
    seconds_per_tick: Positive
    rounding: Literal["ceil"] = "ceil"


class Body(StrictModel):
    id: Identifier
    position: Position
    radius: Positive


class Layout(StrictModel):
    width: Positive
    height: Positive
    source: Position
    sink: Position
    source_dock_id: Identifier | None = None
    sink_dock_id: Identifier | None = None


class Obstacle(StrictModel):
    id: Identifier
    minimum: Position
    maximum: Position

    @model_validator(mode="after")
    def rectangle(self):
        if any(a >= b for a, b in zip(self.minimum, self.maximum)):
            raise ValueError("obstacle minimum must precede maximum")
        return self


class Calendar(StrictModel):
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def order(self):
        if self.end <= self.start:
            raise ValueError("calendar end must exceed start")
        return self


class Machine(Body):
    capacity: int = 1
    in_buffer: Identifier
    out_buffer: Identifier
    dock: Identifier
    calendar: list[Calendar] = Field(default_factory=list)

    @model_validator(mode="after")
    def unit(self):
        if self.capacity != 1:
            raise ValueError("UNSUPPORTED_FEATURE: machine capacity other than one")
        return self


class Arm(Body):
    capacity: int = 1
    reach: Positive
    initial_pose: Literal["home"]
    profile: Literal["home"]
    service_duration: Positive
    compatible_machines: list[Identifier]
    serves_source: bool = False
    serves_sink: bool = False

    @model_validator(mode="after")
    def unit(self):
        if self.capacity != 1:
            raise ValueError("UNSUPPORTED_FEATURE: arm multicarga")
        if len(set(self.compatible_machines)) != len(self.compatible_machines):
            raise ValueError("duplicate arm machine compatibility")
        return self


class MobileProfile(StrictModel):
    radius: Positive
    speed: Positive
    turn_seconds: Nonnegative
    motion: Literal["holonomic", "differential"]
    margin: Nonnegative = 0.0


class FleetLocation(StrictModel):
    kind: Literal["dock", "parking", "initial"]
    id: Identifier


class Vehicle(StrictModel):
    id: Identifier
    initial_position: Position
    initial_yaw: Annotated[float, Field(allow_inf_nan=False)] = 0.0
    capacity: int = 1
    profile: MobileProfile
    availability: Nonnegative = 0.0
    initial_load: str | None = None
    compatible_load_classes: list[Identifier] = Field(default_factory=lambda: ["general"])
    initial_location_ref: FleetLocation | None = None
    terminal_parking_id: Identifier | None = None

    @model_validator(mode="after")
    def unit(self):
        if self.capacity != 1:
            raise ValueError("UNSUPPORTED_FEATURE: vehicle multicarga")
        if self.initial_load is not None:
            raise ValueError("UNSUPPORTED_FEATURE: arbitrary initial vehicle load")
        return self


class Buffer(Body):
    capacity: int
    machine_id: Identifier
    kind: Literal["IN", "OUT"]
    initial_jobs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def base(self):
        if self.capacity < 1:
            raise ValueError("UNSUPPORTED_FEATURE: zero/negative buffer capacity; direct transfer not implemented")
        if self.initial_jobs:
            raise ValueError("UNSUPPORTED_FEATURE: arbitrary initial buffer state")
        return self


class Dock(Body):
    yaw: Annotated[float, Field(allow_inf_nan=False)] | None = None
    yaw_tolerance: Nonnegative = 1e-8
    capacity: Annotated[int, Field(ge=1, le=1)] = 1


class Parking(Body):
    yaw: Annotated[float, Field(allow_inf_nan=False)] | None = None
    yaw_tolerance: Nonnegative = 1e-8
    capacity: Annotated[int, Field(ge=1, le=1)] = 1


def canonicalize_free_headings(locations, *, rule='effective'):
    """Match the recorded physical-identity rule when reading archived campaigns."""
    from fms.validation.yaw import covers_all_headings
    if rule == 'declared':
        return
    if rule not in ('free-heading','effective'):
        raise ValueError('unknown heading identity rule')
    for location in locations:
        if location['yaw'] is None or (rule == 'effective' and covers_all_headings(location['yaw_tolerance'])):
            location['yaw'] = None
            location['yaw_tolerance'] = Dock.model_fields['yaw_tolerance'].default


class Alternative(StrictModel):
    machine_id: Identifier
    duration: Positive


class Operation(StrictModel):
    id: Identifier
    alternatives: Annotated[list[Alternative], Field(min_length=1)]

    @model_validator(mode="after")
    def unique(self):
        ids = [a.machine_id for a in self.alternatives]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate machine alternative")
        return self


class Job(StrictModel):
    load_class: Identifier = "general"
    id: Identifier
    release: Nonnegative
    operations: Annotated[list[Operation], Field(min_length=1)]


class Policies(StrictModel):
    buffer_reservation: Literal["deposit_start_to_withdrawal_end"]
    delivery: Literal["final_sink_unload"]
    arm_pose: Literal["home_return_included"]
    initial_state: Literal["all_jobs_at_source"]
    buffer_layout: Literal["attached_to_machine"]


class SolverConfig(StrictModel):
    max_time_seconds: Positive
    workers: Annotated[int, Field(ge=1)]
    random_seed: Annotated[int, Field(ge=0, le=2147483647)]


class Seeds(StrictModel):
    scenario: Annotated[int, Field(ge=0)]
    solver: Annotated[int, Field(ge=0, le=2147483647)]


class DockTravel(StrictModel):
    origin_dock_id: Identifier
    destination_dock_id: Identifier
    duration: Nonnegative


class HandlingTransport(StrictModel):
    profile: Literal["directed_abstract_carriers"] = "directed_abstract_carriers"
    travel_times: list[DockTravel]


class FleetTravel(StrictModel):
    vehicle_id: Identifier
    mode: Literal["loaded", "empty"]
    origin: FleetLocation
    destination: FleetLocation
    duration: Nonnegative


class FleetTransport(StrictModel):
    profile: Literal["directed_temporal_minima"] = "directed_temporal_minima"
    travel_times: list[FleetTravel]


class SpatialConfig(StrictModel):
    schema_version: Literal["1"] = "1"
    resolution: Positive = 0.5
    connectivity: Literal[4, 8] = 8
    tolerance: Annotated[float, Field(gt=0, le=1e-3, allow_inf_nan=False)] = 1e-8
    max_nodes: Annotated[int, Field(gt=0)] = 100000
    max_search_seconds: Nonnegative = 5.0
    allow_wait: bool = True


class Instance(StrictModel):
    default_solver_profile: Literal["processing", "handling", "fleet", "spatial-reference", "spatial-decomposed", "spatial-parallel", "spatial-missions", "spatial-portfolio"] = "processing"
    schema_version: Literal["1"]
    instance_id: Identifier
    time_unit: TimeUnit
    horizon: Annotated[int, Field(gt=0)]
    layout: Layout
    obstacles: list[Obstacle]
    machines: Annotated[list[Machine], Field(min_length=1)]
    arms: list[Arm]
    vehicles: list[Vehicle]
    buffers: list[Buffer]
    docks: list[Dock]
    parking_slots: list[Parking]
    jobs: Annotated[list[Job], Field(min_length=1)]
    policies: Policies
    solver_config: SolverConfig
    seeds: Seeds
    handling_transport: HandlingTransport | None = None
    fleet_transport: FleetTransport | None = None
    spatial_config: SpatialConfig = Field(default_factory=SpatialConfig)

    @model_validator(mode="after")
    def references(self):
        groups = [self.obstacles, self.machines, self.arms, self.vehicles,
                  self.buffers, self.docks, self.parking_slots, self.jobs,
                  [o for j in self.jobs for o in j.operations]]
        ids = [obj.id for group in groups for obj in group]
        if len(ids) != len(set(ids)):
            raise ValueError("IDs must be globally unique")
        machines = {m.id: m for m in self.machines}
        buffers = {b.id: b for b in self.buffers}
        docks = {d.id for d in self.docks}
        for ref in (self.layout.source_dock_id, self.layout.sink_dock_id):
            if ref is not None and ref not in docks:
                raise ValueError("unknown source/sink dock reference")
        if self.handling_transport is not None:
            pairs = [(t.origin_dock_id, t.destination_dock_id) for t in self.handling_transport.travel_times]
            if len(set(pairs)) != len(pairs):
                raise ValueError("duplicate directed travel entry")
            if any(a not in docks or b not in docks for a, b in pairs):
                raise ValueError("unknown directed travel dock")
        resources = {('dock', item.id): item.position for item in self.docks}
        resources.update({('parking', item.id): item.position for item in self.parking_slots})
        for vehicle in self.vehicles:
            ref = vehicle.initial_location_ref
            if ref is not None:
                if (ref.kind, ref.id) not in resources:
                    raise ValueError(f"{vehicle.id}: unknown initial_location_ref {ref.kind}:{ref.id}")
                if resources[ref.kind, ref.id] != vehicle.initial_position:
                    raise ValueError(f"{vehicle.id}: initial location reference position mismatch at {ref.kind}:{ref.id}")
            parking = vehicle.terminal_parking_id
            if parking is not None and ('parking', parking) not in resources:
                raise ValueError(f"{vehicle.id}: unknown terminal parking {parking}")
        if self.fleet_transport is not None:
            vehicles={v.id:v for v in self.vehicles}
            locations=dict(resources)
            locations.update({('initial',v.id):v.initial_position for v in self.vehicles})
            seen=set()
            for t in self.fleet_transport.travel_times:
                key=(t.vehicle_id,t.mode,t.origin.kind,t.origin.id,t.destination.kind,t.destination.id)
                if key in seen: raise ValueError('duplicate fleet directed travel entry')
                seen.add(key)
                if t.vehicle_id not in vehicles: raise ValueError('unknown travel vehicle')
                for loc in (t.origin,t.destination):
                    if (loc.kind,loc.id) not in locations: raise ValueError('unknown fleet travel endpoint')
                    if loc.kind=='initial' and loc.id!=t.vehicle_id: raise ValueError('foreign initial endpoint')
                if t.mode=='loaded' and (t.origin.kind!='dock' or t.destination.kind!='dock'): raise ValueError('loaded travel requires docks')
                if locations[t.origin.kind,t.origin.id]==locations[t.destination.kind,t.destination.id] and t.duration!=0: raise ValueError('coincident fleet endpoints require zero travel')
                if locations[t.origin.kind,t.origin.id]!=locations[t.destination.kind,t.destination.id] and t.duration==0: raise ValueError('distinct fleet positions require positive travel')
            for v in self.vehicles:
                if len(set(v.compatible_load_classes))!=len(v.compatible_load_classes): raise ValueError('duplicate load class')
                matches=[key for key,pos in locations.items() if key[0]!='initial' and pos==v.initial_position]
                if matches and v.initial_location_ref is None: raise ValueError('initial_location_ref required at dock/parking')
                if v.initial_location_ref is not None and len(matches)>1:
                    raise ValueError('ambiguous coincident initial resources')
            # The physical initial instant precedes any t=0 departures. Empty
            # half-open dwell must not erase an already over-capacity state.
            capacities={('dock',d.id):d.capacity for d in self.docks}
            capacities.update({('parking',p.id):p.capacity for p in self.parking_slots})
            initial_occupants={}
            for v in self.vehicles:
                if v.initial_location_ref is not None:
                    ref=v.initial_location_ref
                    initial_occupants.setdefault((ref.kind,ref.id),[]).append(v.id)
            for key,occupants in initial_occupants.items():
                if len(occupants)>capacities[key]:
                    raise ValueError(f'INITIAL_CAPACITY: {key[0]} {key[1]} at timestamp 0 has vehicles {occupants}, capacity {capacities[key]}')
        for m in self.machines:
            for ref, kind in [(m.in_buffer, "IN"), (m.out_buffer, "OUT")]:
                if ref not in buffers or buffers[ref].machine_id != m.id or buffers[ref].kind != kind:
                    raise ValueError(f"invalid {kind} buffer reference for {m.id}")
            if m.dock not in docks:
                raise ValueError(f"unknown dock for {m.id}")
            if any(c.end > self.horizon for c in m.calendar):
                raise ValueError(f"calendar beyond horizon for {m.id}")
        for b in self.buffers:
            if b.machine_id not in machines:
                raise ValueError(f"unknown machine for buffer {b.id}")
            machine = machines[b.machine_id]
            if b.id != (machine.in_buffer if b.kind == "IN" else machine.out_buffer):
                raise ValueError(f"orphan buffer {b.id}")
        for arm in self.arms:
            if not set(arm.compatible_machines) <= machines.keys():
                raise ValueError(f"unknown compatible machine for {arm.id}")
        for job in self.jobs:
            for op in job.operations:
                if any(a.machine_id not in machines for a in op.alternatives):
                    raise ValueError(f"unknown machine alternative for {op.id}")
        if self.seeds.solver != self.solver_config.random_seed:
            raise ValueError("contradictory solver seeds")
        positions = [self.layout.source, self.layout.sink]
        positions += [o.position for group in [self.machines, self.arms, self.buffers, self.docks, self.parking_slots] for o in group]
        positions += [v.initial_position for v in self.vehicles]
        positions += [p for o in self.obstacles for p in [o.minimum, o.maximum]]
        if any(not (0 <= p[0] <= self.layout.width and 0 <= p[1] <= self.layout.height) for p in positions):
            raise ValueError("position outside layout")
        return self

    def content_hash(self) -> str:
        # New optional P5 defaults preserve the canonical P0-P4 identity.
        data = self.model_dump()
        if data['default_solver_profile'] == 'processing': data.pop('default_solver_profile')
        if data['spatial_config'] == SpatialConfig().model_dump():
            data.pop('spatial_config')
        for vehicle in data['vehicles']:
            if vehicle['initial_yaw'] == 0.0: vehicle.pop('initial_yaw')
        for location in data['docks'] + data['parking_slots']:
            if location['yaw'] is None: location.pop('yaw')
            if location['yaw_tolerance'] == 1e-8: location.pop('yaw_tolerance')
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_instance(path: str | Path) -> Instance:
    """Parse the declared file format before applying the strict instance schema.

    JSON is not routed through YAML's different implicit-number resolver. A
    malformed .json document is never retried as YAML, which could silently
    accept non-JSON syntax or change a numeric token into a string.
    """
    return Instance.model_validate(read_document(path, label="instance"))
