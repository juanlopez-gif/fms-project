from common import *
from metrics import measure,selftest
from fms.simulation.spacetime_replay import validate_bundle
from fms.orchestration.snapshot import snapshot
assert snapshot(ROOT)==SNAPSHOT
out=BASE/'inventory';out.mkdir(exist_ok=True);dump(out/'metric_selftests.json',selftest())
paths=[ROOT/f'artifacts/p10/final3/{x}/spatial_bundle.json' for x in ['cell','expanded','tiny']]
paths+=sorted((ROOT/'artifacts/p10/final3/layout').rglob('bundle.json'))
rows=[]
for campaign in ['benchmark','benchmark_demo']:
 raw=ROOT/f'artifacts/p10/final3/{campaign}/raw_runs.json'
 for r in read(raw):
  rows.append(dict(campaign=campaign,scenario=r['scenario_id'],method=r['method'],status=r['status'],runtime=r['runtime_seconds'],execution_method=r.get('execution_method'),config_hash=r['config_hash'],input_instance_hash=r['input_instance_hash'],instance_hash=r['instance_hash'],seed=r['replicate_seed'],evidence=r.get('evidence')))
  if r.get('executable') and r.get('evidence',{}).get('bundle'):paths.append(Path(r['evidence']['bundle']['path']))
seen={};catalog=[]
for path in dict.fromkeys(paths):
 b=read(path);ph=hashlib.sha256(json.dumps(b['plan'],sort_keys=True).encode()).hexdigest()
 entry=dict(bundle_path=str(path.relative_to(ROOT)),bundle_sha=sha(path),code_snapshot=b['plan']['code_snapshot'],instance_hash=b['plan']['instance_hash'],method=b['plan']['method'],status=b['plan']['status'],instance=b['instance']['instance_id'],claimed_executable=b['report']['executable'],plan_sha=ph)
 if ph not in seen:
  name=f'plan_{len(seen):03d}';seen[ph]=name
  validate_bundle(b)
  m=measure(b['plan'],b['trace']);assert m['replay_action_identity'];dump(out/(name+'.json'),m)
 entry['measurement']=str((out/(seen[ph]+'.json')).relative_to(ROOT));catalog.append(entry)
 print(entry['instance'],entry['method'],seen[ph],flush=True)
dump(out/'catalog.json',catalog);dump(out/'benchmark_rows.json',rows)
dump(out/'provenance.json',{'snapshot':SNAPSHOT,'configs':{p:sha(ROOT/p) for p in ['experiments/layout.yaml','experiments/comparison.yaml','experiments/comparison_demo.yaml','instances/demo/cell.yaml','instances/demo/expanded.yaml']},'bundles':len(catalog),'unique_plans':len(seen),'fresh_replayed_all_unique_plans':True})
