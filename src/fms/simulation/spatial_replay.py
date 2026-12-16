"""Attach physical trajectories to an unchanged temporal schedule and replay.

This is a validator/individual router, not P6 coordinated scheduling. Failure
never shifts an action or converts a heuristic routing failure to INFEASIBLE.
"""
import hashlib
import json
from fms.domain.spatial import Trajectories
from fms.routing.graph import build_graph, endpoint_positions
from fms.routing.pathfinding import route
from fms.simulation.replay import replay
from fms.validation.fleet import verify as verify_temporal
from fms.validation.spatial import verify as verify_spatial
from fms.validation.spacetime import plan_digest
from fms.validation.arm_separation import check_arm_separation


def digest(value):
    raw=value.model_dump() if hasattr(value,'model_dump') else value
    return hashlib.sha256(json.dumps(raw,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def spatial_replay(instance,plan,*,code_snapshot='unversioned',max_events=100000):
    raw=plan.model_dump() if hasattr(plan,'model_dump') else plan
    temporal=verify_temporal(instance,raw)
    trace=replay(instance,raw,code_snapshot=code_snapshot,max_events=max_events)
    trajectories=Trajectories(segments=[],horizon=instance.horizon,
        instance_hash=instance.content_hash(),code_snapshot=code_snapshot,
        plan_hash=plan_digest(raw),trace_hash=digest(trace))
    report=dict(status='TEMPORAL_INVALID',executable=False,execution_profile='TEMPORAL_RELAXATION',
        geometry_validated=False,temporal_report=temporal,trace_status=trace.status,
        diagnostics=[],instance_hash=instance.content_hash(),plan_hash=plan_digest(raw),
        trace_hash=digest(trace),code_snapshot=code_snapshot,
        scope='simulated mobile disk geometry plus temporal handling; circular arm reach approximation; not hardware certification')
    if not temporal['valid'] or trace.status!='COMPLETED':
        if trace.status == 'BUDGET_EXHAUSTED' and temporal['valid']:
            report.update(status='BUDGET_EXHAUSTED', stage='event_replay', retryable=True,
                          budget=dict(max_events=max_events))
        report['diagnostics']=temporal.get('violations',[])+trace.diagnostics
        return dict(report=report,trajectories=trajectories.model_dump(),trace=trace.model_dump())
    actions={a['id']:a for a in raw['actions']};segments=[]
    oriented={'dock:'+d.id:d for d in instance.docks}
    oriented.update({'parking:'+p.id:p for p in instance.parking_slots})
    def ref(location):return location['kind']+':'+location['id']
    for vehicle in instance.vehicles:
        graph=build_graph(instance,vehicle);trajectories.graph_keys[vehicle.id]=graph['cache_key']
        if graph['status']!='OK':
            if graph['status'] == 'BUDGET_EXHAUSTED':
                report.update(stage='graph', retryable=True, budget=dict(
                    max_nodes=instance.spatial_config.max_nodes,
                    search_seconds=instance.spatial_config.max_search_seconds))
            report['diagnostics'].append(dict(code=graph['status'],vehicle_id=vehicle.id,detail=graph['diagnostics']));continue
        points=endpoint_positions(instance,vehicle);position=list(vehicle.initial_position);yaw=vehicle.initial_yaw;cargo=None
        entries=sorted([e for e in raw['vehicle_timeline'] if e['vehicle_id']==vehicle.id],key=lambda e:(e['start'],e['end']))
        def stationary(kind,start,end,*,aid=None,jid=None,loaded=False):
            if end>start:
                segments.append(dict(vehicle_id=vehicle.id,type=kind,start=start,end=end,
                    start_position=list(position),end_position=list(position),start_yaw=yaw,end_yaw=yaw,
                    action_id=aid,job_id=jid,loaded=loaded))
        for entry in entries:
            start,end=entry['start'],entry['end'];kind=entry['type'];aid=entry.get('action_id')
            if kind in {'MOVE','EMPTY_MOVE'}:
                if kind=='EMPTY_MOVE':aid='timeline/'+entry['id'];jid=None
                else:jid=actions[aid]['job_id']
                target=ref(entry['destination']);origin=ref(entry['origin'])
                goal = oriented.get(target)
                found=route(instance,vehicle,origin,target,start_yaw=yaw,end_yaw=goal.yaw if goal else None,
                    end_yaw_tolerance=goal.yaw_tolerance if goal else 0.0,
                    start_time=start,loaded=kind=='MOVE',action_id=aid,job_id=jid,graph=graph)
                if found['status']!='FOUND':
                    if found['status'] == 'BUDGET_EXHAUSTED':
                        report.update(stage='route', retryable=True,
                                      budget=dict(search_seconds=instance.spatial_config.max_search_seconds))
                    report['diagnostics'].append(dict(code=found['status'],vehicle_id=vehicle.id,action_id=aid,timestamp=start,detail=found['diagnostics']));break
                if found['duration']>end-start:
                    report['diagnostics'].append(dict(code='TEMPORAL_ROUTE_MISMATCH',vehicle_id=vehicle.id,
                        action_id=aid,timestamp=start,required_ticks=found['duration'],allocated_ticks=end-start,
                        detail='route cannot fit unchanged action interval; no action retimed'));break
                slack=end-start-found['duration']
                if slack and not graph['nodes'][graph['endpoints'][origin]]['can_wait']:
                    report['diagnostics'].append(dict(code='WAIT_NOT_ALLOWED',vehicle_id=vehicle.id,action_id=aid,timestamp=start));break
                stationary('WAIT',start,start+slack,aid=aid,jid=jid,loaded=kind=='MOVE')
                for segment in found['segments']:
                    segment['start']+=slack;segment['end']+=slack;segments.append(segment)
                position=list(points[target]);yaw=found['end_yaw']
            elif kind=='WAIT':
                stationary('WAIT',start,end,jid=cargo,loaded=cargo is not None)
            else:
                action=actions[aid];jid=action['job_id']
                stationary('SERVICE',start,end,aid=aid,jid=jid,loaded=kind in {'D','D_sink'})
                cargo=jid if kind in {'C','C_source'} else None
    trajectories.segments=segments
    if report.get('retryable'):
        report.update(status='BUDGET_EXHAUSTED')
        return dict(report=report,trajectories=trajectories.model_dump(),trace=trace.model_dump())
    spatial=verify_spatial(instance,trajectories,plan=raw,trace=trace)
    report['spatial_report']=spatial
    report['diagnostics'].extend(spatial['diagnostics'])
    # D-05 (INV-013): arm-separation violations of the instance block execution of any plan.
    report['diagnostics'].extend(check_arm_separation(instance))
    valid=spatial['valid'] and not report['diagnostics']
    report.update(status='SPATIOTEMPORAL_VALIDATED' if valid else 'SPATIAL_INVALID',
        executable=valid,geometry_validated=valid,
        execution_profile='SPATIOTEMPORAL_VALIDATED' if valid else 'TEMPORAL_RELAXATION')
    return dict(report=report,trajectories=trajectories.model_dump(),trace=trace.model_dump())


def validate_bundle(bundle):
    """Recheck saved evidence before displaying a positive certificate.

    Hashes bind the files; re-running the independent engine and checkers prevents
    a hand-edited boolean in a saved report from becoming a certificate.
    """
    from fms.domain.schemas import Instance
    instance=Instance.model_validate(bundle['instance'])
    plan=bundle['plan'];trace=bundle['trace'];trajectories=bundle['trajectories'];report=bundle['report']
    for field,expected in [('instance_hash',instance.content_hash()),('plan_hash',plan_digest(plan)),('trace_hash',digest(trace))]:
        if trajectories.get(field)!=expected or report.get(field)!=expected:
            raise ValueError('spatial bundle evidence differs: '+field)
    if trace.get('instance_hash')!=instance.content_hash() or trace.get('plan_hash')!=plan_digest(plan):
        raise ValueError('spatial bundle trace identities differ')
    if trace.get('code_snapshot')!=trajectories.get('code_snapshot') or report.get('code_snapshot')!=trajectories.get('code_snapshot'):
        raise ValueError('spatial bundle code snapshots differ')
    if report.get('executable'):
        temporal=verify_temporal(instance,plan)
        spatial=verify_spatial(instance,trajectories,plan=plan,trace=trace)
        rerun=replay(instance,plan,code_snapshot=trace['code_snapshot'])
        if not temporal['valid'] or not spatial['valid'] or rerun.status!='COMPLETED' or digest(rerun)!=digest(trace):
            raise ValueError('spatial bundle cannot reproduce executable certificate')
    return instance
