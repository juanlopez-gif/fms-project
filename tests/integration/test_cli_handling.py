import json
from pathlib import Path
from fms.cli import main

ROOT=Path(__file__).resolve().parents[2]


def test_handling_cli_solve_verify_and_corruption(tmp_path,capsys):
    instance=str(ROOT/'instances/tiny/p2_single.yaml')
    assert main(['--root',str(ROOT),'solve','--profile','handling','--instance',instance,'--out',str(tmp_path)])==0
    exported=json.loads((tmp_path/'plan.json').read_text())
    assert exported['objective']==15 and exported['validation_report']['valid']
    assert not exported['validation_report']['executable']
    assert main(['verify','--instance',instance,'--plan',str(tmp_path/'plan.json')])==0
    exported['actions'].pop();(tmp_path/'plan.json').write_text(json.dumps(exported))
    assert main(['verify','--instance',instance,'--plan',str(tmp_path/'plan.json')])==4


def test_handling_rejects_processing_fixture_without_implicit_docks(tmp_path,capsys):
    assert main(['solve','--profile','handling','--instance',str(ROOT/'instances/tiny/p1_single.yaml'),'--out',str(tmp_path)])==2
    assert 'source_dock' in capsys.readouterr().err
