"""Anytime mission assignment, routing and continuous replay qualification."""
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


def _vehicle_action(action, vehicle):
    row = {**action, 'vehicle_id': vehicle, 'operation_id': action.get('operation_id')}
    for key in ('origin', 'destination'):
        if row[key]['kind'] in {'abstract_carrier', 'vehicle'}:
            row[key] = loc('vehicle', vehicle)
    row['resources'] = [loc('vehicle', vehicle) if r['kind'] in {'abstract_carrier', 'vehicle'} else r
                        for r in row['resources']]
    return row


def _itinerary(patterns, pattern, actions, assignments, routes, deadline, *, detour=None):
    """Build provisional paths that agree in pose; times may be mutually infeasible."""
    actions = [{**row, 'vehicle_id': None} for row in actions if not row.get('mission_id')]
    timeline, segments, sequences = [], [], []
    idle = frozenset(v.id for v, chain in zip(patterns.vehicles, pattern) if not chain)
    for index, (vehicle, chain) in enumerate(zip(patterns.vehicles, pattern)):
        vid = vehicle.id
        sequences.append(dict(vehicle_id=vid, mission_ids=list(chain)))
        where, yaw, time = initial(vehicle), vehicle.initial_yaw, 0

        def event(kind, end, destination, mission=None, action=None, loaded=False):
            row = dict(id=f'missions/timeline/{len(timeline)}', type=kind, vehicle_id=vid,
                       start=time, end=end, origin=where, destination=destination,
                       mission_id=mission, action_id=action, loaded=loaded)
            timeline.append(row)
            return row

        def move(destination, *, mission=None, action=None):
            nonlocal where, yaw, time
            action_id = action['id'] if action is not None else None
            link = action_id or f'timeline/missions/timeline/{len(timeline)}'
            omitted = detour[1:] if detour and link == detour[0] else None
            found = routes.path(vehicle, reference(where), reference(destination), yaw, action is not None,
                                idle, deadline, omitted_edge=omitted)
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
    seeds = [patterns.greedy(policy) for policy in ('earliest_delivery', 'earliest_pickup', 'long_processing_first')]
    if start is not None:
        seeds.append(start)
    unique = tuple(dict.fromkeys(pattern for pattern in seeds if pattern is not None))
    scores = {}
    for pattern in unique:
        score = patterns.estimate(pattern)
        if score is not None:
            scores[pattern] = score
    for seed in unique:
        for pattern in patterns.insertions(seed):
            if monotonic() >= deadline:
                break
            if pattern not in scores:
                score = patterns.estimate(pattern)
                if score is not None:
                    scores[pattern] = score
    scores = sorted(scores.items(), key=lambda item: (item[1], item[0]))
    return scores[:max_iterations]


def solve(instance, code_snapshot=None, *, root=None, max_seconds=None, max_iterations=8,
          warm_start=None, progress=None, on_incumbent=None, graphs=None):
    """Compare complete, validated plans. Pattern and path restrictions are local."""
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1:
        raise ValueError('max_iterations must be positive')
    allowance = (instance.spatial_config.max_search_seconds * max(1, len(instance.jobs))
                 + instance.solver_config.max_time_seconds if max_seconds is None else max_seconds)
    if isinstance(allowance, bool) or not isfinite(allowance) or allowance < 0:
        raise ValueError('max_seconds must be finite and nonnegative')
    code = code_snapshot or snapshot(Path(root or Path.cwd()).resolve())
    search = parallel._Search(instance, code, allowance, progress, method=MISSION_SEARCH_METHOD,
                              on_incumbent=on_incumbent)
    search.root = root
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
        return search.finish('SEARCH_BUDGET_EXHAUSTED' if not search.available() else 'NO_PRODUCTION_SELECTION')

    patterns = MissionPatterns(instance, actions)
    start = patterns.from_plan(search.incumbent) if search.incumbent is not None else None
    rank_started = monotonic()
    orders = _candidate_patterns(patterns, start, rank_started + min(1.0, search.available() * 0.18), max_iterations)
    search.attempts.append({'stage': 'mission_pattern_ranking', 'seconds': monotonic()-rank_started,
                            'patterns': len(orders), 'purpose': 'heuristic order only, no global bound'})
    templates = _RouteTemplates(instance, graphs)
    for index, (order, score) in enumerate(orders):
        if not search.available():
            break
        remaining_patterns = len(orders) - index
        allowance = min(search.available(), max(0.10, 2 * search.available() / remaining_patterns))
        deadline = monotonic() + allowance
        evidence = {'sequences': {v.id: list(row) for v, row in zip(patterns.vehicles, order)},
                    'surrogate_score': list(score)}
        detour = None
        for attempt in range(2):
            if attempt and (detour is None or monotonic() >= deadline):
                break
            route_start = monotonic()
            observation = {**evidence, 'omitted_graph_edge': detour}
            try:
                template = _itinerary(patterns, order, actions, assignments, templates, deadline, detour=detour)
            except _RouteUnavailable as exc:
                search.attempts.append({**observation, 'stage': 'mission_routes', 'status': exc.status,
                                        'reason': exc.evidence, 'retained': False})
                break
            route_seconds = monotonic() - route_start
            ceiling = search.incumbent.objective if search.incumbent is not None else instance.horizon
            data, retiming = parallel_events.repair_mission_pattern(instance, template, deadline,
                                                                   root=root, max_objective=ceiling)
            search.solver_seconds += retiming['solver_seconds']
            search.build_seconds += retiming['build_seconds']
            observation.update(retiming, route_seconds=route_seconds, route_cache_hits=templates.hits,
                               route_cache_misses=templates.misses)
            if data is not None:
                graph_keys = {vid: graph['cache_key'] for vid, graph in templates.graphs.items()}
                candidate = search.to_plan(data, build_seconds=retiming['build_seconds'], graphs=graph_keys)
                search.evaluate(candidate, 'mission_order_timing', observation)
                break
            search.attempts.append({**observation, 'stage': 'mission_order_timing', 'retained': False})
            if retiming['status'] == 'INFEASIBLE' and retiming.get('separations'):
                detour = _detour_step(template, templates.graphs)
    if search.incumbent is not None and search.incumbent.method == MISSION_SEARCH_METHOD and search.available():
        search.reroute(templates.graphs, min(3.0, search.available() * 0.5))
    return search.finish('SEARCH_BUDGET_EXHAUSTED' if not search.available() else 'MISSION_NEIGHBORHOOD_COMPLETE')
