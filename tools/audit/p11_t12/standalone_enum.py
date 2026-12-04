"""P11-T12 audit tool (not maintained): standalone exhaustive enumerator.

It does NOT import fms (neither fms.routing nor fms.validation). It reads the
serialized instance (instance_<yaw>.json) and the serialized finite graph
(graph_<yaw>.json) written by oracle_check.py --dump, and enumerates every
tick-by-tick joint schedule of the one-job/one-operation/one-vehicle instance
(7 handling stages: C_source, D, L, PROCESS, U, C, D_sink), with the vehicle
following the finite oriented automaton of the graph.

Orientation semantics are implemented explicitly in two variants:

  ff8f5dd  headings canonicalized with (y+pi) mod 2pi - pi; a TURN between two
           headings exists only if |delta| > 1e-10; a dock with yaw accepts a
           heading h iff |delta(h, yaw)| <= yaw_tolerance + 1e-10 (extra slack);
           a differential MOVE needs |delta(h, edge direction)| <= 1e-10.
  851f0d1  headings kept as represented (no canonicalization); a TURN exists
           between any two distinct represented headings (turn_seconds > 0);
           a dock with yaw accepts h iff h == yaw or |shortest arc| <=
           yaw_tolerance (declared tolerance, no extra slack; 0 means exact);
           a differential MOVE needs |shortest arc(h, direction)| <= 1e-10;
           transitions longer than the horizon are pruned.

Durations: TURN ticks = max(1, ceil(|arc| / (pi/2) * turn_seconds / unit));
MOVE ticks = max(1, smallest k with k*speed*unit >= distance), computed with
Fractions on the squared distance; service ticks = ceil(service/unit) of an
eligible arm (reach check); PROCESS = ceil(duration/unit).
Objective: lexicographic (completion tick of D_sink, number of non-WAIT ticks).

Usage: python3 standalone_enum.py --semantics {ff8f5dd,851f0d1} --dump DIR [--yaw 5e-11] [--out FILE]
"""
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

DIRECTIONAL_TOL = 1e-10
HALF_PI = Fraction(math.pi) / 2


