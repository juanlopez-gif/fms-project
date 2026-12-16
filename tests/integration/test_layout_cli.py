"""CLI artifact contract with real operational evaluation."""
import json
from pathlib import Path
from fms.cli import main

ROOT=Path(__file__).resolve().parents[2]


def test_layout_command_exports_frozen_selection(tmp_path,capsys):
    out=tmp_path/'layout'
    assert main(['--root',str(ROOT),'optimize-layout','--config',str(ROOT/'experiments/layout_d05.yaml'),'--out',str(out)])==0
    result=json.loads(capsys.readouterr().out)
    assert result['selected_candidate_id']=='center'
    manifest=json.loads((out/'manifest.json').read_text())
    assert manifest['status']=='FINISHED'
    for name in manifest['artifacts']:assert (out/name).is_file()
    selected=json.loads((out/'selected_layout.json').read_text())
    heldout=json.loads((out/'oos_results.json').read_text())
    assert all(row['selection_hash']==manifest['selection_hash'] for row in heldout)
    assert selected['design_scenario_ids']==['design']
    assert 'heldout' not in json.dumps(selected)
