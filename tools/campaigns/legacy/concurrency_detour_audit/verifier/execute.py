"""Verifier-owned bounded original-code invocations, writes only verifier/."""
from independent import *
import os,subprocess,signal,resource
PYTHON='/home/isecapstone/fms_project/.venv-p10-final3/bin/python'
if len(sys.argv)>1 and sys.argv[1]=='child':
 from fms.domain.schemas import load_instance
 from fms.routing.decomposed import solve as decomp
 from fms.routing.spacetime_model import solve as joint
 from fms.simulation.spacetime_replay import verify_bundle
 from fms.orchestration.snapshot import snapshot
 name=sys.argv[2];directory=OUT/name;directory.mkdir(exist_ok=True);snap=snapshot(ROOT);assert snap=='c9bc137477b1fde423fe1576e2322d30016346e069847ec11a5e83055c918d78'
 if name=='reproduce_e1':i=load_instance(IMP/'experiments/e1_decomp_v1/instance.json');plan=decomp(i,code_snapshot=snap,root=ROOT,max_seconds=30,max_iterations=3)
 else:
  resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3));i=load_instance(IMP/'experiments/e4_expanded_reference_v2/instance.json');plan=joint(i,code_snapshot=snap,root=ROOT,max_build_seconds=120)
 (directory/'plan.json').write_text(json.dumps(plan.model_dump(),indent=2));(directory/'instance.json').write_text(json.dumps(i.model_dump(),indent=2))
 if plan.status in ('FEASIBLE','OPTIMAL'):
  b=verify_bundle(i,plan,code_snapshot=snap);b['instance']=i.model_dump();(directory/'bundle.json').write_text(json.dumps(b,indent=2));emit(name+'/own_checks.json',audit(directory/'bundle.json'))
 print(plan.status,plan.objective,plan.diagnostics,flush=True)
else:
 for name,cap in [('reproduce_e1',60),('expanded_build120',510)]:
  directory=OUT/name;directory.mkdir(exist_ok=True);argv=[PYTHON,str(Path(__file__).absolute()),'child',name];env=dict(os.environ);env.pop('PYTHONPATH',None);env['FMS_SOLVER_LEDGERS']=json.dumps([str(ROOT/'artifacts/concurrency_detour_audit/solver_budget.json')]);env['PYTHONUNBUFFERED']='1';start=time.time();ledger=ROOT/'artifacts/concurrency_detour_audit/solver_budget.json';before=read(ledger)
  rec=dict(argv=argv,cwd=str(ROOT),start=start,timeout=cap,env_overrides={'PYTHONPATH':'removed','FMS_SOLVER_LEDGERS':env['FMS_SOLVER_LEDGERS']},source_script_sha256=sha(__file__),solver_before=before,cp_ceiling_this_verifier=1500,status='running');emit(name+'/receipt.json',rec)
  with open(directory/'stdout.txt','w') as stdout,open(directory/'stderr.txt','w') as stderr:
   p=subprocess.Popen(argv,cwd=ROOT,env=env,stdout=stdout,stderr=stderr,start_new_session=True);rec['pid']=p.pid
   try:code=p.wait(timeout=cap);status='finished'
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);code=p.wait();status='wall_timeout'
  rec.update(status=status,exit_code=code,end=time.time(),wall_seconds=time.time()-start,solver_after=read(ledger),stdout_sha256=sha(directory/'stdout.txt'),stderr_sha256=sha(directory/'stderr.txt'));emit(name+'/receipt.json',rec);print(name,status,code,flush=True)
