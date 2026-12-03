"""Independent continuous disk certificate for exported trajectories.

This module deliberately imports neither routing nor scheduling. Linear motion
is checked analytically, including closed interval endpoints; no sampled-time
collision argument is used. A geometry certificate alone is not an FMS plan
certificate. Metres, radians and instance seconds_per_tick define the units.
"""
from bisect import bisect_right
from collections import defaultdict
from heapq import heappop, heappush, merge
import hashlib
import json
from math import atan2, cos, dist, hypot, isfinite, pi, sin
from fractions import Fraction

from fms.validation.yaw import shortest_signed_arc, within_yaw_tolerance

TOL = 1e-8


def _raw(value):
    return value.model_dump() if hasattr(value, 'model_dump') else value


def _angle(x):
    return atan2(sin(x), cos(x))


def _angle_delta(target, origin):
    """Signed short arc between two finite absolute headings."""
    return shortest_signed_arc(origin, target)


def _interpolate_angle(origin, target, fraction):
    """Interpolate on the short arc without adding to a huge raw angle."""
    start, end = _angle(origin), _angle(target)
    if fraction == 0:
        return start
    if fraction == 1:
        return end
    return _angle(start + fraction * shortest_signed_arc(origin, target))


def _point_segment(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    q = dx*dx+dy*dy
    u = 0 if q == 0 else max(0, min(1, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/q))
    return hypot(p[0]-a[0]-u*dx, p[1]-a[1]-u*dy)


def _cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _segments_distance(a, b, c, d):
    # Collinear cases are handled by point-to-segment distances, so the strict
    # crossing test cannot mistake disjoint collinear segments for a crossing.
    if _cross(a,b,c)*_cross(a,b,d) < 0 and _cross(c,d,a)*_cross(c,d,b) < 0:
        return 0.0
    return min(_point_segment(a,c,d), _point_segment(b,c,d),
               _point_segment(c,a,b), _point_segment(d,a,b))


def _rectangle_distance(a, b, minimum, maximum):
    x0,y0=minimum; x1,y1=maximum
    if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in (a,b)):
        return 0.0
    corners=((x0,y0),(x1,y0),(x1,y1),(x0,y1))
    return min(_segments_distance(a,b,corners[k],corners[(k+1)%4]) for k in range(4))


def _rectangle_witness(a,b,minimum,maximum):
    """Parameter of minimum segment/AABB separation, independently analytic."""
    dx,dy=b[0]-a[0],b[1]-a[1];norm=dx*dx+dy*dy
    candidates=[0.,1.]
    for x in (minimum[0],maximum[0]):
        for y in (minimum[1],maximum[1]):
            if norm:candidates.append(max(0.,min(1.,((x-a[0])*dx+(y-a[1])*dy)/norm)))
    for axis,difference in enumerate((dx,dy)):
        if difference:
            for boundary in (minimum[axis],maximum[axis]):
                u=(boundary-a[axis])/difference
                if 0<=u<=1:candidates.append(u)
    def separation(u):
        p=(a[0]+u*dx,a[1]+u*dy)
        return hypot(max(minimum[0]-p[0],0,p[0]-maximum[0]),max(minimum[1]-p[1],0,p[1]-maximum[1]))
    return min(candidates,key=lambda u:(separation(u),u))


def _position(segment, t):
    if t == segment['start']:
        return segment['start_position']
    if t == segment['end']:
        return segment['end_position']
    u = (t - segment['start']) / (segment['end'] - segment['start'])
    return tuple((1 - u) * a + u * b for a, b in zip(segment['start_position'], segment['end_position']))


