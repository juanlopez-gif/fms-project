"""Budgeted P6 operation plus temporal/event/continuous spatial certificates."""
import time
import hashlib
from pathlib import Path
from fms.domain.schemas import Instance
from fms.domain.spatial_solution import MISSION_SEARCH_METHOD, PORTFOLIO_SEARCH_METHOD
from fms.layout.config import BUDGETED_SPATIAL_PROFILES, EvaluatorConfig
from fms.layout.geometry import validate_layout
from fms.layout import cache
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import bundle_metrics


_METHOD_BY_PROFILE = {
    'spatial-reference': 'joint_cp_sat',
    'spatial-decomposed': 'reservation_decomposition',
    'spatial-parallel': 'parallel_reservation_search',
    'spatial-missions': MISSION_SEARCH_METHOD,
    'spatial-portfolio': PORTFOLIO_SEARCH_METHOD,
}


def configured_instance(instance,config):
    data=instance.model_dump()
    data['solver_config']=dict(max_time_seconds=config.solver_seconds,workers=config.workers,random_seed=config.seed)
    data['seeds']['solver']=config.seed
    data['spatial_config']['max_search_seconds']=config.routing_seconds
    return Instance.model_validate(data)


def evaluate(instance,config,root,cache_dir,*,code_snapshot=None):
    config=EvaluatorConfig.model_validate(config) if isinstance(config,dict) else config
    original=Instance.model_validate(instance.model_dump());root=Path(root);cache_dir=Path(cache_dir)
    code=code_snapshot or snapshot(root.resolve());key=cache.cache_key(original,config,code)
    instance=configured_instance(original,config)
    started=time.perf_counter()
    cpu_started=time.process_time()
    receipt=dict(status='UNKNOWN',objective=None,movement=None,operational_optimal=False,primary_optimal=False,
        instance_hash=instance.content_hash(),input_instance_hash=original.content_hash(),cache_key=key,cache_hit=False,code_snapshot=code,
        budget=config.model_dump(),solver_runtime=0.,build_runtime=0.,geometry_runtime=0.,verification_runtime=0.,
        planning_wall_seconds=0.,bound_wall_seconds=0.,bound_solver_seconds=0.,cache_lookup_wall_seconds=0.,
        elapsed=0.,reasons=[],evidence={},metrics=None,scope='finite graph/horizon simulated operation')
    def success(plan,bundle,metrics,*,verified_solver_run=True):
        receipt.update(status='FEASIBLE',objective=metrics['makespan'],movement=metrics['loaded_movement']+metrics['empty_movement'],
            operational_optimal=verified_solver_run and plan.lexicographic_optimal,
            primary_optimal=verified_solver_run and plan.status=='OPTIMAL',
            solver_status=plan.status if verified_solver_run else 'CACHED_FEASIBILITY_ONLY',
            method=plan.method,metrics=metrics,
            best_bound=plan.best_bound if verified_solver_run else None,
            gap=plan.gap if verified_solver_run else None,
            optimization_passes=[p.model_dump() for p in plan.optimization_passes] if verified_solver_run else [])
        if config.profile in BUDGETED_SPATIAL_PROFILES:
            from fms.routing.parallel_bounds import gap_against_validated_makespan
            receipt['makespan_certificate'] = gap_against_validated_makespan(
                instance, receipt['makespan_lower_bound'], metrics['makespan'],
            )
            if 'additional_relaxation' in receipt:
                receipt['additional_relaxation_gap'] = gap_against_validated_makespan(
                    instance, receipt['additional_relaxation'], metrics['makespan'],
                )
            receipt['incumbent_history'] = (
                plan.metadata.get('incumbent_history', []) if verified_solver_run else []
            )
        receipt['cpu_seconds'] = time.process_time()-cpu_started
        if not verified_solver_run:
            return
        evidence_dir=cache_dir/'evidence'/key
        for name,value in [('plan',plan.model_dump()),('bundle',bundle),('metrics',metrics)]:
            path=evidence_dir/(name+'.json');atomic_json(path,value)
            receipt['evidence'][name]=dict(path=str(path.resolve()),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    t=time.perf_counter();geometry=validate_layout(instance);receipt['geometry_runtime']=time.perf_counter()-t
    receipt['geometry']=dict(geometry);receipt['geometry'].pop('graphs')
    if geometry['status']!='VALID':
        receipt.update(status=geometry['status'],reasons=geometry['reasons'],elapsed=time.perf_counter()-started);return receipt
    if config.profile in BUDGETED_SPATIAL_PROFILES:
        from fms.routing.parallel_bounds import analytic_bound
        receipt['makespan_lower_bound'] = analytic_bound(instance, code_snapshot=code)
    cache_start=time.perf_counter()
    found=cache.load(cache_dir,key,instance,code,expected_method=_METHOD_BY_PROFILE[config.profile])
    receipt['cache_lookup_wall_seconds']=time.perf_counter()-cache_start
    if found:
        # Replaying an untrusted file authenticates feasibility, not its
        # statements about the CP search or the claimed lower bound.
        success(found['plan'],found['bundle'],found['metrics'],verified_solver_run=False)
        receipt['cache_hit']=True
        receipt['cache_evidence_scope']='revalidated feasible plan and trace'
        receipt['cache_input_scope']='preserved input bytes; solver declarations and timing history are unverified'
        receipt['validated_plan_hash']=found['bundle']['report']['plan_hash']
        # Cache.load already checked these paths and digests and reproduced
        # the feasible trace. Preserve the input bytes and distinguish the
        # old receipt from the measurements from this lookup.
        receipt['evidence']=found['original']['evidence']
        receipt['original_execution']=found['original']
        receipt['original_execution_scope']='historical cache metadata, not a current solver receipt'
        receipt['elapsed']=time.perf_counter()-started
        receipt['verification_runtime']=receipt['cache_lookup_wall_seconds'];return receipt
    planning_started=time.perf_counter()
    if config.profile=='spatial-reference':
        from fms.routing.spacetime_model import solve
        plan=solve(instance,code_snapshot=code,root=root,graphs=geometry['graphs'],max_build_seconds=config.routing_seconds)
    elif config.profile in BUDGETED_SPATIAL_PROFILES:
        if config.profile == 'spatial-missions':
            from fms.routing.parallel_missions import solve
        elif config.profile == 'spatial-portfolio':
            from fms.routing.portfolio import solve
        else:
            from fms.routing.parallel import solve
        plan = solve(instance, code_snapshot=code, root=root, max_seconds=config.routing_seconds,
                     max_iterations=config.max_iterations, graphs=geometry['graphs'])
    else:
        from fms.routing.decomposed import solve
        plan=solve(instance,code_snapshot=code,root=root,max_seconds=config.routing_seconds,max_iterations=config.max_iterations)
    receipt['planning_wall_seconds']=time.perf_counter()-planning_started
    seed=plan.metadata.get('production_seed', {})
    measured_cp=(plan.metadata.get('cp_seconds',0.0) if config.profile in BUDGETED_SPATIAL_PROFILES else
                 seed.get('runtime',0.0) if config.profile=='spatial-decomposed' else plan.runtime)
    build_runtime=(seed.get('build_runtime',0.0) if config.profile=='spatial-decomposed' else plan.build_runtime)
    receipt.update(solver_status=plan.status,method=plan.method,solver_runtime=measured_cp,build_runtime=build_runtime,
        optimization_passes=[p.model_dump() for p in plan.optimization_passes],reasons=plan.diagnostics)
    evidence_dir=cache_dir/'evidence'/key;path=evidence_dir/'plan.json';atomic_json(path,plan.model_dump())
    receipt['evidence']['plan']=dict(path=str(path.resolve()),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    portfolio_profile = config.profile == 'spatial-portfolio'
    solver_failures = [row for row in plan.metadata.get('search_attempts', [])
                       if row.get('status') == 'SOLVER_FAILURE'] if portfolio_profile else []
    if config.profile in BUDGETED_SPATIAL_PROFILES and config.bound_seconds:
        from fms.orchestration.solver_budget import RecoverableSolverError, recoverable_solver_errors
        from fms.routing.parallel_bounds import relaxation_bound
        start_bound = time.perf_counter()
        # The saved plan and analytic bound are available independently of this optional solve.
        try:
            with recoverable_solver_errors(enabled=portfolio_profile) as scope:
                supplemental = relaxation_bound(
                    instance, root=root, max_seconds=config.bound_seconds, code_snapshot=code,
                )
        except RecoverableSolverError as exc:
            if exc.scope is not scope:
                raise
            solver_failures.append({**exc.diagnostic(), 'stage': 'makespan_relaxation'})
        else:
            receipt['additional_relaxation'] = supplemental
            receipt['bound_solver_seconds'] = supplemental.get('solver', {}).get('runtime_seconds', 0.0)
        receipt['bound_wall_seconds'] = time.perf_counter() - start_bound
    if solver_failures:
        receipt.update(solver_failures=solver_failures, stop_reason=plan.metadata['stop_reason'])
    if plan.status in ('OPTIMAL','FEASIBLE'):
        t=time.perf_counter();bundle=verify_bundle(instance,plan,code_snapshot=code)
        receipt['verification_runtime']=time.perf_counter()-t
        if bundle['report']['executable']:
            metrics=bundle_metrics(bundle)
            if metrics['makespan']!=plan.objective or metrics['loaded_movement']+metrics['empty_movement']!=plan.movement_objective:
                receipt.update(status='INVALID',reasons=['physical metric/objective mismatch'])
            else:
                full=dict(instance=instance.model_dump(),**bundle);success(plan,full,metrics)
                receipt['elapsed']=time.perf_counter()-started
                cache.save(cache_dir,key,dict(bundle=full,receipt=receipt))
        else:
            receipt.update(status='INVALID',reasons=bundle['report']['diagnostics'])
            path=evidence_dir/'bundle.json';atomic_json(path,dict(instance=instance.model_dump(),**bundle))
            receipt['evidence']['bundle']=dict(path=str(path.resolve()),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    elif plan.status=='INFEASIBLE' and plan.method=='joint_cp_sat':receipt['status']='INFEASIBLE'
    elif plan.status=='MODEL_INVALID':receipt['status']='INVALID'
    receipt['elapsed']=time.perf_counter()-started
    receipt['cpu_seconds']=time.process_time()-cpu_started
    return receipt
