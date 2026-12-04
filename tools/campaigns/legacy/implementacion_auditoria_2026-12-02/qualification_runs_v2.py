"""Run candidate qualification under one shared solver account with independently hashed receipts."""
import argparse, json, os, subprocess, sys, tarfile
from hashlib import sha256
from pathlib import Path
p=Path(__file__).resolve().parent
def read(path):return json.loads(path.read_bytes())
def write(path,x):path.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def digest(path):return sha256(path.read_bytes()).hexdigest()
def cli():
    a=argparse.ArgumentParser();a.add_argument('label');a.add_argument('stages',nargs='+');args=a.parse_args()
    b=p/'builds'/args.label;source=b/'source';env=b/'venv/bin/python';origin=p.parents[1]/'.venv/bin/python'
    wheel=next((b/'dist').glob('*.whl'));snapshot=read(b/'freeze.json')['snapshot']
    os.environ['FMS_SOLVER_LEDGERS']=json.dumps([str(p/'ledger.json')])
    def run(name,kind,cmd,timeout=900,json_output=None):
        key=f'{name}_{args.label}'
        receipt=p/'receipts'/(key+'.json')
        if not receipt.exists():
            subprocess.run([str(origin),str(p/'phase.py'),'run','--id',key,'--kind',kind,'--cwd',str(source),'--seconds',str(timeout),'--',*map(str,cmd)],check=False)
        row=read(receipt)
        if row['exit_code'] or row['source_snapshot']!=snapshot or row['snapshot_after']!=snapshot:
            raise RuntimeError(str(receipt)+' failed')
        if json_output:write(json_output,read(p/row['log']))
        return row
    isolated=['env','-u','PYTHONPATH',str(env),'-I']
    for step in args.stages:
        if step=='suite':
            run('wheel_suite','installed_suite',['env','-u','PYTHONPATH','bash','-ec','cd "$1"; exec "$2" -I -m pytest -o pythonpath= --import-mode=importlib --junitxml="$3" -q "$4/tests"','fms',b/'external',env,b/'suite.xml',source],1800)
        elif step=='archive':
            run('archive14','historical_archives',isolated+[source/'tools/replay_archive.py',p/'evidence/release/historical_archive'],500,b/'replay14.json')
        elif step=='p1':
            run('oracle24_ext','oracle',isolated[:-1]+[p/'evidence/documentacion/p1/comparar.py','--wheel',wheel,'--snapshot',snapshot,'--ledger',p/'ledger.json','--out',b/'p1.json'],350)
        elif step=='readme':
            run('readme','published_commands',[origin,p/'check_readme.py',source,b/'venv',b/'doc-test'],360,b/'readme.json')
        elif step=='browser':
            animation=next((b/'doc-test/outputs').glob('*/control/animation.html'))
            browser_env=p.parents[1]/'.venv-browser'
            executable=next((browser_env/'browsers').glob('chromium-*/chrome-linux*/chrome'))
            run('chromium_local','browser',['env','FMS_CHROMIUM='+str(executable),browser_env/'bin/python',p/'browser_check.py',animation,b/'browser.json'],120)
        elif step=='reserve':
            run('reserved16','holdout',isolated+['-m','fms.experiments.portfolio_campaign','--protocol',p/'planificacion/protocolo_16.json','--wheel',wheel,'--out',b/'reserve16'],1100)
        elif step=='paired':
            run('paired28','paired_benchmark',['env','FMS_FROZEN_SOURCE='+str(source),'FMS_FROZEN_PYTHON='+str(env),'FMS_ARCHIVE_PYTHON='+str(origin),'FMS_AUDIT_MEASUREMENT='+args.label+'-paired28',env,p/'evidence/calificacion/paired28.py'],1000)
        elif step=='physical':
            run('physical27','paired_benchmark',[env,p/'evidence/physical/verify_physical.py',b/'physical_check'],1050)
        elif step=='kit':
            kit=b/'kit';archive=b/'kit.tar.gz'
            if not archive.exists():
                gen=subprocess.check_output([sys.executable,str(p/'create_bundle_v3.py'),str(wheel),str(source),str(kit),snapshot],text=True);write(b/'bundle_build.json',json.loads(gen))
            package=read(b/'bundle_build.json');assert digest(archive)==package['sha256']
            extracted=b/'kit-clean'
            if not extracted.exists():
                extracted.mkdir()
                with tarfile.open(archive) as tar:tar.extractall(extracted,filter='data')
            install=(extracted/'fms/REPRODUCIR.md').read_text().split(chr(96)*3+'bash\n',1)[1].split(chr(96)*3,1)[0]
            runner=b/'run_kit.sh';runner.write_text('cd "$1"\n'+install)
            row=run('offline_kit','distribution',['env','-u','PYTHONPATH','bash',runner,extracted/'fms'],700)
            write(b/'kit_validation.json',dict(snapshot=snapshot,archive_sha256=package['sha256'],files=package['files'],verified=True,receipt=row['id'],log_sha256=row['log_sha256']))
        else:raise ValueError(step)
if __name__=='__main__':cli()
