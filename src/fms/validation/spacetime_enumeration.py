"""Independent exhaustive joint production/movement oracle for tiny instances.

One or two jobs (two jobs at most), each with one operation (including
alternatives), and one or two unit-capacity vehicles.
This deliberately bounded oracle is not the general scheduler. Graphs are data;
no CP builder, scheduling constraints, or route search is imported. A budget or
unsupported feature NEVER yields an optimality/infeasibility certificate.
"""
import itertools
import math
import time
from fractions import Fraction
from fms.validation.yaw import within_yaw_tolerance, shortest_signed_arc


def _ceil(value, unit):
    ratio=Fraction(str(value))/Fraction(str(unit))
    whole,remainder=divmod(ratio.numerator,ratio.denominator)
    return whole+bool(remainder)


def _motion_ticks(a,b,speed,unit):
    # Independent binary search over exact squared decimal-input distances.
    # No floating square root or rounded intermediate travel time is used.
    offsets=[Fraction(str(y))-Fraction(str(x)) for x,y in zip(a,b)]
    step=Fraction(str(speed))*Fraction(str(unit))
    squared=sum(d*d for d in offsets)
    lo=0;hi=_ceil(sum(abs(d) for d in offsets),step)
    while lo<hi:
        mid=(lo+hi)//2
        if (mid*step)**2>=squared:hi=mid
        else:lo=mid+1
    return lo


def _rotation_ticks(angle,seconds,unit):
    ratio=Fraction(str(angle))*Fraction(str(seconds))/(Fraction(str(math.pi/2))*Fraction(str(unit)))
    whole,remainder=divmod(ratio.numerator,ratio.denominator)
    return whole+bool(remainder)


def _fixed_layout_issues(instance):
    """Independent preconditions for the declared fixed disk/rectangle layout."""
    issues=[];tol=max(1e-8,instance.spatial_config.tolerance)
    solids=[*instance.machines,*instance.arms,*instance.buffers]
    def point_box(point,box):
        return math.hypot(*[max(box.minimum[k]-point[k],0.,point[k]-box.maximum[k]) for k in range(2)])
    for body in solids:
        x,y=body.position
        if not (body.radius+tol<x<instance.layout.width-body.radius-tol and body.radius+tol<y<instance.layout.height-body.radius-tol):
            issues.append('fixed solid touches/crosses boundary: '+body.id)
        for obstacle in instance.obstacles:
            if point_box(body.position,obstacle)<=body.radius+tol:issues.append('fixed solid intersects obstacle: '+body.id+'/'+obstacle.id)
    for a,b in itertools.combinations(solids,2):
        if math.dist(a.position,b.position)<=a.radius+b.radius+tol:issues.append('fixed solids overlap/touch: '+a.id+'/'+b.id)
    for obstacle in instance.obstacles:
        if any(not 0<=obstacle.minimum[k]<obstacle.maximum[k]<=limit for k,limit in enumerate((instance.layout.width,instance.layout.height))):issues.append('obstacle outside layout: '+obstacle.id)
    for a,b in itertools.combinations(instance.obstacles,2):
        gaps=[max(a.minimum[k]-b.maximum[k],b.minimum[k]-a.maximum[k],0.) for k in range(2)]
        if math.hypot(*gaps)<=tol:issues.append('obstacles overlap/touch: '+a.id+'/'+b.id)
    parking={p.id:p for p in instance.parking_slots}
    for v in instance.vehicles:
        if v.profile.motion=='differential' and v.profile.turn_seconds<=0:issues.append('invalid differential turn duration: '+v.id)
        if v.terminal_parking_id:
            p=parking.get(v.terminal_parking_id)
            if p is None or p.radius<v.profile.radius+v.profile.margin:issues.append('terminal parking missing or too small: '+v.id)
    return issues


def _delta(a,b):
    # Both discrete models use the same represented headings and real angular period.
    return shortest_signed_arc(a,b)


def _distance_point(p,a,b):
    d=[b[k]-a[k] for k in range(2)];den=sum(x*x for x in d)
    u=max(0,min(1,sum((p[k]-a[k])*d[k] for k in range(2))/den)) if den else 0
    return math.dist(p,[a[k]+u*d[k] for k in range(2)])


def _intersect(a,b,c,d):
    def cross(p,q,r):return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    def on(p,q,r):return min(p[0],q[0])<=r[0]<=max(p[0],q[0]) and min(p[1],q[1])<=r[1]<=max(p[1],q[1])
    x,y,z,w=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
    return x*y<0 and z*w<0 or x==0 and on(a,b,c) or y==0 and on(a,b,d) or z==0 and on(c,d,a) or w==0 and on(c,d,b)


