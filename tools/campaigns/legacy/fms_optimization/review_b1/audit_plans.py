"""Raw-record audit of temporal occupancy, custody and continuous disk clearance."""

from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import combinations
import json
from math import atan2, ceil, cos, pi, sin, sqrt

from export_cases import PHASE, REVIEW, EXPECTED_SNAPSHOT, read, sha


def f(x):
    return F(str(x))


def xy(p):
    return tuple(f(x) for x in p)


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def point_at(row, mark):
    a, b = xy(row['start_position']), xy(row['end_position'])
    dt = f(row['end'])-f(row['start'])
    alpha = (mark-f(row['start']))/dt if dt else F(1)
    return tuple(x*(1-alpha)+y*alpha for x, y in zip(a, b))


def nearest_squared(a, b):
    delta = sub(b, a)
    squared = dot(delta, delta)
    w = max(F(0), min(F(1), -dot(a, delta)/squared)) if squared else F(0)
    point = tuple(x+w*y for x, y in zip(a, delta))
    return dot(point, point), w


def edge_distance(a, b, c, d):
    # The two parameters in segment separation range from zero to one.
    # Search the stationary point in the square plus its four boundaries.
    vec, other, base = sub(b, a), sub(c, d), sub(a, c)
    vv, ww, vw = dot(vec, vec), dot(other, other), dot(vec, other)
    vr, wr = dot(vec, base), dot(other, base)
    det = vv*ww-vw*vw
    if det:
        s, t = (vw*wr-ww*vr)/det, (vw*vr-vv*wr)/det
        if 0 <= s <= 1 and 0 <= t <= 1:
            return F(0)
    return min(nearest_squared(sub(a, c), sub(a, d))[0], nearest_squared(sub(b, c), sub(b, d))[0],
               nearest_squared(sub(a, c), sub(b, c))[0], nearest_squared(sub(a, d), sub(b, d))[0])


def physical(instance, groups):
    horizon = instance['horizon']
    unit = f(instance['time_unit']['seconds_per_tick'])
    epsilon = f(instance['spatial_config']['tolerance'])
    statics = [item for kind in ('machines', 'buffers', 'arms') for item in instance[kind]]
    vehicles = {v['id']: v for v in instance['vehicles']}
    disks = {}
    mobile_min = None
    pair_checks = 0
    path_checks = 0
    kinds = Counter()
    terminal = {}
    for vid, chain in groups.items():
        previous_t = 0
        prev_yaw = vehicles[vid]['initial_yaw']
        prev_position = xy(vehicles[vid]['initial_position'])
        pr = vehicles[vid]['profile']
        disk = f(pr['radius'])+f(pr['margin'])
        disks[vid] = disk
        for row in chain:
            start, stop = f(row['start']), f(row['end'])
            a, b = xy(row['start_position']), xy(row['end_position'])
            assert start == previous_t < stop and a == prev_position, (vid, row, previous_t)
            delta = sub(b, a)
            kind = row['type']
            y0, y1 = row['start_yaw'], row['end_yaw']
            yaw_delta = atan2(sin(y1-y0), cos(y1-y0))
            assert abs(atan2(sin(y0-prev_yaw), cos(y0-prev_yaw))) <= float(epsilon)
            if kind in {'MOVE', 'EMPTY_MOVE'}:
                assert dot(delta, delta) <= (f(pr['speed'])*(stop-start)*unit)**2
                assert abs(yaw_delta) <= float(epsilon)
                if pr['motion'] == 'differential':
                    assert float(dot(delta, (f(cos(y0)), f(sin(y0))))) > 0
                    assert abs(float(delta[0])*sin(y0)-float(delta[1])*cos(y0)) <= float(epsilon)
            else:
                assert a == b
                if kind != 'TURN':
                    assert abs(yaw_delta) <= float(epsilon)
                else:
                    assert abs(yaw_delta)*pr['turn_seconds']/(pi/2) <= float(unit*(stop-start) + epsilon)
            assert all(disk+epsilon < pos[0] < f(instance['layout']['width'])-disk-epsilon and
                       disk+epsilon < pos[1] < f(instance['layout']['height'])-disk-epsilon for pos in (a,b))
            for body in statics:
                p = xy(body['position'])
                assert nearest_squared(sub(a, p), sub(b, p))[0] > (disk+f(body['radius'])+epsilon)**2
                path_checks += 1
            for obs in instance['obstacles']:
                x0, y0 = xy(obs['minimum'])
                x1, y1 = xy(obs['maximum'])
                assert all(not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1) for p in (a, b))
                corners = [(x0,y0), (x1,y0), (x1,y1), (x0,y1), (x0,y0)]
                assert all(edge_distance(a,b,c,d) > (disk+epsilon)**2 for c,d in zip(corners,corners[1:]))
                path_checks += 4
            previous_t, prev_position, prev_yaw = stop, b, row['end_yaw']
            kinds[kind] += 1
        assert previous_t == horizon
        dest = vehicles[vid]['terminal_parking_id']
        if dest:
            slot = next(s for s in instance['parking_slots'] if s['id'] == dest)
            assert dot(sub(prev_position, xy(slot['position'])), sub(prev_position, xy(slot['position']))) <= (
                f(slot['radius'])-disk+epsilon)**2
            if slot['yaw'] is not None:
                difference = prev_yaw-slot['yaw']
                assert abs(atan2(sin(difference), cos(difference))) <= slot['yaw_tolerance']
        terminal[vid] = dict(position=list(map(float, prev_position)), yaw=prev_yaw, parking=dest)
    for left, right in combinations(groups, 2):
        # Sweep the merged pair of timelines. Closed endpoints are intentional.
        a, b = groups[left], groups[right]
        i = j = 0
        while i < len(a) and j < len(b):
            x, y = a[i], b[j]
            lo = f(max(x['start'], y['start']))
            hi = f(min(x['end'], y['end']))
            assert lo <= hi
            sq, w = nearest_squared(sub(point_at(x,lo), point_at(y,lo)), sub(point_at(x,hi), point_at(y,hi)))
            clearance = disks[left]+disks[right]+epsilon
            pair_checks += 1
            assert sq > clearance**2, (left, right, float(lo+w*(hi-lo)), sqrt(sq), float(clearance))
            margin = sqrt(sq)-float(clearance)
            if mobile_min is None or margin < mobile_min['excess']:
                mobile_min = dict(vehicles=[left,right], distance=sqrt(sq), clearance=float(clearance),
                                  excess=margin, tick=float(lo+w*(hi-lo)))
            i += x['end'] <= y['end']
            j += y['end'] <= x['end']
    return dict(checked_intervals=pair_checks, checked_static_distances=path_checks,
                closest_pair=mobile_min, segment_types=kinds, terminal_poses=terminal)


