import json
import os
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]

def command(*args):
    env=os.environ.copy();env.pop('PYTHONPATH',None)
    # Spatial replay must not import the scheduler or OR-Tools.
    guard='''
import sys,importlib.abc
class Guard(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname.startswith(('fms.scheduling','ortools')):raise AssertionError('forbidden '+fullname)
sys.meta_path.insert(0,Guard())
from fms.cli import main
raise SystemExit(main(sys.argv[1:]))
'''
    return subprocess.run([sys.executable,'-c',guard,'--root',str(ROOT),*map(str,args)],env=env,cwd='/tmp',capture_output=True,text=True)

def test_cli_spatial_export_and_visualize(tmp_path):
    result=command('spatial-replay','--instance',ROOT/'instances/tiny/p5_spatial.yaml','--plan',ROOT/'instances/regression/p5_spatial_plan.json','--out',tmp_path/'replay')
    assert result.returncode==0,result.stdout+result.stderr
    report=json.loads(result.stdout)
    assert report['executable']
    for name in ['trace.json','trajectories.json','spatial_report.json','spatial_bundle.json','metrics.json','animation.html','snapshot.png','gantt.svg']:
        assert (tmp_path/'replay'/name).is_file(),name
    result=command('visualize','--trace',tmp_path/'replay'/'trace.json','--out',tmp_path/'custom.html')
    assert result.returncode==0,result.stderr
    assert 'SPATIOTEMPORAL_VALIDATED' in (tmp_path/'custom.html').read_text()
    trace=json.loads((tmp_path/'replay'/'trace.json').read_text());trace['status']='INVALID_PLAN'
    (tmp_path/'replay'/'trace.json').write_text(json.dumps(trace))
    result=command('visualize','--trace',tmp_path/'replay'/'trace.json','--out',tmp_path/'corrupted.html')
    assert result.returncode==2 and 'differs' in result.stderr

def test_cli_route_and_invalid_old_initial_position(tmp_path):
    result=command('route','--instance',ROOT/'instances/tiny/p5_spatial.yaml','--vehicle','v1','--origin','initial:v1','--destination','dock:source_dock','--out',tmp_path/'route.json')
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)['executable'] is False
    result=command('spatial-replay','--instance',ROOT/'instances/tiny/p3_single.yaml','--plan',ROOT/'instances/regression/p4_fleet_plan.json','--out',tmp_path/'invalid')
    assert result.returncode==4,result.stderr
    assert json.loads(result.stdout)['executable'] is False
    assert 'NOT EXECUTABLE' in (tmp_path/'invalid'/'animation.html').read_text()