def _clear(instance,v,a,b):
    radius=v.profile.radius+v.profile.margin+max(1e-8,instance.spatial_config.tolerance)
    if any(min(p[0],p[1],instance.layout.width-p[0],instance.layout.height-p[1])<=radius for p in (a,b)):return False
    if any(_distance_point(body.position,a,b)<=radius+body.radius for body in [*instance.machines,*instance.arms,*instance.buffers]):return False
    for o in instance.obstacles:
        lo,hi=o.minimum,o.maximum
        if any(lo[0]<=p[0]<=hi[0] and lo[1]<=p[1]<=hi[1] for p in (a,b)):return False
        corners=[lo,[hi[0],lo[1]],hi,[lo[0],hi[1]]]
        for c,d in zip(corners,corners[1:]+corners[:1]):
            if _intersect(a,b,c,d) or min(_distance_point(a,c,d),_distance_point(b,c,d),_distance_point(c,a,b),_distance_point(d,a,b))<=radius:return False
    return True


def _separated(a,b,c,d,distance):
    # Exact minimum of squared relative linear displacement over the unit tick.
    r=[a[k]-c[k] for k in range(2)]
    u=[b[k]-a[k]-d[k]+c[k] for k in range(2)]
    den=sum(x*x for x in u)
    t=max(0,min(1,-sum(r[k]*u[k] for k in range(2))/den)) if den else 0
    return sum((r[k]+t*u[k])**2 for k in range(2))>distance**2


def _automaton(instance,v,g,deadline,max_states):
    if g.get('status')!='OK':raise ValueError('graph is not complete/OK')
    nodes=g['nodes']; endpoints=g['endpoints']; edges=g['edges']
    for name,row in nodes.items():
        pos=row.get('position',[])
        if len(pos)!=2 or any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in pos):raise ValueError('graph position must be finite 2D: '+name)
    if any(a not in nodes or any(b not in nodes for b in bs) for a,bs in edges.items()):raise ValueError('graph adjacency refers to unknown node')
    expected={'initial:'+v.id:v.initial_position,**{'dock:'+d.id:d.position for d in instance.docks},**{'parking:'+p.id:p.position for p in instance.parking_slots}}
    for ref,node in endpoints.items():
        if ref not in expected or node not in nodes or math.dist(nodes[node]['position'],expected[ref])>instance.spatial_config.tolerance:raise ValueError('graph endpoint does not match physical location: '+ref)
    differential=v.profile.motion=='differential'
    if differential and v.profile.turn_seconds<=0:raise ValueError('positive differential turn duration required')
    locations=[*instance.docks,*instance.parking_slots]
    for kind,items in [('dock',instance.docks),('parking',instance.parking_slots)]:
        for location in items:
            ref=kind+':'+location.id
            if ref not in endpoints or math.dist(nodes[endpoints[ref]]['position'],location.position)>1e-9:
                raise ValueError('graph endpoint does not match physical location: '+ref)
    # Keep represented service headings unchanged, especially at zero tolerance.
    headings={v.initial_yaw}
    headings.update(location.yaw for location in locations if location.yaw is not None)
    if differential:
        headings.update(math.atan2(nodes[b]['position'][1]-nodes[a]['position'][1],
                                   nodes[b]['position'][0]-nodes[a]['position'][0])
                        for a,neighbors in edges.items() for b in neighbors)
    headings=sorted(headings)
    positions=[];angles=[];names=[];adj=[];base={}
    def state(position,heading,name):
        if len(positions)>=max_states or time.monotonic()>deadline:raise TimeoutError('automaton budget')
        i=len(positions);positions.append(tuple(position));angles.append(heading);names.append(name);adj.append([]);return i
    for n,row in nodes.items():
        if not _clear(instance,v,row['position'],row['position']):raise ValueError('graph contains blocked node')
        for h in headings:base[n,h]=state(row['position'],h,n)
    pruned_by_horizon=False
    def chain(a,b,duration,motion):
        nonlocal pruned_by_horizon
        if duration > instance.horizon:
            pruned_by_horizon=True
            return
        previous=a
        for k in range(1,duration+1):
            u=k/duration
            pos=[positions[a][j]+u*(positions[b][j]-positions[a][j]) for j in range(2)]
            angle=angles[a]+u*_delta(angles[a],angles[b])
            target=b if k==duration else state(pos,angle,None)
            adj[previous].append((target,motion));previous=target
    unit=instance.time_unit.seconds_per_tick
    for n,row in nodes.items():
        for h in headings:
            a=base[n,h]
            if row.get('can_wait',False):adj[a].append((a,0))
            if v.profile.turn_seconds > 0:
                for h2 in headings:
                    if h!=h2:chain(a,base[n,h2],max(1,_rotation_ticks(abs(_delta(h,h2)),v.profile.turn_seconds,unit)),1)
            for dest in edges.get(n,[]):
                p,q=row['position'],nodes[dest]['position']
                if math.dist(p,q)<=1e-10:raise ValueError('graph edge below supported resolution')
                if not _clear(instance,v,p,q):raise ValueError('graph contains blocked edge')
                direction=math.atan2(q[1]-p[1],q[0]-p[0])
                if differential and abs(_delta(h,direction))>1e-10:continue
                duration=max(1,_motion_ticks(p,q,v.profile.speed,unit))
                chain(a,base[dest,h],duration,1)
    if not any(adj) and not pruned_by_horizon:raise ValueError('empty graph transition relation')
    initial=endpoints['initial:'+v.id]
    if math.dist(nodes[initial]['position'],v.initial_position)>1e-9:raise ValueError('initial graph position mismatch')
    return dict(positions=positions,angles=angles,names=names,adj=adj,base=base,endpoints=endpoints,initial=base[initial,v.initial_yaw])


