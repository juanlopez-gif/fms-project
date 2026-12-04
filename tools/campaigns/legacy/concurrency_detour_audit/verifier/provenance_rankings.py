from independent import *
import copy
rr={str((ROOT/x['path']).absolute()):x for x in read(OUT/'independent_results.json')};rank={};differences=[]
for case in ['e5_layout','e5_parallel_layout','e5_parallel_layout_v2']:
 rows=read(IMP/'experiments'/case/'results.json');out=[]
 for row in rows:
  r=rr[str(Path(row['evidence']['bundle']['path']).absolute())];b=read(ROOT/r['path']);p=b['plan'];candidate=row.get('candidate',row.get('candidate_id'));profile=row['budget']['profile'];assert row['objective']==r['Cmax'] and row['movement']==r['movement'];assert not row['cache_hit']
  for key,e in row['evidence'].items():
   if sha(e['path'])!=e['sha256']:differences.append(dict(case=case,kind='evidence_hash',path=e['path']))
  out.append(dict(candidate=candidate,profile=profile,Cmax=r['Cmax'],movement=r['movement'],primary_optimal=row['primary_optimal'],operational_optimal=row['operational_optimal'],solver_seconds_per_pass=row['budget']['solver_seconds'],runtime=row['solver_runtime'],passes=p['optimization_passes'],instance_hash=p['instance_hash'],instance=b['instance'],bundle=r['path'],categories={k:dict(max_count=v['max_count'],duration_ge2=v['duration_ge2']) for k,v in r['windows'][0]['categories'].items()}))
 paired={}
 for candidate in {x['candidate'] for x in out}:
  pair=[x for x in out if x['candidate']==candidate];copies=[copy.deepcopy(x['instance']) for x in pair]
  # Evaluator writes only budget config into the same scenario input.
  for x in copies:
   x.pop('solver_config',None);x['spatial_config'].pop('max_search_seconds',None)
  paired[candidate]=all(x==copies[0] for x in copies)
 for x in out:x.pop('instance')
 rank[case]=dict(rows=out,rankings={profile:[x['candidate'] for x in sorted([r for r in out if r['profile']==profile],key=lambda x:(x['Cmax'],x['movement'],x['candidate']))] for profile in {x['profile'] for x in out}},paired_physical_inputs=paired)
receipts=[];runner_files={sha(p):str(p) for p in IMP.glob('common*.py')}
for path in (IMP/'receipts').glob('*/receipt.json'):
 r=read(path);issues=[]
 if r['argv'][0]!='/home/isecapstone/fms_project/.venv-p10-final3/bin/python':issues.append('python')
 if r.get('environment',{}).get('PYTHONPATH')!='removed':issues.append('pythonpath')
 if r.get('environment',{}).get('FMS_SOLVER_LEDGERS')!='["/home/isecapstone/fms_project/artifacts/concurrency_detour_audit/solver_budget.json"]':issues.append('ledger')
 for kind in ['stdout','stderr']:
  if r.get(kind+'_sha')!=sha(path.parent/(kind+'.txt')):issues.append(kind+'_sha')
 receipts.append(dict(path=str(path.relative_to(ROOT)),issues=issues,exit_code=r['exit_code'],wall_seconds=r['wall_seconds'],runner_version_retained=r.get('runner_sha') in runner_files))
# Original bundle hashes and metadata, physical input identity for demo variants.
catalog=read(IMP/'inventory/catalog.json');original=[]
for x in catalog:
 b=read(ROOT/x['bundle_path']);original.append(dict(path=x['bundle_path'],bundle_hash=sha(ROOT/x['bundle_path'])==x['bundle_sha'],plan_hash=hashlib.sha256(json.dumps(b['plan'],sort_keys=True).encode()).hexdigest()==x['plan_sha'],code_snapshot=b['plan']['code_snapshot']))
demos={}
for name in ('cell','expanded'):
 orig=read(ROOT/f'artifacts/p10/final3/{name}/spatial_bundle.json')['instance'];attempt=read(IMP/f'experiments/e4_{name}_reference_v2/instance.json');a=copy.deepcopy(orig);z=copy.deepcopy(attempt);a.pop('solver_config');z.pop('solver_config');demos[name]=dict(reference_physical_input_identical=a==z,manuals_exact=[])
 for path in (IMP/f'experiments/e4_{name}_retiming').glob('*/bundle.json'):demos[name]['manuals_exact'].append(dict(path=str(path.relative_to(ROOT)),same_instance=read(path)['instance']==orig))
ledger=read(ROOT/'artifacts/concurrency_detour_audit/solver_budget.json');leases=ledger['leases'];summary=dict(leases=len(leases),statuses={s:sum(x['status']==s for x in leases.values()) for s in {x['status'] for x in leases.values()}},measured=sum(x.get('measured_seconds',0) for x in leases.values()),reserved=sum(x.get('reserved_seconds',0) for x in leases.values() if x['status']!='settled'),denied=ledger.get('denied_calls'))
emit('provenance_rankings.json',dict(rankings=rank,receipts=receipts,originals=original,demos=demos,differences=differences,ledger=summary))
print('ranking',{k:v['rankings'] for k,v in rank.items()});print('receipts',len(receipts),'issues',[x for x in receipts if x['issues']]);print('original hashes',all(x['bundle_hash'] and x['plan_hash'] for x in original));print('ledger',summary)
