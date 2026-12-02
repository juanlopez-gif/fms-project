from copy import deepcopy
from pathlib import Path
import json
import pytest
import yaml
from fms.domain.schemas import Instance, load_instance
from fms.domain.solution import Solution
from fms.scheduling.model_builder import build_model, solve
from fms.validation.jobshop import verify
from fms.validation.enumeration import enumerate_jobshop

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = '0'*64


def instance(name='p1_competing'):
    return load_instance(ROOT/f'instances/tiny/{name}.yaml')


@pytest.mark.parametrize('name,expected', [('p1_single',7),('p1_competing',5),('p1_alternatives',5),('p1_calendar',10)])
def test_manual_exhaustive_optima(name, expected):
    data = instance(name)
    plan = solve(data, SNAPSHOT)
    brute = enumerate_jobshop(data)
    assert brute['exhaustive'] and brute['status'] == 'OPTIMAL'
    assert plan.status == 'OPTIMAL'
    assert plan.objective == brute['objective'] == expected
    assert plan.best_bound == expected and plan.gap == 0.0
    assert verify(data, plan)['valid']
    assert not verify(data, plan)['executable']
    assert plan.execution_profile == 'TEMPORAL_RELAXATION'
    assert plan.model_profile == 'PROCESSING_ONLY'
    assert plan.objective_scope == 'final_process_completion'
    assert plan.solver_invoked and plan.model_statistics['variables'] > 0
    assert plan.instance_hash == data.content_hash()
    assert plan.code_snapshot == SNAPSHOT
    assert Solution.model_validate_json(plan.model_dump_json()) == plan


def test_optional_alternatives_and_revisits():
    data = instance('p1_alternatives')
    built = build_model(data)
    assert len(built.choices) == 5
    assert sum(1 for c in built.model.proto.constraints if (c.has_interval() if hasattr(c, 'has_interval') else c.HasField('interval'))) == 5
    plan = solve(data, SNAPSHOT)
    chosen = {a.operation_id: a.machine_id for a in plan.assignments}
    assert chosen['o1'] == 'm2'
    assert chosen['o2'] == 'm1'
    repeated = solve(instance('p1_single'), SNAPSHOT)
    assert [a.resources for a in repeated.actions] == [['m1'],['m1']]


def test_infeasible_horizon_has_no_plan():
    raw = instance().model_dump(); raw['horizon'] = 4
    data = Instance.model_validate(raw)
    plan = solve(data, SNAPSHOT)
    assert plan.status == 'INFEASIBLE'
    assert plan.objective is None and plan.gap is None and plan.actions == []
    assert not verify(data, plan)['valid']
    brute = enumerate_jobshop(data)
    assert brute['exhaustive'] and brute['status'] == 'INFEASIBLE'


def test_real_timeout_is_unknown_not_infeasible():
    raw = instance().model_dump(); raw['solver_config']['max_time_seconds'] = 1e-9
    data = Instance.model_validate(raw)
    plan = solve(data, SNAPSHOT)
    assert plan.solver_invoked and plan.status == 'UNKNOWN'
    assert plan.objective is None and plan.gap is None and not plan.actions
    assert not verify(data, plan)['valid']


def test_real_model_invalid_not_fake_solution():
    raw = instance().model_dump(); raw['horizon'] = 2**62
    data = Instance.model_validate(raw)
    plan = solve(data, SNAPSHOT)
    assert plan.solver_invoked and plan.status == 'MODEL_INVALID'
    assert plan.objective is None and plan.gap is None and not plan.actions
    assert any('model_validation' in d for d in plan.diagnostics)


def test_binding_range_error_explicit_model_invalid():
    raw = instance().model_dump(); raw['horizon'] = 2**80
    plan = solve(Instance.model_validate(raw), SNAPSHOT)
    assert plan.status == 'MODEL_INVALID' and not plan.solver_invoked
    assert any('model_construction_error' in d for d in plan.diagnostics)


def test_enum_budget_never_proves_optimality():
    result = enumerate_jobshop(instance(), node_budget=1)
    assert not result['exhaustive'] and result['status'] == 'BUDGET_EXHAUSTED'
    with pytest.raises(ValueError):
        enumerate_jobshop(instance(), node_budget=0)


def test_fractional_release_and_duration():
    raw = instance('p0').model_dump();raw['time_unit']['seconds_per_tick']=0.1
    raw['jobs'][0]['release']=0.21;raw['jobs'][0]['operations'][0]['alternatives'][0]['duration']=0.31
    data=Instance.model_validate(raw);plan=solve(data,SNAPSHOT)
    assert plan.objective==7 and plan.actions[0].start==3 and plan.actions[0].end==7
    assert verify(data,plan)['valid']


