"""Seeded simulation disturbances (action- or job_sequence-keyed delays); never changes nominal inputs."""
import hashlib
import math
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

class Blockage(StrictModel):
    """Seeded PATH_BLOCKED window [start, start+duration) in which a movement whose
    realized route passes within ``radius`` of ``center`` cannot START (non-preemptive)."""
    center: list[float] = Field(min_length=2, max_length=2)  # [x, y]
    radius: float = Field(gt=0)
    start: Delay
    duration: Delay
    @model_validator(mode='after')
    def positive(self):
        if self.duration.minimum<1:raise ValueError('blockage duration must be at least one tick')
        return self

class Cancellation(StrictModel):
    """Seeded JOB_CANCELLED order: from tick ``at`` a job that has not started never starts."""
    job_id: StrictStr
    at: Delay

class NewJob(StrictModel):
    """Seeded NEW_JOB order: from tick ``at`` a copy of a template job of the instance exists."""
    job_id: StrictStr
    template_job_id: StrictStr
    at: Delay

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
    path_blocked: list[Blockage] = Field(default_factory=list)
    job_cancelled: list[Cancellation] = Field(default_factory=list)
    new_job: list[NewJob] = Field(default_factory=list)
    # Draw key of the duration delays: the action id (historical) or the physical
    # operation (job or vehicle, type, ordinal), shared by every strategy.
    realization_key: Literal['action','job_sequence'] = 'action'
    @model_serializer(mode='wrap')
    def _omit_empty_windows(self, handler):
        # Configurations without windows keep their historical dump and hash.
        data=handler(self)
        # Likewise a default (zero) transport delay is omitted.
        if data.get('transport')==Delay().model_dump():data.pop('transport',None)
        for name in (*WINDOW_FIELDS,'path_blocked','job_cancelled','new_job'):
            if not data.get(name):data.pop(name,None)
        # The default draw key is omitted too.
        if data.get('realization_key')=='action':data.pop('realization_key',None)
        return data
    @model_validator(mode='after')
    def failure_kind(self):
        if self.fail_action_type not in {None,'C_source','C','D','D_sink','L','U','PROCESS','MOVE','EMPTY_MOVE'}:
            raise ValueError('unknown failure action type')
        jobs=[c.job_id for c in self.job_cancelled]
        if len(jobs)!=len(set(jobs)):raise ValueError('job_cancelled: repeated job_id')
        jobs=[n.job_id for n in self.new_job]
        if len(jobs)!=len(set(jobs)):raise ValueError('new_job: repeated job_id')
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


def keyed_by_sequence(config):
    """True when duration delays are keyed by (job or vehicle, type, ordinal)."""
    return PerturbationConfig.model_validate(config).realization_key=='job_sequence'


def realization_owner(action):
    """'job/<job_id>' for an action of a job, else 'vehicle/<vehicle_id>' (EMPTY_MOVE)."""
    return f"job/{action['job_id']}" if action.get('job_id') is not None else f"vehicle/{action.get('vehicle_id')}"


def realization_ordinals(events):
    """{action_id: k} from START events in order: k = earlier starts of the same owner and type."""
    seen={};out={}
    for ev in events:
        if ev['type']!='START':continue
        a=ev['action'];key=(realization_owner(a),a['type'])
        out[a['id']]=seen.get(key,0);seen[key]=out[a['id']]+1
    return out


def duration_delay(config, action, ordinal=None):
    """Seeded duration delay of an action.

    Default key ('action'): the action id; ``ordinal`` is ignored. With 'job_sequence'
    the event is '<owner>/<type>/<ordinal>' (see realization_owner) and ``ordinal``,
    the number of earlier starts of the same owner and type, is required."""
    category='transport' if action['type'] in {'MOVE','EMPTY_MOVE'} else 'process' if action['type']=='PROCESS' else 'handling'
    if not keyed_by_sequence(config):return draw(config,category,action['id'])
    if type(ordinal) is not int or ordinal<0:raise ValueError('job_sequence realization requires a nonnegative integer ordinal')
    return draw(config,category,f"{realization_owner(action)}/{action['type']}/{ordinal}")


def realize_movement(config, action, segments, ordinal=None):
    """Realized segments of a movement: a stationary hold at its origin pose during
    the seeded transport delay d, then the nominal route shifted by d ticks.

    The hold has the movement's segment type and is linked like its first segment.
    Without delay (or without segments) the nominal segments are returned unchanged.
    """
    from copy import deepcopy
    from fms.routing.reservations import stationary
    segments=deepcopy(list(segments or []))
    d=duration_delay(config,action,ordinal) if action['type'] in {'MOVE','EMPTY_MOVE'} else 0
    if not d or not segments:return segments
    first=min(segments,key=lambda s:(s['start'],s['end']))
    hold=stationary(first['vehicle_id'],first['start_position'],first['start_yaw'],action['start'],action['start']+d,
        loaded=first.get('loaded',False),action_id=first.get('action_id'),job_id=first.get('job_id'),kind=first['type'])
    return [hold]+[dict(s,start=s['start']+d,end=s['end']+d) for s in segments]


