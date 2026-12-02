"""Anytime mission assignment, routing and continuous replay qualification."""
from collections import defaultdict
from math import isfinite
from pathlib import Path
from time import monotonic

from fms.domain.spatial_solution import MISSION_SEARCH_METHOD, SpatialSolution
from fms.orchestration.snapshot import snapshot
from fms.routing import decomposed, parallel, parallel_events
from fms.routing.graph import build_graph
from fms.routing.mission_patterns import MissionPatterns, duration, reference
from fms.routing.reservations import ReservationTable, route, stationary
from fms.scheduling.fleet_model import initial, loc
from fms.validation.spacetime import digest


_LARGE_MISSION_COUNT = 12
_LEGACY_RESERVE_SECONDS = 60.0


class _RouteUnavailable(Exception):
    def __init__(self, status, evidence):
        self.status = status
        self.evidence = evidence


class _RouteTemplates:
    """Cache fixed paths within one instance, including the permanently idle fleet."""

    def __init__(self, instance, graphs=None):
        self.instance = instance
        self.end_yaws = {reference(loc(kind, place.id)): place.yaw
                         for kind, places in (('dock', instance.docks), ('parking', instance.parking_slots))
                         for place in places}
        self.graphs = dict(graphs or {})
        self.tables = {}
        self.completed = {}
        self.hits = 0
        self.misses = 0

    def table(self, idle):
        if idle not in self.tables:
            self.tables[idle] = ReservationTable(self.instance, [
                stationary(v.id, v.initial_position, v.initial_yaw, 0, self.instance.horizon)
                for v in self.instance.vehicles if v.id in idle
            ])
        return self.tables[idle]

    def path(self, vehicle, origin, destination, start_yaw, loaded, idle, deadline, *, omitted_edge=None):
        key = vehicle.id, origin, destination, start_yaw, loaded, idle, omitted_edge
        if key in self.completed:
            self.hits += 1
            return self.completed[key]
        self.misses += 1
        if vehicle.id not in self.graphs:
            graph = build_graph(self.instance, vehicle, deadline=deadline)
            if graph['status'] != 'OK':
                raise _RouteUnavailable(graph['status'], {'vehicle': vehicle.id, 'diagnostics': graph['diagnostics']})
            self.graphs[vehicle.id] = graph
        graph = self.graphs[vehicle.id]
        if omitted_edge is not None:
            start, end = omitted_edge
            graph = {**graph, 'edges': {**graph['edges'], start: [n for n in graph['edges'][start] if n != end]}}
        table = self.table(idle)
        if destination in graph['endpoints']:
            point = graph['nodes'][graph['endpoints'][destination]]['position']
            parked = stationary(vehicle.id, point, start_yaw, 0, 0)
            conflicts = table.conflicts(parked)
            if conflicts:
                raise _RouteUnavailable('ROUTING_NOT_FOUND', {
                    'vehicle': vehicle.id, 'destination': destination, 'idle_blockers': conflicts,
                })
        result = route(
            self.instance, vehicle, origin, destination, graph=graph, reservations=table,
            start_yaw=start_yaw, end_yaw=self.end_yaws.get(destination), loaded=loaded,
            max_seconds=max(0, min(self.instance.spatial_config.max_search_seconds, deadline-monotonic())),
        )
        if result['status'] != 'FOUND':
            raise _RouteUnavailable(result['status'], {
                'vehicle': vehicle.id, 'origin': origin, 'destination': destination, 'route_search': result,
            })
        self.completed[key] = result
        return result


