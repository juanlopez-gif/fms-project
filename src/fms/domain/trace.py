"""Versioned deterministic simulation evidence."""
from typing import Literal
from pydantic import Field
from fms.domain.schemas import StrictModel

class SimulationTrace(StrictModel):
    schema_version: Literal['1'] = '1'
    instance_hash: str
    plan_hash: str | None = None
    code_snapshot: str
    model_profile: Literal['FLEET_TEMPORAL','FLEET_SPATIAL'] = 'FLEET_TEMPORAL'
    geometry_validated: Literal[False] = False
    mode: Literal['replay','policy']
    time_unit: dict
    seed: int
    initial_state: dict
    events: list[dict] = Field(default_factory=list)
    snapshots: list[dict] = Field(default_factory=list)
    status: str = 'RUNNING'
    diagnostics: list[dict] = Field(default_factory=list)