def _job_table(instance,job,alternative,unit,docks,buffers,machines,single):
    """Per-stage (arm, ticks) service modes of one job on one machine alternative."""
    m=machines[alternative.machine_id];bi=buffers[m.in_buffer];bo=buffers[m.out_buffer];dock=docks[m.dock]
    source=docks[instance.layout.source_dock_id];sink=docks[instance.layout.sink_dock_id]
    points=[(instance.layout.source,source.position),(dock.position,bi.position),(bi.position,m.position),None,(m.position,bo.position),(bo.position,dock.position),(sink.position,instance.layout.sink)]
    stages=[]
    for stage in range(7):
        if stage==3:stages.append([(-1,_ceil(alternative.duration,unit))]);continue
        eligible=set()
        for index,arm in enumerate(instance.arms):
            allowed=arm.serves_source if stage==0 else arm.serves_sink if stage==6 else m.id in arm.compatible_machines
            # The declared spatial arm profile requires the entire circular
            # workspace to be clear of rectangular obstacles. Compute the
            # center-to-box distance independently of the scheduler filter.
            workspace_clear=all(math.hypot(*[max(o.minimum[k]-arm.position[k],0.,arm.position[k]-o.maximum[k]) for k in range(2)])>arm.reach+instance.spatial_config.tolerance for o in instance.obstacles)
            if allowed and workspace_clear and all(math.dist(arm.position,p)<=arm.reach+1e-9 for p in points[stage]):
                # With one job no arm can be contended, so only durations matter.
                eligible.add((-1 if single else index,_ceil(arm.service_duration,unit)))
        if not eligible:return None
        stages.append(sorted(eligible))
    return dict(machine=m,dock=dock,stages=stages,inb=bi.id,outb=bo.id,
                capacity={bi.id:bi.capacity,bo.id:bo.capacity},
                locations=[source,dock,None,None,None,dock,sink])


