import json
from pathlib import Path
from fms.cli import main
ROOT=Path(__file__).resolve().parents[2]

def test_fleet_cli_solve_verify_mutation_and_schema(tmp_path):
    instance=str(ROOT/'instances/tiny/p3_single.yaml')
    assert main(['--root',str(ROOT),'solve','--profile','fleet','--instance',instance,'--out',str(tmp_path)])==0
    p=json.loads((tmp_path/'plan.json').read_text());assert p['objective']==19 and p['validation_report']['valid'] and not p['validation_report']['executable']
    assert main(['verify','--instance',instance,'--plan',str(tmp_path/'plan.json')])==0
    p['vehicle_terminal_states']=[];(tmp_path/'plan.json').write_text(json.dumps(p))
    assert main(['verify','--instance',instance,'--plan',str(tmp_path/'plan.json')])==4
    assert main(['export-schemas','--out',str(tmp_path/'schemas')])==0
    assert (tmp_path/'schemas/FleetSolution.v1.json').is_file()
