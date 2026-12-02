"""Joint finite-graph CP-SAT production, handling and fleet reference.

Every tick selects a physical transition. Multi-tick translations and turns
have private transit states, so no other choice is possible before completion.
"""
import math
import time
from pathlib import Path
import ortools
from ortools.sat.python import cp_model
from fms.domain.spatial import validate_graph_structure
from fms.domain.schemas import Instance
from fms.domain.units import ticks, travel_ticks, turn_ticks
from fms.domain.spatial_solution import SpatialSolution
from fms.routing.graph import build_graph, endpoint_positions
from fms.routing.geometry import geometry_issues, segment_free
from fms.routing.pathfinding import angle_delta
from fms.validation.yaw import within_yaw_tolerance, shortest_signed_arc
from fms.routing.spatial_export import assemble
from fms.scheduling.handling_model import build_model as handling_core
from fms.scheduling.fleet_model import mission_circuit, initial, loc
from fms.orchestration.snapshot import build_snapshot
from fms.orchestration.solver_budget import budgeted_solve


class BuildBudgetExceeded(Exception):
    def __init__(self, stage, detail):
        super().__init__(detail)
        self.stage = stage



def expand_graph(instance,vehicle,graph,deadline=None,*,clock=None):
    """Public finite automaton: node states plus compulsory transit states."""
    now = time.monotonic if clock is None else clock
    def check():
        if deadline is not None and now() >= deadline:
            raise BuildBudgetExceeded('automaton', 'automaton build deadline')
    check()
    validate_graph_structure(graph,check)
    if graph.get('status') == 'BUDGET_EXHAUSTED':
        raise BuildBudgetExceeded('graph', '; '.join(graph.get('diagnostics', [])) or 'graph budget exhausted')
    if graph.get('status')!='OK':raise ValueError('graph not OK: '+str(graph.get('status')))
    issues=geometry_issues(instance,vehicle)
    if issues:raise ValueError('; '.join(issues))
    nodes=graph['nodes'];edges=graph['edges'];dt=instance.time_unit.seconds_per_tick
    # Retain input floats: at zero service tolerance even one ULP matters.
    yaws = {vehicle.initial_yaw}
    yaws.update(p.yaw for p in [*instance.docks, *instance.parking_slots] if p.yaw is not None)
    if vehicle.profile.motion == 'differential':
        if vehicle.profile.turn_seconds <= 0:
            raise ValueError('differential spatial profile requires positive turn_seconds')
        for a, neighbors in edges.items():
            for b in neighbors:
                check()
                p, q = nodes[a]['position'], nodes[b]['position']
                yaws.add(math.atan2(q[1]-p[1], q[0]-p[0]))
    yaws=sorted(yaws);states=[];nodal={};transitions=[];macros=[]
    for n,data in nodes.items():
        check()
        if not segment_free(instance,vehicle,data['position'],data['position']):raise ValueError('blocked graph node '+n)
        for y in yaws:
            check()
            nodal[n,y]=len(states);states.append(dict(node=n,position=list(data['position']),yaw=y))
    beyond_horizon = 0
    def macro(kind,a,b,duration,p,q,ya,yb):
        nonlocal beyond_horizon
        check()
        if duration > instance.horizon:
            beyond_horizon += 1
            return
        mid=len(macros);macros.append(dict(type=kind,duration=duration,start_position=list(p),end_position=list(q),start_yaw=ya,end_yaw=yb))
        previous=a
        arc = angle_delta(ya, yb)
        for k in range(duration):
            check()
            pos0=[p[i]+(q[i]-p[i])*k/duration for i in range(2)];pos1=[p[i]+(q[i]-p[i])*(k+1)/duration for i in range(2)]
            yaw0=ya if k==0 else ya+arc*k/duration
            yaw1=yb if k+1==duration else ya+arc*(k+1)/duration
            target=b if k==duration-1 else len(states)
            if k<duration-1:states.append(dict(node=None,position=pos1,yaw=yaw1))
            transitions.append(dict(source=previous,target=target,macro=mid,progress=k,start_position=pos0,end_position=pos1,start_yaw=yaw0,end_yaw=yaw1,type=kind))
            previous=target
    for n,data in nodes.items():
        check();p=data['position']
        for y in yaws:
            if data.get('can_wait',False):macro('WAIT',nodal[n,y],nodal[n,y],1,p,p,y,y)
            for yy in yaws:
                check()
                d=abs(angle_delta(y,yy))
                if y != yy and vehicle.profile.turn_seconds>0:
                    if d == 0:
                        d = abs(shortest_signed_arc(y, yy))
                    duration=turn_ticks(d,vehicle.profile.turn_seconds,dt)
                    macro('TURN',nodal[n,y],nodal[n,yy],duration,p,p,y,yy)
            for other in edges.get(n,[]):
                check()
                q=nodes[other]['position']
                if math.dist(p,q)<=1e-10:raise ValueError('zero-length graph edge')
                if not segment_free(instance,vehicle,p,q):raise ValueError('blocked graph edge')
                heading=math.atan2(q[1]-p[1],q[0]-p[0])
                if vehicle.profile.motion=='differential' and abs(angle_delta(y,heading))>1e-10:continue
                duration=travel_ticks(p,q,vehicle.profile.speed,dt)
                macro('MOVE',nodal[n,y],nodal[other,y],duration,p,q,y,y)
    expected_endpoints=endpoint_positions(instance,vehicle)
    for ref,n in graph['endpoints'].items():
        check()
        if n not in nodes:raise ValueError('unknown endpoint node '+ref)
        if ref not in expected_endpoints or math.dist(nodes[n]['position'],expected_endpoints[ref])>instance.spatial_config.tolerance:raise ValueError('endpoint position differs from instance '+ref)
    start_ref='initial:'+vehicle.id
    if start_ref not in graph['endpoints']:raise ValueError('initial endpoint missing')
    return dict(pruned_by_horizon=beyond_horizon,states=states,nodal=nodal,transitions=transitions,macros=macros,initial=nodal[graph['endpoints'][start_ref],vehicle.initial_yaw],yaws=yaws)


