"""Seeded, action-keyed simulation disturbances; never changes nominal inputs."""
import hashlib
from typing import Literal
from pydantic import Field, StrictInt, model_validator
from fms.domain.schemas import StrictModel

class Delay(StrictModel):
    distribution: Literal['constant','uniform'] = 'constant'
    minimum: StrictInt = Field(default=0, ge=0)
    maximum: StrictInt = Field(default=0, ge=0)
    @model_validator(mode='after')
    def bounds(self):
        if self.maximum < self.minimum or (self.distribution=='constant' and self.maximum!=self.minimum):
            raise ValueError('delay bounds inconsistent')
        return self

class PerturbationConfig(StrictModel):
    seed: StrictInt = Field(default=0, ge=0)
    process: Delay = Field(default_factory=Delay)
    handling: Delay = Field(default_factory=Delay)
    observation: Delay = Field(default_factory=Delay)
    lost_ack: bool = False
    duplicate_submit: bool = False
    fail_action_type: str | None = None
    fail_after_start: bool = True
    recover: bool = False
    @model_validator(mode='after')
    def failure_kind(self):
        if self.fail_action_type not in {None,'C_source','C','D','D_sink','L','U','PROCESS','MOVE','EMPTY_MOVE'}:
            raise ValueError('unknown failure action type')
        return self


def draw(config, category, event_id):
    """Stable uniform integer draw independent of candidate enumeration order."""
    config=PerturbationConfig.model_validate(config)
    rule=getattr(config,category)
    value=int.from_bytes(hashlib.sha256(f'{config.seed}:{category}:{event_id}'.encode()).digest(),'big')
    return rule.minimum+value%(rule.maximum-rule.minimum+1)


def duration_delay(config, action):
    if action['type'] in {'MOVE','EMPTY_MOVE'}:return 0
    return draw(config,'process' if action['type']=='PROCESS' else 'handling',action['id'])