class _IncumbentItineraries:
    """Preserve the geometry of a validated fleet while changing a few missions."""

    def __init__(self, raw, patterns):
        self.sequences = {row['vehicle_id']: tuple(row['mission_ids']) for row in raw['vehicle_sequences']}
        self.actions = defaultdict(list)
        self.activities = defaultdict(list)
        self.trajectories = defaultdict(list)
        self.paths = defaultdict(list)
        self.hits = 0
        latest = max((a for a in raw['actions'] if a['type'] == 'D_sink'), key=lambda a: a['end'])
        self.critical_job = latest['job_id']
        segments_by_activity = defaultdict(list)
        for row in raw['trajectories']:
            self.trajectories[row['vehicle_id']].append(row)
            if row['action_id'] is not None:
                segments_by_activity[row['action_id']].append(row)
        for action in raw['actions']:
            if action.get('mission_id'):
                self.actions[action['vehicle_id']].append(action)
        for row in raw['vehicle_timeline']:
            vehicle = row['vehicle_id']
            self.activities[vehicle].append(row)
            if row['type'] not in {'MOVE', 'EMPTY_MOVE'}:
                continue
            link = row['action_id'] or 'timeline/' + row['id']
            segments = segments_by_activity[link]
            if not segments:
                continue
            segments = sorted(segments, key=lambda s: (s['start'], s['end']))
            key = (vehicle, reference(row['origin']), reference(row['destination']),
                   segments[0]['start_yaw'], row['loaded'])
            self.paths[key].append((row['action_id'], dict(
                duration=duration(row), end_yaw=segments[-1]['end_yaw'],
                segments=[{**s, 'start': s['start']-row['start'], 'end': s['end']-row['start']} for s in segments],
            )))
        self.vehicle_ids = tuple(vehicle.id for vehicle in patterns.vehicles)

    def path(self, vehicle, origin, destination, yaw, loaded, action_id):
        paths = self.paths[vehicle, origin, destination, yaw, loaded]
        if not paths:
            return None
        self.hits += 1
        return min(paths, key=lambda item: (item[0] != action_id, item[1]['duration']))[1]

    def neighborhood(self, proposed, patterns):
        unchanged = set()
        releasable = {self.critical_job}
        for vehicle, chain in zip(self.vehicle_ids, proposed):
            before = self.sequences[vehicle]
            if before == chain:
                unchanged.add(vehicle)
            else:
                releasable.update(patterns.missions[mid].job for mid in (*before, *chain))
        return unchanged, sorted(releasable)


def _vehicle_action(action, vehicle):
    row = {**action, 'vehicle_id': vehicle, 'operation_id': action.get('operation_id')}
    for key in ('origin', 'destination'):
        if row[key]['kind'] in {'abstract_carrier', 'vehicle'}:
            row[key] = loc('vehicle', vehicle)
    row['resources'] = [loc('vehicle', vehicle) if r['kind'] in {'abstract_carrier', 'vehicle'} else r
                        for r in row['resources']]
    return row