def realize_path_blocks(config):
    """Realized PATH_BLOCKED windows in configuration order.

    Keys (seed:PATH_BLOCKED:index:field) are disjoint from every other draw.
    """
    config=PerturbationConfig.model_validate(config)
    blocks=[]
    for index,rule in enumerate(config.path_blocked):
        key=f'{config.seed}:PATH_BLOCKED:{index}'
        start=_uniform(rule.start,key+':start')
        blocks.append(dict(kind='PATH_BLOCKED',index=index,center=list(rule.center),radius=rule.radius,
            start=start,end=start+_uniform(rule.duration,key+':duration')))
    return blocks


def _segment_distance(c, a, b):
    """Euclidean distance from point c to the straight segment a-b."""
    dx,dy=b[0]-a[0],b[1]-a[1];length=dx*dx+dy*dy
    u=0.0 if length==0 else max(0.0,min(1.0,((c[0]-a[0])*dx+(c[1]-a[1])*dy)/length))
    return math.hypot(a[0]+u*dx-c[0],a[1]+u*dy-c[1])


def blocking(blocks, t, segments):
    """Blocks active at tick t (start <= t < end) that the given realized segments
    (straight lines start_position -> end_position, holds included) cross within radius."""
    return [b for b in blocks if b['start']<=t<b['end'] and any(
        _segment_distance(b['center'],s['start_position'],s['end_position'])<=b['radius']+1e-9 for s in segments)]


def realize_job_cancellations(config):
    """Realized JOB_CANCELLED orders in configuration order.

    Keys (seed:JOB_CANCELLED:index:at) are disjoint from every other draw.
    """
    config=PerturbationConfig.model_validate(config)
    return [dict(kind='JOB_CANCELLED',index=index,job_id=rule.job_id,at=_uniform(rule.at,f'{config.seed}:JOB_CANCELLED:{index}:at'))
        for index,rule in enumerate(config.job_cancelled)]


def effective_cancellations(cancellations, events):
    """{job_id: at} of the cancellations that take effect: the job has no START
    with timestamp < at (a later cancellation of a begun job has no effect)."""
    return {c['job_id']:c['at'] for c in cancellations
        if not any(e['type']=='START' and e['action'].get('job_id')==c['job_id'] and e['timestamp']<c['at'] for e in events)}


def realize_new_jobs(config):
    """Realized NEW_JOB orders in configuration order.

    Keys (seed:NEW_JOB:index:at) are disjoint from every other draw.
    """
    config=PerturbationConfig.model_validate(config)
    return [dict(kind='NEW_JOB',index=index,job_id=rule.job_id,template_job_id=rule.template_job_id,
        at=_uniform(rule.at,f'{config.seed}:NEW_JOB:{index}:at')) for index,rule in enumerate(config.new_job)]


def extended_instance(instance, config):
    """Pure: the instance plus its NEW_JOB copies in configuration order (the instance itself
    without any). A copy keeps the template's load class and alternatives, renames operation k
    to ``<job_id>_O<k>`` and is released at its arrival tick ``at``."""
    from fractions import Fraction
    arrivals=realize_new_jobs(config)
    if not arrivals:return instance
    jobs={j.id:j for j in instance.jobs};rows=[]
    unit=Fraction(str(instance.time_unit.seconds_per_tick))
    for n in arrivals:
        if n['job_id'] in jobs:raise ValueError(f"NEW_JOB: job {n['job_id']} already exists in the instance")
        template=jobs.get(n['template_job_id'])
        if template is None:raise ValueError(f"NEW_JOB: unknown template job {n['template_job_id']}")
        release=float(unit*n['at'])
        if Fraction(str(release))/unit!=n['at']:raise ValueError(f"NEW_JOB: arrival {n['at']} is not representable in seconds")
        rows.append(dict(template.model_dump(mode='json'),id=n['job_id'],release=release,
            operations=[dict(op.model_dump(mode='json'),id=f"{n['job_id']}_O{k}") for k,op in enumerate(template.operations)]))
    return type(instance).model_validate(dict(instance.model_dump(mode='json'),jobs=[j.model_dump(mode='json') for j in instance.jobs]+rows))
