from independent import *
import os,subprocess
scripts=['independent.py','compare.py','routes.py','supplement.py','provenance_rankings.py','visual_checks.py'];scripts=sys.argv[1:] or scripts;rec=read(OUT/'check_receipts.json') if (OUT/'check_receipts.json').exists() else []
for name in scripts:
 argv=['/home/isecapstone/fms_project/.venv-p10-final3/bin/python',str(OUT/name)];env=dict(os.environ);env.pop('PYTHONPATH',None);env['FMS_SOLVER_LEDGERS']='["/home/isecapstone/fms_project/artifacts/concurrency_detour_audit/solver_budget.json"]';start=time.time()
 p=subprocess.run(argv,cwd=ROOT,env=env,capture_output=True,text=True,timeout=180);(OUT/(name+'.stdout.txt')).write_text(p.stdout);(OUT/(name+'.stderr.txt')).write_text(p.stderr);rec.append(dict(argv=argv,cwd=str(ROOT),start=start,end=time.time(),wall_seconds=time.time()-start,exit_code=p.returncode,script_sha256=sha(OUT/name),stdout_sha256=sha(OUT/(name+'.stdout.txt')),stderr_sha256=sha(OUT/(name+'.stderr.txt')),timeout=180,environment={'PYTHONPATH':'removed','FMS_SOLVER_LEDGERS':env['FMS_SOLVER_LEDGERS']},solver_calls=0));emit('check_receipts.json',rec);print(name,p.returncode,flush=True)
 if p.returncode:break