def _itinerary(patterns, pattern, actions, assignments, routes, deadline, *, detour=None, incumbent=None):
    """Build provisional paths that agree in pose; times may be mutually infeasible."""
    actions = [{**row, 'vehicle_id': None} for row in actions if not row.get('mission_id')]
    timeline, segments, sequences = [], [], []
    idle = frozenset(v.id for v, chain in zip(patterns.vehicles, pattern) if not chain)
    unchanged = set() if incumbent is None else incumbent.neighborhood(pattern, patterns)[0]
    occupied_ids = {row['id'] for v in unchanged for row in incumbent.activities[v]}
    prefix = 'missions/timeline/'
    while any(ident.startswith(prefix) for ident in occupied_ids):
        prefix += 'new/'
    for index, (vehicle, chain) in enumerate(zip(patterns.vehicles, pattern)):
        vid = vehicle.id
        sequences.append(dict(vehicle_id=vid, mission_ids=list(chain)))
        if vid in unchanged:
            actions.extend(incumbent.actions[vid])
            timeline.extend(incumbent.activities[vid])
            segments.extend(incumbent.trajectories[vid])
            continue
        where, yaw, time = initial(vehicle), vehicle.initial_yaw, 0

        def event(kind, end, destination, mission=None, action=None, loaded=False):
            row = dict(id=f'{prefix}{len(timeline)}', type=kind, vehicle_id=vid,
                       start=time, end=end, origin=where, destination=destination,
                       mission_id=mission, action_id=action, loaded=loaded)
            timeline.append(row)
            return row

        def move(destination, *, mission=None, action=None):
            nonlocal where, yaw, time
            action_id = action['id'] if action is not None else None
            link = action_id or f'timeline/{prefix}{len(timeline)}'
            omitted = detour[1:] if detour and link == detour[0] else None
            origin, target, loaded = reference(where), reference(destination), action is not None
            found = None if incumbent is None else incumbent.path(vid, origin, target, yaw, loaded, action_id)
            if found is None:
                found = routes.path(vehicle, origin, target, yaw, loaded, idle, deadline, omitted_edge=omitted)
            end = time + found['duration']
            event('MOVE' if action is not None else 'EMPTY_MOVE', end, destination,
                  mission, action_id, action is not None)
            segments.extend({**s, 'start': s['start'] + time, 'end': s['end'] + time,
                             'action_id': link, 'job_id': action['job_id'] if action is not None else None}
                            for s in found['segments'])
            if action is not None:
                actions.append({**_vehicle_action(action, vid), 'start': time, 'end': end})
            where, yaw, time = destination, found['end_yaw'], end

        def service(action, loaded):
            nonlocal time
            end = time + duration(action)
            row = _vehicle_action(action, vid)
            actions.append({**row, 'start': time, 'end': end})
            event(action['type'], end, where, action['mission_id'], action['id'], loaded)
            if time < end:
                point = patterns.points[index][reference(where)]
                segments.append(stationary(vid, point, yaw, time, end, loaded=loaded, kind='SERVICE',
                                           action_id=action['id'], job_id=action['job_id']))
            time = end

        for mid in chain:
            mission = patterns.missions[mid]
            move(loc('dock', mission.move['origin_dock_id']), mission=mid)
            service(mission.load, False)
            move(loc('dock', mission.move['destination_dock_id']), mission=mid, action=mission.move)
            service(mission.unload, True)
        if chain and vehicle.terminal_parking_id:
            move(loc('parking', vehicle.terminal_parking_id))
    return dict(actions=actions, assignments=assignments, vehicle_sequences=sequences,
                vehicle_timeline=timeline, trajectories=segments)


def _detour_step(template, graphs):
    """Sample a different fixed path after the timing model reports a conflict."""
    moves = (s for s in template['trajectories'] if s['type'] in {'MOVE', 'EMPTY_MOVE'})
    segment = max(moves, key=duration, default=None)
    if segment is None:
        return None
    graph = graphs[segment['vehicle_id']]
    nodes = {tuple(node['position']): ident for ident, node in graph['nodes'].items()}
    return segment['action_id'], nodes[tuple(segment['start_position'])], nodes[tuple(segment['end_position'])]


def _candidate_patterns(patterns, start, deadline, max_iterations):
    if patterns.small_order_domain:
        unique = ()
        alternatives = patterns.small_orders()
    else:
        seeds = [patterns.greedy(policy) for policy in ('earliest_delivery', 'earliest_pickup', 'long_processing_first')]
        if start is not None:
            seeds.append(start)
        unique = tuple(dict.fromkeys(pattern for pattern in seeds if pattern is not None))
        alternatives = (insertion.pattern for seed in unique for insertion in patterns.insertions(seed))
    scores = {}
    for pattern in unique:
        score = patterns.estimate(pattern)
        if score is not None:
            scores[pattern] = score
    for pattern in alternatives:
        if monotonic() >= deadline:
            break
        if pattern not in scores:
            score = patterns.estimate(pattern)
            if score is not None:
                scores[pattern] = score
    scores = sorted(scores.items(), key=lambda item: (item[1], item[0]))
    return scores[:max_iterations]