def ceil_ticks(seconds, unit):
    q = Fraction(seconds) / Fraction(unit)
    return -((-q.numerator) // q.denominator)


def wrap_old(a, b):
    return (b - a + math.pi) % (2 * math.pi) - math.pi


def arc_new(a, b):
    """Shortest signed arc of two represented headings (exact for |gap| <= 3)."""
    if a == b:
        return Fraction(0)
    gap = Fraction(b) - Fraction(a)
    if abs(gap) <= 3:
        return gap
    tau = 2 * Fraction(math.pi)
    turns = (gap / tau + Fraction(1, 2)) // 1
    return gap - turns * tau


class Semantics:
    def __init__(self, name):
        if name not in ('ff8f5dd', '851f0d1'):
            raise ValueError(name)
        self.name = name

    def heading(self, y):
        return (y + math.pi) % (2 * math.pi) - math.pi if self.name == 'ff8f5dd' else y

    def arc(self, a, b):
        return Fraction(wrap_old(a, b)) if self.name == 'ff8f5dd' else arc_new(a, b)

    def turn_exists(self, a, b):
        if self.name == 'ff8f5dd':
            return abs(wrap_old(a, b)) > DIRECTIONAL_TOL
        return a != b

    def service_ok(self, h, yaw, tolerance):
        if yaw is None:
            return True
        if self.name == 'ff8f5dd':
            return abs(wrap_old(h, yaw)) <= tolerance + 1e-10
        return h == yaw or abs(arc_new(h, yaw)) <= Fraction(tolerance)

    def move_ok(self, h, direction):
        return abs(self.arc(h, direction)) <= Fraction(DIRECTIONAL_TOL)


def move_ticks(p, q, speed, unit):
    d2 = sum((Fraction(q[i]) - Fraction(p[i])) ** 2 for i in range(2))
    step = Fraction(speed) * Fraction(unit)
    k = 1
    while (k * step) ** 2 < d2:
        k += 1
    return k


def turn_ticks(arc, turn_seconds, unit):
    q = abs(arc) / HALF_PI * Fraction(turn_seconds) / Fraction(unit)
    return max(1, -((-q.numerator) // q.denominator))


def automaton(inst, vehicle, graph, sem):
    nodes, edges = graph['nodes'], graph['edges']
    differential = vehicle['profile']['motion'] == 'differential'
    turn_seconds = vehicle['profile']['turn_seconds']
    unit = inst['time_unit']['seconds_per_tick']
    locations = inst['docks'] + inst['parking_slots']
    headings = {sem.heading(vehicle['initial_yaw'])}
    headings.update(sem.heading(x['yaw']) for x in locations if x['yaw'] is not None)
    if differential:
        for a, bs in edges.items():
            for b in bs:
                p, q = nodes[a]['position'], nodes[b]['position']
                headings.add(sem.heading(math.atan2(q[1] - p[1], q[0] - p[0])))
    headings = sorted(headings)
    names, angles, adj = [], [], []
    base = {}

    def new_state(name, angle):
        names.append(name); angles.append(angle); adj.append([])
        return len(names) - 1

    for n in nodes:
        for h in headings:
            base[n, h] = new_state(n, h)

    def chain(a, b, duration):
        if sem.name == '851f0d1' and duration > inst['horizon']:
            return
        previous = a
        for k in range(1, duration + 1):
            target = b if k == duration else new_state(None, None)
            adj[previous].append((target, 1))
            previous = target

    for n, row in nodes.items():
        for h in headings:
            a = base[n, h]
            if row.get('can_wait', False):
                adj[a].append((a, 0))
            if turn_seconds > 0:
                for h2 in headings:
                    if sem.turn_exists(h, h2):
                        chain(a, base[n, h2], turn_ticks(sem.arc(h, h2), turn_seconds, unit))
            for dest in edges.get(n, []):
                p, q = row['position'], nodes[dest]['position']
                direction = sem.heading(math.atan2(q[1] - p[1], q[0] - p[0]))
                if differential and not sem.move_ok(h, direction):
                    continue
                chain(a, base[dest, h], move_ticks(p, q, vehicle['profile']['speed'], unit))
    initial = base[graph['endpoints']['initial:' + vehicle['id']], sem.heading(vehicle['initial_yaw'])]
    return dict(names=names, angles=angles, adj=adj, initial=initial, endpoints=graph['endpoints'])


def enumerate_instance(inst, graphs, sem):
    if len(inst['vehicles']) != 1 or len(inst['jobs']) != 1 or len(inst['jobs'][0]['operations']) != 1:
        raise ValueError('standalone enumerator supports one vehicle, one job, one operation')
    if inst['obstacles']:
        raise ValueError('standalone enumerator supports no obstacles')
    vehicle = inst['vehicles'][0]
    job = inst['jobs'][0]
    unit = inst['time_unit']['seconds_per_tick']
    auto = automaton(inst, vehicle, graphs[vehicle['id']], sem)
    docks = {d['id']: d for d in inst['docks']}
    buffers = {b['id']: b for b in inst['buffers']}
    machines = {m['id']: m for m in inst['machines']}
    source, sink = docks[inst['layout']['source_dock_id']], docks[inst['layout']['sink_dock_id']]
    release = ceil_ticks(job['release'], unit)
    availability = ceil_ticks(vehicle['availability'], unit)
    if vehicle['terminal_parking_id'] is not None:
        raise ValueError('standalone enumerator supports no terminal parking')

    def at(s, dock):
        return auto['names'][s] == auto['endpoints'].get('dock:' + dock['id']) and \
            sem.service_ok(auto['angles'][s], dock['yaw'], dock['yaw_tolerance'])

    best = None
    stats = dict(states=0, transitions=0)
    for alternative in job['operations'][0]['alternatives']:
        m = machines[alternative['machine_id']]
        bi, bo, dock = buffers[m['in_buffer']], buffers[m['out_buffer']], docks[m['dock']]
        points = [(inst['layout']['source'], source['position']), (dock['position'], bi['position']),
                  (bi['position'], m['position']), None, (m['position'], bo['position']),
                  (bo['position'], dock['position']), (sink['position'], inst['layout']['sink'])]
        durations = []
        for stage in range(7):
            if stage == 3:
                durations.append([ceil_ticks(alternative['duration'], unit)])
                continue
            eligible = set()
            for arm in inst['arms']:
                role = arm['serves_source'] if stage == 0 else arm['serves_sink'] if stage == 6 \
                    else m['id'] in arm['compatible_machines']
                if role and all(math.dist(arm['position'], p) <= arm['reach'] + 1e-9 for p in points[stage]):
                    eligible.add(ceil_ticks(arm['service_duration'], unit))
            durations.append(sorted(eligible))
        if any(not row for row in durations):
            continue
        stage_dock = {0: source, 1: dock, 5: dock, 6: sink}
        # key: (stage, remaining, vehicle_state, completion, unloaded, departed)
        # unloaded/departed track movement since the carrier's latest unload
        # (end of D or D_sink); a later load (C_source or C) clears both.
        states = {(0, 0, auto['initial'], -1, False, False): 0}
        for tick in range(inst['horizon']):
            stats['states'] += len(states)
            future = {}
            for (stage, remaining, s, completion, unloaded, departed), movement in states.items():
                choices = [(remaining, False)]
                if remaining == 0 and stage < 7 and (stage != 0 or tick >= release):
                    if stage not in stage_dock or (tick >= availability and at(s, stage_dock[stage])):
                        choices += [(d, True) for d in durations[stage]]
                for active, starting in choices:
                    busy = stage in (3, 4) or (stage == 2 and active > 0)
                    if busy and any(w['start'] < tick + 1 and tick < w['end'] for w in m['calendar']):
                        continue
                    locked = active > 0 and stage in (0, 1, 5, 6)
                    moves = [mv for mv in auto['adj'][s] if mv == (s, 0)] if (locked or tick < availability) \
                        else auto['adj'][s]
                    for target, motion in moves:
                        stats['transitions'] += 1
                        nstage, nrem, ncomp = stage, max(0, active - 1), completion
                        nunl, ndep = unloaded, departed
                        if starting and stage in (0, 5):
                            nunl = ndep = False
                        if motion and nunl:
                            ndep = True
                        if active == 1:
                            nstage += 1
                            if stage == 6:
                                ncomp = tick + 1
                            if stage in (1, 6):
                                nunl, ndep = True, False
                        key = (nstage, nrem, target, ncomp, nunl, ndep)
                        cost = movement + motion
                        if cost < future.get(key, math.inf):
                            future[key] = cost
            states = future
            if not states:
                break
        for (stage, remaining, s, completion, unloaded, departed), movement in states.items():
            if stage != 7 or remaining or departed:
                continue
            score = (completion, movement)
            if best is None or score < best:
                best = score
    return dict(status='OPTIMAL' if best else 'INFEASIBLE', exhaustive=True,
                objective=best[0] if best else None, movement_objective=best[1] if best else None,
                automaton_states=len(auto['names']), automaton_transitions=sum(map(len, auto['adj'])), **stats)


def parse_opts(spec, argv=None):
    """Minimal '--name value' option parser for this audit script.

    spec maps an option name to (kind, required); kind is 'str', 'list' (repeatable float) or 'flag'.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    vals = {k: [] if kind == 'list' else False if kind == 'flag' else None for k, (kind, _) in spec.items()}
    while argv:
        tok = argv.pop(0)
        key = tok[2:].replace('-', '_') if tok.startswith('--') else None
        if key not in spec:
            sys.exit(f'unknown argument: {tok}')
        kind = spec[key][0]
        if kind == 'flag':
            vals[key] = True
            continue
        if not argv:
            sys.exit(f'missing value for {tok}')
        value = argv.pop(0)
        if kind == 'list':
            vals[key].append(float(value))
        else:
            vals[key] = value
    missing = [k for k, (_, req) in spec.items() if req and vals[k] in (None, [])]
    if missing:
        sys.exit('missing required options: ' + ', '.join('--' + k for k in missing))
    return SimpleNamespace(**vals)


def main():
    args = parse_opts({'semantics': ('str', True), 'dump': ('str', True), 'yaw': ('list', False), 'out': ('str', False)})
    if args.semantics not in ('ff8f5dd', '851f0d1'):
        sys.exit('--semantics must be ff8f5dd or 851f0d1')
    rows = []
    for required_yaw in args.yaw or [5e-11, 5e-10]:
        inst = json.loads((Path(args.dump) / f'instance_{required_yaw!r}.json').read_text())
        graphs = json.loads((Path(args.dump) / f'graph_{required_yaw!r}.json').read_text())
        result = enumerate_instance(inst, graphs, Semantics(args.semantics))
        rows.append(dict(method='standalone', semantics=args.semantics, required_yaw=required_yaw, **result))
    text = json.dumps(rows, indent=1)
    if args.out:
        Path(args.out).write_text(text)
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
