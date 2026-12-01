"""Typed simulation transport contracts, independent of scheduling and hardware.

All timestamps are integer simulation ticks. Concrete physical devices and vision
providers are intentionally only interfaces, not implementations or certifications.
"""
from copy import deepcopy
import math
from typing import Annotated, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Tick = Annotated[int, Field(ge=0)]
Name = Annotated[str, Field(min_length=1)]
Status = Literal['accepted', 'started', 'completed', 'failed', 'cancelled']


def json_copy(value):
    """Copy JSON data without silently coercing keys, tuples, NaN or objects."""
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is list:
        return [json_copy(item) for item in value]
    if type(value) is dict and all(type(key) is str for key in value):
        return {key: json_copy(item) for key, item in value.items()}
    raise ValueError('adapter payload must contain only finite JSON values and string keys')


class AdapterRecord(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True,
                              revalidate_instances='always')
    schema_version: Literal['1'] = '1'
    simulated: Literal[True] = True

    @field_validator('simulated', mode='before')
    @classmethod
    def simulation_only(cls, value):
        if value is not True:
            raise ValueError('only simulated=True is supported')
        return value


class HardwareCommand(AdapterRecord):
    order_id: Name
    action_id: Name
    resource_ids: Annotated[list[Name], Field(min_length=1)]
    kind: Name
    issued_at: Tick
    payload: dict

    @field_validator('payload', mode='before')
    @classmethod
    def copied_payload(cls, value):
        if type(value) is not dict:
            raise ValueError('command payload must be a JSON object')
        return json_copy(value)

    @model_validator(mode='after')
    def identity(self):
        if any(not item.strip() for item in
               [self.order_id, self.action_id, self.kind, *self.resource_ids]):
            raise ValueError('command identifiers must not be blank')
        if len(self.resource_ids) != len(set(self.resource_ids)):
            raise ValueError('duplicate command resource')
        return self


class AdapterFailure(AdapterRecord):
    code: Name
    message: Name

    @model_validator(mode='after')
    def nonblank(self):
        if not self.code.strip() or not self.message.strip():
            raise ValueError('failure code and message must not be blank')
        return self


class Acknowledgement(AdapterRecord):
    order_id: Name
    status: Status
    timestamp: Tick
    error: AdapterFailure | None = None

    @model_validator(mode='after')
    def failure_reason(self):
        if (self.status == 'failed') != (self.error is not None):
            raise ValueError('exactly failed acknowledgements require an error')
        return self


class Observation(AdapterRecord):
    observation_id: Name
    captured_at: Tick
    received_at: Tick
    state: dict

    @field_validator('state', mode='before')
    @classmethod
    def copied_state(cls, value):
        if type(value) is not dict:
            raise ValueError('observation state must be a JSON object')
        return json_copy(value)

    @model_validator(mode='after')
    def chronology(self):
        if not self.observation_id.strip():
            raise ValueError('observation identifier must not be blank')
        if self.captured_at > self.received_at:
            raise ValueError('observation cannot arrive before capture')
        return self


class ObservationReceipt(AdapterRecord):
    observation_id: Name
    status: Literal['accepted', 'duplicate', 'stale']
    captured_at: Tick
    received_at: Tick
    latest_captured_at: Tick
    reason: Name


class AdapterError(ValueError):
    def __init__(self, code: str, detail: str):
        self.code = code
        self.detail = detail
        super().__init__(f'{code}: {detail}')


def validated_copy(record_type, value):
    """Revalidate even model_construct/model_copy inputs and mutated nested data."""
    if isinstance(value, BaseModel):
        value = value.model_dump(mode='python')
    return record_type.model_validate(deepcopy(value))


@runtime_checkable
class HardwareAdapter(Protocol):
    def submit(self, command: HardwareCommand, *, now: int) -> Acknowledgement: ...
    def start(self, order_id: str, *, now: int) -> Acknowledgement: ...
    def complete(self, order_id: str, *, now: int) -> Acknowledgement: ...
    def cancel(self, order_id: str, *, now: int) -> Acknowledgement: ...
    def fail(self, order_id: str, *, now: int,
             error: AdapterFailure | dict | str) -> Acknowledgement: ...
    def status(self, order_id: str) -> Acknowledgement: ...
    def history(self) -> list[dict]: ...
    def commands(self) -> list[dict]: ...


@runtime_checkable
class VisionAdapter(Protocol):
    def ingest(self, observation: Observation) -> ObservationReceipt: ...
    def latest(self) -> Observation | None: ...
    def history(self) -> list[dict]: ...