def test_rename_ids_conserves_certified_optimum():
    original=instance('p1_alternatives');raw=original.model_dump()
    ids=set()
    def collect(value):
        if isinstance(value,dict):
            if 'id' in value:ids.add(value['id'])
            for x in value.values():collect(x)
        elif isinstance(value,list):
            for x in value:collect(x)
    collect(raw)
    def rename(value):
        if isinstance(value,str):return 'renamed_'+value if value in ids else value
        if isinstance(value,list):return [rename(x) for x in value]
        if isinstance(value,dict):return {k:rename(v) for k,v in value.items()}
        return value
    other=Instance.model_validate(rename(raw))
    a,b=solve(original,SNAPSHOT),solve(other,SNAPSHOT)
    assert a.status==b.status=='OPTIMAL' and a.objective==b.objective
    assert verify(other,b)['valid']


def test_optional_resource_cannot_worsen_certified_tiny_optimum():
    data=instance('p1_competing');raw=data.model_dump()
    duplicate=deepcopy(raw['machines'][0])
    duplicate.update(id='m2',in_buffer='in2',out_buffer='out2',dock='d2')
    raw['machines'].append(duplicate)
    for buffer in deepcopy(raw['buffers']):
        buffer.update(id=buffer['id'].replace('1','2'),machine_id='m2')
        raw['buffers'].append(buffer)
    dock=deepcopy(raw['docks'][0]);dock['id']='d2';raw['docks'].append(dock)
    for job in raw['jobs']:
        for op in job['operations']:
            op['alternatives'].append({'machine_id':'m2','duration':op['alternatives'][0]['duration']})
    extended=Instance.model_validate(raw)
    a,b=solve(data,SNAPSHOT),solve(extended,SNAPSHOT)
    assert a.status==b.status=='OPTIMAL' and b.objective<=a.objective
    assert enumerate_jobshop(extended)['objective']==b.objective==3
    assert verify(extended,b)['valid']


@pytest.mark.parametrize('mutation,code',[
    (lambda p:p['actions'][0].update(end=p['actions'][0]['end']+1),'DURATION'),
    (lambda p:p['actions'][0].update(resources=['absent']),'MACHINE_COMPATIBILITY'),
    (lambda p:p['assignments'][0].update(machine_id='absent'),'ASSIGNMENT_LINK'),
    (lambda p:p['actions'].append(deepcopy(p['actions'][0])),'OPERATION_COVERAGE'),
    (lambda p:p['resource_reservations'].pop(),'RESERVATION_LINK'),
    (lambda p:p['terminal_states'].pop(),'TERMINAL_STATE'),
    (lambda p:p.update(instance_hash='a'*64),'INSTANCE_HASH'),
    (lambda p:p['converted_data'][0].update(release_ticks=99),'UNIT_CONVERSION'),
])
def test_corruptions_detected(mutation,code):
    data=instance('p1_single');raw=solve(data,SNAPSHOT).model_dump();mutation(raw)
    result=verify(data,raw)
    assert not result['valid'] and code in {v['code'] for v in result['violations']}


def test_overlap_precedence_release_and_calendar_mutations():
    data=instance('p1_calendar');raw=solve(data,SNAPSHOT).model_dump()
    raw['actions'][0].update(start=0,end=3)
    codes={v['code'] for v in verify(data,raw)['violations']}
    assert {'CALENDAR','TIME_WINDOW'}<=codes
    data=instance('p1_single');raw=solve(data,SNAPSHOT).model_dump()
    raw['actions'][1].update(start=3,end=5)
    codes={v['code'] for v in verify(data,raw)['violations']}
    assert {'PRECEDENCE','MACHINE_OVERLAP'}<=codes


def test_no_physical_certificate_and_no_fabricated_incumbent():
    data=instance();raw=solve(data,SNAPSHOT).model_dump()
    raw['execution_profile']='SPATIOTEMPORAL_VALIDATED'
    assert not verify(data,raw)['valid']
    raw=solve(data,SNAPSHOT).model_dump();raw['status']='UNKNOWN'
    assert not verify(data,raw)['valid']


def test_checker_and_enumerator_do_not_import_builder():
    import ast
    for relative in ['src/fms/validation/jobshop.py','src/fms/validation/enumeration.py']:
        tree=ast.parse((ROOT/relative).read_text())
        for node in ast.walk(tree):
            if isinstance(node,ast.ImportFrom):assert not (node.module or '').startswith(('fms.scheduling','ortools'))
            elif isinstance(node,ast.Import):assert all(not a.name.startswith(('fms.scheduling','ortools')) for a in node.names)
