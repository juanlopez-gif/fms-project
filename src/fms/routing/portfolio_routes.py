"""Bilateral route proposals against an earlier production schedule."""

from collections import Counter, defaultdict
from itertools import product
from math import ceil
from time import monotonic

from fms.domain.units import travel_ticks
from fms.routing.geometry import segment_free
from fms.routing.graph import build_graph
from fms.routing.parallel_routes import _link, _ref
from fms.routing.parallel_timing import shifted
from fms.routing.reservations import ReservationTable, route, stationary
from fms.scheduling.fleet_model import initial


def _with_waits(instance, raw):
    """Rebuild continuous holds from the unchanged activity order and revised ticks."""
    events, paths = defaultdict(list), defaultdict(list)
    for row in raw['vehicle_timeline']:
        if row['type'] != 'WAIT':
            events[row['vehicle_id']].append(row)
    for segment in raw['trajectories']:
        if segment['action_id'] is not None:
            paths[segment['action_id']].append(segment)
    for path in paths.values():
        path.sort(key=lambda s: (s['start'], s['end']))
    jobs = {action['id']: action['job_id'] for action in raw['actions']}
    existing = {row['id'] for rows in events.values() for row in rows}
    sequences = raw['vehicle_sequences']
    timeline, segments = [], []
    for vehicle in instance.vehicles:
        vid = vehicle.id
        position, yaw = vehicle.initial_position, vehicle.initial_yaw
        place, cargo, end = initial(vehicle), None, 0
        rows = sorted(events[vid], key=lambda row: (row['start'], row['end']))
        for index, row in enumerate([*rows, None]):
            start = row['start'] if row is not None else instance.horizon
            if start < end:
                return None
            if end < start or row is None and not events[vid]:
                ident = f'portfolio/hold/{vid}/{index}'
                while ident in existing:
                    ident += '/wait'
                timeline.append(dict(id=ident, vehicle_id=vid, type='WAIT', start=end, end=start,
                                     origin=place, destination=place, loaded=cargo is not None))
                if end < start:
                    segments.append(stationary(vid, position, yaw, end, start, loaded=cargo is not None,
                                               job_id=cargo))
            if row is None:
                break
            path = paths[_link(row)]
            if path:
                position, yaw = path[-1]['end_position'], path[-1]['end_yaw']
                segments.extend(path)
            if row['type'] in {'C', 'C_source'}:
                cargo = jobs[row['action_id']]
            elif row['type'] in {'D', 'D_sink'}:
                cargo = None
            place, end = row['destination'], row['end']
            timeline.append(row)
    return dict(actions=raw['actions'], assignments=raw['assignments'], vehicle_sequences=sequences,
                vehicle_timeline=timeline, trajectories=segments)


def advance_job(instance, raw, job, amount, *, from_tick=0):
    """Advance a suffix of a job and pull in its access legs when required."""
    actions = {row['id'] for row in raw['actions'] if row['job_id'] == job and row['start'] >= from_tick}
    missions = {row['mission_id'] for row in raw['actions']
                if row['id'] in actions and row.get('mission_id')}
    next_start = defaultdict(lambda: instance.horizon)
    event_offsets = {}
    events = []
    any_advance = False
    ordered = sorted(raw['vehicle_timeline'], key=lambda row: (row['start'], row['end']))
    for row in reversed(ordered):
        if row['type'] == 'WAIT':
            continue
        vid = row['vehicle_id']
        owned = row['action_id'] in actions or (
            row['type'] == 'EMPTY_MOVE' and row['start'] >= from_tick and row.get('mission_id') in missions
        )
        offset = -amount if owned else 0
        if row['end'] + offset > next_start[vid]:
            if row['type'] != 'EMPTY_MOVE':
                return None, set()
            offset = next_start[vid] - row['end']
        if row['start'] + offset < 0:
            return None, set()
        proposal = shifted(row, offset) if offset else row
        event_offsets[_link(row)] = offset
        next_start[vid] = proposal['start']
        events.append(proposal)
        any_advance |= bool(offset)
    if not any_advance or any(row['start'] < amount for row in raw['actions'] if row['id'] in actions):
        return None, set()
    segments = [shifted(row, event_offsets[row['action_id']]) if event_offsets.get(row['action_id']) else row
                for row in raw['trajectories'] if row['action_id'] is not None]
    proposal = {**raw, 'vehicle_timeline': list(reversed(events)), 'trajectories': segments,
                'actions': [shifted(row, -amount) if row['id'] in actions else row for row in raw['actions']]}
    return _with_waits(instance, proposal), {link for link, offset in event_offsets.items() if offset}


