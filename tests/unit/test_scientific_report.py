"""Reproduce report data and reject mixed provenance or concealed failures."""
from copy import deepcopy
import json
from pathlib import Path
import pytest

from fms.domain.schemas import load_instance
from fms.experiments.analysis import analyze
from fms.experiments.report import generate_report,_campaign,_demo,_portability,_read
from fms.orchestration.snapshot import build_snapshot
from fms.validation.spacetime import digest
from fms.routing.spacetime_model import solve
from fms.simulation.controller import run
from fms.simulation.portability import apply_profile
from fms.simulation.spacetime_replay import verify_bundle


ROOT = Path(__file__).resolve().parents[2]


def write(root,path,data):
    p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data,allow_nan=False))


@pytest.fixture(scope='module')
def package(tmp_path_factory):
    root=tmp_path_factory.mktemp('scientific');(root/'artifacts').mkdir();version=build_snapshot()
    instance=load_instance(ROOT/'instances/tiny/p6_joint.json')
    plan=solve(instance,root=Path.cwd()).model_dump(mode='json');plan['code_snapshot']=version
    bundle=dict(instance=instance.model_dump(mode='json'),**verify_bundle(instance,plan,code_snapshot=version))
    assert bundle['report']['executable']
    write(root,'artifacts/demo.json',bundle);write(root,'artifacts/tiny.json',plan)
    write(root,'artifacts/reference_instance.json',instance.model_dump(mode='json'))
    from fms.experiments.config import BenchmarkConfig
    from fms.experiments.runner import run as run_benchmark
    blocked=load_instance(ROOT/'instances/perturbations/blocked_access.json')
    write(root,'artifacts/blocked.json',blocked.model_dump(mode='json'))
    config=BenchmarkConfig(scenarios=[
        dict(id='design',instance='artifacts/reference_instance.json'),
        dict(id='one',instance='artifacts/reference_instance.json',process_scale=1.5,horizon=30),
        dict(id='two',instance='artifacts/blocked.json',process_scale=2)],
        design_scenario_ids=['design'],evaluation_scenario_ids=['one','two'],
        methods=['A','B','C'],candidates=[{'id':'layout'}],bootstrap_samples=10)
    campaign=run_benchmark(config,root/'artifacts/campaign',root)
    assert campaign['manifest']['completed']==3 and campaign['manifest']['attempted']==6
    base=load_instance(ROOT/'instances/perturbations/portable_cell.json');write(root,'artifacts/scenario.json',base.model_dump(mode='json'));portable=[]
    for index,profile in enumerate([dict(radius=.1,margin=.01,speed=1,motion='holonomic',turn_seconds=1),dict(radius=.12,margin=.01,speed=.5,motion='differential',turn_seconds=2)]):
        applied=apply_profile(base,profile);receipt=run(applied,dict(seed=13),max_seconds=5,code_snapshot=version)
        assert receipt['executable']
        path=f'artifacts/receipt{index}.json';write(root,path,receipt)
        from fms.routing.graph import build_graph
        graphs={v.id:build_graph(applied,v,use_cache=False) for v in applied.vehicles}
        portable.append(dict(graph_keys={v:g['cache_key'] for v,g in graphs.items()},graph_statuses={v:g['status'] for v,g in graphs.items()},
                             diagnostics=receipt.get('diagnostics',[]),expected_compatible=True,assessment=dict(expectation='executable',observed='executable',verdict='matched',blocked_initial_vehicles=[]),profile=f'profile{index}',profile_data=profile,scenario='artifacts/scenario.json',seed=13,config_hash=digest(receipt['config']),instance_hash=applied.content_hash(),evidence=path,status=receipt['status'],executable=True,metrics=receipt['metrics']))
    write(root,'artifacts/portability.json',dict(simulated=True,hardware_validated=False,rows=portable,status='SIMULATED_PORTABILITY_COMPLETED',
        config=dict(instance='artifacts/scenario.json',seeds=[13],profiles=[dict(name=r['profile'],profile=r['profile_data']) for r in portable]),scope='unit fixture; real local simulations'))
    write(root,'artifacts/runtime.json',dict(status='unit fixture, not provider proof'))
    config=dict(demos=[dict(name='tiny',bundle='artifacts/demo.json')],experiments=[dict(name='paired',raw_rows='artifacts/campaign/raw_runs.json',analysis='artifacts/campaign/analysis/summary.json',manifest='artifacts/campaign/manifest.json')],portability='artifacts/portability.json',tiny_plan='artifacts/tiny.json',tiny_instance='artifacts/reference_instance.json',runtime_cycle='artifacts/runtime.json')
    return root,version,config


