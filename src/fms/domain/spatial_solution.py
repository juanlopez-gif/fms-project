"""P6 route-linked fleet plans; executability requires independent replay."""
from typing import Literal
from pydantic import Field, model_validator
from fms.domain.handling_solution import HandlingSolution, HandlingValidation
from fms.domain.fleet_solution import (FleetAction, VehicleSequence, TimelineEntry,
    VehicleTerminal, FleetReservation, OptimizationPass)
from fms.domain.spatial import SpatialSegment
from fms.domain.solution import Tick

MISSION_SEARCH_METHOD = 'mission_reservation_search'
PORTFOLIO_SEARCH_METHOD = 'operational_portfolio_search'

class SpatialValidation(HandlingValidation):
    # Attestation copied from the independent validator (verify_bundle); never trusted by validators.
    executable: bool = False
    scope: Literal['FLEET_SPATIAL'] = 'FLEET_SPATIAL'

class SpatialSolution(HandlingSolution):
    execution_profile: Literal['TEMPORAL_RELAXATION', 'SPATIOTEMPORAL_VALIDATED'] = 'TEMPORAL_RELAXATION'
    model_profile: Literal['FLEET_SPATIAL'] = 'FLEET_SPATIAL'
    approximation: Literal['circular_arm_reach; mobile_disk; finite_graph_time_orientation'] = 'circular_arm_reach; mobile_disk; finite_graph_time_orientation'
    method: Literal['joint_cp_sat','reservation_decomposition','local_dispatch','parallel_reservation_search',
                    'mission_reservation_search', 'operational_portfolio_search']
    metadata: dict = Field(default_factory=dict)
    actions: list[FleetAction]
    vehicle_sequences: list[VehicleSequence] = Field(default_factory=list)
    vehicle_timeline: list[TimelineEntry] = Field(default_factory=list)
    vehicle_terminal_states: list[VehicleTerminal] = Field(default_factory=list)
    vehicle_reservations: list[FleetReservation] = Field(default_factory=list)
    trajectories: list[SpatialSegment] = Field(default_factory=list)
    movement_objective: Tick | None = None
    optimization_passes: list[OptimizationPass] = Field(default_factory=list)
    lexicographic_optimal: bool = False
    validation_report: SpatialValidation = Field(default_factory=SpatialValidation)

    @model_validator(mode='after')
    def spatial_semantics(self):
        incumbent=self.status in {'OPTIMAL','FEASIBLE'}
        if not incumbent and any((self.vehicle_sequences,self.vehicle_timeline,self.vehicle_terminal_states,self.vehicle_reservations,self.trajectories,self.movement_objective is not None)):
            raise ValueError('no incumbent cannot contain spatial fleet data')
        if incumbent and (not self.trajectories or self.movement_objective is None):
            raise ValueError('spatial incumbent requires trajectories and movement objective')
        if set(self.omitted_constraints)!={'full_arm_kinematics'}:
            raise ValueError('spatial scope must declare full arm kinematics omitted')
        attested=self.validation_report.executable
        if attested!=(self.execution_profile=='SPATIOTEMPORAL_VALIDATED'):
            raise ValueError('executable attestation requires SPATIOTEMPORAL_VALIDATED profile and vice versa')
        if attested and (self.validation_report.valid is not True or self.validation_report.violations or not incumbent):
            raise ValueError('executable attestation requires a valid incumbent without violations')
        if self.method in {'reservation_decomposition','local_dispatch','parallel_reservation_search',
                           MISSION_SEARCH_METHOD, PORTFOLIO_SEARCH_METHOD}:
            if self.status=='OPTIMAL' or self.lexicographic_optimal or self.optimization_passes or self.solver_invoked:
                raise ValueError('heuristic cannot inherit optimization certificates')
            if incumbent and (self.best_bound!=0 or self.metadata.get('bound_kind')!='trivial_nonnegative'):
                raise ValueError('heuristic bound must be explicitly trivial')
        elif self.optimization_passes:
            first=self.optimization_passes[0]
            if (first.status,first.objective,first.best_bound,first.gap,first.solver_invoked,first.effective_solver_time_limit)!=(self.status,self.objective,self.best_bound,self.gap,self.solver_invoked,self.effective_solver_time_limit):
                raise ValueError('joint primary pass differs')
            if abs(sum(p.runtime for p in self.optimization_passes)-self.runtime)>1e-8:
                raise ValueError('joint runtime differs from passes')
            if len(self.optimization_passes)!=(2 if incumbent else 1):raise ValueError('joint pass count differs')
            if any(p.effective_solver_time_limit>self.solver_config.max_time_seconds for p in self.optimization_passes):raise ValueError('joint pass allowance exceeds request')
            if incumbent:
                second=self.optimization_passes[1]
                if second.best_bound is not None and second.best_bound>self.movement_objective+1e-8:raise ValueError('secondary bound exceeds retained movement')
                if second.status=='INFEASIBLE':raise ValueError('secondary infeasible contradicts incumbent')
                if second.status in {'OPTIMAL','FEASIBLE'} and second.objective!=self.movement_objective:raise ValueError('secondary objective differs')
        elif self.method=='joint_cp_sat' and not (self.status in {'MODEL_INVALID','UNKNOWN'} and not self.solver_invoked):
            raise ValueError('joint passes missing')
        if self.lexicographic_optimal and (self.method!='joint_cp_sat' or len(self.optimization_passes)!=2 or any(p.status!='OPTIMAL' for p in self.optimization_passes)):
            raise ValueError('lexicographic optimum requires two joint optimal passes')
        return self
