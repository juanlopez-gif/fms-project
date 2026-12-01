"""Typed fleet temporal export; no spatial executability claim."""
from typing import Literal
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Identifier, FleetLocation, Nonnegative
from fms.domain.solution import Tick
from fms.domain.handling_solution import HandlingSolution, HandlingAction, Location, ResourceUse, HandlingValidation

class FleetPieceLocation(Location):
    kind: Literal['source','sink','buffer','machine','vehicle']

class FleetResource(ResourceUse):
    kind: Literal['arm','dock','machine','vehicle']

class FleetAction(HandlingAction):
    origin: FleetPieceLocation
    destination: FleetPieceLocation
    resources: list[FleetResource]
    vehicle_id: Identifier | None = None

class TimelineEntry(StrictModel):
    id: Identifier
    type: Literal['WAIT','EMPTY_MOVE','MOVE','C_source','C','D','D_sink']
    vehicle_id: Identifier
    mission_id: Identifier | None = None
    action_id: Identifier | None = None
    start: Tick
    end: Tick
    origin: FleetLocation
    destination: FleetLocation
    loaded: bool
    @model_validator(mode='after')
    def order(self):
        if self.end < self.start: raise ValueError('timeline ends before start')
        return self

class VehicleSequence(StrictModel):
    vehicle_id: Identifier
    mission_ids: list[Identifier]

class VehicleTerminal(StrictModel):
    vehicle_id: Identifier
    location: FleetLocation
    start: Tick
    end: Tick
    loaded: Literal[False] = False

class FleetReservation(StrictModel):
    kind: Literal['dock','parking','vehicle']
    resource_id: Identifier
    vehicle_id: Identifier
    mission_id: Identifier | None = None
    start: Tick
    end: Tick
    demand: Literal[1] = 1

class OptimizationPass(StrictModel):
    status: Literal['OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','MODEL_INVALID']
    objective: Tick | None
    best_bound: Nonnegative | None
    gap: Nonnegative | None
    runtime: Nonnegative
    solver_invoked: bool
    effective_solver_time_limit: Nonnegative

    @model_validator(mode='after')
    def arithmetic(self):
        incumbent=self.status in {'OPTIMAL','FEASIBLE'}
        if incumbent:
            if self.objective is None or self.best_bound is None or self.gap is None or not self.solver_invoked:
                raise ValueError('incumbent pass requires objective, bound, gap and invoked solver')
            expected=max(0.,self.objective-self.best_bound)/max(1,abs(self.objective))
            if self.best_bound>self.objective+1e-8 or abs(self.gap-expected)>1e-8:
                raise ValueError('inconsistent optimization-pass minimization bound/gap')
            if self.status=='OPTIMAL' and abs(self.best_bound-self.objective)>1e-8:
                raise ValueError('optimal optimization pass requires closed bound')
        elif self.objective is not None or self.gap is not None:
            raise ValueError('no-incumbent pass requires null objective/gap')
        if self.status in {'INFEASIBLE','MODEL_INVALID'} and self.best_bound is not None:
            raise ValueError('infeasible/invalid pass has no objective bound')
        if not self.solver_invoked and (self.status!='UNKNOWN' or self.runtime!=0 or self.best_bound is not None or self.effective_solver_time_limit!=0):
            raise ValueError('uninvoked pass must be zero-runtime UNKNOWN without bound')
        if self.solver_invoked and self.effective_solver_time_limit<=0:
            raise ValueError('invoked pass requires positive allowance')
        return self

class FleetValidation(HandlingValidation):
    scope: Literal['FLEET_TEMPORAL'] = 'FLEET_TEMPORAL'

class FleetSolution(HandlingSolution):
    model_profile: Literal['FLEET_TEMPORAL'] = 'FLEET_TEMPORAL'
    approximation: Literal['circular_arm_reach_without_obstacles; vehicle_directed_temporal_minima'] = 'circular_arm_reach_without_obstacles; vehicle_directed_temporal_minima'
    actions: list[FleetAction]
    vehicle_sequences: list[VehicleSequence]
    vehicle_timeline: list[TimelineEntry]
    vehicle_terminal_states: list[VehicleTerminal]
    vehicle_reservations: list[FleetReservation]
    movement_objective: Tick | None
    optimization_passes: list[OptimizationPass]
    lexicographic_optimal: bool
    validation_report: FleetValidation = Field(default_factory=FleetValidation)
    @model_validator(mode='after')
    def fleet_semantics(self):
        if self.trajectories: raise ValueError('temporal fleet cannot certify trajectories')
        if self.status not in {'OPTIMAL','FEASIBLE'} and (self.vehicle_sequences or self.vehicle_timeline or self.vehicle_terminal_states or self.vehicle_reservations or self.movement_objective is not None): raise ValueError('no incumbent fleet data')
        incumbent=self.status in {'OPTIMAL','FEASIBLE'}
        if self.optimization_passes:
            first=self.optimization_passes[0]
            if (first.status,first.objective,first.best_bound,first.gap,first.solver_invoked,first.effective_solver_time_limit)!=(self.status,self.objective,self.best_bound,self.gap,self.solver_invoked,self.effective_solver_time_limit):
                raise ValueError('primary optimization pass inconsistent with result')
            if any(p.effective_solver_time_limit>self.solver_config.max_time_seconds for p in self.optimization_passes):raise ValueError('pass allowance exceeds requested limit')
            if abs(sum(p.runtime for p in self.optimization_passes)-self.runtime)>1e-8:raise ValueError('pass runtime sum inconsistent')
            if len(self.optimization_passes)!=(2 if incumbent else 1):raise ValueError('incorrect optimization-pass count')
            if incumbent:
                second=self.optimization_passes[1]
                if second.best_bound is not None and self.movement_objective is not None and second.best_bound>self.movement_objective+1e-8:raise ValueError('secondary bound exceeds retained movement incumbent')
                if second.status=='INFEASIBLE':raise ValueError('secondary infeasible contradicts fixed primary incumbent')
                if second.status in {'OPTIMAL','FEASIBLE'} and second.objective!=self.movement_objective:raise ValueError('secondary objective differs from exported movement')
        elif not (self.status=='MODEL_INVALID' and not self.solver_invoked):raise ValueError('optimization passes missing')
        if incumbent and self.movement_objective is None:raise ValueError('incumbent requires movement objective')
        if self.lexicographic_optimal and (len(self.optimization_passes)!=2 or any(p.status!='OPTIMAL' for p in self.optimization_passes)): raise ValueError('uncertified lexicographic optimum')
        return self
