"""Anytime parallel improvement with a complete replay gate for each incumbent."""
from math import isfinite
import resource

import ortools

from fms.domain.schemas import Instance
from fms.domain.spatial_solution import SpatialSolution
from fms.orchestration.snapshot import build_snapshot
from fms.routing import decomposed, parallel_events, parallel_routes, parallel_timing, stage_profile, work_budget
from fms.routing.spatial_export import assemble
from fms.routing.work_budget import now, wall
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest, plan_digest

METHOD = 'parallel_reservation_search'
_DIAGNOSTIC = 'Verified incumbent from restricted neighborhoods; no global optimality certificate.'


def _score(plan):
    return plan.objective, plan.movement_objective


class _Search:
    def __init__(self, instance, code, allowance, progress, *, method=METHOD, on_incumbent=None):
        self.instance = instance
        self.code = code
        self.allowance = allowance
        self.started = wall()
        self.cpu_started = work_budget.cpu()
        self.deadline = now() + allowance
        self.progress = progress
        self.method = method
        self.on_incumbent = on_incumbent
        self.incumbent = None
        self.history = []
        self.attempts = []
        self.graph_keys = {}
        self.solver_seconds = 0.0
        self.build_seconds = 0.0
        self.neighborhood_keys = set()

    def available(self):
        return max(0.0, self.deadline-now())

    def elapsed(self):
        return wall()-self.started

    def evaluate(self, plan, stage, evidence, *, validate_for_repair=False):
        """Replay once, retain any strict improvement, and return replay validity."""
        observation = {
            **evidence, 'stage': stage, 'objective': plan.objective,
            'movement': plan.movement_objective,
        }
        improves = self.incumbent is None or _score(plan) < _score(self.incumbent)
        if not improves and not validate_for_repair:
            self.attempts.append({
                **observation, 'validation': 'skipped_no_lexicographic_improvement',
                'retained': False,
            })
            return False
        start = wall()
        # A complete replay is counted work proportional to the plan size.
        work_budget.charge(len(plan.actions) + len(plan.trajectories))
        try:
            with stage_profile.stage('validation'):
                stage_profile.count('validation', replays=1)
                checked = verify_bundle(self.instance, plan, code_snapshot=self.code)['report']
        except (TypeError, ValueError) as exc:
            observation.setdefault('status', 'INVALID')
            self.attempts.append({
                **observation, 'validation': 'invalid',
                'validation_seconds': wall()-start, 'diagnostics': [str(exc)],
                'retained': False, 'candidate': plan.model_dump(mode='json'),
            })
            return False
        observation.setdefault('status', checked['status'])
        observation.update(validation_seconds=wall()-start,
                           validation=checked['status'], retained=improves and checked['executable'])
        if not checked['executable']:
            self.attempts.append({
                **observation, 'diagnostics': checked['diagnostics'],
                'candidate': plan.model_dump(mode='json'),
            })
            return False
        self.attempts.append(observation)
        if not improves:
            return True
        self.incumbent = plan
        self.graph_keys = dict(plan.metadata.get('graph_keys', {})) if plan.code_snapshot == self.code else {}
        event = {
            'elapsed_seconds': self.elapsed(), 'stage': stage,
            'objective': plan.objective, 'movement': plan.movement_objective,
            'status': checked['status'],
            'action_trajectory_hash': digest({
                'actions': [row.model_dump(mode='json') for row in plan.actions],
                'trajectory': [row.model_dump(mode='json') for row in plan.trajectories],
            }),
        }
        self.history.append(event)
        if self.progress is not None:
            self.progress(dict(event))
        if self.on_incumbent is not None:
            self.on_incumbent(plan)
        return True

    def finish(self, reason=None):
        metadata = {
            'bound_kind': 'trivial_nonnegative', 'optimality_certified': False,
            'incumbent_history': self.history, 'search_attempts': self.attempts,
            'first_validated_seconds': self.history[0]['elapsed_seconds'] if self.history else None,
            'stop_reason': reason, 'cp_seconds': self.solver_seconds,
            # Logical labels: every solver_seconds increment is the wall time of an invoked CP-SAT solve.
            'winning_stage': self.history[-1]['stage'] if self.incumbent is not None else None,
            'cp_sat_invoked': self.solver_seconds > 0,
            'graph_keys': self.graph_keys, 'cpu_seconds': work_budget.cpu()-self.cpu_started,
            'process_peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            'budget_scope': 'cooperative construction/search deadline, with full replay of each competitive candidate',
            **work_budget.metadata(self.allowance),
        }
        common = {
            'method': self.method, 'code_snapshot': self.code, 'runtime': self.elapsed(),
            'build_runtime': self.build_seconds, 'metadata': metadata,
            'solver_invoked': False, 'effective_solver_time_limit': None,
            'lexicographic_optimal': False, 'optimization_passes': [],
        }
        if self.incumbent is None:
            return SpatialSolution(
                **common, instance_hash=self.instance.content_hash(),
                solver_version=ortools.__version__, omitted_constraints=['full_arm_kinematics'],
                time_unit=self.instance.time_unit, horizon=self.instance.horizon,
                status='UNKNOWN', objective=None, best_bound=None, gap=None,
                seeds=self.instance.seeds, workers=self.instance.solver_config.workers,
                solver_config=self.instance.solver_config, assignments=[], actions=[],
                resource_reservations=[], terminal_states=[], converted_data=[],
                model_statistics={}, diagnostics=[reason or 'No incumbent within the search limits.'],
            )
        raw = self.incumbent.model_dump(mode='json')
        if 'trajectory_metrics' in raw['metadata']:
            metadata['trajectory_metrics'] = raw['metadata']['trajectory_metrics']
        objective = self.incumbent.objective
        raw.update(**common, status='FEASIBLE', best_bound=0.0, gap=objective/max(1, objective),
                   execution_profile='TEMPORAL_RELAXATION', validation_report={},  # search output is never attested
                   model_statistics={}, diagnostics=[_DIAGNOSTIC])
        return SpatialSolution.model_validate(raw)

    def to_plan(self, data, *, build_seconds=0.0, graphs=None):
        objective = max(a['end'] for a in data['actions'] if a['type'] == 'D_sink')
        return assemble(
            self.instance, **data, method=self.method, status='FEASIBLE',
            objective=objective, best_bound=0.0, gap=objective/max(1, objective),
            code_snapshot=self.code, solver_version=ortools.__version__, runtime=self.elapsed(),
            build_runtime=build_seconds, solver_invoked=False,
            metadata={'bound_kind': 'trivial_nonnegative', 'graph_keys': graphs or {}},
        )

    def repair(self, plan, root, stage, *, limit=None, jobs=None):
        if plan is self.incumbent:
            key = self.history[-1]['action_trajectory_hash'], stage, tuple(sorted(jobs or ()))
            if key in self.neighborhood_keys:
                return
            self.neighborhood_keys.add(key)
        deadline = self.deadline if limit is None else min(self.deadline, now()+limit)
        repair = parallel_timing.repair if jobs is None else parallel_events.repair
        args = {} if jobs is None else {'jobs': jobs}
        data, telemetry = repair(
            self.instance, plan, deadline, root=root, max_objective=self.incumbent.objective if self.incumbent else self.instance.horizon,
            **args,
        )
        self.solver_seconds += telemetry['solver_seconds']
        self.build_seconds += telemetry['build_seconds']
        if data is None:
            self.attempts.append({**telemetry, 'stage': stage, 'retained': False})
            return
        graph_keys = plan.metadata.get('graph_keys') if plan.instance_hash == self.instance.content_hash() else None
        candidate = self.to_plan(data, build_seconds=telemetry['build_seconds'], graphs=graph_keys)
        self.evaluate(candidate, stage, telemetry)

    def extended_template(self, root, iterations):
        # The enlarged horizon belongs only to the template generator. It
        # cannot supply an incumbent or a bound for the original instance.
        template_horizon = self.instance.horizon*3
        template_instance = Instance.model_validate({
            **self.instance.model_dump(), 'horizon': template_horizon,
        })
        seed = decomposed.solve(
            template_instance, code_snapshot=self.code, root=root,
            max_seconds=self.available()*0.55, max_iterations=iterations,
        )
        solver = seed.metadata.get('production_seed', {})
        self.solver_seconds += solver.get('runtime', 0.0)
        self.build_seconds += solver.get('build_runtime', 0.0)
        self.attempts.append({
            'stage': 'extended_template_seed', 'status': seed.status,
            'original_horizon': self.instance.horizon, 'template_horizon': template_horizon,
            'template_instance_hash': template_instance.content_hash(),
            'production_seed': solver, 'runtime_seconds': seed.runtime,
            'retained': False, 'diagnostics': seed.diagnostics,
            'failed_attempts': seed.metadata.get('iterations', []) if seed.status != 'FEASIBLE' else [],
        })
        if seed.status == 'FEASIBLE' and self.available():
            self.repair(seed, root, 'retime_extended_template_to_original_horizon')

    def try_vehicle_assignment(self, serial, root, round_index=0):
        iterations = serial.metadata.get('iterations', [])
        if not iterations or 'candidate_actions' not in iterations[0]:
            return
        original = iterations[0]['candidate_actions']
        loads = {a.job_id: a.start for a in serial.actions if a.type == 'C_source'}
        productive = {a.job_id: a.end-loads[a.job_id] for a in serial.actions if a.type == 'D_sink'}
        source_starts = {}
        for a in original:
            job = a['job_id']
            source_starts[job] = min(a['start'], source_starts.get(job, a['start']))
        priority = sorted(productive, key=lambda job: (-productive[job], job))
        rank = {job: index for index, job in enumerate(priority)}
        prioritized = [parallel_timing.shifted(a, rank[a['job_id']]-source_starts[a['job_id']])
                       for a in original]
        # A vehicle already at source can block an attempt to simply rotate
        # assignment order. Also change which jobs request that dock first.
        templates = []
        if round_index < len(self.instance.vehicles):
            templates.append(('longest_productive_path_first', prioritized, round_index))
        if round_index+1 < len(self.instance.vehicles):
            templates.append(('rotated_vehicle_priority', original, round_index+1))
        if priority == sorted(source_starts, key=lambda job: (source_starts[job], job)):
            templates = [template for template in templates if template[0] != 'longest_productive_path_first']
        assignments = [a.model_dump(mode='json') for a in serial.assignments]
        for strategy, actions, rotation in templates:
            if not self.available():
                break
            key = strategy, rotation
            if key in self.neighborhood_keys:
                continue
            self.neighborhood_keys.add(key)
            self.try_template(root, strategy, {'actions': actions, 'assignments': assignments}, rotation)

    def try_template(self, root, strategy, seed, rotation):
        deadline = min(self.deadline, now()+max(0.5, self.available()*0.25))
        started = wall()
        try:
            data = decomposed._serial_refinement(self.instance, seed, deadline, priority_offset=rotation)
        except decomposed.RoutingFailure as exc:
            self.attempts.append({
                'stage': 'alternate_vehicle_assignment', 'strategy': strategy,
                'rotation': rotation, 'status': exc.status, 'retained': False,
                'routing_seconds': wall()-started, 'details': exc.details,
            })
            return
        graph_keys = data.pop('graph_keys')
        route_seconds = wall()-started
        plan = self.to_plan(data, graphs=graph_keys)
        valid = self.evaluate(plan, 'alternate_vehicle_assignment', {
            'strategy': strategy, 'routing_seconds': route_seconds, 'rotation': rotation,
            'vehicle_by_job': {a.job_id: a.vehicle_id for a in plan.actions if a.type == 'C_source'},
        }, validate_for_repair=True)
        if valid and self.available():
            self.repair(plan, root, 'alternate_vehicle_offsets', limit=self.available()*0.25)

    def reroute(self, graphs, limit):
        key = self.history[-1]['action_trajectory_hash'], 'reroute'
        if key in self.neighborhood_keys:
            return
        self.neighborhood_keys.add(key)
        deadline = min(self.deadline, now()+limit)
        data, telemetry = parallel_routes.repair(self.instance, self.incumbent, deadline, graphs=graphs)
        self.attempts.append({**telemetry, 'retained': False})
        for alternative in data:
            if not self.available():
                break
            plan = self.to_plan(alternative, graphs=telemetry['graph_keys'])
            self.evaluate(plan, 'window_route_candidate', {'status': 'CANDIDATE'})
        if key[0] != self.history[-1]['action_trajectory_hash'] and self.available():
            # Recover new arrival slack after a shorter path. Positional,
            # resource and assignment boundaries remain in the event model.
            self.repair(self.incumbent, self.root, 'post_route_event_repair',
                        jobs=_neighbor_jobs(self.incumbent), limit=min(4.0, self.available()*0.25))


