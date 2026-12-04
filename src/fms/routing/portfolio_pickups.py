"""Pickup proposals that use free approach time to prepare a loaded departure."""

from collections import defaultdict

from fms.domain.units import ticks
from fms.routing.parallel_routes import _link
from fms.routing.parallel_timing import shifted
from fms.routing.portfolio_routes import _with_waits
from fms.routing.work_budget import now


def _move_turn(instance, raw, approach, pickup, move, paths, earliest):
    inbound = paths[_link(approach)]
    service = paths[pickup['action_id']]
    loaded = paths[move['id']]
    if not inbound or len(service) != 1 or len(loaded) < 2:
        return None
    first = loaded[0]
    duration = first['end'] - first['start']
    if (first['type'] != 'TURN' or first['start'] != move['start']
            or duration <= 0 or duration != int(duration)
            or approach['start'] - duration < earliest
            or first['start_position'] != inbound[-1]['end_position']
            or first['start_yaw'] != inbound[-1]['end_yaw']):
        return None
    duration = int(duration)
    replaced = {_link(approach), pickup['action_id'], move['id']}
    trajectory = [segment for segment in raw['trajectories'] if segment['action_id'] not in replaced]
    trajectory.extend(shifted(segment, -duration) for segment in inbound)
    trajectory.append({**first, 'start': approach['end']-duration, 'end': approach['end'],
                       'action_id': _link(approach), 'loaded': False, 'job_id': inbound[-1]['job_id']})
    heading = first['end_yaw']
    trajectory.append({**service[0], 'start_yaw': heading, 'end_yaw': heading})
    trajectory.extend(shifted(segment, -duration) for segment in loaded[1:])
    events = [
        {**row, 'start': row['start']-duration} if row['id'] == approach['id']
        else {**row, 'end': row['end']-duration} if row['action_id'] == move['id'] else row
        for row in raw['vehicle_timeline']
    ]
    actions = [{**row, 'end': row['end']-duration} if row['id'] == move['id'] else row
               for row in raw['actions']]
    proposal = _with_waits(instance, {**raw, 'actions': actions, 'vehicle_timeline': events,
                                      'trajectories': trajectory})
    if proposal is None:
        return None
    return proposal, {'job_id': move['job_id'], 'mission_id': move['mission_id'],
                      'vehicle_id': approach['vehicle_id'], 'dock_id': pickup['origin']['id'],
                      'turn_ticks': duration, 'approach_start_before': approach['start'],
                      'approach_start_after': approach['start']-duration,
                      'arrival_tick': approach['end']}


def advance_pickup_heading(instance, plan, deadline):
    """Yield a candidate and evidence for each transferable departure turn.

    Use a validated incumbent as input. Each proposal keeps the pickup window
    and the turn's duration, while putting the turn before loading. The caller
    must validate the complete result (including the earlier approach) before
    retaining it, or use the proposal as a template for queue repair.
    """
    if now() >= deadline:
        return
    raw = plan.model_dump(mode='json')
    free_heading = {dock.id for dock in instance.docks if dock.yaw is None}
    release = {vehicle.id: ticks(vehicle.availability, instance.time_unit.seconds_per_tick)
               for vehicle in instance.vehicles if vehicle.profile.motion == 'differential'}
    moves = {row['mission_id']: row for row in raw['actions'] if row['type'] == 'MOVE'}
    paths = defaultdict(list)
    for segment in raw['trajectories']:
        if segment['action_id'] is not None:
            paths[segment['action_id']].append(segment)
    for path in paths.values():
        path.sort(key=lambda segment: (segment['start'], segment['end']))
    previous = {}
    earliest = release.copy()
    events = sorted(raw['vehicle_timeline'], key=lambda row: (row['start'], row['end']))
    for pickup in events:
        if now() >= deadline:
            break
        vid = pickup['vehicle_id']
        if vid not in release or pickup['type'] == 'WAIT':
            continue
        approach = previous.get(vid)
        previous[vid] = pickup
        if (pickup['type'] in {'C_source', 'C'} and pickup['origin']['kind'] == 'dock'
                and pickup['origin']['id'] in free_heading
                and approach is not None and approach['type'] == 'EMPTY_MOVE'
                and approach['end'] > approach['start'] and approach['destination'] == pickup['origin']):
            move = moves.get(pickup['mission_id'])
            if move is not None:
                candidate = _move_turn(instance, raw, approach, pickup, move, paths, earliest[vid])
                if candidate is not None:
                    yield candidate
        if approach is not None:
            earliest[vid] = max(release[vid], approach['end'])
