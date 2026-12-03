"""Finite layout decisions; all non-position instance data are invariant."""
from itertools import product
from fractions import Fraction
from pydantic import Field
from fms.domain.schemas import StrictModel, Position, Identifier, Instance, canonicalize_free_headings


class LayoutCandidate(StrictModel):
    id: Identifier
    machine_positions: dict[str, Position] = Field(default_factory=dict)
    arm_positions: dict[str, Position] = Field(default_factory=dict)
    parking_positions: dict[str, Position] = Field(default_factory=dict)


def _translated(point, old, new):
    return [float(Fraction(str(p)) + Fraction(str(n)) - Fraction(str(o))) for p,o,n in zip(point,old,new)]


def invariant_data(instance):
    """Strip precisely the permitted dependent position changes, nothing else."""
    data=instance.model_dump()
    for group in ('machines','arms','parking_slots','buffers'):
        for row in data[group]: row.pop('position')
    attached={m.dock for m in instance.machines}
    for row in data['docks']:
        if row['id'] in attached: row.pop('position')
    for row in data['vehicles']:
        ref=row['initial_location_ref']
        if ref and (ref['kind']=='parking' or ref['kind']=='dock' and ref['id'] in attached):row.pop('initial_position')
    return data


def canonical_scenario_data(instance, *, rule='effective'):
    """Normalize unordered inputs and equivalent physical predicates."""

    data = instance.model_dump(mode='json')
    for key in ('instance_id', 'solver_config', 'seeds', 'default_solver_profile'):
        data.pop(key)
    for key in ('max_search_seconds', 'max_nodes'):
        data['spatial_config'].pop(key)
    # Resource records and eligibility predicates are unordered in the
    # physical model. Operation sequences and coordinate pairs are ordered.
    for group in ('obstacles', 'machines', 'arms', 'vehicles', 'buffers',
                  'docks', 'parking_slots', 'jobs'):
        data[group].sort(key=lambda record: record['id'])
    for machine in data['machines']:
        calendar = []
        for window in sorted(machine['calendar'], key=lambda w: (w['start'], w['end'])):
            if calendar and window['start'] <= calendar[-1]['end']:
                calendar[-1]['end'] = max(calendar[-1]['end'], window['end'])
            else:
                calendar.append(window)
        machine['calendar'] = calendar
    for arm in data['arms']:
        arm['compatible_machines'] = sorted(set(arm['compatible_machines']))
    for vehicle in data['vehicles']:
        vehicle['compatible_load_classes'] = sorted(set(vehicle['compatible_load_classes']))
    for job in data['jobs']:
        for operation in job['operations']:
            operation['alternatives'].sort(key=lambda alternative: alternative['machine_id'])
    canonicalize_free_headings([*data['docks'], *data['parking_slots']], rule=rule)
    if rule == 'declared':
        return _normalize_signed_zero(data)
    handling = data['handling_transport']
    if handling is not None:
        handling['travel_times'].sort(key=lambda row: (row['origin_dock_id'], row['destination_dock_id']))
    fleet = data['fleet_transport']
    if fleet is not None:
        fleet['travel_times'].sort(key=lambda row: (
            row['vehicle_id'], row['mode'], row['origin']['kind'], row['origin']['id'],
            row['destination']['kind'], row['destination']['id']))
    return _normalize_signed_zero(data)


def scenario_identity(instance, *, rule='effective'):
    """Full modeled scenario, independently of experiment labels and search budgets."""
    from fms.layout.cache import digest
    return digest(canonical_scenario_data(instance, rule=rule))


def _normalize_signed_zero(value):
    if isinstance(value, dict):
        return {key: _normalize_signed_zero(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_signed_zero(item) for item in value]
    return 0.0 if type(value) is float and value == 0 else value


def apply_candidate(base, candidate):
    base=Instance.model_validate(base.model_dump())
    candidate=LayoutCandidate.model_validate(candidate) if isinstance(candidate,dict) else candidate
    data=base.model_dump()
    maps={group:{r['id']:r for r in data[group]} for group in ('machines','arms','parking_slots','buffers','docks')}
    attached={}
    for m in base.machines:
        if m.dock in attached:raise ValueError('layout requires one attached dock per machine')
        attached[m.dock]=m.id
        if m.dock in (base.layout.source_dock_id,base.layout.sink_dock_id):raise ValueError('attached machine dock cannot be fixed source/sink dock')
    for field,group in [('machine_positions','machines'),('arm_positions','arms'),('parking_positions','parking_slots')]:
        for ident,position in getattr(candidate,field).items():
            if ident not in maps[group]:raise ValueError('unknown layout equipment: '+ident)
            item=maps[group][ident];old=item['position']
            if group=='machines':
                for kind,ref in [('buffers',item['in_buffer']),('buffers',item['out_buffer']),('docks',item['dock'])]:
                    maps[kind][ref]['position']=_translated(maps[kind][ref]['position'],old,position)
            item['position']=list(position)
    for v in data['vehicles']:
        ref=v['initial_location_ref']
        if ref and ref['kind'] in ('parking','dock'):
            group='parking_slots' if ref['kind']=='parking' else 'docks'
            v['initial_position']=list(maps[group][ref['id']]['position'])
    # P6 derives travel from geometry. Stale temporal tables cannot be retained.
    if base.fleet_transport is not None or base.handling_transport is not None:
        raise ValueError('layout input must omit temporal travel tables; P6 regenerates geometry travel')
    result=Instance.model_validate(data)
    if invariant_data(result)!=invariant_data(base):raise ValueError('layout changed fixed inventory or non-design data')
    return result


def generate_candidates(*,machine_positions=None,arm_positions=None,parking_positions=None,max_candidates=10000):
    """Exact Cartesian product; fail before expanding beyond an explicit cap."""
    choices=[];count=1
    for field,values in [('machine_positions',machine_positions or {}),('arm_positions',arm_positions or {}),('parking_positions',parking_positions or {})]:
        for ident,positions in sorted(values.items()):
            if not positions:raise ValueError('empty position domain')
            count*=len(positions)
            if count>max_candidates:raise ValueError('candidate product exceeds max_candidates')
            choices.append((field,ident,positions))
    result=[]
    for index,positions in enumerate(product(*(c[2] for c in choices))):
        row=dict(id=f'layout-{index}',machine_positions={},arm_positions={},parking_positions={})
        for (field,ident,_),position in zip(choices,positions):row[field][ident]=position
        result.append(LayoutCandidate.model_validate(row))
    return result
