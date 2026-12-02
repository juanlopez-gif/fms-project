"""Source-bound scientific synthesis; never a project-acceptance authority."""
from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path

from fms.domain.structured_input import load_mapping_document, read_document
from fms.domain.schemas import Instance,load_instance
from fms.experiments.analysis import analyze
from fms.orchestration.snapshot import build_snapshot
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import validate_bundle,verify_bundle
from fms.simulation.portability import apply_profile
from fms.validation.perturbations import verify_execution
from fms.validation.spacetime import digest
from fms.visualization.metrics import metrics as trace_metrics


def _read(root,path,inputs,*,parse_json=True):
    file=(root/path).resolve()
    try:relative=str(file.relative_to(root.resolve()))
    except ValueError as exc:raise ValueError('report input must remain inside project') from exc
    content=file.read_bytes();inputs[relative]=hashlib.sha256(content).hexdigest()
    if not parse_json:return content
    return load_mapping_document(content.decode('utf-8'), 'json')


def _counts(stats):
    if not isinstance(stats,dict) or any(type(stats.get(k)) is not int or stats[k]<=0 for k in ('variables','constraints')):
        raise ValueError('observed CP variable and constraint counts must be positive integers')


def _demo(root,row,version,inputs):
    bundle=_read(root,row['bundle'],inputs)
    instance=validate_bundle(bundle);plan=bundle['plan'];trace=bundle['trace']
    if plan['code_snapshot']!=version or trace['code_snapshot']!=version:
        raise ValueError('demo belongs to another source snapshot')
    if not bundle['report']['executable'] or trace['status']!='COMPLETED':
        raise ValueError('scientific demo must be a completed independently executable bundle')
    final={e['action']['job_id']:e['timestamp'] for e in trace['events'] if e['type']=='END' and e['action']['type']=='D_sink'}
    if set(final)!={j.id for j in instance.jobs} or max(final.values())!=plan['objective']:
        raise ValueError('demo objective must equal every job final sink unloading')
    unit=instance.time_unit.seconds_per_tick
    size=dict(jobs=len(instance.jobs),operations=sum(len(j.operations) for j in instance.jobs),vehicles=len(instance.vehicles),machines=len(instance.machines),arms=len(instance.arms),buffers=len(instance.buffers),parking=len(instance.parking_slots))
    seed=plan.get('metadata',{}).get('production_seed')
    if seed is not None and not all(k in seed for k in ('model_statistics','build_runtime','runtime','best_bound','solver_version')):
        raise ValueError('production seed must retain measured CP metadata separately')
    if seed is not None:_counts(seed['model_statistics'])
    return dict(name=row['name'],bundle=row['bundle'],instance_id=instance.instance_id,size=size,status=plan['status'],makespan_ticks=plan['objective'],makespan_seconds=plan['objective']*unit,movement_ticks=plan['movement_objective'],movement_seconds=plan['movement_objective']*unit,horizon=instance.horizon,runtime_seconds=plan['runtime'],build_runtime_seconds=plan['build_runtime'],best_bound=plan['best_bound'],gap=plan['gap'],method=plan['method'],model_statistics=plan['model_statistics'],production_seed=seed,solver_version=plan['solver_version'],peak_memory_bytes=None,peak_memory_note='not measured',executable=True,completed_jobs=len(final))


def _campaign(root,row,version,inputs):
    raw=_read(root,row['raw_rows'],inputs);saved=_read(root,row['analysis'],inputs)
    cfg=saved['configuration']
    actual=analyze(raw,baseline=saved['baseline'],bootstrap_seed=cfg['bootstrap_seed'],bootstrap_samples=cfg['bootstrap_samples'],analysis_version=saved['analysis_version'])
    if actual!=saved:raise ValueError('scientific analysis does not reproduce its recorded attempts')
    if actual['code_snapshot']!=version:raise ValueError('experiment belongs to another source snapshot')
    manifest=_read(root,row['manifest'],inputs)
    from fms.experiments.campaign import validate_campaign
    identity = validate_campaign(root,row,manifest,raw,saved,version,inputs)
    return dict(name=row['name'],raw_rows=row['raw_rows'],analysis=row['analysis'],campaign=identity,attempts=len(raw),status_counts=dict(Counter(r['status'] for r in raw)),methods=actual['methods'],comparisons=actual['comparisons'],interpretation=actual['interpretation'],configuration=actual['configuration'],source_rows_hash=actual['source_rows_hash'],design_policy='Layout selected only on designated design scenarios; paired comparisons use held-out scenarios and fixed resource signatures. Inspect resolved campaign configuration and per-factor artifacts.')


