"""Controls for physical statistical groups, inventory-matched factors and cold campaign cuts."""
import json
import os
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.experiments.analysis import analyze
from fms.experiments.baselines import parking_control,parking_contrasts
from fms.experiments.portfolio_campaign import observe, scheduled, summarize, process_leases, solver_time
from fms.layout.candidates import LayoutCandidate,apply_candidate
from fms.simulation.controller import run
from fms.simulation.portability import PortabilityConfig,apply_profile,assess_expectation,expected_matrix,portability_verdict

ROOT=Path(__file__).resolve().parents[2]


def test_aliased_realization_counts_once_and_distinct_groups_remain():
    base=dict(status='FEASIBLE',objective=10,movement=0,executable=True,time_unit_seconds=1,
              evaluation_partition='evaluation',resource_signature='same inventory',realization_hash='physical demand',
              config_hash='budget',code_snapshot='0'*64)
    rows=[dict(base,scenario_id=s,replicate_seed=seed,method=m,objective=10-(m=='candidate'))
          for s,seed in [('case',1),('alias',9)] for m in ('base','candidate')]
    comparison=analyze(rows,baseline='base')['comparisons'][0]
    assert comparison['eligible_scenarios']==1 and comparison['complete_pairs']==2
    assert comparison['objective_delta_seconds']['interval95'] is None
    independent=[dict(r,scenario_id='new',realization_hash='other demand') for r in rows[:2]]
    comparison=analyze(rows+independent,baseline='base')['comparisons'][0]
    assert comparison['eligible_scenarios']==2 and comparison['objective_delta_seconds']['interval95'] is not None


def test_physical_parking_effect_and_null_control():
    i=load_instance(ROOT/'instances/tiny/p6_joint.json')
    moved=apply_candidate(i,LayoutCandidate(id='alternate',parking_positions={'park0':[1.5,3.25]}))
    def row(m,instance):
        return dict(scenario_id='case',replicate_seed=0,method=m,instance_hash=instance.content_hash(),
                    status='FEASIBLE',parking_control=parking_control(instance))
    changed=parking_contrasts([row('C',moved),row('C_fixed_parking',i)])[0]
    assert changed['classification']=='parking_changed' and changed['changes']['park0']['fixed']==[1.,3.]
    assert parking_contrasts([row('C',i),row('C_fixed_parking',i)])[0]['classification']=='null_control'
    other=apply_candidate(i,LayoutCandidate(id='x',arm_positions={'R0':[3.1,2.3]}))
    with pytest.raises(ValueError,match='other physical inputs'):
        parking_contrasts([row('C',moved),row('C_fixed_parking',other)])


def test_portability_requires_each_declared_outcome():
    cfg=PortabilityConfig.model_validate_json((ROOT/'experiments/portability.json').read_text())
    matrix=expected_matrix(cfg);profile=cfg.profiles[0]
    rows=[]
    for path in cfg.incompatible_instances:
        instance=apply_profile(load_instance(ROOT/path),profile.profile)
        receipt=run(instance,code_snapshot='0'*64)
        assessed=assess_expectation(instance,receipt,matrix[profile.name][path])
        assert assessed['verdict']=='matched'
        rows.append(dict(assessment=assessed))
    assert portability_verdict(rows)=='SIMULATED_PORTABILITY_COMPLETED'
    compatible=apply_profile(load_instance(ROOT/cfg.instance),profile.profile)
    real=run(compatible,code_snapshot='0'*64)
    contradiction=assess_expectation(compatible,real,'initial_geometry_rejection')
    assert portability_verdict([*rows,dict(assessment=contradiction)])=='PORTABILITY_CONTRADICTION'
    timeout=run(compatible,code_snapshot='0'*64,max_seconds=0)
    inconclusive=assess_expectation(compatible,timeout,'initial_geometry_rejection')
    assert portability_verdict([*rows,dict(assessment=inconclusive)])=='PORTABILITY_INCOMPLETE'
    with pytest.raises(ValueError,match='each profile'):
        expected_matrix(cfg.model_copy(update={'expectations':{}}))


def test_campaign_schedule_is_paired_and_cutoffs_use_observed_time():
    protocol=dict(semillas=[7,23],instancias=[dict(nombre=s,rol='reserva') for s in ('a','b','c')],
                  politicas=['portfolio','missions_first'],reinicios_frios_independientes_por_semilla=2,
                  workers=1,max_iterations=12,tiempo_max_busqueda_por_intento_s=12,cortes_comunes_wall_s=[2,6,12],intentos_programados=24)
    tasks=scheduled(protocol)
    assert len(tasks)==24 and [t['policy'] for t in tasks[:4]]==['portfolio','missions_first','missions_first','portfolio']
    point=dict(at_s=4,makespan_s=17,movement_s=8)
    rows=[dict(task=t,status='FEASIBLE',curve=[point],cuts={'2':None,'6':point,'12':point}) for t in tasks]
    summary=summarize(rows)
    assert summary['complete'] and len(summary['paired_differences'])==36
    assert all(r['censored']==12 and r['rate']==0 for r in summary['coverage'] if r['cut_s']==2)
    assert all(r['median_first_s']==4 for r in summary['coverage'] if r['cut_s']==6)
    rows[0]=dict(rows[0],task=dict(tasks[0],role='control_negativo'),initial_footprint_blocked=[])
    assert not summarize(rows)['complete']


