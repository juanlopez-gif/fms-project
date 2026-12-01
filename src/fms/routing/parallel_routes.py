"""Window-preserving rerouting against the current complete fleet trajectories."""
from collections import deque
from time import monotonic

from fms.routing.graph import build_graph
from fms.routing.reservations import ReservationTable, route, stationary


def _ref(location):
    return location['kind'] + ':' + location['id']


def _link(row):
    return row['action_id'] or 'timeline/'+row['id']


def _route_window(instance, raw, ident, graphs, deadline):
    row = next(row for row in raw['vehicle_timeline'] if row['id'] == ident)
    link = _link(row)
    path = [segment for segment in raw['trajectories'] if segment['action_id'] == link]
    if not path:
        return None, {'status': 'NO_MOVEMENT_SEGMENTS'}
    path.sort(key=lambda s: s['start'])
    vid = row['vehicle_id']
    vehicle = next(v for v in instance.vehicles if v.id == vid)
    if vid not in graphs:
        graphs[vid] = build_graph(instance, vehicle, deadline=deadline)
    reservations = ReservationTable(instance, (
        segment for segment in raw['trajectories'] if segment['vehicle_id'] != vid
    ))
    result = route(
        instance, vehicle, _ref(row['origin']), _ref(row['destination']),
        reservations=reservations, start_time=row['start'],
        start_yaw=path[0]['start_yaw'], end_yaw=path[-1]['end_yaw'],
        loaded=row['loaded'], job_id=path[0]['job_id'], action_id=link,
        graph=graphs[vid], latest_arrival=row['end'], hold_until=row['end'],
        max_seconds=max(0, min(0.25, instance.spatial_config.max_search_seconds,
                               deadline-monotonic())),
    )
    summary = {
        'status': result['status'], 'vehicle_id': vid, 'action_id': link,
        'expanded_states': result['expanded_states'], 'conflicts': result['reservation_conflicts'],
        'first_conflict': result.get('first_conflict'),
        'previous_arrival': row['end'],
    }
    if result['status'] != 'FOUND':
        return None, summary
    path_new = result['segments']
    arrival = row['start']+result['duration']
    if path == path_new:
        return None, {**summary, 'status': 'UNCHANGED', 'arrival': arrival}
    segments = [segment for segment in raw['trajectories'] if segment['action_id'] != link]
    segments.extend(path_new)
    timeline = list(raw['vehicle_timeline'])
    actions = raw['actions']
    if arrival < row['end']:
        # Move the slack from inside the route to an explicit destination
        # wait. The service still takes place as previously committed.
        ident = row['id']+'/arrival_wait'
        existing = {event['id'] for event in timeline}
        while ident in existing:
            ident += '/wait'
        wait = dict(id=ident, vehicle_id=vid, type='WAIT', start=arrival, end=row['end'],
                    origin=row['destination'], destination=row['destination'], loaded=row['loaded'])
        timeline = [{**event, 'end': arrival} if event['id'] == row['id'] else event for event in timeline]
        timeline.append(wait)
        if row['action_id']:
            actions = [
                {**action, 'end': arrival} if action['id'] == row['action_id'] else action
                for action in actions
            ]
        segments.append(stationary(
            vid, path[-1]['end_position'], result['end_yaw'], arrival, row['end'],
            loaded=row['loaded'], job_id=path[0]['job_id'],
        ))
    timeline.sort(key=lambda event: (event['vehicle_id'], event['start'], event['end']))
    segments.sort(key=lambda segment: (segment['vehicle_id'], segment['start'], segment['end']))
    result_raw = {**raw, 'actions': actions, 'vehicle_timeline': timeline, 'trajectories': segments}
    moving = {'MOVE', 'EMPTY_MOVE', 'TURN'}
    summary.update(
        arrival=arrival,
        previous_motion=sum(s['end']-s['start'] for s in path if s['type'] in moving),
        motion=sum(s['end']-s['start'] for s in path_new if s['type'] in moving),
    )
    return result_raw, summary


def repair(instance, plan, deadline, *, graphs=None, max_attempts=12):
    """Propose single and two-vehicle reroutes in the same service windows.

    On a reservation conflict, attempt the opposite side as well. If that
    vehicle has a movable segment, reroute it against the incumbent, then
    retry the original leg against the new path. Every result remains a
    candidate until the caller completes independent replay.
    """
    started = monotonic()
    raw = plan.model_dump(mode='json')
    legs = {
        _link(row): row for row in raw['vehicle_timeline']
        if row['type'] in {'MOVE', 'EMPTY_MOVE'} and row['end'] > row['start']
    }
    queue = deque(sorted(legs, key=lambda key: (
        -(legs[key]['end']-legs[key]['start']), -legs[key]['start'], key,
    )))
    graph_cache = dict(graphs or {})
    observations = []
    attempted = set()
    attempts = 0

    def trial(data, key, stage):
        nonlocal attempts
        result, receipt = _route_window(instance, data, legs[key]['id'], graph_cache, deadline)
        attempts += 1
        observations.append({**receipt, 'stage': stage})
        return result, receipt

    def allows_trial():
        return attempts < max_attempts and monotonic() < deadline

    candidates = []
    while queue and allows_trial():
        key = queue.popleft()
        if key in attempted:
            continue
        attempted.add(key)
        candidate, receipt = trial(raw, key, 'selected_leg')
        if candidate:
            candidates.append(candidate)
        conflict = receipt.get('first_conflict')
        if not conflict:
            continue
        other = conflict['reserved'].get('action_id')
        if other not in legs or not allows_trial():
            continue
        # This branch is independent of the first leg's attempted replacement.
        # It explores the same conflict with the other vehicle allowed to move.
        alternative, _ = trial(raw, other, 'other_vehicle')
        if alternative:
            candidates.append(alternative)
            if allows_trial():
                combined, _ = trial(alternative, key, 'both_vehicles')
                if combined:
                    candidates.append(combined)

    keyset = ('actions', 'assignments', 'vehicle_sequences', 'vehicle_timeline', 'trajectories')
    return [{key: candidate[key] for key in keyset} for candidate in candidates], {
        'stage': 'reservation_reroutes', 'router_seconds': monotonic()-started,
        'route_attempts': observations, 'candidates': len(candidates),
        'graph_keys': {vid: graph['cache_key'] for vid, graph in graph_cache.items()},
        'status': 'BUDGET_EXHAUSTED' if monotonic() >= deadline else 'NEIGHBORHOOD_COMPLETE',
    }