def _portability(root,path,version,inputs):
    report=_read(root,path,inputs)
    if report.get('simulated') is not True or report.get('hardware_validated') is not False:
        raise ValueError('portability must explicitly remain simulated')
    from fms.simulation.portability import PortabilityConfig, expected_matrix, assess_expectation, portability_verdict
    config = PortabilityConfig.model_validate(report['config'])
    matrix = expected_matrix(config)
    graph_evidence = {}
    declared_profiles = {p.name:p.profile.model_dump(mode='json') for p in config.profiles}
    declared = {(name,path,seed) for name,paths in matrix.items() for path in paths for seed in config.seeds}
    profiles={};statuses=Counter();successes=Counter();identities=set()
    for row in report['rows']:
        identity=(row['profile'],row['scenario'],row['seed'])
        if identity not in declared or row['profile_data'] != declared_profiles.get(row['profile']):
            raise ValueError('portability row differs from declared profile, map or seed')
        if identity in identities:raise ValueError('duplicate portability attempt')
        identities.add(identity);profiles[row['profile']]=row['profile_data'];statuses[row['status']]+=1
        receipt=_read(root,row['evidence'],inputs)
        instance=apply_profile(load_instance(root/row['scenario']),row['profile_data'])
        # Bind the original scenario input as well as the profile-specific export.
        _read(root,row['scenario'],inputs,parse_json=False)
        realization=instance.content_hash()
        if realization not in graph_evidence:
            from fms.routing.graph import build_graph
            graphs={v.id:build_graph(instance,v,use_cache=False) for v in instance.vehicles}
            graph_evidence[realization]=({v:g['cache_key'] for v,g in graphs.items()},
                                         {v:g['status'] for v,g in graphs.items()})
        if (row.get('graph_keys'),row.get('graph_statuses')) != graph_evidence[realization]:
            raise ValueError('portability graph identity or outcome differs from its physical scenario')
        if row.get('diagnostics') != receipt.get('diagnostics',[]):
            raise ValueError('portability diagnostics differ from the executed receipt')
        if instance.content_hash()!=row['instance_hash'] or receipt['checkpoint']['instance_hash']!=row['instance_hash']:
            raise ValueError('portability instance identity differs')
        if receipt['checkpoint']['trace']['code_snapshot']!=version:
            raise ValueError('portability belongs to another source snapshot')
        expected_config=config.perturbations.model_copy(update={'seed':row['seed']})
        expected_data=expected_config.model_dump(mode='json')
        if (row.get('config_hash')!=digest(expected_config) or receipt.get('config')!=expected_data
                or receipt['checkpoint'].get('config')!=expected_data):
            raise ValueError('portability seed or perturbation configuration differs from its receipt')
        if row['status']!=receipt['status'] or row['executable']!=receipt.get('executable',False):
            raise ValueError('portability row differs from its executed receipt')
        if row['executable']:
            bundle=receipt['bundle']
            if Instance.model_validate(bundle['instance']).content_hash()!=instance.content_hash() or bundle['plan']['code_snapshot']!=version:
                raise ValueError('portability success belongs to another build or physical scenario')
            if not verify_execution(instance,bundle)['executable']:
                raise ValueError('portability success cannot be independently reproduced')
            if bundle.get('config_hash')!=digest(expected_config) or bundle.get('config')!=expected_data:
                raise ValueError('portability bundle configuration differs from its trial')
            observed=trace_metrics(bundle['trace'],bundle['trajectories'])
            supplied=row.get('metrics')
            if (not isinstance(supplied,dict) or supplied!=receipt.get('metrics')
                    or not {'completed','makespan'}.issubset(supplied)
                    or any(supplied[k]!=v for k,v in observed.items() if k in supplied)):
                raise ValueError('portability metrics differ from the verified execution')
            successes[row['profile']]+=1
        elif any(receipt.get(k) is not None for k in ('objective','movement','metrics')) or row['metrics'] is not None:
            raise ValueError('failed portability attempt cannot have numerical success costs')
        expectation=matrix[row['profile']][row['scenario']]
        assessed=assess_expectation(instance,receipt,expectation)
        if row.get('assessment')!=assessed or row.get('expected_compatible')!=(expectation=='executable'):
            raise ValueError('portability row assessment differs from actual receipt')
    if identities != declared or portability_verdict(report['rows']) != report.get('status'):
        raise ValueError('portability coverage or campaign verdict differs')
    if report['status']!='SIMULATED_PORTABILITY_COMPLETED':
        raise ValueError('portability campaign has inconclusive or contradictory attempts')
    if len(profiles)<2 or any('executable' in matrix[name].values() and successes[name]==0 for name in profiles):
        raise ValueError('both simulated profiles must have actual compatible successes')
    return dict(report=path,attempts=len(identities),profiles=profiles,successful_by_profile=dict(successes),status_counts=dict(statuses),simulated=True,hardware_validated=False,scope=report['scope'],negative_policy='SAFE_STOP_FAILED for invalid initial geometry is not a certified safe stop; failed attempts retain null costs.')


