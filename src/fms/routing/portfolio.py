"""Budgeted operational search over coordinated schedule, route and mode proposals."""

from collections import Counter
from itertools import combinations, product
from math import isfinite
from random import Random

from fms.domain.spatial_solution import PORTFOLIO_SEARCH_METHOD, SpatialSolution
from fms.orchestration.snapshot import build_snapshot
from fms.orchestration.solver_budget import RecoverableSolverError, recoverable_solver_errors
from fms.routing import decomposed, lns, parallel, parallel_events, parallel_missions, portfolio_pickups, portfolio_routes, work_budget
from fms.routing.mission_patterns import MissionPatterns
from fms.routing.parallel_collision_cache import CollisionCache
from fms.routing.work_budget import now, wall
from fms.validation.spacetime import digest, plan_digest


_POLICIES = {'portfolio', 'fixed_timing', 'no_routes', 'no_modes', 'no_cache', 'no_anchor',
             'arm_repair', 'missions_first', 'lns'}


def _late_jobs(plan):
    return [a.job_id for a in sorted((a for a in plan.actions if a.type == 'D_sink'),
                                     key=lambda a: (-a.end, a.job_id))]


def _coordinated_advance(search, graph_cache, deadline, jobs, *, arm_repair=None):
    raw = search.incumbent.model_dump(mode='json')
    observations = Counter()
    started = wall()
    for job in jobs:
        chain = sorted((row for row in raw['actions'] if row['job_id'] == job),
                       key=lambda row: (row['start'], row['end']))
        scopes = [right['start'] for left, right in zip(chain, chain[1:]) if right['start'] > left['end']]
        for offset, scope in product((1, 2, 4, 8, 3, 6), [0, *reversed(scopes[-2:])]):
            if now() >= deadline:
                break
            proposal, moves = portfolio_routes.advance_job(search.instance, raw, job, offset, from_tick=scope)
            if proposal is None:
                observations['blocked_access_or_order'] += 1
                continue
            evidence = {'advanced_job': job, 'advance_ticks': offset, 'suffix_begin_tick': scope}
            if search.evaluate(search.to_plan(proposal), 'coordinated_schedule', evidence):
                continue
            if arm_repair is not None:
                arm_repair(proposal, search.attempts[-1], deadline)
            for row in portfolio_routes.conflict_legs(search.instance, proposal, moves)[:3]:
                until = min(deadline, now()+0.55)
                for repair in portfolio_routes.alternate_leg(search.instance, proposal, row, until,
                                                              graph_cache, observations):
                    search.evaluate(search.to_plan(repair), 'coordinated_route_and_schedule',
                                    {**evidence, 'routed_leg': row['id'], 'routed_vehicle': row['vehicle_id']})
    search.attempts.append(dict(stage='bilateral_neighborhood', status='SAMPLED', retained=False,
                                wall_seconds=wall()-started, exploration=dict(observations)))


def _compact_routes(search, graphs, deadline):
    raw = search.incumbent.model_dump(mode='json')
    observations = Counter()
    started = wall()
    for excess, row in portfolio_routes.compressible_legs(search.instance, raw)[:16]:
        if now() >= deadline:
            break
        improved = False
        for delay in (0, int(excess)):
            until = min(deadline, now()+0.35)
            for data in portfolio_routes.alternate_leg(search.instance, raw, row, until, graphs, observations,
                                                      compact=True, delay=delay):
                tested = search.to_plan(data)
                evidence = {'routed_leg': row['id'], 'routed_vehicle': row['vehicle_id'], 'delay_ticks': delay}
                if search.evaluate(tested, 'compact_route_envelope', evidence):
                    raw = tested.model_dump(mode='json')
                    improved = True
                    break
            if improved:
                break
    search.attempts.append(dict(stage='route_envelope_neighborhood', status='SAMPLED', retained=False,
                                wall_seconds=wall()-started, exploration=dict(observations)))


def _connect_pickups(search, graphs, cache, deadline, *, repair_queue):
    observations = Counter()
    began = wall()
    tested = set()
    while now() < deadline and len(tested) < 8:
        raw = search.incumbent.model_dump(mode='json')
        stop = next((s for s in portfolio_routes.intermediate_parking(raw) if s[1]['id'] not in tested), None)
        if stop is None:
            break
        left, right, pickup = stop
        tested.add(right['id'])
        candidate = portfolio_routes.bypass_parking(search.instance, raw, stop, graphs, deadline, observations)
        if candidate is not None:
            context = {'via_parking': left['destination']['id'], 'pickup': pickup['action_id'],
                       'routed_vehicle': left['vehicle_id']}
            search.evaluate(search.to_plan(candidate), 'direct_connection_to_pickup', context)
            if repair_queue:
                local = min(deadline, now()+1.4)
                _repair(search, candidate, 'connection_and_queue_repair', local, cache, context, max_shift=6)
    search.attempts.append(dict(stage='parking_connection_neighborhood', status='SAMPLED', retained=False,
                                wall_seconds=wall()-began, exploration=dict(observations)))


