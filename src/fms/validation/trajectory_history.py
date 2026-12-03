"""Compare verified piecewise-linear vehicle histories on their common time partition."""
from collections import defaultdict
from math import dist

from fms.validation.spatial import TOL, _position
from fms.validation.yaw import interpolate_heading, within_yaw_tolerance


def vehicle_paths(segments):
    paths = defaultdict(list)
    for segment in segments:
        paths[segment['vehicle_id']].append(segment)
    for path in paths.values():
        path.sort(key=lambda segment: (segment['start'], segment['end']))
    return paths


def held_position_violations(instance, paths):
    """A vehicle can change its location only during a dispatched translation."""
    for vehicle in instance.vehicles:
        path = paths.get(vehicle.id, [])
        anchor = vehicle.initial_position
        last_order = max((s['end'] for s in path if s.get('action_id')), default=0)
        for segment in path:
            ends = ('start',) if segment['type'] in ('MOVE', 'EMPTY_MOVE') else ('start', 'end')
            for end in ends:
                if dist(segment[end + '_position'], anchor) > TOL:
                    tick = segment[end]
                    code = 'IDLE_POSE' if not last_order else 'TERMINAL_POSE' if tick >= last_order else 'HELD_POSE'
                    yield dict(code=code, detail='vehicle departed from its last established position without a translation',
                               action_id=segment.get('action_id') or 'hold/'+vehicle.id, resource_id=vehicle.id,
                               vehicle_id=vehicle.id, timestamp=tick)
                    break
            else:
                if segment['type'] in ('MOVE', 'EMPTY_MOVE'):
                    anchor = segment['end_position']
                continue
            break


def _heading_at(segment, tick):
    portion = (tick - segment['start']) / (segment['end'] - segment['start'])
    return interpolate_heading(segment['start_yaw'], segment['end_yaw'], portion)


def _same_interval(left, right, lo, hi):
    if left == right:
        return True
    # Synthetic stationary fills from a checkpoint have no dispatched action.
    # Each recorded command, cargo and segment kind must retain its identity.
    if left['type'] != right['type'] or left.get('action_id') != right.get('action_id'):
        return False
    if left.get('action_id') and any(left.get(key) != right.get(key) for key in ('job_id','loaded')):
        return False
    # Two linear position curves agree within tolerance throughout if their
    # endpoints do. Turn midpoints also distinguish opposite arcs at a half turn.
    if any(dist(_position(left, t), _position(right, t)) > TOL for t in (lo, hi)):
        return False
    samples = (lo, lo + (hi-lo)/2, hi) if left['type'] == 'TURN' else (lo, hi)
    return all(within_yaw_tolerance(_heading_at(left,t), _heading_at(right,t), TOL) for t in samples)


def check_confirmed_paths(final_paths, checkpoint, verified_segments):
    """Compare whole confirmed prefixes and every already-started nonpreemptive trip."""
    until = {vid:checkpoint['timestamp'] for vid in final_paths}
    for action in checkpoint['state']['active'].values():
        vid = action.get('vehicle_id')
        if vid in until:
            until[vid] = max(until[vid], action['end'])
    for vid, saved in vehicle_paths(verified_segments).items():
        final = final_paths[vid]
        stop = until[vid]
        i = j = 0
        tick = 0
        while tick < stop and i < len(saved) and j < len(final):
            a, b = saved[i], final[j]
            end = min(stop, a['end'], b['end'])
            if max(a['start'], b['start']) > tick or end <= tick or not _same_interval(a,b,tick,end):
                raise ValueError(f'checkpoint trajectory differs for {vid} between ticks {tick} and {end}')
            tick = end
            if a['end'] == end:
                i += 1
            if b['end'] == end:
                j += 1
        if tick != stop:
            raise ValueError(f'checkpoint trajectory does not cover {vid} up to tick {stop}')
