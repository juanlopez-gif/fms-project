"""Real distance-only design and local/coordinated execution choices."""
from math import dist
import time
from fms.layout.candidates import apply_candidate, LayoutCandidate
from fms.layout.geometry import validate_layout
from fms.experiments.local import dispatch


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