def _prepare_pickup_headings(search, cache, deadline):
    proposals = portfolio_pickups.advance_pickup_heading(search.instance, search.incumbent, deadline)
    for data, evidence in proposals:
        if search.evaluate(search.to_plan(data), 'pickup_heading', evidence):
            break
        _repair(search, data, 'pickup_heading_timing', min(deadline, now()+1.0),
                cache, evidence, max_shift=10)
        if search.attempts[-1].get('retained'):
            break


def _swap_complete_jobs(patterns, order, job_pair):
    left, right = job_pair
    owners = {job: [index for index, chain in enumerate(order)
                    if any(mid in chain for mid in patterns.chains[job])] for job in job_pair}
    if any(len(indexes) != 1 for indexes in owners.values()):
        return None
    chains = []
    for chain in order:
        output = []
        for mission in chain:
            job = patterns.missions[mission].job
            if job not in owners:
                output.append(mission)
            elif mission == patterns.chains[job][0]:
                output.extend(patterns.chains[right if job == left else left])
        chains.append(tuple(output))
    return tuple(chains)


def _orders(patterns, base, jobs, deadline, rng):
    candidates = {}

    def add(order, family):
        if now() < deadline and order is not None and order not in candidates:
            cost = patterns.estimate(order)
            if cost is not None:
                candidates[order] = (family, cost)

    add(base, 'current_order_rebuilt')
    if patterns.small_order_domain:
        for order in patterns.small_orders():
            add(order, 'enumerated_order')
    else:
        for policy in ('earliest_delivery', 'earliest_pickup', 'long_processing_first'):
            add(patterns.greedy(policy), policy)
        for pair in combinations(jobs, 2):
            add(_swap_complete_jobs(patterns, base, pair), 'job_exchange')
        alternatives = parallel_missions._nearby_orders(patterns, base, min(deadline, now()+0.35), 6)
        for order, _, family in alternatives:
            add(order, family)
    ranked = sorted(candidates, key=lambda order: (candidates[order][1], rng.random(), order))
    if base in ranked:
        ranked.remove(base)
        ranked.insert(0, base)
    return [(order, *candidates[order]) for order in ranked]


def _solver_stage(search, stage, solve, **evidence):
    started = wall()
    try:
        with recoverable_solver_errors() as scope:
            return solve()
    except RecoverableSolverError as exc:
        if exc.scope is not scope:
            raise
        search.attempts.append({**evidence, **exc.diagnostic(), 'stage': stage, 'retained': False,
                                'incumbent_available': search.incumbent is not None,
                                'wall_seconds': wall() - started})
        return None


def _repair(search, template, stage, deadline, cache, evidence, *, jobs=None, trace_route=None, max_shift=None,
            max_objective=None):
    if now() >= deadline:
        return
    trace_route = trace_route or {}
    key = digest({field: template[field] for field in ('actions', 'vehicle_timeline', 'trajectories', 'assignments')})
    ceiling = search.incumbent.objective if max_objective is None else max_objective
    identity = ('portfolio_event', key, ceiling, tuple(sorted(jobs or ())), max_shift)
    if identity in search.neighborhood_keys:
        search.attempts.append(dict(**evidence, stage=stage, retained=False, status='DUPLICATE_TEMPLATE'))
        return
    search.neighborhood_keys.add(identity)
    context = {**evidence, **trace_route, 'template_hash': key, 'tested_ceiling_ticks': ceiling}
    result = _solver_stage(
        search, stage,
        lambda: parallel_events.repair_mission_pattern(search.instance, template, deadline, root=search.root,
                                                       max_objective=ceiling, jobs=jobs, collision_cache=cache,
                                                       max_shift=max_shift),
        **context,
    )
    if result is None:
        return
    data, timing = result
    search.solver_seconds += timing['solver_seconds']
    search.build_seconds += timing['build_seconds']
    observation = {**timing, **context, 'stage': stage}
    if data is None:
        search.attempts.append({**observation, 'retained': False})
    else:
        search.evaluate(search.to_plan(data), stage, observation)