def conflict(a,b,radius,tolerance):
    """Minimum relative linear distance over the closed unit time interval."""
    p=[a['start_position'][i]-b['start_position'][i] for i in range(2)]
    d=[a['end_position'][i]-a['start_position'][i]-b['end_position'][i]+b['start_position'][i] for i in range(2)]
    norm=sum(x*x for x in d);u=max(0.,min(1.,-sum(p[i]*d[i] for i in range(2))/norm)) if norm else 0.
    return sum((p[i]+u*d[i])**2 for i in range(2))<=(radius+tolerance)**2


def build_model(instance,graphs=None,*,max_build_seconds=None):
    if not instance.layout.source_dock_id or not instance.layout.sink_dock_id:raise ValueError('spatial source/sink docks required')
    deadline=time.monotonic()+(instance.spatial_config.max_search_seconds if max_build_seconds is None else max_build_seconds)
    def check():
        if time.monotonic()>=deadline:raise BuildBudgetExceeded('model', 'joint model build deadline')
    if graphs is None:
        graphs={v.id:build_graph(instance,v,deadline=deadline) for v in instance.vehicles}
    if not isinstance(graphs, dict) or set(graphs) != {v.id for v in instance.vehicles}:
        raise ValueError('explicit graphs must provide one graph per vehicle')
    for graph in graphs.values():
        if not isinstance(graph, dict):
            raise ValueError('vehicle graph must be an object')
        if graph.get('status') == 'BUDGET_EXHAUSTED':
            validate_graph_structure(graph)
            raise BuildBudgetExceeded('graph', '; '.join(graph.get('diagnostics', [])) or 'graph budget exhausted')
    check()
    built=handling_core(instance,fleet=True,spatial=True);m=built.model;H=instance.horizon
    automata={};positions={};steps={};move_cost=[]
    def bounded(items):
        for index, item in enumerate(items):
            if index % 32 == 0:
                check()
            yield item

    for v in instance.vehicles:
        check();a=expand_graph(instance,v,graphs[v.id],deadline);automata[v.id]=a
        if not a['transitions']:
            if not a['pruned_by_horizon']:
                raise ValueError('empty transition graph')
            # A well-formed graph with no usable transition cannot span H ticks.
            m.add(False)
        pos=[m.new_int_var(0,len(a['states'])-1,f'pos:{v.id}:{t}') for t in bounded(range(H+1))]
        tr=[m.new_int_var(0,max(0,len(a['transitions'])-1),f'transition:{v.id}:{t}') for t in bounded(range(H))]
        rows = []
        costs = []
        for index, transition in enumerate(bounded(a['transitions'])):
            rows.append((transition['source'], index, transition['target']))
            costs.append(int(transition['type'] != 'WAIT'))
        for t in range(H):
            check()
            m.add_allowed_assignments([pos[t],tr[t],pos[t+1]],rows)
            cost=m.new_bool_var(f'motion:{v.id}:{t}')
            if costs:
                m.add_element(tr[t], costs, cost)
            move_cost.append(cost)
        m.add(pos[0]==a['initial']);m.add_allowed_assignments([pos[-1]],[(n,) for n in a['nodal'].values()])
        for t in bounded(range(min(H,ticks(v.availability,instance.time_unit.seconds_per_tick))+1)):m.add(pos[t]==a['initial'])
        positions[v.id]=pos;steps[v.id]=tr
    for i,v in enumerate(instance.vehicles):
        for w in instance.vehicles[i+1:]:
            radius=v.profile.radius+v.profile.margin+w.profile.radius+w.profile.margin
            forbidden=[]
            for ai,a in enumerate(automata[v.id]['transitions']):
                check()
                for bi,b in enumerate(automata[w.id]['transitions']):
                    if bi % 32 == 0: check()
                    if conflict(a,b,radius,max(1e-8,instance.spatial_config.tolerance)):forbidden.append((ai,bi))
            for t in range(H):
                check()
                if forbidden:m.add_forbidden_assignments([steps[v.id][t],steps[w.id][t]],forbidden)
    def both(*cs):
        if all(isinstance(c,int) for c in cs):return int(all(cs))
        z=m.new_bool_var('and')
        for c in cs:m.add(z<=c)
        m.add(z>=sum(cs)-len(cs)+1);return z
    def active(s,e,t):
        left=m.new_bool_var('started');right=m.new_bool_var('unfinished')
        m.add(s<=t).only_enforce_if(left);m.add(s>t).only_enforce_if(left.Not())
        m.add(e>t).only_enforce_if(right);m.add(e<=t).only_enforce_if(right.Not())
        return both(left,right)
    def dock_states(v,dock):
        graph=graphs[v.id];a=automata[v.id];ref='dock:'+dock
        if ref not in graph['endpoints']:return []
        d=next(d for d in instance.docks if d.id==dock)
        return [sid for (n,y),sid in bounded(a['nodal'].items()) if n==graph['endpoints'][ref] and (d.yaw is None or within_yaw_tolerance(y,d.yaw,d.yaw_tolerance))]
    def at_time(v,when,allowed,presence):
        at=m.new_int_var(0,len(automata[v.id]['states'])-1,'at_event');m.add_element(when,positions[v.id],at)
        if allowed:m.add_allowed_assignments([at],[(n,) for n in allowed]).only_enforce_if(presence)
        else:m.add(presence==0)
    selection={};circuits={};jobs={j.id:j for j in instance.jobs}
    for mission in built.missions:
        check();zs=[]
        # Absorb all on-board waiting into the path-linked MOVE interval.
        m.add(mission['move'][0]==mission['load'][1]);m.add(mission['move'][1]==mission['unload'][0])
        for v in instance.vehicles:
            z=m.new_bool_var('carrier');selection[mission['id'],v.id]=z;zs.append(z)
            if jobs[mission['job']].load_class not in v.compatible_load_classes:m.add(z==0)
            m.add(mission['load'][0]>=ticks(v.availability,instance.time_unit.seconds_per_tick)).only_enforce_if(z)
            for interval,modes in [(mission['load'],mission['origins']),(mission['unload'],mission['destinations'])]:
                for x,dock in modes:
                    p=both(z,x);allowed=dock_states(v,dock)
                    at_time(v,interval[0],allowed,p);at_time(v,interval[1],allowed,p)
                    for t in range(H):
                        check()
                        on=both(p,active(*interval,t))
                        if allowed:
                            m.add_allowed_assignments([positions[v.id][t]],[(n,) for n in allowed]).only_enforce_if(on)
                            m.add(positions[v.id][t+1]==positions[v.id][t]).only_enforce_if(on)
                        else:m.add(on==0)
        m.add_exactly_one(zs)
    for v in instance.vehicles:
        check();zs=[selection[t['id'],v.id] for t in built.missions];idle,arcs=mission_circuit(m,zs);circuits[v.id]=(idle,arcs)
        intervals=[]
        for t,z in zip(built.missions,zs):
            size=m.new_int_var(0,H,'cargo_span');m.add(size==t['unload'][1]-t['load'][0]).only_enforce_if(z)
            intervals.append(m.new_optional_interval_var(t['load'][0],size,t['unload'][1],z,'cargo'))
        m.add_no_overlap(intervals)
        for pos in bounded(positions[v.id]):m.add(pos==automata[v.id]['initial']).only_enforce_if(idle)
        for (a,b),q in arcs.items():
            if a and b:m.add(built.missions[a-1]['unload'][1]<=built.missions[b-1]['load'][0]).only_enforce_if(q)
            if a and not b:
                last=built.missions[a-1]
                if v.terminal_parking_id:
                    ref='parking:'+v.terminal_parking_id;parking=next(p for p in instance.parking_slots if p.id==v.terminal_parking_id)
                    node=graphs[v.id]['endpoints'].get(ref)
                    allowed=[sid for (n,y),sid in bounded(automata[v.id]['nodal'].items()) if n==node and (parking.yaw is None or within_yaw_tolerance(y,parking.yaw,parking.yaw_tolerance))]
                    at_time(v,H,allowed,q)
                else:
                    for x,dock in last['destinations']:
                        for tick in range(H):
                            check()
                            finished=m.new_bool_var('last_unloaded');m.add(last['unload'][1]<=tick).only_enforce_if(finished);m.add(last['unload'][1]>tick).only_enforce_if(finished.Not())
                            on=both(q,x,finished);m.add(positions[v.id][tick+1]==positions[v.id][tick]).only_enforce_if(on)
    check()
    built.spatial=dict(graphs=graphs,automata=automata,positions=positions,steps=steps,selection=selection,circuits=circuits,movement=sum(move_cost))
    return built


