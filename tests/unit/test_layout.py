"""P7 development checks: actual finite search and adversarial dispositions."""
import json
from pathlib import Path
import pytest
from fms.domain.schemas import Instance, load_instance
from fms.layout.candidates import LayoutCandidate, apply_candidate, generate_candidates
from fms.layout.config import load_config, EvaluatorConfig
from fms.layout.geometry import validate_layout
from fms.layout.evaluator import evaluate
from fms.layout.search import optimize

ROOT=Path(__file__).resolve().parents[2]


def base():return load_instance(ROOT/'instances/tiny/layout_design_center_d05.json')


def test_cartesian_generation_and_attachment():
    candidates=generate_candidates(machine_positions={'M0':[[2.5,3.0],[3.0,3.0]]},arm_positions={'R0':[[2.5,2.3],[3.0,2.3]]})
    assert len(candidates)==4
    moved=apply_candidate(base(),candidates[0]);original=base()
    assert moved.buffers[0].position==[2.0,2.8]
    assert next(d.position for d in moved.docks if d.id=='dock_M0')==[2.5,1.0]
    assert moved.layout==original.layout
    with pytest.raises(ValueError,match='exceeds'):generate_candidates(machine_positions={'M0':[[2.5,3.0],[3.0,3.0]]},max_candidates=1)


def test_initial_vehicle_moves_with_parking():
    raw=base().model_dump();raw['vehicles'][0]['initial_position']=[1.0,3.0]
    raw['vehicles'][0]['initial_location_ref']={'kind':'parking','id':'park0'}
    moved=apply_candidate(Instance.model_validate(raw),LayoutCandidate(id='p',parking_positions={'park0':[1.5,3.0]}))
    assert moved.vehicles[0].initial_position==[1.5,3.0]
    assert moved.vehicles[0].capacity==1


def test_reach_geometry_connectivity_and_budget_are_distinct():
    raw=base().model_dump();raw['arms'][0]['reach']=0.1
    assert any(r['code']=='ARM_REACH' for r in validate_layout(Instance.model_validate(raw))['reasons'])
    raw=base().model_dump();raw['machines'][0]['position']=raw['arms'][0]['position']
    assert any(r['code']=='GEOMETRY' for r in validate_layout(Instance.model_validate(raw))['reasons'])
    raw=base().model_dump();raw['spatial_config']['max_nodes']=1
    assert validate_layout(Instance.model_validate(raw))['status']=='UNKNOWN'
    raw=base().model_dump();raw['spatial_config']['max_search_seconds']=0.0
    assert validate_layout(Instance.model_validate(raw))['status']=='UNKNOWN'


def test_local_descent_is_real_and_finite(tmp_path):
    cfg=load_config(ROOT/'experiments/layout_d05.yaml')
    cfg.search.method='local';cfg.search.start_candidate_id='left';cfg.search.max_evaluations=3
    result=optimize(cfg,tmp_path/'local',ROOT)
    assert result['selected_candidate_id']=='center'
    assert result['certificate']['kind']=='LOCAL_HEURISTIC'
    assert any(h['reason']=='IMPROVEMENT' for h in result['search_history'])
    assert len(result['design_results'])<=3
    assert all(r['candidate_id']=='center' for r in result['oos_results'])


def test_actual_cache_hit_replays_and_corrupt_payload_misses(tmp_path,monkeypatch):
    import fms.routing.spacetime_model as model
    cfg=EvaluatorConfig();first=evaluate(base(),cfg,ROOT,tmp_path,code_snapshot='d'*64)
    assert first['status']=='FEASIBLE'
    def forbidden(*a,**kw):raise AssertionError('cache hit invoked solver')
    original=model.solve;monkeypatch.setattr(model,'solve',forbidden)
    second=evaluate(base(),cfg,ROOT,tmp_path,code_snapshot='d'*64)
    assert second['cache_hit'] and second['objective']==12 and second['movement']==4
    entry=tmp_path/(first['cache_key']+'.json');raw=json.loads(entry.read_text())
    raw['payload']['bundle']['plan']['actions'][0]['end']+=1;entry.write_text(json.dumps(raw))
    monkeypatch.setattr(model,'solve',original)
    third=evaluate(base(),cfg,ROOT,tmp_path,code_snapshot='d'*64)
    assert not third['cache_hit'] and third['status']=='FEASIBLE'


def test_unknown_is_not_infeasible_or_zero(tmp_path):
    result=evaluate(base(),EvaluatorConfig(routing_seconds=0.0),ROOT,tmp_path)
    assert result['status']=='UNKNOWN'
    assert result['objective'] is None and result['movement'] is None


def test_no_eligible_layout_is_explicit_and_oos_not_run(tmp_path):
    cfg=load_config(ROOT/'experiments/layout_d05.yaml');cfg.evaluator.routing_seconds=0.0
    result=optimize(cfg,tmp_path/'none',ROOT)
    assert result['selection_status']=='NO_ELIGIBLE_LAYOUT'
    assert result['selected_candidate_id'] is None and result['oos_results']==[]
    assert result['certificate']['kind']=='NONE'
    assert all(r['objective'] is None for r in result['design_results'])


def test_disconnected_parking_rejected_for_profile():
    raw=base().model_dump();raw['layout']['width']=12.0
    raw['parking_slots'][0]['position']=[10.0,3.0]
    raw['obstacles']=[dict(id='wall',minimum=[7.0,0.0],maximum=[7.3,4.0])]
    report=validate_layout(Instance.model_validate(raw))
    assert report['status']=='INVALID'
    assert any(r['code']=='DISCONNECTED_IN_DISCRETIZATION' for r in report['reasons'])


def test_finite_infeasible_and_decomposed_heuristic(tmp_path):
    raw=base().model_dump();raw['horizon']=8
    result=evaluate(Instance.model_validate(raw),EvaluatorConfig(),ROOT,tmp_path/'infeasible')
    assert result['status']=='INFEASIBLE' and result['objective'] is None
    heuristic=evaluate(base(),EvaluatorConfig(profile='spatial-decomposed',routing_seconds=5.0),ROOT,tmp_path/'heuristic')
    assert heuristic['status']=='FEASIBLE'
    assert not heuristic['operational_optimal'] and not heuristic['primary_optimal']
