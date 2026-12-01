"""Budgeted P6 operation plus temporal/event/continuous spatial certificates."""
import time
import hashlib
from pathlib import Path
from fms.domain.schemas import Instance
from fms.layout.config import EvaluatorConfig
from fms.layout.geometry import validate_layout
from fms.layout import cache
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import bundle_metrics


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
    receipt=dict(status='UNKNOWN',objective=None,movement=None,operational_optimal=False,primary_optimal=False,
        instance_hash=instance.content_hash(),input_instance_hash=original.content_hash(),cache_key=key,cache_hit=False,code_snapshot=code,
        budget=config.model_dump(),solver_runtime=0.,build_runtime=0.,geometry_runtime=0.,verification_runtime=0.,
        elapsed=0.,reasons=[],evidence={},metrics=None,scope='finite graph/horizon simulated operation')
    def success(plan,bundle,metrics):
        receipt.update(status='FEASIBLE',objective=metrics['makespan'],movement=metrics['loaded_movement']+metrics['empty_movement'],
            operational_optimal=plan.lexicographic_optimal,primary_optimal=plan.status=='OPTIMAL',solver_status=plan.status,
            method=plan.method,metrics=metrics,best_bound=plan.best_bound,gap=plan.gap,
            optimization_passes=[p.model_dump() for p in plan.optimization_passes])
        if config.profile == 'spatial-parallel':
            from fms.routing.parallel_bounds import gap_against_validated_makespan
            receipt['makespan_certificate'] = gap_against_validated_makespan(
                instance, receipt['makespan_lower_bound'], metrics['makespan'],
            )
            receipt['incumbent_history'] = plan.metadata.get('incumbent_history', [])
        evidence_dir=cache_dir/'evidence'/key
        for name,value in [('plan',plan.model_dump()),('bundle',bundle),('metrics',metrics)]:
            path=evidence_dir/(name+'.json');atomic_json(path,value)
            receipt['evidence'][name]=dict(path=str(path.resolve()),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    t=time.perf_counter();geometry=validate_layout(instance);receipt['geometry_runtime']=time.perf_counter()-t
    receipt['geometry']=dict(geometry);receipt['geometry'].pop('graphs')
    if geometry['status']!='VALID':
        receipt.update(status=geometry['status'],reasons=geometry['reasons'],elapsed=time.perf_counter()-started);return receipt
    if config.profile == 'spatial-parallel':
        from fms.routing.parallel_bounds import analytic_bound
        receipt['makespan_lower_bound'] = analytic_bound(instance, code_snapshot=code)
    found=cache.load(cache_dir,key,instance,code)
    if found:
        success(found['plan'],found['bundle'],found['metrics']);receipt['cache_hit']=True
        receipt['original_execution']=found['original'];receipt['elapsed']=time.perf_counter()-started
        receipt['verification_runtime']=receipt['elapsed']-receipt['geometry_runtime'];return receipt
    if config.profile=='spatial-reference':
        from fms.routing.spacetime_model import solve
        plan=solve(instance,code_snapshot=code,root=root,graphs=geometry['graphs'],max_build_seconds=config.routing_seconds)
    elif config.profile == 'spatial-parallel':
        from fms.routing.parallel import solve
        plan = solve(instance, code_snapshot=code, root=root, max_seconds=config.routing_seconds,
                     max_iterations=config.max_iterations, graphs=geometry['graphs'])
        if config.bound_seconds:
            from fms.routing.parallel_bounds import relaxation_bound
            start_bound = time.perf_counter()
            receipt['makespan_lower_bound'] = relaxation_bound(
                instance, root=root, max_seconds=config.bound_seconds, code_snapshot=code,
            )
            receipt['bound_wall_seconds'] = time.perf_counter() - start_bound
    else:
        from fms.routing.decomposed import solve
        plan=solve(instance,code_snapshot=code,root=root,max_seconds=config.routing_seconds,max_iterations=config.max_iterations)
    receipt.update(solver_status=plan.status,method=plan.method,solver_runtime=plan.runtime,build_runtime=plan.build_runtime,
        optimization_passes=[p.model_dump() for p in plan.optimization_passes],reasons=plan.diagnostics)
    evidence_dir=cache_dir/'evidence'/key;path=evidence_dir/'plan.json';atomic_json(path,plan.model_dump())
    receipt['evidence']['plan']=dict(path=str(path.resolve()),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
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
    return receipt