def _extract(instance,built,solver):
    def extract(row):return {k:solver.value(v) if k in {'start','end'} and not isinstance(v,int) else v for k,v in row.items()}
    sp=built.spatial
    assignments=[dict(job_id=j.id,operation_id=o.id,machine_id=a.machine_id) for j in instance.jobs for o in j.operations for a in o.alternatives if solver.value(built.choices[o.id,a.machine_id])]
    carriers={t['id']:next(v.id for v in instance.vehicles if solver.value(sp['selection'][t['id'],v.id])) for t in built.missions}
    actions=[]
    for p,row in built.exports:
        if not solver.value(p):continue
        a=extract(row);vid=carriers.get(a.get('mission_id'));a['vehicle_id']=vid
        for field in ['origin','destination']:
            if a[field]['kind']=='abstract_carrier':a[field]=loc('vehicle',vid)
        a['resources']=[loc('vehicle',vid) if r['kind']=='abstract_carrier' else r for r in a['resources']];actions.append(a)
    sequences=[];timeline=[];segments=[]
    for v in instance.vehicles:
        idle,arcs=sp['circuits'][v.id];order=[];node=0
        if not solver.value(idle):
            while True:
                node=next(b for (a,b),p in arcs.items() if a==node and solver.value(p))
                if not node:break
                order.append(built.missions[node-1]['id'])
        sequences.append(dict(vehicle_id=v.id,mission_ids=order));cursor=0;where=initial(v)
        def entry(kind,start,end,origin,dest,mid=None,aid=None,loaded=False):
            row=dict(id=f'timeline:{len(timeline)}',vehicle_id=v.id,type=kind,start=start,end=end,origin=origin,destination=dest,mission_id=mid,action_id=aid,loaded=loaded);timeline.append(row);return row
        for mid in order:
            ma={a['type']:a for a in actions if a.get('mission_id')==mid};load=next(a for k,a in ma.items() if k in {'C','C_source'});unload=next(a for k,a in ma.items() if k in {'D','D_sink'});move=ma['MOVE']
            source=loc('dock',move['origin_dock_id']);dest=loc('dock',move['destination_dock_id'])
            available=ticks(v.availability,instance.time_unit.seconds_per_tick)
            if cursor<available:
                entry('WAIT',cursor,available,where,where);cursor=available
            entry('EMPTY_MOVE',cursor,load['start'],where,source,mid)
            entry(load['type'],load['start'],load['end'],source,source,mid,load['id'],False)
            entry('MOVE',move['start'],move['end'],source,dest,mid,move['id'],True)
            entry(unload['type'],unload['start'],unload['end'],dest,dest,mid,unload['id'],True)
            cursor=unload['end'];where=dest
        if order and v.terminal_parking_id:
            terminal=loc('parking',v.terminal_parking_id);entry('EMPTY_MOVE',cursor,instance.horizon,where,terminal);cursor=instance.horizon;where=terminal
        if cursor<instance.horizon:entry('WAIT',cursor,instance.horizon,where,where)
        # A zero-H suffix is not required: terminal state is still explicit.
        entries=[e for e in timeline if e['vehicle_id']==v.id];a=sp['automata'][v.id]
        t=0
        while t<instance.horizon:
            transition=a['transitions'][solver.value(sp['steps'][v.id][t])]
            if transition['progress']!=0:raise AssertionError('export starts mid-transit')
            macro=a['macros'][transition['macro']];duration=macro['duration'];end=t+duration
            e=next(e for e in entries if e['start']<=t<e['end'])
            if end>e['end']:raise AssertionError('physical transition crosses action boundary')
            moving=e['type'] in {'MOVE','EMPTY_MOVE'}
            kind=macro['type']
            if not moving:kind='WAIT' if e['type']=='WAIT' else 'SERVICE'
            elif kind=='MOVE':kind=e['type']
            aid=('timeline/'+e['id']) if e['type']=='EMPTY_MOVE' else e['action_id']
            jid=next((r['job_id'] for r in actions if r['id']==aid),None)
            segment=dict(vehicle_id=v.id,type=kind,start=t,end=end,start_position=macro['start_position'],end_position=macro['end_position'],start_yaw=macro['start_yaw'],end_yaw=macro['end_yaw'],action_id=aid,job_id=jid,loaded=e['loaded'])
            # Merge consecutive tick waits/services, but retain actual edge/turn durations.
            if segments and kind in {'WAIT','SERVICE'} and all(segments[-1].get(k)==segment.get(k) for k in ['vehicle_id','type','start_position','end_position','start_yaw','end_yaw','action_id','job_id','loaded']) and segments[-1]['end']==t:segments[-1]['end']=end
            else:segments.append(segment)
            t=end
    return actions,assignments,sequences,timeline,segments


