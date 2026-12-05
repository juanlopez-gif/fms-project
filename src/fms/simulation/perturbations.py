"""Seeded, action-keyed simulation disturbances; never changes nominal inputs."""
import hashlib
from typing import Literal
from pydantic import Field, StrictInt, StrictStr, model_serializer, model_validator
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

class Unavailability(StrictModel):
    """Seeded window [start, start+duration) in which a resource cannot START actions."""
    resource_id: StrictStr
    start: Delay
    duration: Delay
    @model_validator(mode='after')
    def positive(self):
        if self.duration.minimum<1:raise ValueError('unavailability duration must be at least one tick')
        return self

WINDOW_FIELDS={'machine_unavailable':('MACHINE_UNAVAILABLE','machine'),'amr_unavailable':('AMR_UNAVAILABLE','vehicle')}

class PerturbationConfig(StrictModel):
    seed: StrictInt = Field(default=0, ge=0)
    process: Delay = Field(default_factory=Delay)
    handling: Delay = Field(default_factory=Delay)
    transport: Delay = Field(default_factory=Delay)
    observation: Delay = Field(default_factory=Delay)
    lost_ack: bool = False
    duplicate_submit: bool = False
    fail_action_type: str | None = None
    fail_after_start: bool = True
    recover: bool = False
    machine_unavailable: list[Unavailability] = Field(default_factory=list)
    amr_unavailable: list[Unavailability] = Field(default_factory=list)
    @model_serializer(mode='wrap')
    def _omit_empty_windows(self, handler):
        # Configurations without windows keep their historical dump and hash.
        data=handler(self)
        # Likewise a default (zero) transport delay is omitted.
        if data.get('transport')==Delay().model_dump():data.pop('transport',None)
        for name in WINDOW_FIELDS:
            if not data.get(name):data.pop(name,None)
        return data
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


def _uniform(rule, key):
    value=int.from_bytes(hashlib.sha256(key.encode()).digest(),'big')
    return rule.minimum+value%(rule.maximum-rule.minimum+1)


def realize_unavailability(config):
    """Realized windows: machine rules then AMR rules, each in configuration order.

    Keys (seed:kind:resource:index:field) are disjoint from the action-keyed draws.
    """
    config=PerturbationConfig.model_validate(config)
    windows=[]
    for name,(kind,_) in WINDOW_FIELDS.items():
        for index,rule in enumerate(getattr(config,name)):
            key=f'{config.seed}:{kind}:{rule.resource_id}:{index}'
            start=_uniform(rule.start,key+':start')
            windows.append(dict(kind=kind,resource_id=rule.resource_id,start=start,end=start+_uniform(rule.duration,key+':duration')))
    return windows


def window_resource(window):
    """Engine resource reference blocked by a realized window."""
    return dict(kind=dict(WINDOW_FIELDS.values())[window['kind']],id=window['resource_id'])


def duration_delay(config, action):
    if action['type'] in {'MOVE','EMPTY_MOVE'}:return draw(config,'transport',action['id'])
    return draw(config,'process' if action['type']=='PROCESS' else 'handling',action['id'])


def realize_movement(config, action, segments):
    """Realized segments of a movement: a stationary hold at its origin pose during
    the seeded transport delay d, then the nominal route shifted by d ticks.

    The hold has the movement's segment type and is linked like its first segment.
    Without delay (or without segments) the nominal segments are returned unchanged.
    """
    from copy import deepcopy
    from fms.routing.reservations import stationary
    segments=deepcopy(list(segments or []))
    d=duration_delay(config,action) if action['type'] in {'MOVE','EMPTY_MOVE'} else 0
    if not d or not segments:return segments
    first=min(segments,key=lambda s:(s['start'],s['end']))
    hold=stationary(first['vehicle_id'],first['start_position'],first['start_yaw'],action['start'],action['start']+d,
        loaded=first.get('loaded',False),action_id=first.get('action_id'),job_id=first.get('job_id'),kind=first['type'])
    return [hold]+[dict(s,start=s['start']+d,end=s['end']+d) for s in segments]