def test_campaign_ledger_counts_only_new_pid_leases(tmp_path,monkeypatch):
    import fms.orchestration.solver_budget as budget
    ledger=tmp_path/'ledger.json'
    def lease(amount):
        return dict(status='settled',pid=os.getpid(),requested_seconds=1,reserved_seconds=1,measured_seconds=amount)
    data=dict(schema_version='1',leases={'old':lease(.1),'new':lease(.25)},limit_seconds=20.,legacy_charge_seconds=0.,
              measured_seconds=.35,denied_calls=0)
    ledger.write_text(json.dumps(data))
    monkeypatch.setattr(budget,'inherited_paths',lambda:[str(ledger)])
    assert solver_time(None,{'old':1})['seconds']==.25
    if hasattr(budget,'migrate_ledger'):
        budget.migrate_ledger(ledger)
        assert solver_time(None,{'old':1})['seconds']==.25


def test_development_portfolio_measurement_retains_unsolved_cut(tmp_path):
    instance=load_instance(ROOT/'instances/tiny/p6_joint.json')
    task=dict(policy='portfolio',seconds=0,iterations=1,cuts=[0,1])
    result=observe(task,instance,tmp_path,dict(build_snapshot='0'*64))
    assert result['cuts']=={'0':None,'1':None} and result['curve']==[]
    assert result['solver_time']['seconds']==0 and result['peak_RSS_KiB']>0
    assert result['bound']['instance_hash']==instance.content_hash() and result['stop_reason']=='BUDGET_EXHAUSTED'


@pytest.mark.parametrize('file',['final_plan.json','instance.json','process.log'])
def test_campaign_resume_authenticates_each_worker_output(tmp_path,file):
    from fms.experiments.portfolio_campaign import verify_attempt_outputs, sha
    instance=load_instance(ROOT/'instances/tiny/p6_joint.json')
    (tmp_path/'instance.json').write_text(instance.model_dump_json())
    (tmp_path/'final_plan.json').write_text('{}')
    (tmp_path/'process.log').write_text('completed')
    row=dict(final_plan_sha256=sha(tmp_path/'final_plan.json'),curve=[])
    process=dict(log_sha256=sha(tmp_path/'process.log'))
    verify_attempt_outputs(tmp_path,row,instance,process)
    (tmp_path/file).write_text('{"altered":true}')
    with pytest.raises(ValueError):
        verify_attempt_outputs(tmp_path,row,instance,process)


def test_sampling_units_and_holdout_are_invariant_to_equivalent_presentations():
    from copy import deepcopy
    from math import inf, nextafter, pi
    from fms.domain.schemas import Instance
    from fms.experiments.scenarios import check_heldout_partition, resource_signature, sampling_group
    from fms.layout.candidates import scenario_identity
    from fms.validation.yaw import covers_all_headings

    assert not covers_all_headings(pi)
    assert covers_all_headings(nextafter(pi,inf))
    raw = load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump()
    raw['machines'][0]['calendar'] = [dict(start=13,end=16)]
    raw['docks'][0].update(yaw=0.,yaw_tolerance=3.2)
    design = Instance.model_validate(raw)
    raw['machines'][0]['calendar'] = [dict(start=13,end=14),dict(start=14,end=16)]
    raw['docks'][0].update(yaw=1.,yaw_tolerance=4.)
    duplicate = Instance.model_validate(raw)
    assert sampling_group(duplicate) == sampling_group(design)
    assert scenario_identity(duplicate) == scenario_identity(design)
    assert resource_signature(duplicate) == resource_signature(design)
    with pytest.raises(ValueError,match='duplicates design realization'):
        check_heldout_partition({'design':design},{'alias':duplicate})
    raw['docks'][0].update(yaw=1.,yaw_tolerance=pi)
    constrained = Instance.model_validate(raw)
    assert scenario_identity(constrained) != scenario_identity(duplicate)
    assert sampling_group(constrained) == sampling_group(duplicate)
    raw['spatial_config']['resolution'] *= 2.
    raw['vehicles'][0]['initial_yaw'] = 0.45
    assert sampling_group(Instance.model_validate(raw)) == sampling_group(design)
    raw['jobs'][0]['operations'][0]['alternatives'][0]['duration'] += 1.
    distinct = Instance.model_validate(raw)
    assert check_heldout_partition({'d':design},{'e':distinct}) == {'e':sampling_group(distinct)}
    assert sampling_group(distinct) != sampling_group(design)
    moved = deepcopy(raw)
    moved['layout']['width'] += 1.
    assert sampling_group(Instance.model_validate(moved)) != sampling_group(distinct)


def test_statistical_group_is_bound_to_each_paired_method_with_versioned_reanalysis():
    from fms.experiments.analysis import PHYSICAL_VERSION
    data = dict(status='FEASIBLE',objective=4,movement=1,executable=True,time_unit_seconds=1.,
                evaluation_partition='evaluation',resource_signature='r',realization_hash='w',
                config_hash='common',code_snapshot='f'*64)
    rows = [dict(data,scenario_id=name,replicate_seed=0,method=m,physical_scenario_hash=key,
                 sampling_group_hash='3'*64) for name,key in [('a','1'*64),('b','2'*64)] for m in ['A','B']]
    current = analyze(rows,baseline='A')
    assert current['comparisons'][0]['eligible_scenarios']==1
    assert current['comparisons'][0]['objective_delta_seconds']['interval95'] is None
    legacy = [{k:v for k,v in row.items() if k!='sampling_group_hash'} for row in rows]
    assert analyze(legacy,baseline='A',analysis_version=PHYSICAL_VERSION)['comparisons'][0]['eligible_scenarios']==2
    rows[-1]['sampling_group_hash'] = '4'*64
    with pytest.raises(ValueError,match='sampling group mismatch'):
        analyze(rows,baseline='A')
    rows[-1].pop('sampling_group_hash')
    with pytest.raises(ValueError,match='sampling group coverage'):
        analyze(rows,baseline='A')