def solve(instance,code_snapshot=None,*,graphs=None,root=None,max_build_seconds=None):
    instance=Instance.model_validate(instance.model_dump());digest=code_snapshot or build_snapshot();start=time.perf_counter()
    def empty(status,diagnostics,**extras):
        data=dict(instance_hash=instance.content_hash(),code_snapshot=digest,solver_version=ortools.__version__,method='joint_cp_sat',omitted_constraints=['full_arm_kinematics'],time_unit=instance.time_unit,horizon=instance.horizon,status=status,objective=None,best_bound=None,gap=None,runtime=0.,build_runtime=time.perf_counter()-start,seeds=instance.seeds,workers=instance.solver_config.workers,solver_config=instance.solver_config,assignments=[],actions=[],resource_reservations=[],terminal_states=[],converted_data=[],model_statistics={},diagnostics=diagnostics,solver_invoked=False,metadata=dict(scope='joint production/services/finite graph paths; disk geometry; fixed horizon'))
        data.update(extras);return SpatialSolution(**data)
    try:built=build_model(instance,graphs,max_build_seconds=max_build_seconds)
    except BuildBudgetExceeded as exc:
        return empty('UNKNOWN', ['BUDGET_EXHAUSTED: '+str(exc)],
                     metadata=dict(scope='finite graph and model construction', stage=exc.stage,
                                   retryable=True, reason='BUDGET_EXHAUSTED',
                                   budget=dict(max_nodes=instance.spatial_config.max_nodes,
                                               build_seconds=(instance.spatial_config.max_search_seconds
                                                              if max_build_seconds is None else max_build_seconds))))
    except (ValueError,OverflowError,TypeError,KeyError) as exc:return empty('MODEL_INVALID',[type(exc).__name__+': '+str(exc)])
    build_runtime=time.perf_counter()-start
    def search(objective):
        solver=cp_model.CpSolver();solver.parameters.max_time_in_seconds=instance.solver_config.max_time_seconds;solver.parameters.num_search_workers=instance.solver_config.workers;solver.parameters.random_seed=instance.solver_config.random_seed
        outcome=budgeted_solve(solver,built.model,root=root);status=solver.status_name(outcome.status);inc=status in {'OPTIMAL','FEASIBLE'}
        value=solver.value(objective) if inc else None;bound=solver.best_objective_bound if outcome.invoked and status in {'OPTIMAL','FEASIBLE','UNKNOWN'} else None
        info=dict(status=status,objective=value,best_bound=bound,gap=max(0.,value-bound)/max(1,abs(value)) if inc else None,runtime=solver.wall_time if outcome.invoked else 0.,solver_invoked=outcome.invoked,effective_solver_time_limit=outcome.allowance_seconds)
        return solver,outcome,info
    solver,outcome,primary=search(built.makespan);passes=[primary];inc=primary['status'] in {'OPTIMAL','FEASIBLE'}
    metadata=dict(scope='joint production/services/finite graph paths; disk geometry; fixed horizon',graph_keys={k:g.get('cache_key','explicit_graph') for k,g in built.spatial['graphs'].items()},graphs=built.spatial['graphs'],orientation_states={k:a['yaws'] for k,a in built.spatial['automata'].items()},secondary_definition='MOVE + EMPTY_MOVE + TURN ticks; excludes WAIT/SERVICE',idle_policy='unused_stay_initial',bound_kind='cp_sat_joint')
    statistics=dict(variables=len(built.model.proto.variables),constraints=len(built.model.proto.constraints))
    if not inc:
        return empty(primary['status'],built.diagnostics+([outcome.reason] if outcome.reason else [])+['Result applies only to declared graph, orientations and horizon.'],best_bound=primary['best_bound'],runtime=primary['runtime'],build_runtime=build_runtime,solver_invoked=primary['solver_invoked'],effective_solver_time_limit=primary['effective_solver_time_limit'],optimization_passes=passes,model_statistics=statistics,metadata=metadata)
    built.model.add(built.makespan==primary['objective']);built.model.minimize(built.spatial['movement'])
    secondary,out2,second=search(built.spatial['movement']);passes.append(second)
    if second['status'] in {'OPTIMAL','FEASIBLE'}:solver=secondary
    actions,assignments,sequences,timeline,segments=_extract(instance,built,solver)
    return assemble(instance,actions,assignments,sequences,timeline,segments,code_snapshot=digest,solver_version=ortools.__version__,method='joint_cp_sat',status=primary['status'],objective=primary['objective'],best_bound=primary['best_bound'],gap=primary['gap'],runtime=sum(p['runtime'] for p in passes),build_runtime=build_runtime,solver_invoked=primary['solver_invoked'],effective_solver_time_limit=primary['effective_solver_time_limit'],optimization_passes=passes,lexicographic_optimal=all(p['status']=='OPTIMAL' for p in passes),metadata=metadata,model_statistics=statistics,diagnostics=built.diagnostics)