def _closest(a, b, lo, hi):
    start_a, start_b = _position(a, lo), _position(b, lo)
    x0, y0 = start_a[0] - start_b[0], start_a[1] - start_b[1]
    if lo == hi:
        return hypot(x0, y0), lo
    end_a, end_b = _position(a, hi), _position(b, hi)
    x1, y1 = end_a[0] - end_b[0], end_a[1] - end_b[1]
    scale = max(abs(x0), abs(y0), abs(x1), abs(y1))
    if scale == 0:
        return 0., lo

    # Relative position is affine on [lo, hi]. Project zero onto the segment
    # joining the relative endpoint positions, without dividing by time.
    x, y = x0 / scale, y0 / scale
    dx, dy = x1 / scale - x, y1 / scale - y
    norm = dx * dx + dy * dy
    fraction = 0. if norm == 0 else max(0., min(1., -(x * dx + y * dy) / norm))
    distance = hypot((1 - fraction) * x0 + fraction * x1,
                     (1 - fraction) * y0 + fraction * y1)
    return distance, lo + fraction * (hi - lo)


def _overlapping_segment_pairs(left, right):
    """Yield each closed temporal intersection of two start-sorted lists."""
    def starts(segments, side):
        for index, segment in enumerate(segments):
            yield segment['start'], side, index, segment

    active = [{}, {}]
    ends = [[], []]
    for start, side, index, segment in merge(starts(left, 0), starts(right, 1)):
        for expiry, table in zip(ends, active):
            while expiry and expiry[0][0] < start:
                _, finished = heappop(expiry)
                del table[finished]
        for other in active[1 - side].values():
            yield (segment, other) if side == 0 else (other, segment)
        active[side][index] = segment
        heappush(ends[side], (segment['end'], index))


