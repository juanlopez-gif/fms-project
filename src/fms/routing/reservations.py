"""Bounded space-time search with continuous swept-disk reservations.

A failed search is evidence about this search budget/discretization only. Closed
interval contact is rejected, including contact at shared temporal boundaries.
"""
from bisect import bisect_left, bisect_right
import heapq
import math
import time

from fms.domain.spatial import validate_route_graph
from fms.routing.graph import build_graph
from fms.routing.pathfinding import ENDPOINT_HEADING, angle_delta, resolve_route_headings
from fms.validation.yaw import within_yaw_tolerance
from fms.domain.units import travel_ticks, turn_ticks


def stationary(vehicle_id, position, yaw, start, end, *, loaded=False,
               action_id=None, job_id=None, kind='WAIT'):
    return dict(vehicle_id=vehicle_id, type=kind, start=start, end=end,
                start_position=list(position), end_position=list(position),
                start_yaw=yaw, end_yaw=yaw, loaded=loaded,
                action_id=action_id, job_id=job_id)


def swept_distance(a, b):
    """Minimum relative linear distance on the closed common time interval."""
    lo, hi = max(a['start'], b['start']), min(a['end'], b['end'])
    if lo > hi:
        return math.inf
    def position(s, t):
        f = (t-s['start'])/(s['end']-s['start']) if s['end'] > s['start'] else 0.
        return tuple(x+f*(y-x) for x,y in zip(s['start_position'],s['end_position']))
    a0,b0,a1,b1 = position(a,lo),position(b,lo),position(a,hi),position(b,hi)
    r = tuple(x-y for x,y in zip(a0,b0))
    d = tuple((x-y)-z for x,y,z in zip(a1,b1,r))
    den = sum(x*x for x in d)
    u = max(0.,min(1.,-sum(x*y for x,y in zip(r,d))/den)) if den else 0.
    return math.hypot(*(x+u*y for x,y in zip(r,d)))


class ReservationTable:
    """Owned reservations, indexed lazily when a route starts querying them."""

    def __init__(self, instance, segments=()):
        self.radii = {v.id:v.profile.radius+v.profile.margin for v in instance.vehicles}
        self.tolerance = max(1e-8, instance.spatial_config.tolerance)
        self._segments = []
        self._index = None
        self.reserve(segments)

    @staticmethod
    def _copy(segment):
        # The index cannot be invalidated by editing input or returned records.
        return {key: value.copy() if isinstance(value, list) else value
                for key, value in segment.items()}

    @property
    def segments(self):
        """Return a snapshot. Extend the table with reserve()."""
        return [self._copy(segment) for segment in self._segments]

    def _build_index(self):
        groups = {}
        for ordinal, segment in enumerate(self._segments):
            groups.setdefault(segment['vehicle_id'], []).append((ordinal, segment))
        index = {}
        for vehicle, rows in groups.items():
            rows.sort(key=lambda row: row[1]['start'])
            starts = []
            max_ends = []
            furthest_end = -math.inf
            for _, segment in rows:
                starts.append(segment['start'])
                furthest_end = max(furthest_end, segment['end'])
                max_ends.append(furthest_end)
            index[vehicle] = (starts, max_ends, rows)
        self._index = index

    def conflicts(self, candidate):
        if self._index is None:
            self._build_index()
        start, end = candidate['start'], candidate['end']
        radius = self.radii[candidate['vehicle_id']]
        conflicts = []
        for vehicle, (starts, max_ends, rows) in self._index.items():
            if vehicle == candidate['vehicle_id']:
                continue
            threshold = radius + self.radii[vehicle] + self.tolerance
            # Sweep tests use closed intervals: touching endpoints survive.
            first = bisect_left(max_ends, start)
            stop = bisect_right(starts, end)
            for ordinal, other in rows[first:stop]:
                if other['end'] >= start and swept_distance(candidate, other) <= threshold:
                    conflicts.append((ordinal, other))
        # Route diagnostics and tie handling retain original insertion order.
        conflicts.sort(key=lambda row: row[0])
        return [self._copy(segment) for _, segment in conflicts]

    def clear(self, candidates):
        return all(not self.conflicts(s) for s in candidates)

    def reserve(self, segments):
        self._index = None
        self._segments.extend(self._copy(segment) for segment in segments)