def _arm_conflict(actions, diagnostics):
    for issue in diagnostics:
        if not isinstance(issue, dict) or issue.get('code') != 'ARM_CAPACITY':
            continue
        arm, tick = issue['resource_id'], issue['timestamp']
        active = [a for a in actions if a['start'] <= tick < a['end']
                  and {'kind': 'arm', 'id': arm} in a['resources']]
        if len(active) >= 2:
            return arm, tick, active
    return None


def _repair_arm_conflict(search, proposal, rejected, deadline, cache, routes):
    conflict = _arm_conflict(proposal['actions'], rejected.get('diagnostics', []))
    if conflict is None:
        return
    arm, tick, actions = conflict
    jobs = sorted({a['job_id'] for a in actions})
    key = ('arm_neighborhood', arm, tuple(jobs), search.history[-1]['action_trajectory_hash'])
    if key in search.neighborhood_keys:
        return
    search.neighborhood_keys.add(key)
    deadline = min(deadline, now()+3.25)
    ceiling = search.incumbent.objective-1
    evidence = {'arm': arm, 'conflict_tick': tick, 'conflict_actions': [a['id'] for a in actions], 'jobs': jobs}
    _repair(search, proposal, 'arm_queue_timing', min(deadline, now()+0.85), cache, evidence,
            jobs=jobs, max_shift=10, max_objective=ceiling)
    if search.incumbent.objective <= ceiling or now() >= deadline:
        return
    raw = search.incumbent.model_dump(mode='json')
    patterns = MissionPatterns(search.instance, raw['actions'])
    base = patterns.from_plan(search.incumbent)
    preserved = parallel_missions._IncumbentItineraries(raw, patterns)
    missions = {a['mission_id']: abs(a['end']-tick) for a in raw['actions']
                if a['type'] == 'MOVE' and a['job_id'] in jobs}
    options = {}
    rank_deadline = min(deadline, now()+0.25)
    for insertion in patterns.insertions(base):
        if now() >= rank_deadline:
            break
        if insertion.mission_id not in missions or tuple(map(bool, insertion.pattern)) != tuple(map(bool, base)):
            continue
        if insertion.pattern not in options:
            score = patterns.estimate(insertion.pattern)
            if score is not None:
                options[insertion.pattern] = (missions[insertion.mission_id], score, insertion.mission_id)
    for order, (_, score, mission) in sorted(options.items(), key=lambda item: (item[1], item[0]))[:2]:
        if now() >= deadline:
            break
        detail = {**evidence, 'reordered_mission': mission, 'surrogate': list(score)}
        local = min(deadline, now()+1.25)
        try:
            template = parallel_missions._itinerary(patterns, order, raw['actions'], raw['assignments'], routes,
                                                    local, incumbent=preserved)
        except parallel_missions._RouteUnavailable as exc:
            search.attempts.append({**detail, 'stage': 'arm_queue_itinerary', 'status': exc.status,
                                    'reason': exc.evidence, 'retained': False})
            continue
        _, affected = preserved.neighborhood(order, patterns)
        _repair(search, template, 'arm_queue_itinerary', local, cache, detail,
                jobs=sorted(set(jobs).union(affected)), max_objective=min(ceiling, search.incumbent.objective))


def _rebuild(search, routes, cache, rng, seed, budget, stage, mode=None):
    started = now()
    deadline = min(search.deadline, started+budget)
    if started >= deadline:
        return
    actions = seed['actions']
    patterns = MissionPatterns(search.instance, actions)
    base = patterns.from_plan(search.incumbent)
    orders = _orders(patterns, base, _late_jobs(search.incumbent), min(deadline, now()+0.7), rng)
    for index, (order, family, score) in enumerate(orders[:4]):
        if now() >= deadline:
            break
        local = min(deadline, now()+max(0.2, budget/3))
        evidence = {'selection': mode, 'proposal': family, 'surrogate': list(score), 'rank': index,
                    'sequences': {v.id: chain for v, chain in zip(patterns.vehicles, order)}}
        began = wall()
        try:
            template = parallel_missions._itinerary(patterns, order, actions, seed['assignments'], routes, local)
        except parallel_missions._RouteUnavailable as exc:
            search.attempts.append({**evidence, 'status': exc.status, 'stage': stage,
                                    'route_seconds': wall()-began, 'retained': False, 'reason': exc.evidence})
            continue
        _repair(search, template, stage, local, cache, evidence, trace_route={
            'route_seconds': wall()-began, 'route_cache_hits': routes.hits, 'route_cache_misses': routes.misses})