def generate_report(root,config,out):
    root=Path(root).resolve();out=Path(out);version=build_snapshot();inputs={}
    if not isinstance(config,dict):raise ValueError('scientific report configuration must be an object')
    demos=[_demo(root,row,version,inputs) for row in config['demos']]
    if not demos or len({d['name'] for d in demos})!=len(demos):raise ValueError('distinct completed demos required')
    campaigns=[_campaign(root,row,version,inputs) for row in config['experiments']]
    if not campaigns:raise ValueError('recorded experiments required')
    portability=_portability(root,config['portability'],version,inputs)
    tiny=_read(root,config['tiny_plan'],inputs)
    if tiny.get('code_snapshot')!=version or tiny.get('status') not in {'OPTIMAL','FEASIBLE'} or not tiny.get('model_statistics'):
        raise ValueError('current reference CP model statistics required')
    _counts(tiny['model_statistics'])
    _read(root,config['tiny_instance'],inputs,parse_json=False)
    reference=load_instance(root/config['tiny_instance'])
    if not verify_bundle(reference,tiny,code_snapshot=version)['report']['executable']:
        raise ValueError('reference CP plan cannot reproduce executable evidence')
    historical=[]
    for item in config.get('historical_limits',[]):
        observation=_read(root,item['path'],inputs)
        if observation.get('snapshot')!=item['snapshot'] or item['snapshot']==version:
            raise ValueError('historical limits must retain their original distinct snapshot')
        if any(row['status'] not in {'OPTIMAL','FEASIBLE'} and row['objective'] is not None for row in observation['rows']):
            raise ValueError('historical failed attempts must retain null costs')
        historical.append(dict(path=item['path'],snapshot=item['snapshot'],rows=observation['rows'],scope='Historical optional serial residual-controller scale experiments, not current nominal coordinated demo evidence.'))
    runtime_path=config['runtime_cycle'];runtime=_read(root,runtime_path,inputs)
    if not isinstance(runtime,dict):raise ValueError('runtime cycle evidence must be an object')
    report=dict(schema_version='1',report_kind='scientific_synthesis_not_acceptance',code_snapshot=version,
        scope='Software simulation of unit-capacity flexible manufacturing, handling and mobile transport; no hardware validation or novelty claim.',
        problem='Finite jobs with alternative machines, shared home-return arms, finite IN/OUT reservations and unit mobile carriers. Layout is fixed within each batch; fixed resource quantities are compared between candidate layouts.',
        equations=[dict(expression='sum_m x[o,m] = 1; Q[o,m] = [s(L_o), e(U_o))',meaning='Selected alternatives share full machine occupancy, including blocked retirement.',source='docs/math/p2_handling.md'),dict(expression='W_IN = [s(D), e(L)); W_OUT = [s(U), e(C))',meaning='Finite buffer reservation covers transfer and waiting; reservation is not duplicate custody.',source='docs/math/semantics.md'),dict(expression='s(C_beta) >= e(D_alpha) + empty_travel(dest_alpha,orig_beta)',meaning='Actual initial, intermission and terminal movement preserve carrier continuity.',source='docs/math/p3_fleet.md'),dict(expression='Cmax = max_j e(D_sink,j)',meaning='Completion includes final sink unloading; movement excluding waits is secondary, with stated lexicographic scope.',source='docs/math/p6-spacetime.md')],
        algorithms=['Small optional-interval CP-SAT processing/handling/fleet references and coupled finite space-time reference.','Independent event-state replay, bounded tiny enumerators and continuous swept-disk collision checking.','Larger production-seed scheduling followed by reservations and conservative serial refinement; no global optimality or completeness claim.','Finite candidate enumeration and local layout search with versioned physical evidence cache, design/held-out separation and fixed resources.','Observed-state serial residual controller, deterministic action-keyed delays, immutable begun work and simulated idempotent adapters.','Persistent supervisor with real provider invocation evidence, independent reviews and computed final acceptance; this report does not approve itself.'],
        demos=demos,reference_model={k:tiny.get(k) for k in ['status','objective','best_bound','gap','runtime','build_runtime','model_statistics','solver_version','horizon']},experiments=campaigns,portability=portability,historical_limits=historical,
        runtime_evidence=dict(path=runtime_path,note='Actual invocation, correction and recovery provenance is checked separately by the supervisor and final auditor; fixture review is not whole-project approval.'),
        limitations=['General cardinalities are input data, not an assurance of arbitrary computational scale.','Finite graphs and circumscribed disks with conservative margins; circular clear-workspace arms with home return, not full robot kinematics.','The residual controller does not optimize arbitrary imported concurrent nominal timetables.','No multicarga, zero-buffer direct transfers, assembly, battery/recharge, probabilistic rework or arbitrary initial custody support.','Conditional paired success comparisons can be biased by differing failure coverage; negative cases remain visible.','Scenario-cluster bootstrap describes supplied scenarios only; tiny optima apply only to their declared finite models.','No physical robot, bibliographic novelty, universal safety, or paper acceptance certification.'],
        acceptance_policy='Completion is computed separately after phase evidence, current independent rounds and final C; this scientific artifact never sets completed.',input_artifacts=inputs)
    if (out/'report.json').exists() or (out/'report.md').exists():raise ValueError('preserve existing scientific report; use a new output directory')
    out.mkdir(parents=True,exist_ok=True)
    atomic_json(out/'report.json',report);(out/'report.md').write_text(_markdown(report),encoding='utf-8')
    return report