def test_report_preserves_failure_coverage_units_and_no_completion_claim(package):
    root,version,config=package
    r=generate_report(root,config,root/'artifacts/output')
    assert r['code_snapshot']==version and r['report_kind']=='scientific_synthesis_not_acceptance'
    assert 'completed' not in r and r['demos'][0]['makespan_ticks']==12
    c=r['experiments'][0];assert c['status_counts']['FEASIBLE']==3 and sum(c['status_counts'].values())==6
    candidate=next(m for m in c['methods'] if m['method']=='C')
    assert (candidate['successful'],candidate['attempted'])==(1,2)
    assert c['comparisons'][0]['objective_delta_seconds']['interval95'] is None
    assert r['portability']['hardware_validated'] is False
    assert r['reference_model']['model_statistics']['variables']>0
    assert r['input_artifacts']['artifacts/campaign/raw_runs.json']
    assert 'Amenazas a validez' in (root/'artifacts/output/report.md').read_text()
    with pytest.raises(ValueError,match='preserve existing'):generate_report(root,config,root/'artifacts/output')


def test_report_rejects_analysis_that_hides_a_failed_attempt(package):
    root,version,config=package;row=deepcopy(config['experiments'][0])
    saved=json.loads((root/row['analysis']).read_text());saved['methods'][1]['successful']+=1
    write(root,'artifacts/tampered_analysis.json',saved);row['analysis']='artifacts/tampered_analysis.json'
    with pytest.raises(ValueError,match='does not reproduce'):_campaign(root,row,version,{})


def test_report_rejects_mixed_snapshot_demo_even_with_valid_physics(package):
    root,version,config=package
    with pytest.raises(ValueError,match='another source'):_demo(root,config['demos'][0],'f'*64,{})


def test_report_rejects_unverified_saved_demo(package):
    root,version,config=package;b=json.loads((root/'artifacts/demo.json').read_text())
    b['report'].update(executable=False,geometry_validated=False,status='SPATIAL_INVALID',execution_profile='TEMPORAL_RELAXATION')
    write(root,'artifacts/invalid_demo.json',b)
    with pytest.raises(ValueError):_demo(root,dict(name='bad',bundle='artifacts/invalid_demo.json'),version,{})


def test_report_rejects_portability_failed_cost_zero(package):
    root,version,_=package;p=json.loads((root/'artifacts/portability.json').read_text());row=p['rows'][0]
    receipt=json.loads((root/row['evidence']).read_text());receipt.update(status='TIMEOUT',executable=False,objective=0,movement=0)
    write(root,'artifacts/failed_receipt.json',receipt);row.update(evidence='artifacts/failed_receipt.json',status='TIMEOUT',executable=False,metrics=None)
    write(root,'artifacts/bad_portability.json',p)
    with pytest.raises(ValueError,match='numerical success costs'):_portability(root,'artifacts/bad_portability.json',version,{})


def test_report_historical_limits_are_not_relabelled_current(package):
    root,version,config=package;c=deepcopy(config)
    history=dict(snapshot=version,rows=[]);write(root,'artifacts/history.json',history)
    c['historical_limits']=[dict(path='artifacts/history.json',snapshot=version)]
    with pytest.raises(ValueError,match='original distinct snapshot'):generate_report(root,c,root/'artifacts/bad_history_output')
    history=dict(snapshot='b'*64,rows=[dict(instance='cell',mode='perturbed',status='TIMEOUT',objective=0,elapsed=1,receipt_path='old')]);write(root,'artifacts/history.json',history);c['historical_limits'][0]['snapshot']='b'*64
    with pytest.raises(ValueError,match='null costs'):generate_report(root,c,root/'artifacts/bad_history_output')