def enumerate_joint(instance,graphs,*,max_seconds=10.,max_states=300000,max_transitions=3000000):
    """Return exact lexicographic optimum only after all finite states explored.

    Supports one or two jobs (one operation each, alternatives selected
    jointly) and one or two unit-capacity vehicles. Stage service starts of
    every job and every vehicle transition are selected jointly at each tick.
    Jobs share machines (capacity 1 plus calendar), arms (one stage at a time),
    finite IN/OUT buffers and vehicles (one piece at a time). Empty
    repositioning is allowed during services, and waits may delay every stage.
    Vehicles occupy geometry through the common horizon.
    """
    started=time.monotonic();deadline=started+max_seconds
    result=dict(status='UNKNOWN',exhaustive=False,objective=None,secondary_objective=None,
                states=0,transitions=0,scope='one or two jobs (two jobs at most), one operation each; one or two unit vehicles; supplied finite graphs and horizon',
                idle_policy='unused_stay_initial',final_policy='last_unload_or_configured_parking',diagnostics=[])
    def done():result['runtime']=time.monotonic()-started;return result
    if max_seconds<=0 or max_states<=0 or max_transitions<=0:
        result['diagnostics']=['enumeration budget exhausted'];return done()
    try:
        instance=type(instance).model_validate(instance.model_dump())
        issues=_fixed_layout_issues(instance)
    except (ValueError,TypeError,AttributeError) as exc:
        result.update(status='MODEL_INVALID',diagnostics=['instance domain invalid: '+str(exc)]);return done()
    if issues:
        result.update(status='MODEL_INVALID',diagnostics=issues);return done()
    if not 1<=len(instance.jobs)<=2 or any(len(j.operations)!=1 for j in instance.jobs) or not 1<=len(instance.vehicles)<=2:
        result.update(status='UNSUPPORTED_FEATURE',diagnostics=['tiny oracle requires one or two jobs with one operation each and one or two vehicles']);return done()
    vs=instance.vehicles;jobs=instance.jobs;unit=instance.time_unit.seconds_per_tick;single=len(jobs)==1
    try:
        autos=[_automaton(instance,v,graphs[v.id],deadline,max_states) for v in vs]
    except TimeoutError as e:result['diagnostics']=[str(e)];return done()
    except (ValueError,KeyError,TypeError,OverflowError) as e:result.update(status='UNSUPPORTED_FEATURE',diagnostics=[str(e)]);return done()
    docks={x.id:x for x in instance.docks};buffers={x.id:x for x in instance.buffers};machines={x.id:x for x in instance.machines}
    source=instance.layout.source_dock_id;sink=instance.layout.sink_dock_id
    if source not in docks or sink not in docks:
        result.update(status='UNSUPPORTED_FEATURE',diagnostics=['explicit source and sink docks required']);return done()
    compatible=[[i for i,v in enumerate(vs) if job.load_class in v.compatible_load_classes] for job in jobs]
    anyjob=set().union(*compatible)
    releases=[_ceil(job.release,unit) for job in jobs];availability=[_ceil(v.availability,unit) for v in vs]
    tolerance=max(1e-8,instance.spatial_config.tolerance)
    threshold=sum(v.profile.radius+v.profile.margin for v in vs)+tolerance
    initial=tuple(a['initial'] for a in autos)
    def at(vehicle,s,loc):
        a=autos[vehicle];node=a['endpoints'].get(('dock:' if loc.id in docks else 'parking:')+loc.id)
        return a['names'][s]==node and (loc.yaw is None or within_yaw_tolerance(a['angles'][s],loc.yaw,loc.yaw_tolerance))
    def collision(old,new):
        return len(vs)>1 and not _separated(autos[0]['positions'][old[0]],autos[0]['positions'][new[0]],autos[1]['positions'][old[1]],autos[1]['positions'][new[1]],threshold)
    if collision(initial,initial):
        result.update(status='INFEASIBLE',exhaustive=True,diagnostics=['initial vehicles collide']);return done()
    joint_cache={}
    def joint_moves(positions,immobile):
        # Collision-filtered joint transitions: (next positions, motion cost, moved mask).
        key=(positions,immobile)
        if key not in joint_cache:
            options=[]
            for vi,a in enumerate(autos):
                s=positions[vi]
                # Immobilization is a constraint on an existing transition,
                # never permission to invent a WAIT.
                options.append([move for move in a['adj'][s] if move==(s,0)] if immobile>>vi&1 else a['adj'][s])
            rows=[]
            for moves in itertools.product(*options):
                nxt=tuple(move[0] for move in moves)
                if collision(positions,nxt):continue
                rows.append((nxt,sum(move[1] for move in moves),sum(1<<vi for vi,move in enumerate(moves) if move[1])))
            joint_cache[key]=rows
        return joint_cache[key]
    parking={p.id:p for p in instance.parking_slots}
    optimum=None;best=None
    for combo in itertools.product(*[job.operations[0].alternatives for job in jobs]):
        tables=[_job_table(instance,job,alternative,unit,docks,buffers,machines,single) for job,alternative in zip(jobs,combo)]
        if any(t is None for t in tables):continue
        # Exact symmetry reduction: identical jobs on identical modes are interchangeable.
        symmetric=len(jobs)==2 and tables[0]==tables[1] and releases[0]==releases[1] and compatible[0]==compatible[1]
        # Masks preserve the contract that a vehicle never assigned a mission
        # stays at its initial state for the entire horizon. Prepositioning a
        # vehicle later assigned a mission remains legal. Unloaded/departed
        # masks track movement since each carrier's latest unload. A
        # subsequent load legitimately clears that departure history; after
        # its final unload a no-parking carrier must stay at that pose.
        # Per job: (stage, remaining, carrier, arm).
        states={(((0,0,-1,-1),)*len(jobs),initial,-1,0,0,0,0):0}
        for tick in range(instance.horizon):
            result['states']+=len(states)
            if result['states']>max_states or time.monotonic()>deadline:
                result['diagnostics']=['joint state/time budget exhausted'];return done()
            future={}
            for (js,positions,completion,used,moved,unloaded,departed),movement in states.items():
                per_job=[]
                for j,(stage,remaining,carrier,arm) in enumerate(js):
                    table=tables[j];choices=[(remaining,carrier,arm,False)]
                    if remaining==0 and stage<7 and (stage!=0 or tick>=releases[j]):
                        carriers=compatible[j] if stage in (0,5) else [carrier]
                        for cv in carriers:
                            if stage in (0,1,5,6):
                                if cv<0 or tick<availability[cv] or not at(cv,positions[cv],table['locations'][stage]):continue
                            for a,duration in table['stages'][stage]:choices.append((duration,cv,a,True))
                    per_job.append(choices)
                for picked in itertools.product(*per_job):
                    machines_used=set();arms_used=set();carriers_used=set();load={};immobile=0;ok=True
                    for j,(active,cv,a,starting) in enumerate(picked):
                        stage=js[j][0];table=tables[j]
                        if stage in (3,4) or stage==2 and active>0:
                            m=table['machine']
                            if m.id in machines_used or any(w.start<tick+1 and tick<w.end for w in m.calendar):ok=False;break
                            machines_used.add(m.id)
                        if active>0 and stage!=3 and a>=0:
                            if a in arms_used:ok=False;break
                            arms_used.add(a)
                        for b in ([table['inb']] if stage==2 or stage==1 and active>0 else [])+([table['outb']] if stage==5 or stage==4 and active>0 else []):
                            load[b]=load.get(b,0)+1
                            if load[b]>table['capacity'][b]:ok=False
                        if cv>=0:
                            if cv in carriers_used:ok=False;break
                            carriers_used.add(cv)
                        if active>0 and stage in (0,1,5,6):immobile|=1<<cv
                    if not ok:continue
                    for vi in range(len(vs)):
                        if tick<availability[vi] or vi not in anyjob:immobile|=1<<vi
                    newjs=[];end=completion;cleared=0;finished=0
                    for j,(active,cv,a,starting) in enumerate(picked):
                        stage=js[j][0];newstage=stage;newcarrier=cv
                        if starting and stage in (0,5):cleared|=1<<cv
                        if active==1:
                            newstage+=1
                            if stage in (1,6):newcarrier=-1;finished|=1<<cv
                            if stage==6:end=max(end,tick+1)
                        newremaining=max(0,active-1)
                        newjs.append((newstage,newremaining,newcarrier,a if newremaining else -1))
                    newjs=tuple(sorted(newjs)) if symmetric else tuple(newjs)
                    newused=used|cleared;base_unloaded=unloaded&~cleared;base_departed=departed&~cleared
                    for nxt,cost,mask in joint_moves(positions,immobile):
                        result['transitions']+=1
                        if result['transitions']>max_transitions or (result['transitions']%2048==0 and time.monotonic()>deadline):
                            result['diagnostics']=['joint transition/time budget exhausted'];return done()
                        newdeparted=(base_departed|mask&base_unloaded)&~finished
                        key=(newjs,nxt,end,newused,(moved|mask)&~newused,base_unloaded|finished,newdeparted)
                        total=movement+cost
                        if total<future.get(key,math.inf):future[key]=total
            states=future
            if not states:break
        for (js,positions,completion,used,moved,unloaded,departed),movement in states.items():
            if any(stage!=7 or remaining for stage,remaining,_,_ in js):continue
            if moved & ~used:continue
            if any(used & (1<<vi) and not v.terminal_parking_id and departed & (1<<vi) for vi,v in enumerate(vs)):continue
            if any(used & (1<<vi) and v.terminal_parking_id and not at(vi,positions[vi],parking[v.terminal_parking_id]) for vi,v in enumerate(vs)):continue
            score=(completion,movement)
            if optimum is None or score<optimum:optimum=score;best=[t['machine'].id for t in tables]
    result.update(exhaustive=True,status='OPTIMAL' if optimum is not None else 'INFEASIBLE',
                  objective=optimum[0] if optimum else None,secondary_objective=optimum[1] if optimum else None,
                  best_machine=best[0] if best else None,best_machines=best)
    return done()