def _mode_choices(search, routes, cache, rng, round_index, budget):
    current = {row.operation_id: row.machine_id for row in search.incumbent.assignments}
    jobs = {job.id: job for job in search.instance.jobs}
    choices = [
        (operation.id, alternative.machine_id) for job in _late_jobs(search.incumbent)
        for operation in jobs[job].operations for alternative in operation.alternatives
        if alternative.machine_id != current[operation.id]
    ]
    fresh = [mode for mode in choices if ('portfolio_mode', tuple(sorted(current.items())), mode)
             not in search.neighborhood_keys]
    if not fresh or budget <= 0:
        return
    mode = fresh[round_index % len(fresh)]
    search.neighborhood_keys.add(('portfolio_mode', tuple(sorted(current.items())), mode))
    seed = _solver_stage(
        search, 'joint_mode_seed',
        lambda: decomposed.production_seed(search.instance, root=search.root, max_seconds=min(1.5, budget),
                                            fixed_modes={**current, mode[0]: mode[1]}),
        mode=mode,
    )
    if seed is None:
        return
    result = seed['metadata']
    search.solver_seconds += result['runtime']
    search.build_seconds += result['build_runtime']
    search.attempts.append(dict(stage='joint_mode_seed', status=result['status'], retained=False,
                                mode=mode, solver_seconds=result['runtime'], build_seconds=result['build_runtime']))
    if seed['actions'] and search.available():
        _rebuild(search, routes, cache, rng, seed, min(search.available(), budget), 'joint_mode_order_timing', mode)


def _legacy(search, solver, stage, allowance, iterations, graphs, **solver_options):
    if allowance <= 0:
        return
    before = len(search.history)

    def retain(plan):
        with recoverable_solver_errors(enabled=False):
            search.evaluate(plan, stage, {})

    result = _solver_stage(
        search, stage,
        lambda: solver(search.instance, root=search.root, code_snapshot=search.code, max_seconds=allowance,
                       max_iterations=iterations, warm_start=search.incumbent, graphs=graphs, on_incumbent=retain,
                       **solver_options),
        budget_seconds=allowance,
    )
    if result is None:
        return
    search.solver_seconds += result.metadata.get('cp_seconds', 0.0)
    search.build_seconds += result.build_runtime
    search.attempts.append(dict(stage=stage+'_receipt', status=result.status, retained=len(search.history)>before,
                                budget_seconds=allowance, build_seconds=result.build_runtime, wall_seconds=result.runtime,
                                solver_seconds=result.metadata.get('cp_seconds', 0.0),
                                search_attempts=result.metadata.get('search_attempts', [])))
    if result.status in {'OPTIMAL', 'FEASIBLE'} and (search.incumbent is None or
                                                   parallel._score(result) < parallel._score(search.incumbent)):
        retain(result)