def _nearby_orders(patterns, start, deadline, limit):
    """Sample different missions in both insertion and reassignment neighborhoods."""
    options = {False: [], True: []}
    used = tuple(map(bool, start))
    seen = set()
    for insertion in patterns.insertions(start):
        if monotonic() >= deadline:
            break
        if tuple(map(bool, insertion.pattern)) != used:
            # All preserved routes were validated for the incumbent's idle fleet.
            continue
        if insertion.pattern in seen:
            continue
        seen.add(insertion.pattern)
        score = patterns.estimate(insertion.pattern)
        if score is not None:
            options[insertion.source != insertion.target].append((insertion, score))
    families = []
    for cross_vehicle, rows in options.items():
        rows.sort(key=lambda item: (item[1], item[0].pattern))
        diverse = {}
        for insertion, score in rows:
            diverse.setdefault(insertion.mission_id, (insertion, score))
        families.append((cross_vehicle, list(diverse.values())))
    picks = []
    for index in range(limit):
        for cross_vehicle, rows in families:
            if index < len(rows):
                insertion, score = rows[index]
                picks.append((insertion.pattern, score, 'reassignment' if cross_vehicle else 'insertion'))
            if len(picks) == limit:
                return picks
    return picks


def _attempt_order(search, patterns, order, score, actions, assignments, templates, deadline, evaluate,
                   *, incumbent=None, neighborhood='rebuild'):
    evidence = {'sequences': {v.id: list(row) for v, row in zip(patterns.vehicles, order)},
                'surrogate_score': list(score), 'neighborhood': neighborhood}
    free_jobs = None
    if incumbent is not None:
        unchanged, free_jobs = incumbent.neighborhood(order, patterns)
        evidence['preserved_vehicle_itineraries'] = sorted(unchanged)
    detour = None
    for attempt in range(2):
        if monotonic() >= deadline or (attempt and detour is None):
            break
        route_start = monotonic()
        before_hits = incumbent.hits if incumbent is not None else 0
        observation = {**evidence, 'omitted_graph_edge': detour}
        try:
            template = _itinerary(patterns, order, actions, assignments, templates, deadline,
                                  detour=detour, incumbent=incumbent)
        except _RouteUnavailable as exc:
            search.attempts.append({**observation, 'stage': 'mission_routes', 'status': exc.status,
                                    'reason': exc.evidence, 'retained': False,
                                    'route_seconds': monotonic()-route_start})
            break
        route_seconds = monotonic() - route_start
        ceiling = search.incumbent.objective if search.incumbent is not None else search.instance.horizon
        data, retiming = parallel_events.repair_mission_pattern(search.instance, template, deadline,
                                                               root=search.root, max_objective=ceiling,
                                                               jobs=free_jobs)
        search.solver_seconds += retiming['solver_seconds']
        search.build_seconds += retiming['build_seconds']
        observation.update(retiming, route_seconds=route_seconds, route_cache_hits=templates.hits,
                           route_cache_misses=templates.misses)
        if incumbent is not None:
            observation['incumbent_path_reuses'] = incumbent.hits - before_hits
        if data is not None:
            graph_keys = {vid: graph['cache_key'] for vid, graph in templates.graphs.items()}
            candidate = search.to_plan(data, build_seconds=retiming['build_seconds'], graphs=graph_keys)
            evaluate(candidate, 'mission_order_timing', observation)
            break
        search.attempts.append({**observation, 'stage': 'mission_order_timing', 'retained': False})
        if incumbent is None and retiming['status'] == 'INFEASIBLE' and retiming.get('separations'):
            detour = _detour_step(template, templates.graphs)


def _continue_parallel(search, seed, max_iterations, graphs):
    """Use remaining time for whole-excursion neighborhoods from a compatible seed."""
    started = monotonic()
    saved = search.available()
    offset = len(search.history)

    def retain(plan):
        if parallel._score(plan) < parallel._score(search.incumbent):
            search.evaluate(plan, 'legacy_parallel_continuation', {
                'source_profile': 'spatial-parallel', 'source_plan_hash': digest(seed),
            })

    result = parallel.solve(search.instance, code_snapshot=search.code, root=search.root,
                            max_seconds=saved, max_iterations=max_iterations, warm_start=seed,
                            graphs=graphs, on_incumbent=retain)
    search.solver_seconds += result.metadata.get('cp_seconds', 0.0)
    search.build_seconds += result.build_runtime
    search.attempts.append({'stage': 'legacy_parallel_portfolio', 'status': result.status,
                            'retained': len(search.history) > offset, 'budget_seconds': saved,
                            'seed_objective': seed.objective, 'seed_plan_hash': digest(seed),
                            'wall_seconds': monotonic()-started, 'objective': result.objective,
                            'movement': result.movement_objective,
                            'build_seconds': result.build_runtime,
                            'solver_seconds': result.metadata.get('cp_seconds', 0.0),
                            'stop_reason': result.metadata.get('stop_reason'),
                            'search_attempts': result.metadata.get('search_attempts', [])})