def verify(instance, trajectories, *, plan=None, trace=None, check_terminal=True):
    """Return continuous geometric/kinematic validation and concrete witnesses.

    Optional plan/trace links add service and action consistency. They do not
    replace independent temporal verification or discrete-event replay.
    Internal checkpoint callers may defer terminal parking with check_terminal=False:
    a retained intermediate footprint is not the completed lot's terminal state.
    This option never comes from trajectory data, and leaves continuous physical
    checks and full-horizon coverage intact. Complete-plan callers use the default.
    """
    raw=_raw(trajectories); diagnostics=[]
    def fail(code, detail, segment=None, resource=None, timestamp=None, **extra):
        segment=segment or {}
        diagnostics.append(dict(code=code, detail=detail,
            action_id=segment.get('action_id') or 'trajectory',
            vehicle_id=segment.get('vehicle_id'), resource_id=resource or segment.get('vehicle_id') or 'trajectory',
            timestamp=segment.get('start',0) if timestamp is None else timestamp, **extra))
    def result():
        return dict(valid=not diagnostics, geometry_validated=not diagnostics,
                    scope='continuous_circumscribed_disks_only' if check_terminal else 'continuous_retained_prefix_disks_only',
                    terminal_policy_checked=check_terminal, diagnostics=diagnostics, violations=diagnostics)
    if type(check_terminal) is not bool:
        fail('FORMAT','check_terminal must be an explicit boolean'); return result()
    if not isinstance(raw,dict):
        fail('FORMAT','trajectory must be an object'); return result()
    if raw.get('instance_hash') != instance.content_hash():
        fail('INSTANCE_HASH','trajectory instance hash differs')
    if not isinstance(raw.get('code_snapshot'),str) or not raw['code_snapshot']:
        fail('PROVENANCE','code snapshot identifier required')
    horizon=raw.get('horizon')
    if isinstance(horizon,bool) or not isinstance(horizon,(float,int)) or not isfinite(horizon) or horizon <= 0:
        fail('HORIZON','finite positive common horizon required'); return result()
    if horizon > instance.horizon+TOL:
        fail('HORIZON','trajectory exceeds instance horizon')
    segments=raw.get('segments')
    if not isinstance(segments,list):
        fail('FORMAT','segments must be a list'); return result()
    vehicles={v.id:v for v in instance.vehicles}; groups=defaultdict(list)
    kinds={'MOVE','EMPTY_MOVE','TURN','WAIT','SERVICE'}
    for index, supplied in enumerate(segments):
        s=_raw(supplied)
        if not isinstance(s,dict):
            fail('FORMAT',f'segment {index} must be an object'); continue
        try:
            numeric=[s['start'],s['end'],s['start_yaw'],s['end_yaw']]
            for key in ('start_position','end_position'):
                if not isinstance(s[key],(list,tuple)) or len(s[key])!=2:raise ValueError('position needs two coordinates')
                numeric.extend(s[key])
            if any(isinstance(x,bool) or not isinstance(x,(float,int)) or not isfinite(x) for x in numeric):raise ValueError('all numeric values must be finite')
            if s['vehicle_id'] not in vehicles:raise ValueError('unknown vehicle')
            if s['type'] not in kinds:raise ValueError('unknown segment type')
            if not isinstance(s['loaded'],bool):raise ValueError('loaded must be boolean')
            if s['end']<=s['start'] or s['start']<0 or s['end']>horizon+TOL:raise ValueError('positive interval within common horizon required')
        except (KeyError,TypeError,ValueError) as exc:
            fail('FORMAT',f'segment {index}: {exc}',s);continue
        groups[s['vehicle_id']].append(s)
    unit=instance.time_unit.seconds_per_tick
    # A configured distance tolerance expands collision exclusions; it never
    # grants clearance through a body. Pose continuity uses fixed numeric error.
    clearance_tolerance=max(TOL,getattr(getattr(instance,'spatial_config',None),'tolerance',TOL))
    solids=[(x.id,x.position,x.radius) for collection in (instance.machines,instance.arms,instance.buffers) for x in collection]
    for index,(sid,position,radius) in enumerate(solids):
        if min(position[0],position[1],instance.layout.width-position[0],instance.layout.height-position[1])<=radius+clearance_tolerance:
            fail('INVALID_GEOMETRY','fixed circular body touches or crosses border',resource=sid)
        for other,point,r in solids[index+1:]:
            if dist(position,point)<=radius+r+clearance_tolerance:
                fail('INVALID_GEOMETRY',f'fixed circular bodies intersect: {sid}, {other}',resource=sid)
        for obstacle in instance.obstacles:
            if _rectangle_distance(position,position,obstacle.minimum,obstacle.maximum)<=radius+clearance_tolerance:
                fail('INVALID_GEOMETRY',f'fixed body intersects obstacle {obstacle.id}',resource=sid)
    for index,obstacle in enumerate(instance.obstacles):
        # Walls may be supported on the layout boundary, unlike moving disks.
        if any(obstacle.minimum[k]<0 or obstacle.maximum[k]>(instance.layout.width,instance.layout.height)[k] for k in (0,1)):
            fail('INVALID_GEOMETRY','obstacle lies outside layout',resource=obstacle.id)
        for other in instance.obstacles[index+1:]:
            if all(obstacle.minimum[k]<=other.maximum[k]+clearance_tolerance and other.minimum[k]<=obstacle.maximum[k]+clearance_tolerance for k in (0,1)):
                fail('INVALID_GEOMETRY',f'fixed rectangles intersect: {obstacle.id}, {other.id}',resource=obstacle.id)
    for vid,vehicle in vehicles.items():
        ss=sorted(groups[vid],key=lambda s:(s['start'],s['end']))
        groups[vid]=ss
        if not ss:
            fail('COVERAGE','vehicle absent from common horizon',resource=vid);continue
        if abs(ss[0]['start'])>TOL or abs(ss[-1]['end']-horizon)>TOL:
            fail('COVERAGE','vehicle must cover entire common horizon',ss[0])
        if dist(ss[0]['start_position'],vehicle.initial_position)>TOL or abs(_angle_delta(ss[0]['start_yaw'],getattr(vehicle,'initial_yaw',0)))>TOL:
            fail('INITIAL_POSE','initial trajectory pose differs from vehicle',ss[0])
        radius=vehicle.profile.radius+vehicle.profile.margin
        if vehicle.profile.motion=='differential' and vehicle.profile.turn_seconds<=0:
            fail('INVALID_GEOMETRY','differential profile requires positive quarter-turn duration',ss[0])
        initial_ref=vehicle.initial_location_ref
        if initial_ref and initial_ref.kind=='parking':
            parking=next(p for p in instance.parking_slots if p.id==initial_ref.id)
            if dist(parking.position,vehicle.initial_position)+radius>parking.radius+TOL:
                fail('PARKING_FIT','mobile footprint does not fit initial parking',ss[0],parking.id)
        previous=None
        for s in ss:
            a,b=s['start_position'],s['end_position'];duration=(s['end']-s['start'])*unit
            displacement=dist(a,b); rotation=abs(_angle_delta(s['end_yaw'],s['start_yaw']))
            if previous and (abs(s['start']-previous['end'])>TOL or dist(a,previous['end_position'])>TOL or abs(_angle_delta(s['start_yaw'],previous['end_yaw']))>TOL):
                fail('CONTINUITY','gap, overlap or discontinuous pose',s)
            previous=s
            if s['start']*unit<vehicle.availability-TOL and (s['type']!='WAIT' or dist(a,vehicle.initial_position)>TOL or displacement>TOL or rotation>TOL):
                fail('AVAILABILITY','vehicle moves or serves before availability',s)
            if s['type'] in {'WAIT','TURN','SERVICE'} and displacement>TOL:
                fail('STATIONARY','wait, turn and service cannot translate',s)
            if s['type']=='WAIT' and not getattr(getattr(instance,'spatial_config',None),'allow_wait',True):
                allowed=[vehicle.initial_position]+[d.position for d in instance.docks]+[p.position for p in instance.parking_slots]
                if not any(dist(a,p)<=TOL for p in allowed):
                    fail('WAIT_PERMISSION','waiting disabled except at exact service, parking or initial endpoints',s)
            if s['type'] in {'WAIT','SERVICE','MOVE','EMPTY_MOVE'} and rotation>TOL:
                fail('YAW','rotation requires explicit TURN segment',s)
            if displacement>vehicle.profile.speed*duration+TOL:
                fail('SPEED','translation exceeds profile speed',s)
            if s['type']=='MOVE' and not s['loaded'] or s['type']=='EMPTY_MOVE' and s['loaded']:
                fail('LOAD','movement type and load disagree',s)
            if rotation>TOL and vehicle.profile.turn_seconds<=0:
                fail('ANGULAR_SPEED','nonzero rotation requires positive declared turn duration',s)
            elif rotation*vehicle.profile.turn_seconds/(pi/2)>duration+TOL:
                fail('ANGULAR_SPEED','turn exceeds profile angular speed',s)
            if vehicle.profile.motion=='differential':
                if displacement>TOL and abs(_angle_delta(atan2(b[1]-a[1],b[0]-a[0]),s['start_yaw']))>TOL:
                    fail('HEADING','differential translation is not forward along yaw',s)
            if any(min(p[0],p[1],instance.layout.width-p[0],instance.layout.height-p[1])<=radius+clearance_tolerance for p in (a,b)):
                fail('BORDER','swept disk touches or crosses layout border',s)
            for obstacle in instance.obstacles:
                clearance=_rectangle_distance(a,b,obstacle.minimum,obstacle.maximum)
                if clearance<=radius+clearance_tolerance:
                    u=_rectangle_witness(a,b,obstacle.minimum,obstacle.maximum)
                    fail('OBSTACLE','swept disk intersects rectangular obstacle',s,obstacle.id,s['start']+u*(s['end']-s['start']),clearance=clearance)
            for sid,position,body_radius in solids:
                clearance=_point_segment(position,a,b)
                if clearance<=radius+body_radius+clearance_tolerance:
                    norm=displacement*displacement
                    u=0 if norm==0 else max(0,min(1,sum((position[k]-a[k])*(b[k]-a[k]) for k in (0,1))/norm))
                    fail('SOLID_BODY','swept disk intersects fixed body',s,sid,s['start']+u*(s['end']-s['start']),clearance=clearance)
        # A terminal destination is required only for a vehicle that participates
        # in an action; idle vehicles remain physically present at their initial pose.
        if check_terminal and vehicle.terminal_parking_id and any(s.get('action_id') for s in ss):
            parking=next(p for p in instance.parking_slots if p.id==vehicle.terminal_parking_id)
            if dist(ss[-1]['end_position'],parking.position)>TOL:
                fail('TERMINAL_PARKING','terminal position differs from required parking',ss[-1],parking.id,horizon)
            if radius>parking.radius+TOL:
                fail('PARKING_FIT','mobile footprint does not fit terminal parking',ss[-1],parking.id,horizon)
            if getattr(parking,'yaw',None) is not None and not within_yaw_tolerance(
                    ss[-1]['end_yaw'],parking.yaw,getattr(parking,'yaw_tolerance',TOL)):
                fail('TERMINAL_YAW','terminal orientation differs from parking',ss[-1],parking.id,horizon)
    vids=sorted(vehicles)
    for ai,va in enumerate(vids):
        for vb in vids[ai+1:]:
            threshold=sum(vehicles[v].profile.radius+vehicles[v].profile.margin for v in (va,vb))
            for a,b in _overlapping_segment_pairs(groups[va],groups[vb]):
                lo=max(a['start'],b['start']);hi=min(a['end'],b['end'])
                separation,t=_closest(a,b,lo,hi)
                if separation<=threshold+clearance_tolerance:
                    fail('VEHICLE_COLLISION','continuous swept disks intersect',a,vb,t,separation=separation,other_action_id=b.get('action_id'))
    actions = {}
    linked = plan is not None or trace is not None
    if linked:
        try:
            actions = _links(instance,raw,groups,_raw(plan),_raw(trace),fail)
        except (KeyError,TypeError,ValueError,StopIteration) as exc:
            fail('LINK_FORMAT',f'malformed plan/trace link: {exc}')
    if not diagnostics and (linked or check_terminal):
        _check_path_kinematics(instance, groups, actions, fail, check_terminal)
    return result()


