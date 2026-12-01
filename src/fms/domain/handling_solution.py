"""Handling export is a temporal relaxation with explicit abstract carriers."""
from typing import Annotated, Literal
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Identifier, TimeUnit, Seeds, SolverConfig, Nonnegative
from fms.domain.solution import Digest, Tick, Assignment


class Location(StrictModel):
    kind: Literal['source', 'sink', 'buffer', 'machine', 'abstract_carrier']
    id: Identifier


class ResourceUse(StrictModel):
    kind: Literal['arm', 'dock', 'machine', 'abstract_carrier']
    id: Identifier


class HandlingAction(StrictModel):
    id: Identifier
    type: Literal['C_source', 'D', 'L', 'PROCESS', 'U', 'C', 'MOVE', 'D_sink']
    job_id: Identifier
    operation_id: str | None = None
    machine_id: str | None = None
    mission_id: str | None = None
    origin_dock_id: str | None = None
    destination_dock_id: str | None = None
    origin: Location
    destination: Location
    resources: list[ResourceUse]
    start: Tick
    end: Tick
    presence: bool = True

    @model_validator(mode='after')
    def times(self):
        if not self.presence or self.end < self.start or (self.type != 'MOVE' and self.end == self.start):
            raise ValueError('selected action requires valid nonempty service; only zero-distance MOVE may be empty')
        if len({(r.kind, r.id) for r in self.resources}) != len(self.resources):
            raise ValueError('duplicate simultaneous resource')
        return self


class HandlingReservation(StrictModel):
    kind: Literal['machine', 'buffer', 'dock', 'abstract_carrier']
    resource_id: Identifier
    job_id: Identifier
    operation_id: str | None = None
    mission_id: str | None = None
    start: Tick
    end: Tick
    demand: Annotated[int, Field(ge=1, le=1)] = 1


class HandlingTerminal(StrictModel):
    job_id: Identifier
    end: Tick
    location: Location
    state: Literal['sink_unloaded'] = 'sink_unloaded'


class HandlingValidation(StrictModel):
    valid: bool | None = None
    executable: Literal[False] = False
    scope: Literal['HANDLING_ABSTRACT_TRANSPORT'] = 'HANDLING_ABSTRACT_TRANSPORT'
    violations: list[dict] = Field(default_factory=list)
    piece_states: list[dict] = Field(default_factory=list)


class HandlingSolution(StrictModel):
    schema_version: Literal['1'] = '1'
    instance_hash: Digest
    code_snapshot: Digest
    solver_version: Identifier
    execution_profile: Literal['TEMPORAL_RELAXATION'] = 'TEMPORAL_RELAXATION'
    model_profile: Literal['HANDLING_ABSTRACT_TRANSPORT'] = 'HANDLING_ABSTRACT_TRANSPORT'
    objective_scope: Literal['final_sink_unload'] = 'final_sink_unload'
    omitted_constraints: list[str]
    approximation: Literal['circular_arm_reach_without_obstacles; abstract_directed_travel'] = 'circular_arm_reach_without_obstacles; abstract_directed_travel'
    time_unit: TimeUnit
    horizon: Annotated[int, Field(gt=0)]
    status: Literal['OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','MODEL_INVALID']
    objective: Tick | None
    best_bound: Nonnegative | None
    gap: Nonnegative | None
    runtime: Nonnegative
    build_runtime: Nonnegative
    seeds: Seeds
    workers: Annotated[int, Field(ge=1)]
    solver_config: SolverConfig
    assignments: list[Assignment]
    actions: list[HandlingAction]
    vehicle_sequences: list[dict] = Field(default_factory=list)
    trajectories: list[dict] = Field(default_factory=list)
    resource_reservations: list[HandlingReservation]
    terminal_states: list[HandlingTerminal]
    validation_report: HandlingValidation = Field(default_factory=HandlingValidation)
    converted_data: list[dict]
    model_statistics: dict[str,int]
    diagnostics: list[str]
    solver_invoked: bool
    effective_solver_time_limit: Nonnegative | None = None

    @model_validator(mode='after')
    def status_semantics(self):
        if self.effective_solver_time_limit is not None:
            if self.effective_solver_time_limit > self.solver_config.max_time_seconds or (self.solver_invoked and self.effective_solver_time_limit <= 0):
                raise ValueError('inconsistent effective solver time allowance')
        if self.status in {'OPTIMAL','FEASIBLE'}:
            if self.objective is None or self.best_bound is None or self.gap is None or not self.actions:
                raise ValueError('incumbent requires plan and objective/bound/gap')
            expected = max(0.0,self.objective-self.best_bound)/max(1,abs(self.objective))
            if self.best_bound > self.objective+1e-8 or abs(self.gap-expected)>1e-8:
                raise ValueError('inconsistent bound/gap')
            if self.status=='OPTIMAL' and (self.gap>1e-8 or abs(self.best_bound-self.objective)>1e-8):
                raise ValueError('optimal requires closed gap')
        elif self.objective is not None or self.gap is not None or self.actions or self.assignments or self.resource_reservations or self.terminal_states:
            raise ValueError('no incumbent cannot contain a schedule')
        if self.model_profile == "HANDLING_ABSTRACT_TRANSPORT" and (self.vehicle_sequences or self.trajectories):
            raise ValueError('abstract carriers cannot fabricate fleet assignments or trajectories')
        return self
