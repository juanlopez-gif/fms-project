"""Campaign freeze, complete attempt rows, hashes, CLI and analysis regeneration."""
import hashlib
import json
from pathlib import Path
import yaml
from fms.cli import main
from fms.experiments.config import load_config
from fms.experiments.runner import run
from fms.simulation.spacetime_replay import validate_bundle

ROOT=Path(__file__).resolve().parents[2]


def test_real_cli_campaign_freezes_layouts_and_exports_recomputable_rows(tmp_path,monkeypatch):
    config=yaml.safe_load((ROOT/'experiments/comparison_tiny_d05.yaml').read_text())
    config['scenarios']=config['scenarios'][:2]
    config['evaluation_scenario_ids']=['processing_heavy']
    path=tmp_path/'config.yaml';path.write_text(yaml.safe_dump(config))
    out=tmp_path/'campaign'
    import fms.experiments.runner as runner
    original=runner.generate
    def observe_freeze(spec,instance):
        if spec.id=='processing_heavy':assert (out/'selected_layouts.json').is_file()
        return original(spec,instance)
    monkeypatch.setattr(runner,'generate',observe_freeze)
    assert main(['--root',str(ROOT),'benchmark','--config',str(path),'--out',str(out)])==0
    rows=[json.loads(line) for line in (out/'raw_runs.jsonl').read_text().splitlines()]
    assert len(rows)==3 and {r['method'] for r in rows}=={'A','B','C'}
    assert all(r['executable'] and r['status']=='FEASIBLE' for r in rows)
    assert len({r['realization_hash'] for r in rows})==len({r['resource_signature'] for r in rows})==1
    a,b,c=rows
    assert a['instance_hash']==b['instance_hash']
    assert a['layout']==b['layout'] and a['layout']!=c['layout']
    freeze=json.loads((out/'selected_layouts.json').read_text())
    assert all(r['selected_layout_hash']==rows[0]['selected_layout_hash'] for r in rows)
    assert set(freeze['design_instance_hashes'])=={'design'}
    for row in rows:
        assert not row['cache_hit']
        assert row['effective_budget']['requested']['solver_seconds']==2.
        if row['method']=='A':assert row['effective_budget']['local_dispatch']['wall_seconds']==2.
        else:assert row['effective_budget']['solver_passes']
        bundle=json.loads(Path(row['evidence']['bundle']['path']).read_text())
        validate_bundle(bundle)
    manifest=json.loads((out/'manifest.json').read_text())
    for rel,expected in manifest['artifacts'].items():
        assert hashlib.sha256((out/rel).read_bytes()).hexdigest()==expected
    regenerated=tmp_path/'reanalysis'
    assert main(['--root',str(ROOT),'analyze-benchmark','--rows',str(out/'raw_runs.jsonl'),'--out',str(regenerated),'--bootstrap-samples','100'])==0
    assert list(regenerated.glob('*.png')) and list(regenerated.glob('*.svg'))


def test_all_failed_attempts_remain_null_without_retry_or_erasure(tmp_path,monkeypatch):
    import fms.experiments.runner as runner
    config=load_config(ROOT/'experiments/comparison_tiny.yaml')
    # IDs are data, not filesystem paths.
    from fms.experiments.config import BenchmarkConfig
    data=config.model_dump();old=data['evaluation_scenario_ids'][0]
    for spec in data['scenarios']:
        if spec['id']==old:spec['id']='../escaped'
    data['evaluation_scenario_ids']=['../escaped' if s==old else s for s in data['evaluation_scenario_ids']]
    config=BenchmarkConfig.model_validate(data)
    # Controlled failures test accounting; these doubles are not scientific runs.
    monkeypatch.setattr(runner,'optimize',lambda *args,**kwargs:{'selected_candidate_id':config.candidates[0].id})
    calls=[];cache_events=[]
    import fms.routing.graph as graph
    monkeypatch.setattr(graph,'_CACHE',{'old_attempt':{}})
    original_clear=runner.clear_graph_cache
    def clear():
        cache_events.append('clear');original_clear()
    monkeypatch.setattr(runner,'clear_graph_cache',clear)
    def failed(*args,**kwargs):
        assert not graph._CACHE
        graph._CACHE['this_attempt']={}
        cache_events.append('attempt');calls.append(kwargs)
        return dict(status='TIMEOUT',objective=None,movement=None,executable=False,cache_hit=False,evidence={},diagnostics=['injected finite timeout'])
    monkeypatch.setattr(runner,'evaluate',failed)
    monkeypatch.setattr(runner,'dispatch',failed)
    result=run(config,tmp_path/'failed',ROOT)
    assert len(calls)==6 and len(result['rows'])==6
    assert not (tmp_path/'escaped').exists()
    assert all(Path(r['receipt_path']).resolve().is_relative_to(tmp_path/'failed') for r in result['rows'])
    assert cache_events==['clear','attempt']*6
    assert all(r['graph_cache_policy'].startswith('cold_at_attempt_start') for r in result['rows'])
    assert all(r['status']=='TIMEOUT' and r['objective'] is None and r['movement'] is None and not r['executable'] for r in result['rows'])
    assert result['manifest']['attempted']==6 and result['manifest']['completed']==0
    assert len((tmp_path/'failed'/'raw_runs.jsonl').read_text().splitlines())==6
