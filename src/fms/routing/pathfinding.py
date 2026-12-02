"""Budgeted shortest-time search with explicit turn-in-place segments.

Differential orientation states are the finite set of exact incoming edge
headings plus the initial/required terminal headings. No orientation snapping.
No other vehicles are considered here; multi-vehicle coordination is P6.
"""
import heapq
import math
import time
from fms.domain.spatial import validate_route_graph
from fms.routing.graph import build_graph
from fms.validation.yaw import within_yaw_tolerance, shortest_signed_arc
from fms.domain.units import ticks, travel_ticks, turn_ticks


ENDPOINT_HEADING = object()


def angle_delta(a,b):
    return shortest_signed_arc(a,b)


def endpoint_pose(instance, vehicle, reference):
    """Return the required heading and its own tolerance at an exact endpoint."""
    if reference == 'initial:' + vehicle.id:
        return vehicle.initial_yaw, 0.0
    for prefix, locations in (('dock:', instance.docks), ('parking:', instance.parking_slots)):
        for location in locations:
            if reference == prefix + location.id:
                return location.yaw, location.yaw_tolerance
    return None, 0.0


def resolve_route_headings(instance,vehicle,origin,destination,start_yaw,end_yaw,end_yaw_tolerance):
    if start_yaw is None:
        start_yaw, _ = endpoint_pose(instance, vehicle, origin)
    target, tolerance = endpoint_pose(instance, vehicle, destination)
    if end_yaw is ENDPOINT_HEADING:
        end_yaw = target
    if end_yaw_tolerance is None:
        end_yaw_tolerance = tolerance if end_yaw == target else 0.0
    return start_yaw,end_yaw,end_yaw_tolerance


def _ticks(seconds,delta):
    return ticks(seconds,delta)


def route(instance,vehicle,origin,destination,*,start_yaw=None,end_yaw=ENDPOINT_HEADING,end_yaw_tolerance=None,
          start_time=0,loaded=False,action_id=None,job_id=None,graph=None,max_seconds=None):
    """origin/destination are 'kind:id' exact endpoint references."""
    start_yaw,end_yaw,end_yaw_tolerance=resolve_route_headings(instance,vehicle,origin,destination,start_yaw,end_yaw,end_yaw_tolerance)
    allowance=instance.spatial_config.max_search_seconds if max_seconds is None else max_seconds
    deadline=time.monotonic()+allowance
    result=dict(status='NOT_FOUND_WITHIN_BUDGET',segments=[],duration=None,polyline=[],
                executable=False,scope='individual route only; no fleet collision certificate',diagnostics=[])
    if allowance<=0:
        result.update(status='BUDGET_EXHAUSTED',diagnostics=['route deadline exhausted']);return result
    if graph is not None:
        try:
            validate_route_graph(graph, deadline)
        except TimeoutError as exc:
            result.update(status='BUDGET_EXHAUSTED', diagnostics=[str(exc)])
            return result
        except (ValueError, OverflowError) as exc:
            result.update(status='MODEL_INVALID', diagnostics=[str(exc)])
            return result
    graph=build_graph(instance,vehicle,deadline=deadline) if graph is None else graph
    result['graph_key']=graph.get('cache_key','explicit_graph')
    if graph['status']!='OK':result.update(status=graph['status'],diagnostics=graph.get('diagnostics',[]));return result
    if origin not in graph['endpoints'] or destination not in graph['endpoints']:
        result.update(status='ENDPOINT_BLOCKED',diagnostics=[f'endpoint blocked or unknown: {origin} -> {destination}']);return result
    start,goal=graph['endpoints'][origin],graph['endpoints'][destination]
    yaw=vehicle.initial_yaw if start_yaw is None else start_yaw
    delta=instance.time_unit.seconds_per_tick;profile=vehicle.profile
    initial=(start,yaw);cost={initial:0};previous={};counter=0;queue=[(0,counter,initial)]
    best=None;best_cost=math.inf
    while queue:
        if time.monotonic()>=deadline:
            result.update(status='BUDGET_EXHAUSTED',diagnostics=['route search deadline exhausted']);return result
        value,_,state=heapq.heappop(queue)
        if value!=cost[state]:continue
        if value>=best_cost:break
        node,heading=state
        if node==goal:
            aligned = end_yaw is None or within_yaw_tolerance(heading, end_yaw, end_yaw_tolerance)
            if not aligned and profile.turn_seconds <= 0:
                continue
            final_turn = 0 if aligned else turn_ticks(abs(shortest_signed_arc(heading, end_yaw)), profile.turn_seconds, delta)
            if value+final_turn<best_cost:best=state;best_cost=value+final_turn
        a=graph['nodes'][node]['position']
        for neighbour in graph['edges'].get(node,[]):
            b=graph['nodes'][neighbour]['position']
            direction=math.atan2(b[1]-a[1],b[0]-a[0])
            next_yaw=direction if profile.motion=='differential' else heading
            turn=turn_ticks(abs(angle_delta(heading,next_yaw)),profile.turn_seconds,delta)
            move=travel_ticks(a,b,profile.speed,delta)
            target=(neighbour,next_yaw)
            new=value+turn+move
            if new<cost.get(target,math.inf):
                cost[target]=new;previous[target]=(state,turn,move)
                counter+=1;heapq.heappush(queue,(new,counter,target))
    if best is None:
        result.update(status='NO_PATH_IN_DISCRETIZATION',diagnostics=['no path in finite graph/orientation states; not continuous infeasibility']);return result
    steps=[];state=best
    while state!=initial:
        parent,turn,move=previous[state];steps.append((parent,state,turn,move));state=parent
    steps.reverse();segments=[];clock=start_time
    def emit(kind,duration,a,b,ya,yb):
        nonlocal clock
        segments.append(dict(vehicle_id=vehicle.id,type=kind,start=clock,end=clock+duration,
            start_position=list(a),end_position=list(b),start_yaw=ya,end_yaw=yb,
            loaded=loaded,action_id=action_id,job_id=job_id));clock+=duration
    for parent,child,turn,move in steps:
        a=graph['nodes'][parent[0]]['position'];b=graph['nodes'][child[0]]['position']
        turned=child[1]
        if turn:emit('TURN',turn,a,a,parent[1],turned)
        emit('MOVE' if loaded else 'EMPTY_MOVE',move,a,b,turned,turned)
    final_heading=segments[-1]['end_yaw'] if segments else yaw
    final_position=graph['nodes'][goal]['position']
    if end_yaw is not None and not within_yaw_tolerance(final_heading,end_yaw,end_yaw_tolerance):
        turn=turn_ticks(abs(shortest_signed_arc(final_heading,end_yaw)),profile.turn_seconds,delta)
        if turn:emit('TURN',turn,final_position,final_position,final_heading,end_yaw)
    result.update(status='FOUND',segments=segments,duration=clock-start_time,
                  polyline=[graph['nodes'][start]['position']]+[graph['nodes'][step[1][0]]['position'] for step in steps],
                  end_yaw=segments[-1]['end_yaw'] if segments else yaw)
    return result
