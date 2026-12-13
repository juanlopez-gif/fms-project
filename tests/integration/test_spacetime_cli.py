"""CLI exposes real joint evidence and rechecks it on every consumer path."""
from pathlib import Path
import json
from fms.cli import main
ROOT=Path(__file__).parents[2]

def test_reference_cli_exports_and_rechecks_bundle(tmp_path,capsys):
    raw=json.loads((ROOT/'instances/tiny/p6_joint_d05.json').read_text());raw['default_solver_profile']='spatial-reference'
    source=tmp_path/'instance.json';source.write_text(json.dumps(raw))
    instance=str(source);out=tmp_path/'reference'
    assert main(['--root',str(ROOT),'solve','--instance',instance,'--out',str(out)])==0
    capsys.readouterr()
    for name in ['plan.json','trace.json','trajectories.json','spatial_report.json','spatial_bundle.json','metrics.json','animation.html','snapshot.png','gantt.svg']:
        assert (out/name).is_file(),name
    assert main(['verify','--instance',instance,'--plan',str(out/'plan.json')])==0
    assert main(['simulate','--instance',instance,'--plan',str(out/'plan.json'),'--out',str(tmp_path/'simulation')])==0
    assert main(['visualize','--trace',str(tmp_path/'simulation/trace.json'),'--out',str(tmp_path/'view.html')])==0
    assert main(['spatial-replay','--instance',instance,'--plan',str(out/'plan.json'),'--out',str(tmp_path/'replay')])==0
    for directory in [out,tmp_path/'simulation',tmp_path/'replay']:
        measured=json.loads((directory/'metrics.json').read_text())
        assert measured['loaded_movement']==4 and measured['empty_movement']==0
        assert measured['movement_source']=='physical_trajectory_segments'
    assert main(['--root',str(ROOT),'solve','--profile','processing','--instance',instance,'--out',str(tmp_path/'processing')])==0
    assert json.loads((tmp_path/'processing/plan.json').read_text())['model_profile']=='PROCESSING_ONLY'
    bundle=json.loads((out/'spatial_bundle.json').read_text())
    bundle['plan']['trajectories'][0]['end_position']=[0,0]
    (out/'spatial_bundle.json').write_text(json.dumps(bundle))
    assert main(['visualize','--trace',str(out/'spatial_bundle.json'),'--out',str(tmp_path/'corrupt.html')])==2
