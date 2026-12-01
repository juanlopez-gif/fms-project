import json
from pathlib import Path
import subprocess
import sys
import yaml

ROOT=Path(__file__).resolve().parents[2]


def cli(*args):
    return subprocess.run([sys.executable,'-m','fms.cli',*map(str,args)],cwd=ROOT,capture_output=True,text=True)


def test_solve_verify_and_corruption_exit_codes(tmp_path):
    source=ROOT/'instances/tiny/p1_alternatives.yaml'
    solved=cli('solve','--instance',source,'--out',tmp_path)
    assert solved.returncode==0,solved.stderr
    assert json.loads(solved.stdout)['executable'] is False
    exported=tmp_path/'plan.json';plan=json.loads(exported.read_text())
    assert plan['validation_report']['valid'] and not plan['validation_report']['executable']
    checked=cli('verify','--instance',source,'--plan',exported)
    assert checked.returncode==0,checked.stderr
    plan['actions'][0]['end']+=1;exported.write_text(json.dumps(plan))
    invalid=cli('verify','--instance',source,'--plan',exported)
    assert invalid.returncode==4 and not json.loads(invalid.stdout)['valid']


def test_solve_without_incumbent_is_structured_not_crash(tmp_path):
    raw=yaml.safe_load((ROOT/'instances/tiny/p1_competing.yaml').read_text())
    raw['horizon']=1
    source=tmp_path/'impossible.yaml';source.write_text(yaml.safe_dump(raw))
    output=tmp_path/'out'
    result=cli('solve','--instance',source,'--out',output)
    assert result.returncode==4,result.stderr
    assert json.loads(result.stdout)['status']=='INFEASIBLE'
    plan=json.loads((output/'plan.json').read_text())
    assert plan['objective'] is None and plan['gap'] is None and plan['actions']==[]
    assert cli('verify','--instance',source,'--plan',output/'plan.json').returncode==4


def test_schema_error_and_model_invalid_are_distinct(tmp_path):
    raw=yaml.safe_load((ROOT/'instances/tiny/p1_competing.yaml').read_text())
    source=tmp_path/'input.yaml';raw['horizon']=2**62;source.write_text(yaml.safe_dump(raw))
    result=cli('solve','--instance',source,'--out',tmp_path/'out')
    assert result.returncode==5 and json.loads(result.stdout)['status']=='MODEL_INVALID'
    raw['horizon']=-1;source.write_text(yaml.safe_dump(raw))
    result=cli('solve','--instance',source,'--out',tmp_path/'invalid')
    assert result.returncode==2 and 'error' in json.loads(result.stderr)


def test_standard_json_exponent_roundtrip_produces_unknown(tmp_path):
    raw=yaml.safe_load((ROOT/'instances/tiny/p1_competing.yaml').read_text())
    raw['solver_config']['max_time_seconds']=1e-9
    source=tmp_path/'tiny_budget.json';source.write_text(json.dumps(raw))
    assert '1e-09' in source.read_text()
    validation=cli('validate-instance','--instance',source)
    assert validation.returncode==0,validation.stderr
    result=cli('solve','--instance',source,'--out',tmp_path/'out')
    assert result.returncode==4,result.stderr
    assert json.loads(result.stdout)['status']=='UNKNOWN'
    plan=json.loads((tmp_path/'out/plan.json').read_text())
    assert plan['objective'] is None and plan['gap'] is None and plan['actions']==[]
    assert plan['solver_invoked'] is True
    assert plan['solver_config']['max_time_seconds']==1e-9


def test_malformed_json_cli_reports_json_error(tmp_path):
    source=tmp_path/'invalid.json';source.write_text('{instance_id: yaml_is_not_json}')
    result=cli('validate-instance','--instance',source)
    assert result.returncode==2
    error=json.loads(result.stderr)
    assert error['error']=='JSONDecodeError' and 'line 1' in error['detail']
