"""P1 export contract: a processing relaxation, never an executable FMS plan."""
from typing import Annotated, Literal
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Identifier, Nonnegative, Positive, TimeUnit, Seeds, SolverConfig

Tick = Annotated[int, Field(ge=0)]
Digest = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]


class ProcessAction(StrictModel):
    id: Identifier
    type: Literal['PROCESS'] = 'PROCESS'
    job_id: Identifier
    operation_id: Identifier
    origin: Identifier
    destination: Identifier
    resources: Annotated[list[Identifier], Field(min_length=1, max_length=1)]
    start: Tick
    end: Tick
    presence: Literal[True] = True

    @model_validator(mode='after')
    def positive_interval(self):
        if self.end <= self.start:
            raise ValueError('process interval must be positive')
        return self


class Assignment(StrictModel):
    job_id: Identifier
    operation_id: Identifier
    machine_id: Identifier


class Reservation(StrictModel):
    resource_id: Identifier
    action_id: Identifier
    start: Tick
    end: Tick
    kind: Literal['PROCESSING_ONLY'] = 'PROCESSING_ONLY'


class ProcessingTerminal(StrictModel):
    job_id: Identifier
    last_operation_id: Identifier
    end: Tick
    state: Literal['last_process_finished'] = 'last_process_finished'
    physical_completion: Literal[False] = False


class ConvertedAlternative(StrictModel):
    machine_id: Identifier
    original_duration_seconds: Positive
    duration_ticks: Annotated[int, Field(gt=0)]


class ConvertedOperation(StrictModel):
    job_id: Identifier
    operation_id: Identifier
    original_release_seconds: Nonnegative
    release_ticks: Tick
    alternatives: list[ConvertedAlternative]


class ValidationSummary(StrictModel):
    valid: bool | None = None
    executable: Literal[False] = False
    scope: Literal['PROCESSING_ONLY'] = 'PROCESSING_ONLY'
    violations: list[dict] = Field(default_factory=list)


class Solution(StrictModel):
    schema_version: Literal['1'] = '1'
    instance_hash: Digest
    code_snapshot: Digest
    solver_version: Identifier
    execution_profile: Literal['TEMPORAL_RELAXATION'] = 'TEMPORAL_RELAXATION'
    model_profile: Literal['PROCESSING_ONLY'] = 'PROCESSING_ONLY'
    objective_scope: Literal['final_process_completion'] = 'final_process_completion'
    omitted_constraints: list[str]
    time_unit: TimeUnit
    horizon: Annotated[int, Field(gt=0)]
    status: Literal['OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNKNOWN', 'MODEL_INVALID']
    objective: Tick | None
    best_bound: Nonnegative | None
    gap: Nonnegative | None
    runtime: Nonnegative
    build_runtime: Nonnegative
    seeds: Seeds
    workers: Annotated[int, Field(ge=1)]
    solver_config: SolverConfig
    assignments: list[Assignment]
    actions: list[ProcessAction]
    vehicle_sequences: list[dict] = Field(default_factory=list)
    trajectories: list[dict] = Field(default_factory=list)
    resource_reservations: list[Reservation]
    terminal_states: list[ProcessingTerminal]
    validation_report: ValidationSummary = Field(default_factory=ValidationSummary)
    converted_data: list[ConvertedOperation]
    model_statistics: dict[str, int]
    diagnostics: list[str] = Field(default_factory=list)
    solver_invoked: bool
    effective_solver_time_limit: Nonnegative | None = None

    @model_validator(mode='after')
    def result_semantics(self):
        if self.effective_solver_time_limit is not None:
            if self.effective_solver_time_limit > self.solver_config.max_time_seconds or (self.solver_invoked and self.effective_solver_time_limit <= 0):
                raise ValueError('inconsistent effective solver time allowance')
        incumbent = self.status in {'OPTIMAL', 'FEASIBLE'}
        if incumbent:
            if self.objective is None or self.best_bound is None or self.gap is None or not self.actions:
                raise ValueError('incumbent requires objective, bound, gap and actions')
            if self.best_bound > self.objective + 1e-8:
                raise ValueError('minimization bound exceeds objective')
            expected = max(0.0, self.objective-self.best_bound)/max(1, abs(self.objective))
            if abs(self.gap-expected) > 1e-8:
                raise ValueError('incorrect minimization gap')
            if self.status == 'OPTIMAL' and (self.gap > 1e-8 or abs(self.best_bound-self.objective) > 1e-8):
                raise ValueError('optimal result requires closed gap')
        elif self.objective is not None or self.gap is not None or any((self.actions, self.assignments, self.resource_reservations, self.terminal_states)):
            raise ValueError('no incumbent: objective/gap null and no plan actions')
        if self.vehicle_sequences or self.trajectories:
            raise ValueError('PROCESSING_ONLY cannot export invented vehicle motion')
        return self