def solve(instance, code_snapshot=None, *, root=None, max_seconds=None, max_iterations=8,
          warm_start=None, progress=None, on_incumbent=None, on_mission_incumbent=None, graphs=None,
          legacy_reserve_seconds=_LEGACY_RESERVE_SECONDS):
    """Compare complete, validated plans. Pattern and path restrictions are local."""
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1:
        raise ValueError('max_iterations must be positive')
    allowance = (instance.spatial_config.max_search_seconds * max(1, len(instance.jobs))
                 + instance.solver_config.max_time_seconds if max_seconds is None else max_seconds)
    if isinstance(allowance, bool) or not isfinite(allowance) or allowance < 0:
        raise ValueError('max_seconds must be finite and nonnegative')
    if isinstance(legacy_reserve_seconds, bool) or not isfinite(legacy_reserve_seconds) or legacy_reserve_seconds <= 0:
        raise ValueError('legacy_reserve_seconds must be finite and positive')
    code = code_snapshot or snapshot(Path(root or Path.cwd()).resolve())
    search = parallel._Search(instance, code, allowance, progress, method=MISSION_SEARCH_METHOD,
                              on_incumbent=on_incumbent)
    search.root = root
    best_mission, mission_evidence = None, None

    def record_mission(candidate, stage):
        nonlocal best_mission, mission_evidence
        best_mission = candidate
        mission_evidence = {'stage': stage, 'objective': candidate.objective,
                            'movement': candidate.movement_objective, 'elapsed_seconds': search.elapsed(),
                            'plan_hash': digest(candidate)}
        if on_mission_incumbent is not None:
            on_mission_incumbent(candidate)

    def evaluate_mission(candidate, stage, evidence):
        improves_family = best_mission is None or parallel._score(candidate) < parallel._score(best_mission)
        valid = search.evaluate(candidate, stage, evidence, validate_for_repair=improves_family)
        if valid and improves_family:
            search.attempts[-1]['retained_mission_family'] = True
            record_mission(candidate, stage)

    def finish(reason):
        plan = search.finish(reason)
        plan.metadata.update(winning_stage=search.history[-1]['stage'] if search.history else None,
                             best_mission_candidate=mission_evidence)
        return plan

    actions, assignments = [], []
    if warm_start is not None:
        warm = SpatialSolution.model_validate(warm_start)
        if warm.instance_hash != instance.content_hash() or warm.status not in {'FEASIBLE', 'OPTIMAL'}:
            raise ValueError('warm start must be feasible for the exact instance')
        if not search.evaluate(warm, 'explicit_warm_start', {'source_plan_hash': digest(warm)}):
            raise ValueError('warm start failed independent replay')
    elif search.available():
        previous = parallel.solve(instance, code_snapshot=code, root=root, max_seconds=search.available() * 0.25,
                                  max_iterations=min(4, max_iterations), graphs=graphs)
        search.solver_seconds += previous.metadata.get('cp_seconds', 0.0)
        search.build_seconds += previous.build_runtime
        if previous.status in {'FEASIBLE', 'OPTIMAL'}:
            search.evaluate(previous, 'cold_spatial_parallel_seed', {'solver_wall_seconds': previous.runtime})
        else:
            search.attempts.append({'stage': 'cold_spatial_parallel_seed', 'status': previous.status,
                                    'retained': False, 'reason': previous.metadata.get('stop_reason')})
    if search.incumbent is not None:
        incumbent = search.incumbent.model_dump(mode='json')
        actions, assignments = incumbent['actions'], incumbent['assignments']
    elif search.available():
        seed = decomposed.production_seed(instance, root=root, max_seconds=min(2.0, search.available() * 0.25))
        search.solver_seconds += seed['metadata']['runtime']
        search.build_seconds += seed['metadata']['build_runtime']
        search.attempts.append({'stage': 'production_selection', **seed['metadata'], 'retained': False})
        actions, assignments = seed['actions'], seed['assignments']
    if not actions or not search.available():
        return finish('SEARCH_BUDGET_EXHAUSTED' if not search.available() else 'NO_PRODUCTION_SELECTION')

    patterns = MissionPatterns(instance, actions)
    seed = search.incumbent
    templates = _RouteTemplates(instance, graphs)
    large = len(patterns.missions) >= _LARGE_MISSION_COUNT
    start = patterns.from_plan(seed) if seed is not None else None
    portfolio = (large and seed is not None and seed.method == parallel.METHOD
                 and search.available() > legacy_reserve_seconds + 5.0)

    def needs_legacy_continuation():
        return portfolio and search.incumbent.objective == seed.objective

    def mission_time():
        reserve = legacy_reserve_seconds if needs_legacy_continuation() else 0.0
        return max(0.0, search.available()-reserve)

    attempted = 0
    if large and start is not None and max_iterations > 1 and mission_time():
        rank_started = monotonic()
        nearby = _nearby_orders(patterns, start, rank_started + min(1.0, mission_time()*0.15),
                                min(6, max_iterations//2))
        search.attempts.append({'stage': 'nearby_mission_pattern_ranking', 'seconds': monotonic()-rank_started,
                                'patterns': len(nearby), 'purpose': 'heuristic order only, no global bound'})
        preserved = _IncumbentItineraries(incumbent, patterns)
        for index, (order, score, neighborhood) in enumerate(nearby):
            remaining = mission_time()
            if remaining <= 0:
                break
            # Leave a portion of the mission window for rebuilding more distant orders.
            deadline = monotonic() + min(4.0, remaining, max(0.10, remaining / (len(nearby)-index+2)))
            _attempt_order(search, patterns, order, score, actions, assignments, templates, deadline, evaluate_mission,
                           incumbent=preserved, neighborhood=neighborhood)
            attempted += 1

    start = patterns.from_plan(search.incumbent) if search.incumbent is not None else None
    rank_started = monotonic()
    remaining = mission_time()
    orders = (_candidate_patterns(patterns, start, rank_started + min(1.0, remaining * 0.18),
                                  max_iterations-attempted) if remaining else [])
    search.attempts.append({'stage': 'mission_pattern_ranking', 'seconds': monotonic()-rank_started,
                            'patterns': len(orders),
                            'strategy': 'small_compatible_orders' if patterns.small_order_domain else 'insertion_neighborhoods',
                            'purpose': 'heuristic order only, no global bound'})
    for index, (order, score) in enumerate(orders):
        remaining = mission_time()
        if remaining <= 0:
            break
        remaining_patterns = len(orders) - index
        deadline = monotonic() + min(remaining, max(0.10, 2 * remaining / remaining_patterns))
        _attempt_order(search, patterns, order, score, actions, assignments, templates, deadline, evaluate_mission)
    if needs_legacy_continuation() and search.available() >= legacy_reserve_seconds-5.0:
        _continue_parallel(search, seed, max_iterations, graphs)
    if search.incumbent is not None and search.incumbent.method == MISSION_SEARCH_METHOD and search.available():
        previous = search.incumbent
        search.reroute(templates.graphs, min(3.0, search.available() * 0.5))
        if search.incumbent is not previous:
            record_mission(search.incumbent, search.history[-1]['stage'])
    return finish('SEARCH_BUDGET_EXHAUSTED' if not search.available() else 'MISSION_NEIGHBORHOOD_COMPLETE')
