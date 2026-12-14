"""The required fleet sizes run through seed, routing, repair and replay.

test_required_demo_pipeline is the demo acceptance test for the D-02 production method (default path);
test_baseline_decomposed_pipeline keeps the serial spatial-decomposed BASELINE assertions.
"""
import json
from itertools import combinations
from pathlib import Path
import pytest
from fms.cli import main as cli
from fms.domain.schemas import load_instance
from fms.routing.decomposed import solve
from fms.simulation.replay import replay
from fms.validation.spacetime import verify

ROOT = Path(__file__).resolve().parents[2]
# D-05 (P14-T00g4d): the demo acceptance test runs on the conforming *_d05 demos with the guardrails
# measured in P14-T00d (results/p14_d05_baseline), not with the D-02 thresholds of the pre-rule demos.
D05_MANIFEST = ROOT / 'results/p14_d05_baseline/manifest.json'


@pytest.mark.parametrize('name,vehicles,machines,jobs',[('cell',4,3,6),('expanded',8,6,12)])
def test_baseline_decomposed_pipeline(name,vehicles,machines,jobs):
    instance=load_instance(ROOT/f'instances/demo/{name}.yaml')
    assert (len(instance.vehicles),len(instance.machines),len(instance.jobs))==(vehicles,machines,jobs)
    if name=='expanded':assert all(len(j.operations)==3 for j in instance.jobs)
    instance.solver_config.max_time_seconds=3
    result=solve(instance,code_snapshot='a'*64,max_seconds=35)
    assert result.status=='FEASIBLE',result.metadata
    assert result.best_bound==0 and result.metadata['bound_kind']=='trivial_nonnegative'
    assert not result.lexicographic_optimal and not result.optimization_passes
    assert result.metadata['assignment_cuts']==[]
    assert result.metadata['iterations'][0]['stage']=='seed_fixed_window_probe'
    assert result.metadata['iterations'][-1]['validation']['valid']
    assert verify(instance,result)['valid']
    trace=replay(instance,result,code_snapshot='a'*64)
    assert trace.status=='COMPLETED',trace.diagnostics
    for vehicle in instance.vehicles:
        pieces=[s for s in result.trajectories if s.vehicle_id==vehicle.id]
        assert pieces[0].start==0 and pieces[-1].end==instance.horizon
    mutated=result.model_dump(mode='json')
    moved=next(s for s in mutated['trajectories'] if s['type']=='MOVE')
    moved['end_position'][0]+=1
    assert not verify(instance,mutated)['valid']


def _overlapping_process_pairs(plan):
    process=[a for a in plan['actions'] if a['type']=='PROCESS' and a.get('presence',True) is True]
    return sum(1 for a,b in combinations(process,2)
               if a['job_id']!=b['job_id'] and a['start']<b['end'] and b['start']<a['end'])


@pytest.mark.parametrize('name',['cell_d05','expanded_d05'])
def test_required_demo_pipeline(name,tmp_path):
    threshold=json.loads(D05_MANIFEST.read_text())['guardrails'][name]['makespan_max']
    instance_path=str(ROOT/f'instances/demo/{name}.yaml')
    hashes=[]
    for run in (1,2):
        out=tmp_path/str(run)
        assert cli(['solve','--instance',instance_path,'--out',str(out)])==0
        plan=json.loads((out/'plan.json').read_text())
        report=json.loads((out/'spatial_report.json').read_text())
        metrics=json.loads((out/'metrics.json').read_text())
        certificate=json.loads((out/'makespan_certificate.json').read_text())
        assert plan['method']=='operational_portfolio_search'
        assert report['executable'] is True and report['trace_status']=='COMPLETED'
        assert metrics['makespan']<=threshold,(metrics['makespan'],threshold)
        assert certificate['lower_bound']['lower_bound_ticks']>0
        assert certificate['gap']['makespan_ticks']==metrics['makespan']
        assert _overlapping_process_pairs(plan)>0
        assert cli(['verify','--instance',instance_path,'--plan',str(out/'plan.json')])==0
        hashes.append(report['plan_hash'])
        print(name,run,'makespan',metrics['makespan'],'lb',certificate['lower_bound']['lower_bound_ticks'],
              'overlaps',_overlapping_process_pairs(plan),'plan_hash',report['plan_hash'])
    assert hashes[0]==hashes[1]


def test_exhausted_decomposition_is_unknown_without_infeasibility_claim():
    instance=load_instance(ROOT/'instances/demo/cell.yaml')
    result=solve(instance,code_snapshot='a'*64,max_seconds=0)
    assert result.status=='UNKNOWN'
    assert result.metadata['routing_status']=='BUDGET_EXHAUSTED'
    assert not result.actions


def test_differential_routes_preserve_turn_occupancy():
    instance=load_instance(ROOT/'instances/demo/cell.yaml')
    instance.solver_config.max_time_seconds=3
    for vehicle in instance.vehicles:
        vehicle.profile.motion='differential'
        vehicle.profile.turn_seconds=1
    result=solve(instance,code_snapshot='b'*64,max_seconds=35)
    assert result.status=='FEASIBLE',result.metadata
    assert any(s.type=='TURN' for s in result.trajectories)
    assert verify(instance,result)['valid']
    assert replay(instance,result,code_snapshot='b'*64).status=='COMPLETED'