def _check_path_kinematics(instance, groups, actions, fail, check_terminal):
    """Bound turn duration and track orientation from the last explicit turn.

    Rounded segment endpoints can express an equivalent wrapped angle. They are
    observations of the carried heading and cannot reset it before a service.
    """
    docks = {dock.id: dock for dock in instance.docks}
    service_docks = {}
    for action in actions.values():
        if action.get('type') in ('C_source', 'C', 'D', 'D_sink'):
            refs = [r['id'] for r in action.get('resources', []) if r['kind'] == 'dock']
            if len(refs) == 1 and refs[0] in docks:
                service_docks[action['id']] = docks[refs[0]]
    vehicles = {vehicle.id: vehicle for vehicle in instance.vehicles}
    parking = {site.id: site for site in instance.parking_slots}
    for vehicle_id, segments in groups.items():
        vehicle = vehicles[vehicle_id]
        heading = vehicle.initial_yaw
        tolerance = TOL
        seconds_per_tick = Fraction(str(instance.time_unit.seconds_per_tick))
        for segment in segments:
            if segment['type'] == 'TURN' and vehicle.profile.turn_seconds > 0:
                if not within_yaw_tolerance(segment['start_yaw'], heading, tolerance):
                    fail('HEADING_HISTORY', 'turn starts away from the last established heading', segment)
                arc = abs(shortest_signed_arc(heading, segment['end_yaw']))
                required = Fraction(str(arc)) * Fraction(str(vehicle.profile.turn_seconds))
                available = ((Fraction(str(segment['end'])) - Fraction(str(segment['start'])))
                             * seconds_per_tick * Fraction(str(pi / 2)))
                if required > available:
                    fail('TURN_DURATION', 'declared turn needs more time at the physical rate', segment)
                heading = segment['end_yaw']
                tolerance = TOL
                continue
            dock = service_docks.get(segment.get('action_id'))
            if segment['type'] == 'SERVICE' and getattr(dock, 'yaw', None) is not None:
                dock_tolerance = getattr(dock, 'yaw_tolerance', TOL)
                raw_service_valid = all(within_yaw_tolerance(segment[key], dock.yaw, dock_tolerance)
                                        for key in ('start_yaw', 'end_yaw'))
                if not raw_service_valid:
                    continue  # The service check reports the offending dock and exact endpoint below.
                if not within_yaw_tolerance(heading, dock.yaw, dock_tolerance):
                    fail('SERVICE_HEADING_HISTORY', 'last explicit turn or initial heading cannot serve this dock',
                         segment, dock.id)
                if dock_tolerance == 0:
                    tolerance = 0
            for endpoint in ('start', 'end'):
                if not within_yaw_tolerance(segment[endpoint + '_yaw'], heading, tolerance):
                    fail('HEADING_HISTORY', 'heading changed without a physical turn',
                         segment, timestamp=segment[endpoint])
                    break
        if check_terminal and vehicle.terminal_parking_id and segments and any(s.get('action_id') for s in segments):
            site = parking[vehicle.terminal_parking_id]
            park_tol = getattr(site, 'yaw_tolerance', TOL)
            if (getattr(site, 'yaw', None) is not None
                    and within_yaw_tolerance(segments[-1]['end_yaw'], site.yaw, park_tol)
                    and not within_yaw_tolerance(heading, site.yaw, park_tol)):
                fail('PARKING_HEADING_HISTORY', 'last explicit turn or initial heading cannot serve parking',
                     segments[-1], site.id, segments[-1]['end'])