def conflict_legs(instance, proposal, moved):
    """Rank both incident legs by conflicts with the advanced trajectory."""
    table = ReservationTable(instance, proposal['trajectories'])
    conflicts = Counter()
    for segment in proposal['trajectories']:
        if segment['action_id'] not in moved:
            continue
        for other in table.conflicts(segment):
            conflicts[segment['action_id']] += 1
            conflicts[other['action_id']] += 1
    rows = [row for row in proposal['vehicle_timeline']
            if row['type'] in {'MOVE', 'EMPTY_MOVE'} and conflicts[_link(row)]]
    return sorted(rows, key=lambda row: (_link(row) in moved, -conflicts[_link(row)], row['start'], row['id']))


def _replace(instance, proposal, row, path):
    start, end = path[0]['start'], path[-1]['end']
    link = _link(row)
    events = [{**other, 'start': start, 'end': end} if other['id'] == row['id'] else other
              for other in proposal['vehicle_timeline']]
    actions = [{**action, 'start': start, 'end': end} if action['id'] == row['action_id'] else action
               for action in proposal['actions']]
    segments = [segment for segment in proposal['trajectories'] if segment['action_id'] != link]
    segments.extend(path)
    return _with_waits(instance, {**proposal, 'vehicle_timeline': events, 'actions': actions,
                                  'trajectories': segments})


def _via_points(instance, vehicle, first, last, start, limit, hold_until, table, deadline, observations):
    """Test direct and local free-space shortcuts using exact tick durations."""
    a, b = first['start_position'], last['end_position']
    step = instance.spatial_config.resolution / 2
    if step <= 0 or max(map(abs, [*a, *b])) > step*2**45:
        return []
    unit, speed = instance.time_unit.seconds_per_tick, vehicle.profile.speed
    offsets = range(-4, 5)
    # Sample a corridor along the segment and bound the number of samples even
    # when the graph resolution is much smaller than a vehicle footprint.
    span = max(abs(a[i]-b[i]) for i in (0, 1))
    slices = min(48, max(1, ceil(span/step)))
    samples = {tuple(a), tuple(b)}
    for index in range(slices+1):
        center = [round((x+(y-x)*index/slices)/step) for x, y in zip(a, b)]
        samples.update(((center[0]+dx)*step, (center[1]+dy)*step) for dx, dy in product(offsets, repeat=2))
    options = []
    for waypoint in sorted(samples):
        if monotonic() >= deadline:
            break
        points = [a, b] if list(waypoint) in (a, b) else [a, waypoint, b]
        now = start
        path = []
        for x, y in zip(points, points[1:]):
            if list(x) == list(y):
                continue
            duration = travel_ticks(x, y, speed, unit)
            path.append({**first, 'start': now, 'end': now+duration,
                         'start_position': list(x), 'end_position': list(y), 'end_yaw': first['start_yaw']})
            now += duration
        if not path or now > limit:
            continue
        observations['polylines_checked'] += 1
        if not all(segment_free(instance, vehicle, s['start_position'], s['end_position']) for s in path):
            continue
        if not table.clear(path + [stationary(vehicle.id, b, last['end_yaw'], now, hold_until,
                                              loaded=first['loaded'])]):
            continue
        options.append((now, waypoint, path))
    options.sort(key=lambda option: (option[0], option[1]))
    return [path for _, _, path in options[:3]]


def alternate_leg(instance, proposal, row, deadline, graphs, observations, *, compact=False, delay=0):
    """Both graph search and shortcuts check other vehicles, including future holds."""
    vid, link = row['vehicle_id'], _link(row)
    vehicle = next(v for v in instance.vehicles if v.id == vid)
    path = [segment for segment in proposal['trajectories'] if segment['action_id'] == link]
    if not path:
        return
    events = [event for event in proposal['vehicle_timeline'] if event['vehicle_id'] == vid and event['type'] != 'WAIT']
    ordinal = next(i for i, event in enumerate(events) if event['id'] == row['id'])
    hold_until = events[ordinal+1]['start'] if ordinal+1 < len(events) else instance.horizon
    limit = min(row['end'], hold_until) if compact else hold_until
    departure = row['start'] + delay
    first, last = path[0], path[-1]
    table = ReservationTable(instance, [s for s in proposal['trajectories'] if s['vehicle_id'] != vid])
    if vehicle.profile.motion == 'holonomic' and first['start_yaw'] == last['end_yaw']:
        motion = {**first, 'type': row['type']}
        for variant in _via_points(instance, vehicle, motion, last, departure, limit, hold_until,
                                   table, deadline, observations):
            candidate = _replace(instance, proposal, row, variant)
            if candidate is not None:
                yield candidate
    if deadline <= monotonic():
        return
    if vid not in graphs:
        graph = build_graph(instance, vehicle, deadline=deadline)
        if graph['status'] != 'OK':
            return
        graphs[vid] = graph
    observations['route_searches'] += 1
    result = route(instance, vehicle, _ref(row['origin']), _ref(row['destination']), reservations=table,
                   start_time=departure, start_yaw=first['start_yaw'], end_yaw=last['end_yaw'],
                   loaded=row['loaded'], action_id=link, job_id=first['job_id'], graph=graphs[vid],
                   latest_arrival=limit, hold_until=hold_until,
                   max_seconds=min(0.35, max(0.0, deadline-monotonic())))
    observations['route_' + result['status']] += 1
    if result['status'] == 'FOUND' and result['segments'] and result['segments'] != path:
        candidate = _replace(instance, proposal, row, result['segments'])
        if candidate is not None:
            yield candidate