def _markdown(r):
    lines=['# Informe científico FMS','',f"Snapshot: `{r['code_snapshot']}`",'',r['scope'],'','## Problema y supuestos','',r['problem'],'','## Formulación','']
    for q in r['equations']:lines.extend([f"- `{q['expression']}`: {q['meaning']} ({q['source']})"])
    lines.extend(['','## Algoritmos y arquitectura','']+[f'- {x}' for x in r['algorithms']])
    lines.extend(['','## Demostraciones y complejidad observada','','| Demo | Jobs / AMR / máquinas / brazos | Cmax (ticks / s) | Movimiento (ticks) | Estado |','|---|---|---|---|---|'])
    for d in r['demos']:
        n=d['size'];lines.append(f"| {d['name']} | {n['jobs']} / {n['vehicles']} / {n['machines']} / {n['arms']} | {d['makespan_ticks']} / {d['makespan_seconds']} | {d['movement_ticks']} | {d['status']} |")
    for d in r['demos']:
        if d['production_seed']:
            s=d['production_seed'];lines.extend(['',f"Semilla CP de {d['name']}: {s['model_statistics']}; construcción {s['build_runtime']:.6f}s, búsqueda {s['runtime']:.6f}s, cota {s['best_bound']}. Es una relajación de producción; no es una cota espacial integrada."])
    lines.extend(['','Modelo CP de referencia: `'+json.dumps(r['reference_model'],sort_keys=True)+'`.','La memoria máxima no se ha medido. Las cotas/gaps de cada demo se conservan en report.json; FEASIBLE no se presenta como OPTIMAL.','','## Experimentos, baselines y resultados negativos',''])
    for c in r['experiments']:
        lines.extend([f"### {c['name']}",'',f"{c['attempts']} intentos; estados: {json.dumps(c['status_counts'],sort_keys=True)}.",'','| Método | Éxitos / intentos | Cmax medio condicionado (s) |','|---|---|---|'])
        for m in c['methods']:lines.append(f"| {m['method']} | {m['successful']} / {m['attempted']} | {m['mean_objective_seconds_conditional']} |")
        lines.extend(['','Comparaciones pareadas (método menos baseline; cobertura e incertidumbre explícitas):',''])
        for p in c['comparisons']:lines.append(f"- {p['method']} vs {p['baseline']}: {p['complete_pairs']}/{p['union_pairs']} pares; ΔCmax={p['objective_delta_seconds']['estimate']}s, intervalo={p['objective_delta_seconds']['interval95']}; escenarios elegibles={p['eligible_scenarios']}.")
        lines.extend(['',c['interpretation']['limitations'],f"Datos: `{c['raw_rows']}`; análisis y artefactos por factor: `{c['analysis']}`."])
    p=r['portability'];lines.extend(['','## Portabilidad simulada','',f"{p['attempts']} intentos: {json.dumps(p['status_counts'],sort_keys=True)}. Éxitos por perfil: {json.dumps(p['successful_by_profile'],sort_keys=True)}.",'',p['negative_policy'],'',f"Perfiles hipotéticos: `{json.dumps(p['profiles'],sort_keys=True)}`."])
    for h in r['historical_limits']:
        lines.extend(['','## Límites históricos del controlador residual','',f"Snapshot histórico `{h['snapshot']}`. {h['scope']}"])
        for row in h['rows']:lines.append(f"- {row['instance']} / {row['mode']}: {row['status']}, tiempo observado {row['elapsed']:.3f}s, objetivo {row['objective']}; evidencia `{row['receipt_path']}`.")
    lines.extend(['','## Amenazas a validez y funciones no soportadas','']+[f'- {x}' for x in r['limitations']])
    lines.extend(['','## Reproducibilidad y aceptación','',f"Runtime: `{r['runtime_evidence']['path']}`. Los hashes de todos los datos leídos están en report.json; el manifiesto final enlaza comandos, recibos, instalación limpia, tests, gráficos y auditorías.",'',r['acceptance_policy'],''])
    return '\n'.join(lines)