def waiting_cargo_mismatches(segments, trace):
    """Read custody from the last event state at or before each undispatched wait."""
    states = sorted(trace.get('snapshots', []), key=lambda state: state['timestamp'])
    ticks = [state['timestamp'] for state in states]
    for segment in segments:
        if segment['type'] != 'WAIT' or segment.get('action_id'):
            continue
        index = bisect_right(ticks, segment['start'])
        state = states[index - 1] if index else trace.get('initial_state', {})
        cargo = state.get('vehicles', {}).get(segment['vehicle_id'], {}).get('cargo')
        if segment['loaded'] != (cargo is not None) or segment.get('job_id') != cargo:
            yield segment


def _links(instance,raw,groups,plan,trace,fail):
    actions=[]
    def digest(value):
        return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if plan is not None:
        if plan.get('instance_hash')!=instance.content_hash():fail('PLAN_HASH','plan instance differs')
        if abs(raw['horizon']-instance.horizon)>TOL:fail('HORIZON','plan validation requires complete instance horizon')
        if raw.get('plan_hash') is not None and raw['plan_hash']!=digest(plan):fail('PLAN_HASH','trajectory plan digest differs')
        actions=list(plan.get('actions',[]))+[dict(a,id='timeline/'+a['id'],resources=[dict(kind='vehicle',id=a['vehicle_id'])]) for a in plan.get('vehicle_timeline',[]) if a['type']=='EMPTY_MOVE']
    if trace is not None:
        if trace.get('instance_hash')!=instance.content_hash():fail('TRACE_HASH','trace instance differs')
        if raw.get('trace_hash') is not None and raw['trace_hash']!=digest(trace):fail('TRACE_HASH','trajectory event trace digest differs')
        if trace.get('status')!='COMPLETED':fail('TRACE_STATUS','completed event replay required')
        if any(s['timestamp']>raw['horizon']+TOL for s in trace.get('snapshots',[])):fail('HORIZON','trajectory truncates event replay')
        starts=[e['action'] for e in trace.get('events',[]) if e.get('type')=='START']
        if actions and {a['id']:a for a in starts}!={a['id']:a for a in actions}:
            fail('TRACE_ACTIONS','plan and replay actions differ')
        if plan is None:actions=starts
    by_id={a['id']:a for a in actions};docks={d.id:d for d in instance.docks}
    def pose(ref,vid):
        if ref['kind']=='dock':return docks[ref['id']].position
        if ref['kind']=='parking':return next(p.position for p in instance.parking_slots if p.id==ref['id'])
        if ref['kind']=='initial' and ref['id']==vid:return next(v.initial_position for v in instance.vehicles if v.id==vid)
        raise ValueError('invalid physical location reference')
    moving={'MOVE','EMPTY_MOVE'};services={'C_source','C','D','D_sink'}
    associated=defaultdict(list)
    for ss in groups.values():
        for s in ss:
            aid=s.get('action_id')
            if aid:
                if aid not in by_id:fail('ACTION_LINK','segment references unknown action',s);continue
                a=by_id[aid];associated[aid].append(s)
                if a.get('vehicle_id')!=s['vehicle_id'] or s['start']<a['start']-TOL or s['end']>a['end']+TOL:
                    fail('ACTION_LINK','segment vehicle or time differs from action',s)
                if a['type'] in services and s['type']!='SERVICE':fail('SERVICE','service must have stationary SERVICE segments',s)
                if a['type'] in moving:
                    expected_loaded=a['type']=='MOVE'
                    if s['type'] not in {a['type'],'TURN','WAIT'} or s['loaded']!=expected_loaded:
                        fail('ACTION_LINK','movement kind or cargo differs from action',s)
                    if s.get('job_id')!=a.get('job_id'):fail('CARGO_LINK','movement piece differs from action',s)
            elif s['type']!='WAIT':fail('ACTION_LINK','non-wait segment has no action link',s)
    if trace is not None:
        for segment in waiting_cargo_mismatches((s for path in groups.values() for s in path), trace):
            fail('WAIT_CARGO', 'waiting cargo differs from event state', segment)
    for a in actions:
        if a['type'] not in moving|services:continue
        ss=sorted(associated[a['id']],key=lambda s:s['start'])
        if a['end']==a['start']:
            # Zero travel is permissible only between the identical physical pose.
            if a['type']=='MOVE':origin=docks[a['origin_dock_id']].position;destination=docks[a['destination_dock_id']].position
            elif a['type']=='EMPTY_MOVE':
                origin=pose(a['origin'],a['vehicle_id']);destination=pose(a['destination'],a['vehicle_id'])
            else:continue
            if dist(origin,destination)>TOL:fail('ZERO_TRAVEL','zero-duration movement changes physical location',a)
            continue
        if not ss or abs(ss[0]['start']-a['start'])>TOL or abs(ss[-1]['end']-a['end'])>TOL or any(abs(x['end']-y['start'])>TOL for x,y in zip(ss,ss[1:])):
            fail('ACTION_COVERAGE','transport/service action lacks exact trajectory coverage',a);continue
        if a['type'] in services:
            refs=[r['id'] for r in a['resources'] if r['kind']=='dock']
            if len(refs)!=1 or refs[0] not in docks:fail('SERVICE_DOCK','service needs known dock',a);continue
            dock=docks[refs[0]]
            for s in ss:
                if dist(s['start_position'],dock.position)>TOL or dist(s['end_position'],dock.position)>TOL:fail('SERVICE_DOCK','vehicle not at exact dock during service',s,dock.id)
                if getattr(dock,'yaw',None) is not None:
                    for endpoint in ('start','end'):
                        if not within_yaw_tolerance(s[endpoint+'_yaw'],dock.yaw,getattr(dock,'yaw_tolerance',TOL)):
                            fail('SERVICE_YAW','dock orientation differs',s,dock.id,s[endpoint])
                            break
                if s.get('job_id')!=a.get('job_id') or s['loaded']!=(a['type'] in {'D','D_sink'}):fail('SERVICE_CARGO','service piece/load differs',s)
        elif a['type']=='MOVE':
            if dist(ss[0]['start_position'],docks[a['origin_dock_id']].position)>TOL or dist(ss[-1]['end_position'],docks[a['destination_dock_id']].position)>TOL:fail('MOVE_ENDPOINT','loaded route differs from docks',ss[0])
        elif a['type']=='EMPTY_MOVE':
            if dist(ss[0]['start_position'],pose(a['origin'],a['vehicle_id']))>TOL or dist(ss[-1]['end_position'],pose(a['destination'],a['vehicle_id']))>TOL:
                fail('MOVE_ENDPOINT','empty route differs from physical origin/destination',ss[0])
    return by_id
