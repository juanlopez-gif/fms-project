"""Actual baseline and ablation executions; no score or route fixtures as oracles."""
from pathlib import Path
from copy import deepcopy
import json
import pytest
from fms.domain.schemas import Instance, load_instance
from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.config import EvaluatorConfig
from fms.layout.evaluator import evaluate
from fms.experiments.local import dispatch
from fms.experiments.scenarios import generate, resource_signature
from fms.experiments.baselines import select_distance, fixed_parking

ROOT=Path(__file__).resolve().parents[2]
CODE='e'*64


def tiny():return load_instance(ROOT/'instances/tiny/p6_joint_d05.json')


def checked_local(instance,**kw):
    r=dispatch(instance,root=ROOT,code_snapshot=CODE,max_seconds=4.,**kw)
    assert r['status']=='FEASIBLE',r['diagnostics']
    assert r['bundle']['report']['executable']
    return r


def test_local_baseline_real_geometry_matches_tiny_certified_optimum():
    r=checked_local(tiny())
    assert (r['objective'],r['movement'])==(12,4)
    assert r['plan']['method']=='local_dispatch'
    assert not r['plan']['solver_invoked']
    assert r['best_bound']==0 # Local result never inherits reference proof.


def test_advance_buffer_reservation_changes_real_actions_not_capacity():
    instance=generate(dict(id='admission',instance='x',jobs=2,horizon=60),tiny())
    local=checked_local(instance);advance=checked_local(instance,admission='advance')
    la=local['partial_actions'];aa=advance['partial_actions']
    def start(rows,kind,jid):return next(a['start'] for a in rows if a['type']==kind and a['job_id']==jid)
    assert start(la,'C_source','job_1')<start(la,'L','job_0')
    assert start(aa,'C_source','job_1')>start(aa,'L','job_0')
    assert any(d['kind']=='ADVANCE_RESERVE' for d in advance['decisions'])
    assert local['bundle']['instance']['buffers']==advance['bundle']['instance']['buffers']


def test_coordinated_arm_choice_changes_service_without_resource_change():
    data=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump();data['horizon']=30
    slow=deepcopy(data['arms'][1]);slow.update(id='A_slow',position=[0.5,1.8],service_duration=3.)
    data['arms'].append(slow);instance=Instance.model_validate(data)
    # P14-T00j (D-05 blocking): p6_joint violates arm separation, so the independent validator rejects
    # both plans (KEEP_PRE_RULE); the dispatch decisions and the plan objectives are still exposed.
    def rejected_local(**kw):
        r=dispatch(instance,root=ROOT,code_snapshot=CODE,max_seconds=4.,**kw)
        assert r['status']=='INVALID' and not r['executable'] and not r['bundle']['report']['executable']
        assert any(d['code']=='ARM_SEPARATION' for d in r['diagnostics'])
        assert any(d['code']=='ARM_SEPARATION' for d in r['bundle']['report']['diagnostics'])
        return r
    local=rejected_local();coordinated=rejected_local(arms='coordinated')
    assert local['plan']['objective']==14 and coordinated['plan']['objective']==12
    assert local['partial_actions'][0]['resources'][-1]['id']=='A_slow'
    assert coordinated['partial_actions'][0]['resources'][-1]['id']=='R_source'
    assert coordinated['coordination_seed']['metadata']['solver_invoked']
    assert resource_signature(Instance.model_validate(local['bundle']['instance']))==resource_signature(Instance.model_validate(coordinated['bundle']['instance']))


def test_parking_fixed_versus_optimized_changes_real_initial_movement(tmp_path):
    data=tiny().model_dump();data['horizon']=24
    data['vehicles'][0].update(initial_location_ref=dict(kind='parking',id='park0'),initial_position=[1.,3.])
    instance=Instance.model_validate(data)
    c=LayoutCandidate(id='near',parking_positions={'park0':[1.,1.]})
    fixed=apply_candidate(instance,fixed_parking([c])[0]);moved=apply_candidate(instance,c)
    config=EvaluatorConfig(solver_seconds=2.,routing_seconds=3.)
    a=evaluate(fixed,config,ROOT,tmp_path/'fixed',code_snapshot=CODE)
    b=evaluate(moved,config,ROOT,tmp_path/'moved',code_snapshot=CODE)
    assert a['status']==b['status']=='FEASIBLE'
    assert a['objective']==16 and b['objective']==12
    assert a['movement']>b['movement']
    assert resource_signature(fixed)==resource_signature(moved)


def test_traffic_feedback_rejects_blocked_distance_design(tmp_path):
    instance=load_instance(ROOT/'instances/benchmarks/traffic_blocking_d05.json')
    center=LayoutCandidate(id='a_center')
    left=LayoutCandidate(id='b_left',machine_positions={'M0':[2.5,3.]},arm_positions={'R0':[2.5,2.]})
    distance=select_distance({'design':instance},[center,left])
    assert distance['candidate']['id']=='a_center'
    config=EvaluatorConfig(solver_seconds=2.,routing_seconds=4.)
    center_result=evaluate(apply_candidate(instance,center),config,ROOT,tmp_path/'center',code_snapshot=CODE)
    left_result=evaluate(apply_candidate(instance,left),config,ROOT,tmp_path/'left',code_snapshot=CODE)
    assert center_result['status']=='INFEASIBLE' and center_result['objective'] is None
    assert left_result['status']=='FEASIBLE' and left_result['objective']==14
    # The stationary incompatible vehicle is retained in both full certificates.
    bundle=json.loads(Path(left_result['evidence']['bundle']['path']).read_text())
    assert len(bundle['instance']['vehicles'])==2
    assert all(s['type']=='WAIT' for s in bundle['plan']['trajectories'] if s['vehicle_id']=='idle')
    assert resource_signature(apply_candidate(instance,center))==resource_signature(apply_candidate(instance,left))


@pytest.mark.parametrize('seconds',[float('nan'),float('inf'),-1.,True])
def test_local_wall_budget_validation(seconds):
    with pytest.raises(ValueError):dispatch(tiny(),max_seconds=seconds)


def test_nearest_feasible_vehicle_not_first_id():
    data=tiny().model_dump();data['horizon']=24
    far=deepcopy(data['vehicles'][0]);far.update(id='A_far',initial_position=[1.,3.],initial_location_ref=dict(kind='parking',id='park0'))
    data['vehicles'].append(far)
    r=checked_local(Instance.model_validate(data))
    first=next(a for a in r['partial_actions'] if a['type']=='C_source')
    assert first['vehicle_id']=='AMR0'


def test_configurable_scenario_sizes_not_demo_caps():
    instance=generate(dict(id='many',instance='x',jobs=37,buffer_capacity=4,process_scale=.5,horizon=500),tiny())
    assert len(instance.jobs)==37 and all(b.capacity==4 for b in instance.buffers)
    assert instance.jobs[0].operations[0].alternatives[0].duration==1.