def overlap_peak(intervals):
    counts = Counter()
    for start, stop in intervals:
        counts[start] += 1
        counts[stop] -= 1
    running = high = 0
    for t in sorted(counts):
        running += counts[t]
        high = max(high, running)
    assert running == 0
    return high


def temporal(instance, plan, trace, groups):
    resources = defaultdict(list)
    caps = {}
    for plural, single in [('docks','dock'),('parking_slots','parking'),('arms','arm'),('machines','machine'),
                           ('buffers','buffer'),('vehicles','vehicle')]:
        caps.update({(single,row['id']): row['capacity'] for row in instance[plural]})
    maps = {plural: {row['id']:row for row in instance[plural]} for plural in
            ('jobs','arms','machines','buffers','vehicles','docks','parking_slots')}
    checks = Counter()
    actions = plan['actions']
    indexed = {a['id']: a for a in actions}
    assigned = {(a['job_id'], a['operation_id']): a['machine_id'] for a in plan['assignments']}
    timeline_keys = Counter()
    unit = f(instance['time_unit']['seconds_per_tick'])
    expected_deliveries = {}
    for jid, job in maps['jobs'].items():
        rows = [a for a in actions if a['job_id']==jid]
        chain = sorted(rows, key=lambda a: (a['start'], a['end']))
        assert chain[0]['type']=='C_source' and chain[-1]['type']=='D_sink'
        assert [a['type'] for a in chain] == ['C_source', *(['MOVE','D','L','PROCESS','U','C']*len(job['operations'])), 'MOVE','D_sink']
        assert chain[0]['start'] >= ceil(f(job['release'])/unit)
        assert all(a['end'] <= b['start'] and a['destination']==b['origin'] for a,b in zip(chain,chain[1:]))
        expected_deliveries[jid] = chain[-1]['end']
        for op in job['operations']:
            machine = assigned[jid,op['id']]
            alt = next(a for a in op['alternatives'] if a['machine_id']==machine)
            fields = {a['type']:a for a in rows if a['operation_id']==op['id']}
            assert set(fields)=={'D','L','PROCESS','U','C'}
            assert all(a['machine_id']==machine for a in fields.values())
            assert fields['PROCESS']['end']-fields['PROCESS']['start']==ceil(f(alt['duration'])/unit)
            m = maps['machines'][machine]
            load, unload = fields['L']['start'], fields['U']['end']
            resources['machine',machine].append((load,unload))
            resources['buffer',m['in_buffer']].append((fields['D']['start'], fields['L']['end']))
            resources['buffer',m['out_buffer']].append((fields['U']['start'], fields['C']['end']))
            machine_windows = m['calendar']
            assert all(load>=w['end'] or unload<=w['start'] for w in machine_windows)
            checks['process_chains'] += 1
        for a in chain:
            arms = [item['id'] for item in a['resources'] if item['kind']=='arm']
            if a['type'] in {'C_source','D','L','U','C','D_sink'}:
                assert len(arms)==1
                arm = maps['arms'][arms[0]]
                assert a['end']-a['start']==ceil(f(arm['service_duration'])/unit)
                if a['machine_id']:
                    assert a['machine_id'] in arm['compatible_machines']
                else:
                    assert arm['serves_source'] if a['type']=='C_source' else arm['serves_sink']
                resources['arm',arms[0]].append((a['start'],a['end']))
                checks['arm_reservations'] += 1
    for vid, veh in maps['vehicles'].items():
        rows = [r for r in plan['vehicle_timeline'] if r['vehicle_id']==vid]
        rows = sorted(rows, key=lambda a:(a['start'],a['end']))
        seen = defaultdict(list)
        for path in groups[vid]:
            if path.get('action_id'):
                seen[path['action_id']].append(path)
        where = veh.get('initial_location_ref') or {'kind':'initial','id':vid}
        t, custody = 0, None
        for row in rows:
            assert row['start']==t<=row['end'] and row['origin']==where
            if row['type']!='WAIT':
                assert row['start']>=ceil(f(veh['availability'])/unit)
                link = row['action_id'] or 'timeline/'+row['id']
                segs = seen.get(link, [])
                if row['start']<row['end']:
                    assert segs and (segs[0]['start'],segs[-1]['end'])==(row['start'],row['end'])
                if segs:
                    for supported, pose in [(row['origin'],segs[0]['start_position']),
                                            (row['destination'],segs[-1]['end_position'])]:
                        if supported['kind'] in {'parking','dock'}:
                            kind = 'docks' if supported['kind']=='dock' else 'parking_slots'
                            assert pose==maps[kind][supported['id']]['position']
                if row['action_id']:
                    a = indexed[row['action_id']]
                    timeline_keys[a['id']] += 1
                    assert a['vehicle_id']==vid and row['type']==a['type']
                    assert (a['start'],a['end'])==(row['start'],row['end'])
                    kind, job = a['type'], a['job_id']
                    if kind in {'C_source','C'}:
                        assert custody is None and not row['loaded']
                        assert maps['jobs'][job]['load_class'] in veh['compatible_load_classes']
                        custody = job
                    else:
                        assert custody == job and row['loaded']
                        if kind in {'D','D_sink'}:
                            custody = None
                else:
                    assert custody is None and row['type']=='EMPTY_MOVE'
            else:
                assert bool(custody)==row['loaded']
            if row['origin']==row['destination'] and row['origin']['kind'] in {'dock','parking'}:
                resources[row['origin']['kind'],row['origin']['id']].append((row['start'],row['end']))
            t, where = row['end'], row['destination']
            checks['fleet_events'] += 1
        assert t==instance['horizon'] and custody is None
        if veh['terminal_parking_id']:
            assert where=={'kind':'parking','id':veh['terminal_parking_id']}
    assert all(timeline_keys[a['id']]==1 for a in actions if a['type'] in {'MOVE','C_source','C','D','D_sink'})
    for key, chunks in resources.items():
        peak = overlap_peak(chunks)
        assert peak<=caps[key], (key,peak,caps[key])
    ends = Counter((event['action'].get('job_id'),event['timestamp']) for event in trace['events']
                   if event['type']=='END' and event['action']['type']=='D_sink')
    assert ends==Counter(expected_deliveries.items())
    assert all(state['location']['kind']=='sink' for state in trace['snapshots'][-1]['pieces'].values())
    return dict(deliveries=expected_deliveries, occupancy_checks=checks,
                peak_occupancies={f'{kind}:{ident}':overlap_peak(rows) for (kind,ident),rows in sorted(resources.items())})


