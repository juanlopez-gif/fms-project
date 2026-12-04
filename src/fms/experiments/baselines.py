"""Real distance-only design and local/coordinated execution choices."""
from math import dist
import time
from fms.layout.candidates import apply_candidate, LayoutCandidate
from fms.layout.geometry import validate_layout
from fms.experiments.local import dispatch  # noqa: F401


def distance_score(instance):
    """Shortest Euclidean process-flow chain, summed over actual demand.

    Ignores traffic, waits, processing and rounding. Alternatives are optimized
    by a layered dynamic program, never by a hidden operational solve.
    """
    docks={d.id:d.position for d in instance.docks};machines={m.id:m for m in instance.machines}
    source=docks[instance.layout.source_dock_id];sink=docks[instance.layout.sink_dock_id]
    total=0.
    for job in instance.jobs:
        states=[(source,0.)]
        for operation in job.operations:
            states=[(docks[machines[a.machine_id].dock],min(cost+dist(origin,docks[machines[a.machine_id].dock]) for origin,cost in states)) for a in operation.alternatives]
        total+=min(cost+dist(origin,sink) for origin,cost in states)
    return total


def select_distance(bases,candidates):
    """Choose on design scenarios only; keep all invalid candidates visible."""
    started=time.perf_counter();rows=[]
    for candidate in candidates:
        scores=[];reasons=[]
        for sid,base in bases.items():
            try:
                instance=apply_candidate(base,candidate);checked=validate_layout(instance)
                if checked['status']!='VALID':reasons.append(dict(scenario_id=sid,status=checked['status'],reasons=checked['reasons']))
                else:scores.append(distance_score(instance))
            except ValueError as exc:reasons.append(dict(scenario_id=sid,status='INVALID',reasons=[str(exc)]))
        rows.append(dict(candidate=candidate.model_dump(),eligible=not reasons,score=sum(scores)/len(scores) if not reasons else None,reasons=reasons))
    eligible=[r for r in rows if r['eligible']]
    selected=min(eligible,key=lambda r:(r['score'],r['candidate']['id'])) if eligible else None
    return dict(candidate=selected['candidate'] if selected else None,rows=rows,elapsed=time.perf_counter()-started,criterion='mean Euclidean loaded process flow; no congestion or operational solves')


def fixed_parking(candidates):
    """Same machine/arm domain with all parking held at base coordinates."""
    return [LayoutCandidate.model_validate(dict(c.model_dump(),parking_positions={})) for c in candidates]


def parking_control(instance):
    """Fingerprint all physical inputs other than park coordinates and their attached initial poses."""
    from fms.experiments.scenarios import digest
    data = instance.model_dump(mode='json')
    positions = {p['id']: p.pop('position') for p in data['parking_slots']}
    for vehicle in data['vehicles']:
        ref = vehicle['initial_location_ref']
        if ref and ref['kind']=='parking':
            vehicle.pop('initial_position')
    return dict(positions=positions,other_inputs_hash=digest(data))


def parking_contrasts(rows):
    index = {(r['scenario_id'],r['replicate_seed'],r['method']):r for r in rows}
    comparisons=[]
    for left in (r for r in rows if r['method']=='C'):
        right=index.get((left['scenario_id'],left['replicate_seed'],'C_fixed_parking'))
        if right is None:
            continue
        a, b = left.get('parking_control'), right.get('parking_control')
        changes = {}
        if a is not None and b is not None:
            if a['other_inputs_hash'] != b['other_inputs_hash'] or set(a['positions'])!=set(b['positions']):
                raise ValueError('parking contrast changed other physical inputs')
            changes = {k:dict(selected=a['positions'][k],fixed=b['positions'][k]) for k in a['positions']
                       if a['positions'][k] != b['positions'][k]}
            kind='parking_changed' if changes else 'null_control'
        elif left['instance_hash']==right['instance_hash']:
            kind='null_control'
        else:
            kind='historical_uncontrolled'
        comparisons.append(dict(scenario_id=left['scenario_id'],replicate_seed=left['replicate_seed'],
            classification=kind,changes=changes,selected_instance_hash=left['instance_hash'],fixed_instance_hash=right['instance_hash'],
            selected_status=left['status'],fixed_status=right['status']))
    return comparisons
