"""Hand-calculated pairs and independently checked resampling/export contracts."""
import copy
import csv
import hashlib
import json
import random
from pathlib import Path

import pytest
from fms.experiments.analysis import analyze, export_analysis, _percentile


def row(case, seed, method, value, *, unit=1., status='FEASIBLE'):
    return dict(scenario_id=case,replicate_seed=seed,method=method,status=status,
                objective=value,movement=2 if value is not None else None,
                executable=value is not None,time_unit_seconds=unit,
                resource_signature='inventory-'+case,realization_hash=f'{case}-{seed}',
                evaluation_partition='evaluation',config_hash='config-'+method,
                code_snapshot='a'*64,common_budget={'solver_seconds':2},
                runtime_seconds=.5,cache_hit=False)


def uneven():
    result=[]
    for seed,b,m in [(0,10,9),(1,20,17),(2,30,25)]:
        result.extend([row('A',seed,'base',b),row('A',seed,'candidate',m)])
    result += [row('B',0,'base',100),row('B',0,'candidate',110),
               row('C',0,'base',15),row('C',0,'candidate',None,status='UNKNOWN'),
               row('D',0,'base',20)]
    return result


def test_paired_scenario_means_do_not_overweight_repeated_seeds():
    report=analyze(uneven(),baseline='base',bootstrap_seed=19)
    c=report['comparisons'][0]
    # A: mean(-1,-3,-5)=-3; B:+10; equally weighted case mean=3.5.
    # Pooling all four successful seeds would incorrectly give0.25.
    assert c['objective_delta_seconds']['estimate']==3.5
    assert c['objective_delta_seconds']['interval95']==[-3.,10.]
    assert (c['complete_pairs'],c['incomplete_pairs'],c['missing_method'],c['missing_baseline'])==(4,1,1,0)
    assert c['eligible_scenarios']==2
    coverage={r['method']:r for r in report['methods']}
    assert coverage['base']['attempted']==6
    assert coverage['candidate']['attempted']==5
    assert coverage['candidate']['successful']==4
    assert coverage['candidate']['status_counts']['UNKNOWN']==1
    assert coverage['candidate']['actual_runtime_seconds']==2.5
    assert next(r for r in report['paired_results'] if r['scenario_id']=='C')['objective_delta_seconds'] is None


def test_time_units_are_normalized_before_combining_scenarios():
    rows=[row('A',0,'base',10,unit=.5),row('A',0,'candidate',8,unit=.5),
          row('B',0,'base',10,unit=2),row('B',0,'candidate',8,unit=2)]
    report=analyze(rows,baseline='base')
    assert report['comparisons'][0]['objective_delta_seconds']['estimate']==-2.5
    assert {r['scenario_id']:r['objective_delta_seconds'] for r in report['scenario_results']}=={'A':-1.,'B':-4.}
    assert report['rows'][0]['objective']==10  # raw ticks retained


def test_many_repeats_of_one_case_do_not_manufacture_independent_clusters():
    rows=[row('same',s,m,10+s-(m=='candidate')) for s in range(30) for m in ('base','candidate')]
    result=analyze(rows,baseline='base')['comparisons'][0]['objective_delta_seconds']
    assert result==dict(estimate=-1.,interval95=None,reason='insufficient_independent_scenarios',clusters=1)


def test_failures_and_missing_baselines_remain_explicit_without_zero_cost():
    rows=[row('A',0,'base',None,status='INFEASIBLE'),row('A',0,'candidate',None,status='TIMEOUT'),
          row('B',0,'candidate',12)]
    result=analyze(rows,baseline='base')
    c=result['comparisons'][0]
    assert c['incomplete_pairs']==1 and c['missing_baseline']==1
    assert c['objective_delta_seconds']['estimate'] is None
    assert c['objective_delta_seconds']['interval95'] is None
    assert c['objective_delta_seconds']['reason']=='no_complete_pairs'
    assert result['methods'][0]['mean_objective_seconds_conditional'] is None


def test_valid_incumbent_with_time_limit_is_retained_as_feasible():
    rows=[row('A',0,'base',10),row('A',0,'candidate',11)]
    rows[1]['termination_reason']='TIME_LIMIT'
    assert analyze(rows,baseline='base')['comparisons'][0]['objective_delta_seconds']['estimate']==1