def concurrency(plan, segments, operational):
    rows = defaultdict(list)
    for move in segments:
        if move['type'] in {'MOVE','EMPTY_MOVE'} and move['start_position'] != move['end_position']:
            rows['moving'].append((move['start'],move['end'],move['vehicle_id'],move['job_id']))
    for action in plan['actions']:
        a,b,j = action['start'], action['end'], action['job_id']
        if action['type']=='PROCESS':
            rows['processing'].append((a,b,action['machine_id'],j))
        for r in action['resources']:
            if r['kind']=='arm':
                rows['handling'].append((a,b,r['id'],j))
        if action['type'] in {'C_source','C','D','D_sink'}:
            rows['transfers'].append((a,b,action['vehicle_id'],j))
    windows = sorted({t for group in rows.values() for a,b,_,_ in group for t in (a,b)})
    result = {}
    busy = 0
    for a,b in zip(windows,windows[1:]):
        simultaneous = False
        for label, group in rows.items():
            concurrent = {ident:j for lo,hi,ident,j in group if lo <= a < hi}
            if len(concurrent) > result.get(label, {}).get('peak', 0):
                result[label] = dict(peak=len(concurrent), interval=[a,b], resources_with_jobs=concurrent)
            if len(concurrent)>1:
                simultaneous = True
        busy += (b-a)*simultaneous
    return dict(category_peaks=result, denominator_ticks=operational,
                ticks_with_multiple_resources_in_same_category=busy,
                fraction_of_operational_window=busy/operational if operational else 0.0)


