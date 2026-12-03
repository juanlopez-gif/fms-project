"""Demand generation and separate inventory, realization and complete identities."""
from copy import deepcopy
import hashlib
import json
import random
from typing import Annotated
from pydantic import Field
from fms.domain.schemas import StrictModel, Identifier, Positive, Nonnegative, Instance, canonicalize_free_headings


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def resource_signature(instance):
    """Inventory/capabilities only. Position and experimental demand are excluded."""
    data=instance.model_dump(mode='json');result={}
    for group in ('machines','arms','vehicles','buffers','docks','parking_slots'):
        result[group]=[]
        for item in data[group]:
            row=deepcopy(item)
            for field in ('position','initial_position','initial_location_ref','calendar','availability','initial_jobs'):
                row.pop(field,None)
            result[group].append(row)
        result[group].sort(key=lambda row:row['id'])
    canonicalize_free_headings([*result['docks'], *result['parking_slots']])
    return digest(result)


def realization_hash(instance):
    return digest(dict(jobs=instance.model_dump(mode='json')['jobs'],
        calendars={m.id:[w.model_dump() for w in m.calendar] for m in instance.machines},
        availability={v.id:v.availability for v in instance.vehicles}))


class ScenarioSpec(StrictModel):
    id: Identifier
    instance: Identifier
    jobs: Annotated[int,Field(ge=1)] | None=None
    vehicles: Annotated[int,Field(ge=1)] | None=None
    buffer_capacity: Annotated[int,Field(ge=1)] | None=None
    process_scale: Positive=1.0
    route_mix: list[Annotated[int,Field(ge=0)]]=Field(default_factory=list)
    release_jitter: Nonnegative=0.0
    duration_jitter: Annotated[float,Field(ge=0,lt=1,allow_inf_nan=False)]=0.0
    scenario_seed: Annotated[int,Field(ge=0)]=0
    horizon: Annotated[int,Field(ge=1)] | None=None


def generate(spec,base_instance):
    """Clone arbitrary template routes/resources; no demo cardinality ceiling.

    Extra vehicles require available declared parking, rather than inventing
    geometry or silently removing vehicles. Add parking to the input for larger
    fleets; all demanded counts are exact or fail with a useful diagnostic.
    """
    spec=ScenarioSpec.model_validate(spec) if isinstance(spec,dict) else spec
    data=base_instance.model_dump(mode='json');rng=random.Random(spec.scenario_seed)
    if spec.vehicles is not None:
        templates=data['vehicles'];chosen=deepcopy(templates[:spec.vehicles])
        used={(v['initial_location_ref']['kind'],v['initial_location_ref']['id']) for v in chosen if v['initial_location_ref']}
        free=[p for p in data['parking_slots'] if ('parking',p['id']) not in used]
        while len(chosen)<spec.vehicles:
            if not free:raise ValueError('requested fleet exceeds available initial parking; extend input parking geometry')
            p=free.pop(0);v=deepcopy(templates[len(chosen)%len(templates)])
            v.update(id=f'generated_vehicle_{len(chosen)}',initial_position=p['position'],initial_location_ref=dict(kind='parking',id=p['id']),terminal_parking_id=p['id'])
            chosen.append(v)
        data['vehicles']=chosen
    if spec.buffer_capacity is not None:
        for b in data['buffers']:b['capacity']=spec.buffer_capacity
    templates=data['jobs'];mix=spec.route_mix or list(range(len(templates)))
    if any(i>=len(templates) for i in mix):raise ValueError('route_mix indexes a missing job template')
    count=spec.jobs if spec.jobs is not None else len(templates)
    jobs=[]
    for k in range(count):
        j=deepcopy(templates[mix[k%len(mix)]]);j['id']=f'job_{k}'
        j['release']+=rng.uniform(0,spec.release_jitter) if spec.release_jitter else 0.
        for oi,op in enumerate(j['operations']):
            op['id']=f'job_{k}_op_{oi}'
            for alt in op['alternatives']:alt['duration']*=spec.process_scale*(rng.uniform(1-spec.duration_jitter,1+spec.duration_jitter) if spec.duration_jitter else 1.)
        jobs.append(j)
    data.update(jobs=jobs,instance_id=spec.id)
    data['seeds']['scenario']=spec.scenario_seed
    if spec.horizon is not None:data['horizon']=spec.horizon
    return Instance.model_validate(data)