def reproduce_campaign(root,manifest_path,out):
    """Reproduce an archived campaign under its recorded analysis version."""
    from fms.experiments.baselines import parking_contrasts
    root=Path(root).resolve()
    path=(root/manifest_path).resolve()
    inputs={}
    manifest=_read(root,path,inputs)
    descriptor=dict(name=path.parent.name,manifest=str(path),raw_rows=str(path.parent/'raw_runs.json'),
                    analysis=str(path.parent/'analysis/summary.json'))
    result=_campaign(root,descriptor,manifest['code_snapshot'],inputs)
    result.update(code_snapshot=manifest['code_snapshot'],input_artifacts=inputs,
        parking_contrasts=parking_contrasts(_read(root,descriptor['raw_rows'],inputs)))
    out=Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError('preserve existing campaign report; choose a fresh output')
    atomic_json(out/'campaign_report.json',result)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',default='.')
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--config')
    mode.add_argument('--campaign-manifest')
    parser.add_argument('--out',required=True)
    args=parser.parse_args(argv)
    try:
        if args.campaign_manifest:
            result=reproduce_campaign(args.root,args.campaign_manifest,args.out)
        else:
            config=read_document(args.config,label='scientific report configuration',fmt='json')
            result=generate_report(Path(args.root),config,Path(args.out))
    except (ValueError,KeyError,TypeError,OSError) as exc:
        print(json.dumps(dict(error='SCIENTIFIC_REPORT_INPUT',detail=str(exc))));return 2
    print(json.dumps(dict(status='generated_not_acceptance',code_snapshot=result['code_snapshot'],out=args.out)));return 0

if __name__=='__main__':raise SystemExit(main())
