"""Bind a completed experiment to its declarations, selection, attempts and files."""
from hashlib import file_digest
import json
from pathlib import Path

from fms.experiments.config import BenchmarkConfig
from fms.experiments.scenarios import digest, generate, realization_hash, resource_signature
from fms.domain.schemas import load_instance
from fms.layout.candidates import LayoutCandidate, apply_candidate, scenario_identity
from fms.layout.evaluator import configured_instance
from fms.experiments.baselines import parking_control


def validate_campaign(root, descriptor, manifest, rows, saved, version, inputs):
    root = Path(root).resolve()
    folder = (root/descriptor['manifest']).resolve().parent
    if (manifest.get('schema_version') != '1' or manifest.get('status') != 'FINISHED'
            or manifest.get('code_snapshot') != version):
        raise ValueError('completed campaign manifest with matching source and schema required')
    files = manifest['artifacts']
    if not isinstance(files, dict):
        raise ValueError('campaign artifact hashes required')
    for name, expected in files.items():
        path = (folder/name).resolve()
        if Path(name).is_absolute() or '..' in Path(name).parts or not path.is_relative_to(folder) or Path(name).as_posix()!=name:
            raise ValueError('campaign artifact escapes output directory')
        with path.open('rb') as stream:
            observed = file_digest(stream, 'sha256').hexdigest()
        if observed != expected:
            raise ValueError('campaign artifact hash differs: '+name)
        inputs[str(path.relative_to(root))] = observed
    def recorded(name):
        if name not in files:
            raise ValueError('campaign artifact missing from manifest: '+name)
        return json.loads((folder/name).read_text())
    for key, required in (('raw_rows','raw_runs.json'), ('analysis','analysis/summary.json')):
        path = (root/descriptor[key]).resolve()
        if path != (folder/required).resolve() or required not in files:
            raise ValueError('campaign does not own the supplied '+key)
    config_data = recorded('resolved_config.json')
    config = BenchmarkConfig.model_validate(config_data)
    selection = recorded('selected_layouts.json')
    config_hash, selection_hash = digest(config_data), digest(selection)
    if (manifest.get('config_hash') != config_hash or manifest.get('selection_hash') != selection_hash
            or selection.get('config_hash') != config_hash or selection.get('code_snapshot') != version):
        raise ValueError('campaign configuration or selection identity differs')
    if manifest['common_budget'] != config_data['evaluator']:
        raise ValueError('campaign budget differs')
    if set(manifest['input_hashes']) != {s.id for s in config.scenarios}:
        raise ValueError('campaign instance coverage differs')
    bases={}
    for scenario in config.scenarios:
        path = (root/scenario.instance).resolve()
        if not path.is_relative_to(root):
            raise ValueError('report input must remain inside project')
        with path.open('rb') as stream:
            observed = file_digest(stream,'sha256').hexdigest()
        if observed != manifest['input_hashes'][scenario.id]:
            raise ValueError('campaign scenario input changed')
        inputs[str(path.relative_to(root))] = observed
        bases[scenario.id] = generate(scenario,load_instance(path))
    for sid in config.design_scenario_ids:
        if (selection['design_instance_hashes'][sid]!=bases[sid].content_hash() or
                selection['design_realization_hashes'][sid]!=realization_hash(bases[sid])):
            raise ValueError('frozen design input differs')
    expected = {(sid,seed,m) for sid in config.evaluation_scenario_ids
                for seed in config.replicate_seeds for m in config.methods}
    actual = {(r['scenario_id'],r['replicate_seed'],r['method']) for r in rows}
    if (actual != expected or len(rows) != len(expected) or type(manifest['attempted']) is not int
            or type(manifest['completed']) is not int or manifest['attempted'] != len(rows)
            or manifest['completed'] != sum(r['executable'] for r in rows)):
        raise ValueError('campaign attempt coverage or counts differ')
    if (saved['configuration']['bootstrap_seed'],saved['configuration']['bootstrap_samples'],saved['baseline']) != (config.bootstrap_seed,config.bootstrap_samples,'A'):
        raise ValueError('campaign analysis configuration differs')
    for row in rows:
        sid, seed, method = row['scenario_id'], row['replicate_seed'], row['method']
        candidate = selection['selected'][method]
        preset = dict(config_data['evaluator'],seed=seed)
        if (row['selected_layout_hash'] != selection_hash or row['layout'] != candidate
                or row['config_hash'] != digest(dict(preset=preset,method=method,candidate=candidate))
                or row['effective_budget']['requested'] != preset
                or row['common_budget'] != {k:v for k,v in preset.items() if k!='seed'}):
            raise ValueError('campaign attempt configuration/selection differs')
        base = bases[sid]
        effective = base
        if candidate is not None:
            try:
                effective=configured_instance(apply_candidate(base, LayoutCandidate.model_validate(candidate)),
                                              config.evaluator.model_copy(update={'seed':seed}))
            except ValueError:
                if row['status']!='ERROR':
                    raise ValueError('recorded candidate cannot reproduce its effective input')
        if (row['input_instance_hash'] != base.content_hash() or row['instance_hash'] != effective.content_hash()
                or row['resource_signature'] != resource_signature(effective) or row['realization_hash'] != realization_hash(effective)
                or row['time_unit_seconds'] != effective.time_unit.seconds_per_tick):
            raise ValueError('campaign physical input differs from scenario and layout')
        if ('physical_scenario_hash' in row and row['physical_scenario_hash']!=scenario_identity(base)
                or 'parking_control' in row and row['parking_control']!=parking_control(effective)):
            raise ValueError('campaign physical group or parking contrast differs')
        attempt = Path('attempts')/digest({'scenario_id':sid})/str(seed)/method
        receipt_path = attempt/'receipt.json'
        # Bind archived absolute paths by their complete attempt-relative suffix.
        prior = Path(row['receipt_path'])
        if prior.parts[-len(receipt_path.parts):] != receipt_path.parts:
            raise ValueError('campaign attempt receipt path differs')
        receipt = recorded(receipt_path.as_posix())
        for key in ('status','objective','movement','executable','evidence'):
            if row[key] != receipt.get(key, False if key=='executable' else None):
                raise ValueError('campaign row disagrees with receipt: '+key)
        for item in row['evidence'].values():
            relative = Path(item['path']).relative_to(prior.parent)
            evidence = (attempt/relative).as_posix()
            if '..' in relative.parts or files.get(evidence) != item['sha256']:
                raise ValueError('attempt evidence missing or altered')
    return dict(config_hash=config_hash,selection_hash=selection_hash,attempted=len(rows),
                completed=manifest['completed'],files_verified=len(files))
