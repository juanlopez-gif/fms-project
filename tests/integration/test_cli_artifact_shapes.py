"""Decoded JSON types must fail before profile selection or artifact generation."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from fms.cli import main
from fms.domain.schemas import load_instance
from fms.simulation.spatial_replay import spatial_replay

ROOT=Path(__file__).resolve().parents[2]
BAD_OBJECTS=[None, [], 17, 'invalid', True]


def rejected(args, capsys, label):
    assert main(['--root',str(ROOT),*map(str,args)])==2
    captured=capsys.readouterr()
    assert 'Traceback' not in captured.err+captured.out
    error=json.loads(captured.err)
    assert error['error']=='ValueError' and label in error['detail']
    assert not captured.out


@pytest.mark.parametrize('value',BAD_OBJECTS)
@pytest.mark.parametrize('command',['verify','simulate','spatial-replay'])
def test_plan_roots_reject_before_profile_selection(tmp_path,capsys,command,value):
    plan=tmp_path/'plan.json';plan.write_text(json.dumps(value))
    out=tmp_path/'output'
    args=[command,'--instance',ROOT/'instances/tiny/p1_alternatives.yaml','--plan',plan]
    if command!='verify':args+=['--out',out]
    rejected(args,capsys,'plan must be a JSON object')
    assert not out.exists()


@pytest.mark.parametrize('value',BAD_OBJECTS)
def test_graph_roots_reject_before_solver(tmp_path,capsys,monkeypatch,value):
    import fms.routing.spacetime_model as model
    def unexpected(*args,**kwargs):
        pytest.fail('malformed graph input must not invoke the solver')
    monkeypatch.setattr(model,'solve',unexpected)
    graphs=tmp_path/'graphs.json';graphs.write_text(json.dumps(value));out=tmp_path/'output'
    rejected(['solve','--profile','spatial-reference','--instance',ROOT/'instances/perturbations/portable_cell.json','--graphs',graphs,'--out',out],capsys,'graphs must be a JSON object')
    assert not out.exists()


@pytest.mark.parametrize('value',[None, {}, 17, 'invalid', True])
def test_analysis_rows_require_array(tmp_path,capsys,value):
    rows=tmp_path/'rows.json';rows.write_text(json.dumps(value));out=tmp_path/'output'
    rejected(['analyze-benchmark','--rows',rows,'--out',out],capsys,'benchmark rows must be a JSON array')
    assert not out.exists()


@pytest.fixture(scope='module')
def saved_bundle():
    instance=load_instance(ROOT/'instances/tiny/p5_spatial.yaml')
    plan=json.loads((ROOT/'instances/regression/p5_spatial_plan.json').read_text())
    bundle=spatial_replay(instance,plan)
    assert bundle['report']['executable']
    return dict(instance=instance.model_dump(mode='json'),plan=plan,**bundle)


@pytest.mark.parametrize('value',BAD_OBJECTS)
def test_visualization_bundle_root_rejected(tmp_path,capsys,value):
    path=tmp_path/'spatial_bundle.json';path.write_text(json.dumps(value));out=tmp_path/'view.html'
    rejected(['visualize','--trace',path,'--out',out],capsys,'spatial bundle must be a JSON object')
    assert not out.exists() and not (tmp_path/'snapshot.png').exists()


@pytest.mark.parametrize('value',BAD_OBJECTS)
@pytest.mark.parametrize('field',['instance','plan','trace','trajectories','report'])
def test_visualization_members_rejected_before_dispatch(tmp_path,capsys,saved_bundle,field,value):
    bundle=deepcopy(saved_bundle);bundle[field]=value
    path=tmp_path/'spatial_bundle.json';path.write_text(json.dumps(bundle));out=tmp_path/'view.html'
    rejected(['visualize','--trace',path,'--out',out],capsys,'spatial bundle '+field+' must be a JSON object')
    assert not out.exists() and not (tmp_path/'snapshot.png').exists()


def test_valid_saved_spatial_bundle_still_visualizes(tmp_path,capsys,saved_bundle):
    path=tmp_path/'spatial_bundle.json';path.write_text(json.dumps(saved_bundle));out=tmp_path/'view.html'
    assert main(['--root',str(ROOT),'visualize','--trace',str(path),'--out',str(out)])==0
    captured=capsys.readouterr();assert not captured.err
    assert json.loads(captured.out)['executable'] is True
    assert out.is_file() and (tmp_path/'snapshot.png').is_file()
