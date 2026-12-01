"""Spatial evidence is separate from a temporal solver result."""
from typing import Literal
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Position, Identifier, Nonnegative

class SpatialSegment(StrictModel):
    vehicle_id: Identifier
    type: Literal['MOVE', 'EMPTY_MOVE', 'TURN', 'WAIT', 'SERVICE']
    start: Nonnegative
    end: Nonnegative
    start_position: Position
    end_position: Position
    start_yaw: float = Field(allow_inf_nan=False)
    end_yaw: float = Field(allow_inf_nan=False)
    action_id: str | None = None
    job_id: str | None = None
    loaded: bool

    @model_validator(mode='after')
    def ordered(self):
        if self.end < self.start:
            raise ValueError('segment end precedes start')
        return self

class Trajectories(StrictModel):
    schema_version: Literal['1'] = '1'
    segments: list[SpatialSegment]
    horizon: Nonnegative
    instance_hash: str
    code_snapshot: str
    plan_hash: str | None = None
    trace_hash: str | None = None
    graph_keys: dict[str, str] = Field(default_factory=dict)