@work_budget.metered
def solve(instance, code_snapshot=None, *, root=None, max_seconds=None, max_iterations=8,
          warm_start=None, graphs=None, progress=None, on_incumbent=None, policy='portfolio',
          cold_seed_share=None):
    """Retain only validated lexicographic improvements found in the finite search."""
    if max_iterations < 1 or policy not in _POLICIES:
        raise ValueError('require positive max_iterations and a supported portfolio policy')
    allowance = (instance.spatial_config.max_search_seconds*max(1, len(instance.jobs))
                 + instance.solver_config.max_time_seconds if max_seconds is None else max_seconds)
    if not isfinite(allowance) or allowance < 0:
        raise ValueError('max_seconds must be finite and nonnegative')
    if cold_seed_share is not None and (isinstance(cold_seed_share, bool) or
                                        not isfinite(cold_seed_share) or not 0 < cold_seed_share < 1):
        raise ValueError('cold_seed_share must be a fraction strictly between zero and one')
    code = code_snapshot or build_snapshot()
    search = parallel._Search(instance, code, allowance, progress,
                              method=PORTFOLIO_SEARCH_METHOD, on_incumbent=on_incumbent)
    search.root = root
    if warm_start is not None:
        warm = SpatialSolution.model_validate(warm_start)
        if warm.instance_hash != instance.content_hash() or warm.status not in {'FEASIBLE', 'OPTIMAL'}:
            raise ValueError('warm start must be a feasible plan for the exact instance')
        if not search.evaluate(warm, 'explicit_warm_start', {'source_plan_hash': plan_digest(warm)}):
            raise ValueError('warm start failed independent replay')
    if allowance == 0:
        return search.finish('BUDGET_EXHAUSTED')
    if warm_start is None:
        mission_count = sum(len(job.operations)+1 for job in instance.jobs)
        share = cold_seed_share if cold_seed_share is not None else (0.82 if mission_count > 32 else 0.60)
        if policy == 'missions_first':
            seed_window = min(search.available(), allowance*0.9)
            _legacy(search, parallel_missions.solve, 'legacy_missions_cold', seed_window, max_iterations, graphs,
                    legacy_reserve_seconds=min(60.0, seed_window*0.64))
        else:
            _legacy(search, parallel.solve, 'legacy_parallel', min(search.available(), allowance*share),
                    max_iterations, graphs)
    if search.incumbent is None and search.available():
        _legacy(search, parallel_missions.solve, 'legacy_missions', search.available(), max_iterations, graphs)
    if search.incumbent is None:
        failed = any(row.get('status') == 'SOLVER_FAILURE' for row in search.attempts)
        return search.finish('SOLVER_FAILURE' if failed else 'NO_VALIDATED_PLAN')
    rng = Random(instance.solver_config.random_seed)
    route_templates = parallel_missions._RouteTemplates(instance, graphs)
    cache = None if policy == 'no_cache' else CollisionCache()
    differential = any(vehicle.profile.motion == 'differential' for vehicle in instance.vehicles)

    if policy == 'lns':
        # LNS replaces the iteration loop; the seed above is the one of 'portfolio'.
        reason = lns.search(search, cache, _repair)
        search.attempts.append(dict(stage='large_neighborhood_receipt', status='MEASURED', retained=False,
                                    policy=policy, stop=reason, cache=cache.statistics()))
        return search.finish('BUDGET_EXHAUSTED' if not search.available() else 'NEIGHBORHOODS_SAMPLED')

    def arm_repair(proposal, rejection, deadline):
        _repair_arm_conflict(search, proposal, rejection, deadline, cache, route_templates)

    for iteration in range(max_iterations):
        if search.available() <= 0:
            break
        previous = len(search.history)
        late = _late_jobs(search.incumbent)
        if policy not in {'fixed_timing', 'no_routes'}:
            if differential and policy != 'no_anchor' and iteration == 0:
                _prepare_pickup_headings(search, cache, now()+min(search.available()*0.20, 4.0))
            _compact_routes(search, route_templates.graphs, now()+min(search.available()*0.15, 4.0))
            observed = list(dict.fromkeys((late[0], late[iteration % len(late)])))
            _coordinated_advance(search, route_templates.graphs, now()+min(search.available()*0.25, 6.0), observed,
                                 arm_repair=arm_repair if policy == 'arm_repair' else None)
            if iteration == 0 or len(search.history) > previous:
                _connect_pickups(search, route_templates.graphs, cache,
                                 now()+min(search.available()*0.20, 5.0),
                                 repair_queue=policy != 'no_anchor')
        raw = search.incumbent.model_dump(mode='json')
        # A small timing window lets CP move a traffic queue jointly while
        # retaining the incumbent as a hint. These are local subproblems.
        if policy != 'no_anchor' and (iteration == 0 or len(search.history) > previous):
            for shift in (3, 10):
                _repair(search, raw, 'anchored_event_repair', now()+min(search.available()*0.25, 7.0),
                        cache, {'policy': policy}, max_shift=shift)
                raw = search.incumbent.model_dump(mode='json')
        elif policy == 'fixed_timing':
            break
        if policy != 'fixed_timing':
            _rebuild(search, route_templates, cache, rng, raw, min(search.available()*0.60, 14.0),
                     'route_order_timing')
        if policy not in {'fixed_timing', 'no_modes'}:
            _mode_choices(search, route_templates, cache, rng, iteration, min(search.available()*0.55, 10.0))
        if iteration == 0 and policy != 'fixed_timing' and search.available() >= 1:
            _legacy(search, parallel_missions.solve, 'legacy_missions', min(search.available()*0.35, 12.0), 2, graphs)
        if iteration >= 1 and len(search.history) == previous:
            break
    search.attempts.append(dict(stage='portfolio_receipt', status='MEASURED', retained=False, policy=policy,
                                cache=cache.statistics() if cache else None))
    return search.finish('BUDGET_EXHAUSTED' if not search.available() else 'NEIGHBORHOODS_SAMPLED')
