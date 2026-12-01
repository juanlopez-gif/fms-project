"""Adversarial contract checks, independent of project completion evidence."""
import json
from pathlib import Path
import shutil
import pytest
from fms.orchestration.acceptance import canonical_requirements,junit_passed,matches,evaluate_engineering,global_acceptance
from fms.orchestration.supervisor import Supervisor,GateError
from fms.orchestration.snapshot import snapshot

ROOT=Path(__file__).resolve().parents[2]


def test_canonical_rows_cannot_be_dropped_reworded_or_source_shifted(tmp_path):
    shutil.copytree(ROOT/'fms_agent_blueprint',tmp_path/'fms_agent_blueprint')
    (tmp_path/'docs').mkdir();original=json.loads((ROOT/'docs/requirements.yaml').read_text())
    target=tmp_path/'docs/requirements.yaml';target.write_text(json.dumps(original))
    assert len(canonical_requirements(tmp_path))==237
    for mutation in ['drop','word','source']:
        data=json.loads(json.dumps(original))
        if mutation=='drop':data['requirements'].pop()
        elif mutation=='word':data['requirements'][0]['requirement']+=' different'
        else:data['requirements'][0]['source']='somewhere:3'
        target.write_text(json.dumps(data))
        with pytest.raises(ValueError,match='canonical'):canonical_requirements(tmp_path)
    target.write_text(json.dumps(original))
    source=tmp_path/'fms_agent_blueprint/AGENTS.md';source.write_text(source.read_text()+'\nchanged\n')
    with pytest.raises(ValueError,match='blueprint'):canonical_requirements(tmp_path)


def test_junit_requires_actual_pass_no_skips(tmp_path):
    p=tmp_path/'junit.xml'
    p.write_text('<testsuites><testsuite><testcase classname="tests.unit.test_x" name="test_y[a]"/></testsuite></testsuites>')
    assert junit_passed(p)=={'tests/unit/test_x.py::test_y[a]'}
    assert matches('tests/unit/test_x.py::test_y','tests/unit/test_x.py::test_y[a]')
    assert not matches('tests/unit/test_x.py::test_other','tests/unit/test_x.py::test_y[a]')
    for tag in ['skipped','failure','error']:
        p.write_text(f'<testsuite><testcase classname="tests.unit.test_x" name="test_y"><{tag}/></testcase></testsuite>')
        with pytest.raises(ValueError,match='failed/error/skipped'):junit_passed(p)


def test_fake_global_booleans_and_stale_manifest_fail_closed(tmp_path):
    s=Supervisor(tmp_path);state=s.initialize()
    state['global_runtime_verified']=True;state['status']='completed'
    for p in state['phases']:state['phases'][p]='accepted'
    result=global_acceptance(s,state,snapshot(tmp_path))
    assert not result['completed'] and any('evidence' in v for v in result['unmet'])
    assert evaluate_engineering(s,state,{'schema_version':'1','snapshot':'0'*64},snapshot(tmp_path))
    with pytest.raises(GateError):s.register_final_evidence('missing.json')


def test_row_manifest_tamper_is_rejected_before_claims(tmp_path):
    s=Supervisor(tmp_path);state=s.initialize()
    (tmp_path/'docs').mkdir();(tmp_path/'docs/requirements.yaml').write_text('{}')
    from fms.orchestration.acceptance import sha
    p=tmp_path/'artifacts/proof';p.parent.mkdir();p.write_text('actual')
    manifest={'schema_version':'1','snapshot':snapshot(tmp_path),'requirements_sha256':sha(tmp_path/'docs/requirements.yaml'),'artifacts':{'artifacts/proof':'0'*64}}
    assert 'changed' in evaluate_engineering(s,state,manifest,snapshot(tmp_path))[0]


def test_historical_unregistered_findings_cannot_be_omitted(tmp_path):
    from fms.orchestration.acceptance import _validate_closures
    s=Supervisor(tmp_path);state=s.initialize()
    with pytest.raises(ValueError,match='unregistered historical finding omitted'):
        _validate_closures(s,state,{'finding_closures':[]},snapshot(tmp_path),set())


def test_required_commands_are_real_module_invocations():
    from fms.orchestration.acceptance import module_command
    assert module_command(['.venv/bin/python','-m','pytest','-q'],'pytest')
    assert module_command(['/usr/bin/python3','-m','fms.cli','solve'],'fms.cli')
    for argv in [['echo','pytest'],['echo','-m','pytest'],['python3','-c','print("pytest")'],['python3','-m','unrelated','pytest']]:
        assert not module_command(argv,'pytest')


def test_paired_scenarios_allow_new_seed_realizations_but_not_method_changes():
    from fms.orchestration.acceptance import _paired_realizations
    rows=[dict(scenario_id='s',replicate_seed=seed,method=method,resource_signature='fixed',realization_hash=f'demand-{seed}') for seed in [1,2] for method in ['A','B','C']]
    _paired_realizations(rows)
    rows[1]['realization_hash']='different-method-demand'
    with pytest.raises(ValueError,match='paired'):_paired_realizations(rows)


def test_actual_cli_command_and_clean_interpreter_boundaries(tmp_path):
    from fms.orchestration.acceptance import module_command,cli_subcommand,clean_python
    argv=['env','-u','PYTHONPATH',str(tmp_path/'.venv-final/bin/python'),'-m','fms.cli','--root',str(tmp_path),'solve']
    assert module_command(argv,'fms.cli') and cli_subcommand(argv)=='solve'
    assert clean_python(argv,tmp_path,'.venv-final')
    assert not clean_python(['python3','-m','pytest'],tmp_path,'.venv-final')