def test_report_rejects_nonfinite_and_outside_project_inputs(package,tmp_path):
    root,_,_=package;(root/'artifacts/nonfinite.json').write_text('{"value":1e999}')
    with pytest.raises(ValueError):_read(root,'artifacts/nonfinite.json',{})
    outside=tmp_path/'external.json';outside.write_text('{}')
    with pytest.raises(ValueError,match='inside project'):_read(root,str(outside),{})


def test_campaign_refuses_crossed_manifest_and_rehashed_counts(package, tmp_path):
    root,version,config=package
    row=config['experiments'][0]
    original=json.loads((root/row['manifest']).read_text())
    copied=root/'artifacts/other'
    import shutil
    shutil.copytree((root/row['manifest']).parent,copied)
    with pytest.raises(ValueError,match='does not own'):
        _campaign(root,dict(row,manifest=str(copied/'manifest.json')),version,{})
    bad=dict(original,attempted=original['attempted']+1)
    write(root,'artifacts/campaign/counts.json',bad)
    with pytest.raises(ValueError,match='counts differ'):
        _campaign(root,dict(row,manifest='artifacts/campaign/counts.json'),version,{})
    artifact=next(copied.glob('attempts/*/*/*/receipt.json'))
    artifact.write_text('{}')
    with pytest.raises(ValueError,match='artifact hash differs'):
        _campaign(root,dict(name='altered',manifest=str(copied/'manifest.json'),raw_rows=str(copied/'raw_runs.json'),
                            analysis=str(copied/'analysis/summary.json')),version,{})


@pytest.mark.parametrize('field', ['seed', 'config_hash', 'metrics'])
def test_portability_links_seed_configuration_and_metrics(package, tmp_path, field):
    root,version,config=package
    report=json.loads((root/config['portability']).read_bytes())
    row=report['rows'][0]
    if field=='seed':
        report['config']['seeds']=[99]
        for other in report['rows']:other['seed']=99
    elif field=='config_hash':row['config_hash']='f'*64
    else:row['metrics']['makespan']+=1
    name='artifacts/tampered-portability-'+field+'.json'
    write(root,name,report)
    with pytest.raises(ValueError,match='seed|configuration|metrics'):
        _portability(root,name,version,{})

def test_scientific_config_and_evidence_reject_duplicate_keys(tmp_path,capsys):
    from fms.experiments.report import main
    source=tmp_path/'config.json'
    source.write_text('{"campaign":{"budget":1,"budget":2}}')
    assert main(['--root',str(tmp_path),'--config',str(source),'--out',str(tmp_path/'report')])==2
    assert 'duplicate' in capsys.readouterr().out.lower()
    with pytest.raises(ValueError,match='(?i)duplicate'):
        _read(tmp_path,'config.json',{})


@pytest.mark.parametrize('alteration', ['renamed_profile','repeated_seed','graph','diagnostic'])
def test_report_requires_distinct_profiles_and_authentic_graphs(package,alteration):
    root,version,config=package
    report=json.loads((root/config['portability']).read_bytes())
    if alteration=='renamed_profile':
        report['config']['profiles'][1]['profile']=report['config']['profiles'][0]['profile']
        report['rows'][1]=dict(report['rows'][0],profile=report['rows'][1]['profile'])
    elif alteration=='repeated_seed':
        report['config']['seeds']*=2
    elif alteration=='graph':
        report['rows'][0]['graph_keys']={}
    else:
        report['rows'][0]['diagnostics']=['CALENDAR']
    filename='artifacts/portability-invalid-'+alteration+'.json'
    write(root,filename,report)
    with pytest.raises(ValueError,match='profiles must differ|seeds must be unique|graph identity|diagnostics differ'):
        _portability(root,filename,version,{})


def test_engineering_gate_checks_each_predeclared_expectation(package):
    from fms.orchestration.acceptance import _validate_portability
    from fms.orchestration.supervisor import Supervisor
    root,version,config=package
    report=json.loads((root/config['portability']).read_bytes())
    report['config']['expectations']={case['name']:{report['config']['instance']:'initial_geometry_rejection'}
                                      for case in report['config']['profiles']}
    name='artifacts/portability-wrong-engineering-expectation.json'
    write(root,name,report)
    with pytest.raises(ValueError,match='expectation|assess'):
        _validate_portability(Supervisor(root),{},dict(portability=dict(receipt_ids=[],report=name)),version)
