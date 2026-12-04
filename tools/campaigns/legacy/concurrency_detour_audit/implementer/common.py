import json,hashlib,os,time,sys,subprocess,signal,resource
from pathlib import Path
ROOT=Path('/home/isecapstone/fms_project');BASE=Path(os.environ.get('FMS_AUDIT_OUTPUT_ROOT',str(ROOT/'artifacts/concurrency_detour_audit/implementer'))).absolute();AUDIT=ROOT/'artifacts/concurrency_detour_audit'
PYTHON=ROOT/'.venv-p10-final3/bin/python'
SNAPSHOT='c9bc137477b1fde423fe1576e2322d30016346e069847ec11a5e83055c918d78'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def read(p):return json.loads(Path(p).read_text())
def run(name,args,timeout=600):
 from fms.orchestration.solver_budget import summary
 out=BASE/'receipts'/name;out.mkdir(parents=True,exist_ok=False)
 check=read(AUDIT/'checkpoint.json');remaining=check['started_at']+check['budget']['max_wall_time']-time.time();assert remaining>0;timeout=min(timeout,remaining)
 env=dict(os.environ);env.pop('PYTHONPATH',None);env['FMS_SOLVER_LEDGERS']=json.dumps([str(AUDIT/'solver_budget.json')]);env['PYTHONUNBUFFERED']='1'
 argv=[str(PYTHON)]+list(map(str,args));before=summary(AUDIT/'solver_budget.json');assert before['charged_seconds']<float(os.environ.get('FMS_AUDIT_STAGE_CP_CEILING','3000')), 'stage CP ceiling reached'
 rec=dict(name=name,argv=argv,cwd=str(ROOT),environment={'FMS_SOLVER_LEDGERS':env['FMS_SOLVER_LEDGERS'],'PYTHONPATH':'removed'},snapshot=SNAPSHOT,started_at=time.time(),timeout=timeout,input_files={str(p):sha(p) for p in args if Path(str(p)).is_file()},solver_before=before)
 dump(out/'receipt.json',dict(rec,status='running'))
 with (out/'stdout.txt').open('w') as stdout,(out/'stderr.txt').open('w') as stderr:
  p=subprocess.Popen(argv,cwd=ROOT,env=env,stdout=stdout,stderr=stderr,start_new_session=True)
  rec.update(pid=p.pid,pid_start=Path(f'/proc/{p.pid}/stat').read_text().split()[21],runner_sha=sha(__file__))
  dump(out/'receipt.json',dict(rec,status='running'))
  try:code=p.wait(timeout=timeout);status='finished'
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGTERM)
   try:p.wait(timeout=5)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=5)
   code=p.returncode;status='wall_timeout'
 rec.update(max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,status=status,exit_code=code,wall_seconds=time.time()-rec['started_at'],solver_after=summary(AUDIT/'solver_budget.json'),stdout_sha=sha(out/'stdout.txt'),stderr_sha=sha(out/'stderr.txt'))
 dump(out/'receipt.json',rec);print(json.dumps(dict(name=name,status=status,exit_code=code,wall_seconds=rec['wall_seconds'])),flush=True);return rec
