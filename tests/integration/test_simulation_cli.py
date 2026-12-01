import os,subprocess,sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_simulate_cli_and_import_guard(tmp_path):
    env=os.environ.copy();env.pop('PYTHONPATH',None)
    script='''
import sys,importlib.abc
class Guard(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname.startswith(('fms.scheduling','ortools')):raise AssertionError('forbidden import '+fullname)
sys.meta_path.insert(0,Guard())
from fms.cli import main
raise SystemExit(main(sys.argv[1:]))
'''
    for mode in ['replay','policy']:
        out=tmp_path/mode
        args=['--root',str(ROOT),'simulate','--mode',mode,'--instance',str(ROOT/'instances/tiny/p3_single.yaml'),'--out',str(out)]
        if mode=='replay':args+=['--plan',str(ROOT/'instances/regression/p4_fleet_plan.json')]
        run=subprocess.run([sys.executable,'-c',script,*args],cwd='/tmp',env=env,capture_output=True,text=True)
        assert run.returncode==0,run.stdout+run.stderr
        assert json.loads((out/'trace.json').read_text())['status']=='COMPLETED'
        assert (out/'gantt.svg').exists()
    args=['--root',str(ROOT),'simulate','--mode','policy','--max-events','0','--instance',str(ROOT/'instances/tiny/p3_single.yaml'),'--out',str(tmp_path/'budget')]
    run=subprocess.run([sys.executable,'-c',script,*args],env=env,capture_output=True,text=True)
    assert run.returncode==4 and 'BUDGET_EXHAUSTED' in run.stdout

def test_engine_import_and_execution_without_checker(tmp_path):
    env=os.environ.copy();env.pop('PYTHONPATH',None)
    script='''
import sys,importlib.abc,json
class Guard(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname.startswith(('fms.scheduling','fms.validation','ortools')):raise AssertionError('forbidden import '+fullname)
sys.meta_path.insert(0,Guard())
from fms.simulation.engine import Engine
from fms.domain.schemas import load_instance
from pathlib import Path
root=Path(sys.argv[1]);instance=load_instance(root/'instances/tiny/p3_single.yaml')
plan=json.loads((root/'instances/regression/p4_fleet_plan.json').read_text())
actions=plan['actions']+[dict(e,id='timeline/'+e['id'],resources=[dict(kind='vehicle',id=e['vehicle_id'])]) for e in plan['vehicle_timeline'] if e['type']=='EMPTY_MOVE']
trace=Engine(instance).run(actions)
assert trace.status=='COMPLETED',trace.diagnostics
print(trace.status)
'''
    p=subprocess.run([sys.executable,'-c',script,str(ROOT)],cwd='/tmp',env=env,capture_output=True,text=True)
    assert p.returncode==0,p.stdout+p.stderr