def review(file, expectation):
    bundle = read(file)
    assert bundle['trace']['status']=='COMPLETED' and bundle['report']['executable']
    assert bundle['plan']['trajectories']==bundle['trajectories']['segments']
    paths = defaultdict(list)
    for segment in bundle['trajectories']['segments']:
        paths[segment['vehicle_id']].append(segment)
    paths = {v:sorted(rows, key=lambda row:(row['start'],row['end'])) for v,rows in paths.items()}
    check1 = physical(bundle['instance'], paths)
    check2 = temporal(bundle['instance'], bundle['plan'], bundle['trace'], paths)
    loaded = sum(s['end']-s['start'] for rows in paths.values() for s in rows
                 if s['type'] in {'MOVE','TURN','EMPTY_MOVE'} and s['loaded'])
    empty = sum(s['end']-s['start'] for rows in paths.values() for s in rows
                if s['type'] in {'MOVE','TURN','EMPTY_MOVE'} and not s['loaded'])
    deliveries = max(check2['deliveries'].values())
    assert (deliveries,loaded+empty)==tuple(expectation)
    assert (deliveries,loaded+empty)==(bundle['plan']['objective'],bundle['plan']['movement_objective'])
    if bundle['plan']['method']=='operational_portfolio_search':
        assert bundle['plan']['status']=='FEASIBLE' and not bundle['plan']['lexicographic_optimal']
    operational = max(s['end'] for rows in paths.values() for s in rows if s['type']!='WAIT')
    return dict(bundle=str(file), input_sha256=sha(file), makespan=deliveries, movement=loaded+empty, loaded=loaded,
                empty=empty, operational_end=max(deliveries,operational),
                continuous_geometry=check1, temporal=check2,
                concurrency=concurrency(bundle['plan'],bundle['trajectories']['segments'],max(deliveries,operational)))


def main():
    cases = {
        'cell_initial_improvement': (PHASE/'evidence/operational_v1_cell_cold/bundle.json', (153,350)),
        'cell': (PHASE/'evidence/operational_v3_cell_cold/bundle.json', (153,348)),
        'expanded': (PHASE/'evidence/operational_v4_expanded_warm/bundle.json', (271,776)),
    }
    results = {}
    for name, (file, expectation) in cases.items():
        print(name, flush=True)
        results[name] = review(file, expectation)
    (REVIEW/'independent_geometry.json').write_text(json.dumps(
        dict(snapshot=EXPECTED_SNAPSHOT, cases=results),indent=2)+'\n')


if __name__=='__main__':
    main()
