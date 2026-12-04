from common import *
import csv,collections
from metrics import measure
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import summary
rows=[]
def row(case,bundle_path,metric_path=None,origin='original_code'):
 b=read(bundle_path);p=b['plan'];m=read(metric_path) if metric_path else measure(p,b['trace'])
 d=dict(case=case,origin=origin,method=p['method'],status=p['status'],executable=b['report']['executable'],jobs=len(b['instance']['jobs']),vehicles=len(b['instance']['vehicles']),machines=len(b['instance']['machines']),arms=len(b['instance']['arms']),makespan=m['makespan'],movement=m['computed_movement'],best_bound=p['best_bound'],gap=p['gap'],lexicographic_optimal=p['lexicographic_optimal'],plan_runtime=p['runtime'],build_runtime=p['build_runtime'],solver_seconds=sum(x['runtime'] for x in p['optimization_passes']) if p['optimization_passes'] else p.get('metadata',{}).get('production_seed',{}).get('runtime',0),wait_empty_productive=m['wait_ticks']['productive_empty'],wait_loaded_productive=m['wait_ticks']['productive_loaded'],window='[0,Cmax)',time_unit_seconds=b['instance']['time_unit']['seconds_per_tick'],bundle=str(Path(bundle_path).relative_to(ROOT)),bundle_sha=sha(bundle_path),instance_hash=p['instance_hash'],code_snapshot=p['code_snapshot'],metrics=str(Path(metric_path).relative_to(ROOT)) if metric_path else None)
 d.update(horizon=p['horizon'],requested_solver_seconds_per_pass=p['solver_config']['max_time_seconds'],workers=p['workers'],seed=p['solver_config']['random_seed'],resolution=b['instance']['spatial_config']['resolution'],secondary_pass=p['optimization_passes'][1] if len(p['optimization_passes'])>1 else None)
 for c,v in m['productive']['categories'].items():
  for name in ['max_count','resource_ticks','duration_ge2','percent_ge2']:d[c+'_'+name]=v[name]
 for c,v in m['productive']['cross_categories'].items():d[c+'_overlap_ticks']=v['duration'];d[c+'_distinct_job_ticks']=v['duration_distinct_jobs']
 rows.append(d)
for n,c in enumerate(read(BASE/'inventory/catalog.json')):row('original_'+str(n),ROOT/c['bundle_path'],ROOT/c['measurement'])
for case in ['e1_decomp_v1','e1_reference_v1','e1_manual_shift_35','e1_manual_parallel_all_v2','e2_reference_v1','e2_decomp_diff_v1','e1_diff_decomp_v1','e1_diff_manual_shift_40','e1_diff_manual_all_v1']:
 p=BASE/'experiments'/case;row(case,p/'bundle.json',p/'concurrency.json','manual_feasible_reference' if 'manual' in case else 'original_code_new_instance')
for group in ['e5_layout','e5_parallel_layout','e5_parallel_layout_v2']:
 for r in read(BASE/'experiments'/group/'results.json'):
  if r['status']=='FEASIBLE':row(group+'_'+r['candidate_id']+'_'+r['budget']['profile'],Path(r['evidence']['bundle']['path']),BASE/'experiments'/group/(r['candidate_id']+'_'+r['budget']['profile']+'_concurrency.json'),'original_code_new_layout')
for demo in ['cell','expanded']:
 chosen=read(BASE/f'experiments/e4_{demo}_retiming/presentation_selection.json')['selected'];folder=(ROOT/chosen['bundle']).parent;row('e4_'+demo+'_derived_shift_'+str(chosen['shift']),folder/'bundle.json',folder/'concurrency.json','derived_demo_retiming_NOT_production_scheduler')
folder=BASE/'experiments/e4_cell_retiming/shift_120';row('e4_cell_derived_arms_shift120',folder/'bundle.json',folder/'concurrency.json','derived_demo_retiming_NOT_production_scheduler')
negative=[]
for name in ['e4_cell_v1','e4_cell_v2','e4_expanded_v2']:
 rec=read(BASE/'receipts'/name/'receipt.json');p=BASE/'experiments'/({'e4_cell_v1':'e4_cell_reference','e4_cell_v2':'e4_cell_reference_v2','e4_expanded_v2':'e4_expanded_reference_v2'}[name]);negative.append(dict(case=name,receipt=rec,status='PROCESS_SIGNAL_'+str(-rec['exit_code']) if rec['exit_code']<0 else read(p/'result.json')['status'],result=read(p/'result.json') if (p/'result.json').exists() else None,configuration=str((p/'configuration.json').relative_to(ROOT)),graphs=str((p/'graph_statistics.json').relative_to(ROOT)),objective=None,interpretation='No feasible alternative demonstrated under this declared resource/build budget; NOT a physical impossibility or general infeasibility proof.'))
for name in ['e1_diff_reference_v1','e1_diff_reference_v2']:
 rec=read(BASE/'receipts'/name/'receipt.json');folder=BASE/'experiments'/name;plan=read(folder/'plan.json') if (folder/'plan.json').exists() else None
 negative.append(dict(case=name,receipt=rec,plan=plan,status=plan['status'] if plan else 'WALL_TIMEOUT_PRE_CP',objective=None,interpretation='Differential joint reference not demonstrated under stated construction/wall budgets; ledger shows no CP invocation; not a proof of physical impossibility.'))
negative.append(dict(case='manual_parallel_all_rejected',report=read(BASE/'experiments/e1_manual_parallel_all/report.json'),impact='Manual productive overlap did not suffice: return path collision detected, corrected by explicitly recalculated return in separate v2 witness.'))
routes=[]
for group in ['e3_temporal_v2','e3_differential']:
 for name in ['short_crossing','long_occupancy']:
  path=BASE/'experiments'/group/(name+'.json');d=read(path)
  for variant,r in d['alternatives'].items():routes.append(dict(case=group+'_'+name,alternative=variant,status=r['status'],arrival_ticks=r['duration'],translation_ticks=r.get('translation_ticks'),turn_ticks=r.get('turn_ticks',0),wait_ticks=r.get('wait_ticks'),geometry_valid=r.get('validation',{}).get('valid'),oracle_arrival=r.get('oracle',{}).get('arrival'),oracle_exhaustive=r.get('oracle',{}).get('exhaustive',False),evidence=str(path.relative_to(ROOT)),scope=d.get('scope','holonomic original route with fixed other vehicle; independent exhaustive finite graph reference')))
out=BASE/'summary';out.mkdir(exist_ok=True);dump(out/'results.json',rows);dump(out/'negative_results.json',negative);dump(out/'routing_results.json',routes)
for name,data in [('results',rows),('routing_results',routes)]:
 with (out/(name+'.csv')).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
protected=read(AUDIT/'checkpoint.json')['protected_files'];assert all(sha(ROOT/p)==digest for p,digest in protected.items());assert snapshot(ROOT)==SNAPSHOT
for r in read(BASE/'inventory/catalog.json'):assert sha(ROOT/r['bundle_path'])==r['bundle_sha']
dump(out/'protection_and_usage.json',dict(snapshot=SNAPSHOT,original_state_hashes_unchanged=protected,original_92_bundles_unchanged=True,audit_solver_usage=summary(AUDIT/'solver_budget.json'),status='implementer results ready for independent verification; not self-approved'))
print(json.dumps(dict(rows=len(rows),routing_rows=len(routes),negative_rows=len(negative),solver=summary(AUDIT/'solver_budget.json'))))