def _neighbor_jobs(plan, alternate=0):
    """Free the late jobs and one possible blocker on a shared resource."""
    finishes = sorted(
        (a for a in plan.actions if a.type == 'D_sink'), key=lambda a: (-a.end, a.job_id),
    )
    if len(finishes) <= 3:
        return [a.job_id for a in finishes]
    late = {finishes[0].job_id, finishes[1+alternate % (len(finishes)-1)].job_id}
    resources = {
        (r.kind, r.id) for a in plan.actions if a.job_id in late and a.type != 'D_sink'
        for r in a.resources if r.kind in {'arm','machine','vehicle'}
    }
    blocker = next((a.job_id for a in finishes if a.job_id not in late and any(
        (r.kind, r.id) in resources
        for action in plan.actions if action.job_id == a.job_id for r in action.resources
    )), None)
    if blocker:
        late.add(blocker)
    return [a.job_id for a in finishes if a.job_id in late]


@work_budget.metered
def solve(instance, code_snapshot=None, *, root=None, max_seconds=None, max_iterations=4,
          warm_start=None, graphs=None, progress=None, neighborhoods=True, on_incumbent=None):
    """Find the best validated plan encountered under explicit finite limits.

    A cold run generates its initial serial plan using the supplied instance.
    An explicit warm plan must match the exact instance and survive full replay.
    Successful repair changes event times and preserves the complete horizon.
    """
    if max_iterations < 1:
        raise ValueError('max_iterations must be positive')
    allowance = (
        instance.spatial_config.max_search_seconds*max(1, len(instance.jobs))
        + instance.solver_config.max_time_seconds if max_seconds is None else max_seconds
    )
    if not isfinite(allowance) or allowance < 0:
        raise ValueError('max_seconds must be finite and nonnegative')
    code = code_snapshot or build_snapshot()
    search = _Search(instance, code, allowance, progress, on_incumbent=on_incumbent)
    search.root = root
    if allowance == 0:
        return search.finish('BUDGET_EXHAUSTED')
    if warm_start is not None:
        warm = SpatialSolution.model_validate(warm_start)
        if warm.instance_hash != instance.content_hash() or warm.status not in {'FEASIBLE', 'OPTIMAL'}:
            raise ValueError('warm start must be a feasible plan for the exact instance')
        search.evaluate(warm, 'explicit_warm_start', {
            'status': warm.status, 'source_code_snapshot': warm.code_snapshot,
            'source_plan_hash': plan_digest(warm),
        })
        if search.incumbent is None:
            raise ValueError('warm start failed independent replay')
    serial = None
    if search.available() and (warm_start is None or neighborhoods):
        serial = decomposed.solve(instance, code_snapshot=code, root=root,
                                  max_seconds=search.available(), max_iterations=max_iterations)
        seed = serial.metadata.get('production_seed', {})
        search.solver_seconds += seed.get('runtime', 0.0)
        search.build_seconds += seed.get('build_runtime', 0.0)
        seed_details = {
            'status': serial.status, 'runtime_seconds': serial.runtime, 'production_seed': seed,
            'reason': serial.metadata.get('routing_status'),
        }
        if serial.status == 'FEASIBLE':
            search.evaluate(serial, 'cold_serial_seed', seed_details)
        else:
            search.attempts.append({
                **seed_details, 'stage': 'cold_serial_seed', 'retained': False,
                'diagnostics': serial.diagnostics, 'iterations': serial.metadata.get('iterations', []),
            })
    tight_horizon_fallback = search.incumbent is None
    if tight_horizon_fallback and search.available():
        search.extended_template(root, max_iterations)
    if search.incumbent is None:
        return search.finish('BUDGET_EXHAUSTED' if not search.available() else 'NO_VALIDATED_INITIAL_PLAN')
    if search.available() and not tight_horizon_fallback:
        search.repair(search.incumbent, root, 'fixed_excursion_offsets',
                      limit=search.available()*0.75 if neighborhoods and max_iterations > 1 else None)
    if neighborhoods and max_iterations > 1 and search.available():
        jobs = _neighbor_jobs(search.incumbent)
        search.repair(search.incumbent, root, 'local_event_repair', jobs=jobs,
                      limit=min(8.0, search.available()*0.55))
    if (neighborhoods and max_iterations > 2 and search.available()
        and serial is not None and serial.status == 'FEASIBLE' and len(instance.vehicles) > 1):
        search.try_vehicle_assignment(serial, root)
    if neighborhoods and max_iterations > 3 and search.available():
        search.reroute(graphs, min(4.0, search.available()*0.5))
    if neighborhoods:
        for round_index in range(1, max(1, max_iterations-3)):
            if not search.available():
                break
            count = len(search.neighborhood_keys)
            jobs = _neighbor_jobs(search.incumbent, alternate=round_index)
            search.repair(search.incumbent, root, 'local_event_repair', jobs=jobs,
                          limit=min(8.0, search.available()*0.4))
            if search.available() and serial is not None and serial.status == 'FEASIBLE':
                search.try_vehicle_assignment(serial, root, round_index=round_index)
            if search.available():
                search.reroute(graphs, min(4.0, search.available()*0.3))
            if len(search.neighborhood_keys) == count:
                break
    return search.finish('SEARCH_BUDGET_EXHAUSTED' if not search.available() else 'NEIGHBORHOOD_COMPLETE')
