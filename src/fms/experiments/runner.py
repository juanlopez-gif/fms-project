"""Frozen design then paired held-out execution, with every attempt persisted."""
from pathlib import Path
import hashlib
import json
import time
from fms.domain.schemas import load_instance
from fms.layout.candidates import apply_candidate, LayoutCandidate, scenario_identity
from fms.layout.config import LayoutConfig, Scenario, SearchConfig
from fms.layout.evaluator import evaluate, configured_instance
from fms.layout.search import optimize
from fms.orchestration.snapshot import build_snapshot
from fms.routing.graph import clear_cache as clear_graph_cache
from fms.orchestration.state import atomic_json
from fms.experiments.config import BenchmarkConfig
from fms.experiments.scenarios import generate, resource_signature, realization_hash, sampling_group, check_heldout_partition, digest
from fms.experiments.baselines import select_distance, fixed_parking, dispatch, parking_control, parking_contrasts


def _persist_receipt(receipt,path):
    path.mkdir(parents=True,exist_ok=True)
    for key in ('plan','bundle','metrics'):
        if receipt.get(key) is not None:
            target=path/(key+'.json');atomic_json(target,receipt[key])
            receipt.setdefault('evidence',{})[key]=dict(path=str(target.resolve()),sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    atomic_json(path/'receipt.json',receipt)
    return receipt


def run(config,out,root):
    config=BenchmarkConfig.model_validate(config) if isinstance(config,dict) else BenchmarkConfig.model_validate(config.model_dump())
    root=Path(root).resolve();out=Path(out).resolve()
    if out.exists() and any(out.iterdir()):raise ValueError('output already contains data; choose a new campaign directory to preserve history, including partial design attempts')
    out.mkdir(parents=True,exist_ok=True)
    code=build_snapshot();specs={s.id:s for s in config.scenarios};paths={sid:(root/s.instance).resolve() for sid,s in specs.items()}
    input_hashes={sid:hashlib.sha256(path.read_bytes()).hexdigest() for sid,path in paths.items()}
    # Canonical file aliases with identical generation parameters cannot leak.
    def declaration(sid):
        d=specs[sid].model_dump();d.pop('id');d['instance']=str(paths[sid]);return digest(d)
    if {declaration(s) for s in config.design_scenario_ids}&{declaration(s) for s in config.evaluation_scenario_ids}:raise ValueError('design/evaluation alias same template realization')
    config_hash=digest(config.model_dump());atomic_json(out/'resolved_config.json',config.model_dump())
    manifest=dict(schema_version='1',code_snapshot=code,config_hash=config_hash,input_hashes=input_hashes,
        status='DESIGN_RUNNING',common_budget=config.evaluator.model_dump(),
        replicate_policy='paired solver seeds; deterministic local dispatch repeats are not independent scenario clusters',
        cache_policy='design may reuse validated cache; each held-out attempt uses its own empty positive-result cache directory and begins with cleared in-process routing graph cache; within-attempt graph reuse is allowed',
        scope='fixed finite suite; conditional comparisons and descriptive scenario-cluster resampling; no required method superiority')
    atomic_json(out/'manifest.json',manifest)
    design={sid:generate(specs[sid],load_instance(paths[sid])) for sid in config.design_scenario_ids}
    designs=[]
    for sid,instance in design.items():
        target=out/'design_instances'/(digest({'scenario_id':sid})+'.json');atomic_json(target,instance.model_dump());designs.append(Scenario(id=sid,instance=str(target)))
    def operational(candidates,name):
        lc=LayoutConfig(scenarios=designs,design_scenario_ids=config.design_scenario_ids,evaluation_scenario_ids=[],
            candidates=candidates,evaluator=config.evaluator,search=SearchConfig(method='enumeration',max_evaluations=len(candidates)))
        result=optimize(lc,out/name,root)
        cid=result['selected_candidate_id']
        return next((c.model_dump() for c in candidates if c.id==cid),None)
    distance=select_distance({sid:configured_instance(i,config.evaluator) for sid,i in design.items()},config.candidates)
    selected=dict(A=distance['candidate'],B=distance['candidate'],C=operational(config.candidates,'operational_design'))
    selected['C_fixed_parking'] = None if selected['C'] is None else fixed_parking(
        [LayoutCandidate.model_validate(selected['C'])])[0].model_dump()
    selected['local_advance']=selected['A'];selected['local_coordinated_arms']=selected['A']
    freeze=dict(selected=selected,distance_design=distance,design_instance_hashes={sid:i.content_hash() for sid,i in design.items()},
        design_realization_hashes={sid:realization_hash(i) for sid,i in design.items()},
        design_sampling_groups={sid:sampling_group(i) for sid,i in design.items()},code_snapshot=code,config_hash=config_hash)
    atomic_json(out/'selected_layouts.json',freeze);freeze_hash=digest(freeze)
    manifest.update(status='SELECTION_FROZEN',selection_hash=freeze_hash);atomic_json(out/'manifest.json',manifest)
    heldout = {}
    for sid in config.evaluation_scenario_ids:
        if hashlib.sha256(paths[sid].read_bytes()).hexdigest()!=input_hashes[sid]:raise ValueError('held-out input changed after design')
        heldout[sid] = generate(specs[sid],load_instance(paths[sid]))
    sampling_groups = check_heldout_partition(design, heldout)
    rows=[]
    for sid, base in heldout.items():
        physical_group = scenario_identity(base)
        for seed in config.replicate_seeds:
            preset=config.evaluator.model_copy(update={'seed':seed})
            for method in config.methods:
                started=time.perf_counter()
                clear_graph_cache()
                candidate=selected[method];effective=base
                receipt=dict(status='UNKNOWN',objective=None,movement=None,executable=False,cache_hit=False,evidence={},diagnostics=['no eligible frozen design layout'])
                attempt=out/'attempts'/digest({'scenario_id':sid})/str(seed)/method
                if candidate is not None:
                    try:
                        laid_out=apply_candidate(base,LayoutCandidate.model_validate(candidate));effective=configured_instance(laid_out,preset)
                        if method in {'A','local_advance','local_coordinated_arms'}:
                            receipt=dispatch(effective,code_snapshot=code,root=root,max_seconds=preset.routing_seconds,
                                admission='advance' if method=='local_advance' else 'local',arms='coordinated' if method=='local_coordinated_arms' else 'local')
                        else:
                            receipt=evaluate(laid_out,preset,root,attempt/'cache',code_snapshot=code)
                            receipt['executable']=receipt['status']=='FEASIBLE'
                            if receipt['status']=='UNKNOWN' and any('BUDGET' in str(r).upper() or 'TIME' in str(r).upper() for r in receipt.get('reasons',[])):receipt['status']='TIMEOUT'
                    except Exception as exc:
                        receipt=dict(status='ERROR',objective=None,movement=None,executable=False,cache_hit=False,evidence={},diagnostics=[type(exc).__name__+': '+str(exc)])
                if receipt['status'] not in {'OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','TIMEOUT','INVALID','ERROR'}:receipt['status']='INVALID'
                receipt['graph_cache_policy']='cold_at_attempt_start; within-attempt reuse allowed'
                receipt=_persist_receipt(receipt,attempt)
                plan=receipt.get('plan')
                if plan is None and receipt.get('evidence',{}).get('plan'):
                    plan=json.loads(Path(receipt['evidence']['plan']['path']).read_text())
                metadata=(plan or {}).get('metadata',{})
                effective_budget=dict(requested=preset.model_dump(),solver_passes=receipt.get('optimization_passes',[]),
                    production_seed=metadata.get('production_seed'),arm_coordination_seed=receipt.get('coordination_seed',{}).get('metadata'),
                    local_dispatch=receipt.get('budget'),decomposition_wall_seconds=metadata.get('max_seconds'))
                success=receipt['status'] in {'OPTIMAL','FEASIBLE'} and receipt.get('executable',False)
                row=dict(scenario_id=sid,replicate_seed=seed,method=method,status=receipt['status'],
                    objective=receipt['objective'] if success else None,movement=receipt['movement'] if success else None,executable=success,
                    physical_scenario_hash=physical_group,sampling_group_hash=sampling_groups[sid],parking_control=parking_control(effective),
                    resource_signature=resource_signature(effective),realization_hash=realization_hash(effective),instance_hash=effective.content_hash(),input_instance_hash=base.content_hash(),
                    evaluation_partition='evaluation',time_unit_seconds=effective.time_unit.seconds_per_tick,code_snapshot=code,
                    config_hash=digest(dict(preset=preset.model_dump(),method=method,candidate=candidate)),common_budget=config.evaluator.model_dump(exclude={'seed'}),
                    selected_layout_hash=freeze_hash,layout=candidate,solver_status=receipt.get('solver_status'),best_bound=receipt.get('best_bound'),gap=receipt.get('gap'),
                    runtime_seconds=time.perf_counter()-started,solver_runtime=receipt.get('solver_runtime',0.),cache_hit=receipt.get('cache_hit',False),
                    original_execution=receipt.get('original_execution'),effective_budget=effective_budget,graph_cache_policy=receipt['graph_cache_policy'],
                    execution_method=receipt.get('method'),dispatch_policy=receipt.get('policy'),model_statistics=(plan or {}).get('model_statistics',{}),
                    size=dict(jobs=len(effective.jobs),operations=sum(len(j.operations) for j in effective.jobs),vehicles=len(effective.vehicles),machines=len(effective.machines),arms=len(effective.arms),buffers=len(effective.buffers)),
                    metrics=receipt.get('metrics'),diagnostics=receipt.get('diagnostics',receipt.get('reasons',[])),evidence=receipt.get('evidence',{}),receipt_path=str(attempt/'receipt.json'))
                rows.append(row)
                with (out/'raw_runs.jsonl').open('a') as stream:stream.write(json.dumps(row,sort_keys=True,allow_nan=False)+'\n')
    if digest(json.loads((out/'selected_layouts.json').read_text()))!=freeze_hash:raise ValueError('frozen selection changed')
    from fms.experiments.analysis import export_analysis
    analysis=export_analysis(rows,out/'analysis',baseline='A',bootstrap_seed=config.bootstrap_seed,bootstrap_samples=config.bootstrap_samples)
    for label,baseline,methods in [('parking','C',{'C','C_fixed_parking'}),('traffic_design','B',{'B','C'}),('admission','A',{'A','local_advance'}),('arm_dispatch','A',{'A','local_coordinated_arms'})]:
        subset=[row for row in rows if row['method'] in methods]
        if {row['method'] for row in subset}==methods:
            atomic_json(out/'ablations'/label/'factor.json',dict(factor=label,baseline=baseline,methods=sorted(methods),resource_policy='equal within each scenario/replicate; scenario resource levels are separate strata',controlled='same execution policy for layout/parking comparisons; same layout and vehicle dispatch for local admission/arm comparisons'))
            if label == 'parking':
                contrasts = parking_contrasts(subset)
                atomic_json(out/'ablations'/label/'contrasts.json', contrasts)
                changed = {(r['scenario_id'],r['replicate_seed']) for r in contrasts if r['classification']=='parking_changed'}
                changed_rows = [r for r in subset if (r['scenario_id'],r['replicate_seed']) in changed]
                if changed_rows:
                    export_analysis(changed_rows,out/'ablations'/label/'changed_only',baseline=baseline,bootstrap_seed=config.bootstrap_seed,bootstrap_samples=config.bootstrap_samples)
            export_analysis(subset,out/'ablations'/label,baseline=baseline,bootstrap_seed=config.bootstrap_seed,bootstrap_samples=config.bootstrap_samples)
    atomic_json(out/'raw_runs.json',rows)
    (out/'raw_runs.csv').write_bytes((out/'analysis'/'source_rows.csv').read_bytes())
    (out/'paired_metrics.csv').write_bytes((out/'analysis'/'paired_results.csv').read_bytes())
    atomic_json(out/'uncertainty.json',dict(baseline='A',comparisons=analysis['comparisons'],interpretation='descriptive scenario-cluster resampling; conditional on joint executable success; per-factor references under ablations'))
    lines=['# Simulated benchmark results', '', 'Source snapshot: `'+code+'`. Selection hash: `'+freeze_hash+'`.', '',
        'All recorded attempts are included. Success averages and paired deltas are conditional on completion; failures are not zero. Resource levels are scenario strata, not method changes.', '',
        '| Method | Attempted | Executable | Unsuccessful |', '|---|---:|---:|---:|']
    for method in config.methods:
        observed=[r for r in rows if r['method']==method];completed=sum(r['executable'] for r in observed)
        lines.append(f'| {method} | {len(observed)} | {completed} | {len(observed)-completed} |')
    lines+=['', '| Method versus A | Paired complete | Scenario clusters | Mean Cmax delta (seconds) | 95% descriptive interval |', '|---|---:|---:|---:|---|']
    for comparison in analysis['comparisons']:
        value=comparison['objective_delta_seconds']
        lines.append(f"| {comparison['method']} | {comparison['complete_pairs']} | {comparison['eligible_scenarios']} | {value['estimate']} | {value['interval95']} |")
    lines+=['', 'Negative deltas mean lower makespan. Per-factor controls use C for parking, B for traffic design, and A for local admission/arm dispatch. Read each ablation coverage table.', '',
        'Assumptions: finite graph and horizon, conservative mobile disks, home-return arms, fixed inventory within pairs, deterministic demand realization. No physical robot validation or required method superiority.', '',
        'Limits: small fixed suite, shared template geometries, time-limited incumbents, conservative serial local execution, and outcome selection when either method fails. Repeated solver seeds do not create new independent cases. See docs/math/p8-experiments.md and p8-analysis.md for algorithms and interpretation.']
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    manifest.update(status='FINISHED',attempted=len(rows),completed=sum(r['executable'] for r in rows),
        artifacts={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in out.rglob('*') if p.is_file() and p!=out/'manifest.json'})
    atomic_json(out/'manifest.json',manifest)
    return dict(manifest=manifest,rows=rows,analysis=analysis)
