"""Controller checkpoint schema. Authenticity is established by prefix replay."""
from typing import Literal
from pydantic import Field, StrictInt
from fms.domain.schemas import StrictModel

class ControllerCheckpoint(StrictModel):
    schema_version: Literal['1']='1'
    instance_hash: str
    config: dict
    timestamp: StrictInt=Field(ge=0)
    state: dict
    trace: dict
    poses: dict
    paths: list[dict]
    timelines: list[dict]
    positions: dict
    yaws: dict
    pending_segments: list[dict]
    commands: list[dict]
    acknowledgements: list[dict]
    observations: list[dict]
    pending_observations: list[dict]
    retries: list[dict]
    replans: list[dict]
    safe_stops: list[dict]
    failure_used: bool
    stopped: bool
    dispatch_counter: StrictInt | None = Field(default=None, ge=0)
    terminal_plan: dict | None = None
    digest: str