def compressible_legs(instance, raw):
    """Rank route envelopes by excess motion above exact direct travel ticks."""
    vehicles = {v.id: v for v in instance.vehicles}
    paths = defaultdict(list)
    for segment in raw['trajectories']:
        paths[segment['action_id']].append(segment)
    ranked = []
    for row in raw['vehicle_timeline']:
        if row['type'] not in {'MOVE', 'EMPTY_MOVE'}:
            continue
        path = paths[_link(row)]
        vehicle = vehicles[row['vehicle_id']]
        if not path or vehicle.profile.motion != 'holonomic':
            continue
        motion = sum(s['end']-s['start'] for s in path if s['type'] in {'MOVE', 'EMPTY_MOVE', 'TURN'})
        distance_ticks = travel_ticks(path[0]['start_position'], path[-1]['end_position'],
                                      vehicle.profile.speed, instance.time_unit.seconds_per_tick)
        if motion > distance_ticks:
            ranked.append((motion-distance_ticks, row))
    return sorted(ranked, key=lambda pair: (-pair[0], pair[1]['start'], pair[1]['id']))


def intermediate_parking(raw):
    """Find an empty trip through parking immediately before another pickup."""
    movements = defaultdict(list)
    for row in raw['vehicle_timeline']:
        if row['type'] != 'WAIT':
            movements[row['vehicle_id']].append(row)
    stops = []
    for rows in movements.values():
        rows.sort(key=lambda row: (row['start'], row['end']))
        for left, right, pickup in zip(rows, rows[1:], rows[2:]):
            if (left['type'] == right['type'] == 'EMPTY_MOVE' and left['destination']['kind'] == 'parking'
                    and left['destination'] == right['origin'] and pickup['type'] in {'C', 'C_source'}
                    and right['destination'] == pickup['origin']):
                stops.append((left, right, pickup))
    actions = {a['id']: a for a in raw['actions']}
    delivered = {a['job_id']: a['end'] for a in raw['actions'] if a['type'] == 'D_sink'}
    return sorted(stops, key=lambda stop: (-delivered[actions[stop[2]['action_id']]['job_id']], stop[0]['start']))


def bypass_parking(instance, raw, stop, graphs, deadline, observations):
    """Search the full empty connection while keeping the next pickup booked."""
    left, right, pickup = stop
    vid = left['vehicle_id']
    vehicle = next(v for v in instance.vehicles if v.id == vid)
    legs = {_link(left), _link(right)}
    former = [segment for segment in raw['trajectories'] if segment['action_id'] in legs]
    former.sort(key=lambda segment: (segment['start'], segment['end']))
    if not former:
        return None
    if vid not in graphs:
        graph = build_graph(instance, vehicle, deadline=deadline)
        if graph['status'] != 'OK':
            return None
        graphs[vid] = graph
    table = ReservationTable(instance, (s for s in raw['trajectories'] if s['vehicle_id'] != vid))
    observations['parking_access_searches'] += 1
    result = route(instance, vehicle, _ref(left['origin']), _ref(right['destination']), reservations=table,
                   start_time=left['start'], start_yaw=former[0]['start_yaw'], end_yaw=former[-1]['end_yaw'],
                   action_id=_link(right), graph=graphs[vid], latest_arrival=pickup['start'],
                   hold_until=pickup['start'], max_seconds=min(0.65, max(0.0, deadline-monotonic())))
    observations['parking_access_' + result['status']] += 1
    if result['status'] != 'FOUND':
        return None
    row = {**right, 'origin': left['origin'], 'start': left['start'], 'end': left['start']+result['duration']}
    events = [row if event['id'] == right['id'] else event for event in raw['vehicle_timeline']
              if event['id'] != left['id']]
    sections = [segment for segment in raw['trajectories'] if segment['action_id'] not in legs]
    sections.extend(result['segments'])
    return _with_waits(instance, {**raw, 'vehicle_timeline': events, 'trajectories': sections})