def test_resampling_and_row_order_are_reproducible_without_global_rng_mutation():
    rows=uneven();state=random.getstate()
    expected=analyze(rows,baseline='base',bootstrap_seed=17,bootstrap_samples=123)
    random.Random(99).shuffle(rows)
    assert analyze(rows,baseline='base',bootstrap_seed=17,bootstrap_samples=123)==expected
    assert random.getstate()==state
    assert _percentile([0.,10.,20.,30.],.25)==7.5


@pytest.mark.parametrize('field,value',[
    ('resource_signature','different'),('realization_hash','other-realization'),
    ('time_unit_seconds',.5),('common_budget',{'solver_seconds':3}),
    ('code_snapshot','b'*64),
])
def test_paired_comparability_cannot_be_silently_broken(field,value):
    rows=[row('A',0,'base',10),row('A',0,'candidate',8)];rows[1][field]=value
    with pytest.raises(ValueError):analyze(rows,baseline='base')


@pytest.mark.parametrize('field,value',[
    ('objective',None),('objective',float('nan')),('objective',-1),('objective',True),
    ('movement',float('inf')),('time_unit_seconds',0),('replicate_seed',True),
    ('status',[]),('evaluation_partition','design'),('executable',False),
    ('runtime_seconds',-1),('cache_hit',1),('resource_signature',{}),
])
def test_invalid_or_mixed_partition_rows_are_rejected(field,value):
    rows=[row('A',0,'base',10),row('A',0,'candidate',8)];rows[1][field]=value
    with pytest.raises(ValueError):analyze(rows,baseline='base')


def test_duplicate_rows_and_failed_numeric_cost_rejected():
    rows=[row('A',0,'base',10),row('A',0,'candidate',8)]
    with pytest.raises(ValueError,match='duplicate'):analyze(rows+[copy.deepcopy(rows[0])],baseline='base')
    rows[1]['status']='UNKNOWN'
    with pytest.raises(ValueError,match='null'):analyze(rows,baseline='base')


def test_cache_runtime_counts_only_current_attempts_and_missing_runtime_is_not_zero():
    rows=[row('A',0,'base',10),row('A',0,'candidate',8)]
    rows[1].update(cache_hit=True,runtime_seconds=.1,original_execution={'runtime_seconds':100})
    methods={r['method']:r for r in analyze(rows,baseline='base')['methods']}
    assert methods['candidate']['actual_runtime_seconds']==.1 and methods['candidate']['cache_hits']==1
    del rows[1]['runtime_seconds']
    methods={r['method']:r for r in analyze(rows,baseline='base')['methods']}
    assert methods['candidate']['actual_runtime_seconds'] is None


def test_export_preserves_data_and_hashes_all_standard_plot_artifacts(tmp_path):
    report=export_analysis(uneven(),tmp_path,baseline='base',bootstrap_samples=100)
    assert json.loads((tmp_path/'source_rows.json').read_text())==report['rows']
    manifest=json.loads((tmp_path/'manifest.json').read_text())
    for name,digest in manifest['artifacts'].items():
        assert hashlib.sha256((tmp_path/name).read_bytes()).hexdigest()==digest
    assert manifest['plotting']['backend']=='Agg'
    assert len([p for p in manifest['artifacts'] if p.endswith('.png')])==3
    with (tmp_path/'paired_results.csv').open() as stream:records=list(csv.DictReader(stream))
    assert next(r for r in records if r['scenario_id']=='C')['objective_delta_seconds']==''
    assert (tmp_path/'coverage.png').read_bytes().startswith(b'\x89PNG')
    assert '<svg' in (tmp_path/'paired_objective.svg').read_text()


@pytest.mark.parametrize('case',['baseline_only','no_complete_pairs','one_case'])
def test_plot_missing_intervals_and_missing_pairs_without_fabricated_bars(tmp_path,case):
    rows=[row('A',0,'base',10)]
    if case=='no_complete_pairs':
        rows.extend([row('A',0,'candidate',None,status='TIMEOUT'),
                     row('A',0,'another_method',None,status='UNKNOWN')])
    if case=='one_case':rows.append(row('A',0,'candidate',11))
    report=export_analysis(rows,tmp_path,baseline='base',bootstrap_samples=2)
    for comparison in report['comparisons']:
        assert comparison['objective_delta_seconds']['interval95'] is None
        if case=='no_complete_pairs':assert comparison['objective_delta_seconds']['estimate'] is None