def route(instance, vehicle, origin, destination, *, reservations=None,
          start_time=0, start_yaw=None, loaded=False, action_id=None, job_id=None,
          end_yaw=ENDPOINT_HEADING, end_yaw_tolerance=None, graph=None, max_seconds=None, latest_arrival=None,
          hold_until=None, goal_hold=0, max_states=200000):
    """A* over exact (node, heading, integer time), including waits and turns.

    goal_hold reserves service dwell after arrival; hold_until reserves the
    terminal pose to an absolute time. Neither dwell is included in output.
    """
    if start_time < 0 or int(start_time) != start_time:
        raise ValueError('space-time search requires a nonnegative integer start tick')
    allowance = instance.spatial_config.max_search_seconds if max_seconds is None else max_seconds
    deadline = time.monotonic()+allowance
    result = dict(status='ROUTING_NOT_FOUND',segments=[],duration=None,
                  executable=False,diagnostics=[],expanded_states=0,reservation_conflicts=0)
    if allowance <= 0:
        result.update(status='BUDGET_EXHAUSTED',diagnostics=['route time budget exhausted']);return result
    table = reservations if reservations is not None else ReservationTable(instance)
    if graph is not None:
        try:
            validate_route_graph(graph, deadline)
        except TimeoutError as exc:
            result.update(status='BUDGET_EXHAUSTED', diagnostics=[str(exc)])
            return result
        except (ValueError, OverflowError) as exc:
            result.update(status='MODEL_INVALID', diagnostics=[str(exc)])
            return result
    graph = build_graph(instance,vehicle,deadline=deadline) if graph is None else graph
    result['graph_key'] = graph.get('cache_key','explicit_graph')
    if graph['status'] != 'OK':
        result.update(status=graph['status'],diagnostics=graph.get('diagnostics',[]));return result
    if origin not in graph['endpoints'] or destination not in graph['endpoints']:
        result['diagnostics'] = [f'blocked or missing endpoint: {origin} -> {destination}'];return result
    start,goal = graph['endpoints'][origin],graph['endpoints'][destination]
    limit = instance.horizon if latest_arrival is None else min(latest_arrival,instance.horizon)
    start_yaw,end_yaw,end_yaw_tolerance=resolve_route_headings(instance,vehicle,origin,destination,start_yaw,end_yaw,end_yaw_tolerance)
    yaw = vehicle.initial_yaw if start_yaw is None else start_yaw
    unit,profile = instance.time_unit.seconds_per_tick,vehicle.profile
    def segment(kind,t,d,a,b,ya,yb):
        return dict(vehicle_id=vehicle.id,type=kind,start=t,end=t+d,
                    start_position=list(a),end_position=list(b),start_yaw=ya,end_yaw=yb,
                    loaded=loaded,action_id=action_id,job_id=job_id)
    def clear(pieces):
        for piece in pieces:
            conflicts=table.conflicts(piece)
            if conflicts:
                result['reservation_conflicts']+=1
                result.setdefault('first_conflict',dict(candidate=piece,reserved=conflicts[0]))
                return False
        return True
    initial = (start,yaw,int(start_time))
    def heuristic(node):
        return math.dist(graph['nodes'][node]['position'],graph['nodes'][goal]['position'])/(profile.speed*unit)
    queue = [(start_time+heuristic(start),0,initial)]
    seen={initial};previous={};counter=0;best=None;finish=[]
    while queue:
        if time.monotonic() >= deadline or len(seen)>max_states:
            result.update(status='BUDGET_EXHAUSTED',diagnostics=['space-time search budget exhausted']);return result
        _,_,state=heapq.heappop(queue);node,heading,t=state
        result['expanded_states'] += 1
        a=graph['nodes'][node]['position']
        if node==goal:
            aligned=end_yaw is None or within_yaw_tolerance(heading,end_yaw,end_yaw_tolerance)
            turn=0 if aligned else turn_ticks(abs(angle_delta(heading,end_yaw)),profile.turn_seconds,unit)
            valid_yaw=aligned or profile.turn_seconds>0
            tail=[]
            if turn:tail.append(segment('TURN',t,turn,a,a,heading,end_yaw))
            end=t+turn;dwell_end=max(end+goal_hold,hold_until or end)
            pose_yaw=tail[-1]['end_yaw'] if tail else heading
            hold=stationary(vehicle.id,a,pose_yaw,end,dwell_end,loaded=loaded)
            if valid_yaw and end<=limit and dwell_end<=instance.horizon and clear(tail+[hold]):
                best=state;finish=tail;break
        alternatives=[]
        if graph['nodes'][node].get('can_wait',False) and t<limit:
            alternatives.append(((node,heading,t+1),[segment('WAIT',t,1,a,a,heading,heading)]))
        for neighbour in graph['edges'].get(node,[]):
            b=graph['nodes'][neighbour]['position']
            direction=math.atan2(b[1]-a[1],b[0]-a[0])
            target_yaw=direction if profile.motion=='differential' else heading
            change=angle_delta(heading,target_yaw)
            if abs(change)>instance.spatial_config.tolerance and profile.turn_seconds<=0:continue
            turn=turn_ticks(abs(change),profile.turn_seconds,unit)
            duration=travel_ticks(a,b,profile.speed,unit)
            if t+turn+duration>limit:continue
            pieces=[];turned=target_yaw if turn else heading
            if turn:pieces.append(segment('TURN',t,turn,a,a,heading,turned))
            pieces.append(segment('MOVE' if loaded else 'EMPTY_MOVE',t+turn,duration,a,b,turned,turned))
            alternatives.append(((neighbour,target_yaw,t+turn+duration),pieces))
        for child,pieces in alternatives:
            if child in seen or not clear(pieces):continue
            seen.add(child);previous[child]=(state,pieces);counter+=1
            heapq.heappush(queue,(child[2]+heuristic(child[0]),counter,child))
    if best is None:
        result['diagnostics']=['no route in finite space-time search; no physical infeasibility claim'];return result
    groups=[];state=best
    while state!=initial:
        parent,pieces=previous[state];groups.append(pieces);state=parent
    segments=[s for group in reversed(groups) for s in group]+finish
    end=segments[-1]['end'] if segments else start_time
    result.update(status='FOUND',segments=segments,duration=end-start_time,
                  end_yaw=segments[-1]['end_yaw'] if segments else yaw)
    return result
