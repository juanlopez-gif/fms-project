"""Controlled Cell hypothesis: jointly retime the last job and vary a return path."""

from collections import defaultdict
import json
from math import ceil, dist
from pathlib import Path
import sys

from recount import coupled, recount_geometry, shifted_access

from fms.domain.schemas import Instance
from fms.routing.spatial_export import assemble
from fms.simulation.spacetime_replay import verify_bundle


def leg(before, start, end, a, b):
    return {**before, 'type': 'EMPTY_MOVE', 'start': start, 'end': end, 'start_position': a, 'end_position': b}


def return_variants(path, ident):
    body = [x for x in path if x['action_id'] == ident]
    first, last = body[0], body[-1]
    prefix = [x for x in path if x['end'] <= first['start']]
    suffix = [x for x in path if x['start'] >= last['end']]
    assert len(suffix) == 1 and suffix[0]['type'] == 'WAIT'
    a, b, start = first['start_position'], last['end_position'], int(first['start'])
    points = [None] + [[x / 2, y / 2] for x in range(8, 50) for y in range(2, 13)
                        if x / 2 < a[0]]
    for waypoint in points:
        coords = [a, waypoint, b] if waypoint else [a, b]
        moves = []
        clock = start
        for p, q in zip(coords, coords[1:]):
            end = clock + ceil(dist(p, q))
            if end > clock:
                moves.append(leg(first, clock, end, p, q))
            clock = end
        yield waypoint, clock, prefix + moves + [{**suffix[0], 'start': clock}]


def run(source):
    bundle = json.loads(source.read_text())
    instance, plan = bundle['instance'], bundle['plan']
    assert not instance['obstacles']
    assert all(v['profile']['speed'] == 1 for v in instance['vehicles'])
    assert instance['time_unit']['seconds_per_tick'] == 1
    parsed = Instance.model_validate(instance)
    actions = plan['actions']
    timeline = plan['vehicle_timeline']
    paths = defaultdict(list)
    for s in plan['trajectories']:
        paths[s['vehicle_id']].append(s)
    for path in paths.values():
        path.sort(key=lambda s: s['start'])
    deliveries = sorted((a for a in actions if a['type'] == 'D_sink'), key=lambda a: a['end'])
    delivery, second = deliveries[-1], deliveries[-2]
    job, lead, competing = delivery['job_id'], delivery['vehicle_id'], second['vehicle_id']
    assert lead != competing
    ret = next(r for r in timeline if r['vehicle_id'] == competing and r['start'] == second['end'])
    assert ret['type'] == 'EMPTY_MOVE' and ret['destination']['kind'] == 'parking'
    pickup = next(a for a in actions if a['job_id'] == job and a['type'] == 'C_source')
    prev = max((r for r in deliveries if r['end'] <= pickup['start'] and r['vehicle_id'] == lead), key=lambda a: a['end'])
    access = [r for r in timeline if r['vehicle_id'] == lead and prev['end'] <= r['start'] < pickup['start']]
    back, wait, next_pickup = access
    assert (back['type'], wait['type'], next_pickup['type']) == ('EMPTY_MOVE', 'WAIT', 'EMPTY_MOVE')
    assert all(s['action_id'] in {'timeline/' + next_pickup['id'], None} for s in paths[lead]
               if wait['start'] <= s['start'] < pickup['start'])

    checked = 0
    eligible = list(return_variants(paths[competing], 'timeline/' + ret['id']))
    eligible.sort(key=lambda row: row[1])
    clearance = sum(v['profile']['radius'] + v['profile']['margin']
                    for v in instance['vehicles'] if v['id'] in {lead, competing})
    for delta in (2, 1):
        lead_path, shift = shifted_access(instance, paths[lead], prev, pickup, access, delta, False)
        departure, _ = shift['access_interval']
        for waypoint, ret_end, ret_path in eligible:
            checked += 1
            if any(d <= clearance + 1e-8 for d, *_ in coupled(lead_path, ret_path)):
                continue
            events = []
            for row in timeline:
                updated = row.copy()
                if row['vehicle_id'] == lead:
                    if row['id'] == wait['id']:
                        updated.update(end=departure)
                    elif row['id'] == next_pickup['id']:
                        updated.update(start=departure, end=row['end'] - delta)
                    elif row['start'] >= pickup['start']:
                        updated.update(start=row['start'] - delta, end=row['end'] - delta
                                       if row['end'] != instance['horizon'] else instance['horizon'])
                if row['vehicle_id'] == competing:
                    if row['id'] == ret['id']:
                        updated.update(end=ret_end)
                    if row['start'] == ret['end']:
                        updated.update(start=ret_end)
                events.append(updated)
            all_paths = {
                **paths,
                lead: [{**s, 'action_id': 'timeline/' + next_pickup['id']} if s['action_id'] == 'counterfactual/access'
                       else s for s in lead_path],
                competing: ret_path,
            }
            shape = recount_geometry(instance, all_paths)
            if shape['violations']:
                continue
            shifted = [{**a, 'start': a['start'] - delta, 'end': a['end'] - delta}
                       if a['job_id'] == job else a for a in actions]
            cmax = max(a['end'] for a in shifted if a['type'] == 'D_sink')
            candidate = assemble(parsed, shifted, plan['assignments'],
                                 plan['vehicle_sequences'], events, [s for seq in all_paths.values() for s in seq],
                                 method=plan['method'], status='FEASIBLE', objective=cmax,
                                 best_bound=0.0, gap=1.0,
                                 code_snapshot=plan['code_snapshot'], solver_version=plan['solver_version'],
                                 runtime=0.0, build_runtime=0.0, solver_invoked=False,
                                 metadata={'manual_counterfactual': True, 'bound_kind': 'trivial_nonnegative',
                                           'optimality_certified': False})
            replay = verify_bundle(parsed, candidate)
            if replay['report']['executable']:
                return dict(trials=checked, executable_trials=1, objective=[cmax, candidate.movement_objective],
                            waypoint=waypoint, closest=shape['closest_mobile_approach'],
                            bundle={'instance': instance, **replay})
    return dict(trials=checked, executable_trials=0)


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1])), indent=2) + '\n')
