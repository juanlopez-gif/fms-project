"""P15-T02: optional per-stage profile of fms solve (telemetry outside plan_hash)."""
import json
import time
from pathlib import Path

from fms.cli import main as cli
from fms.routing import stage_profile

ROOT = Path(__file__).resolve().parents[2]
D05 = str(ROOT / 'instances/demo/cell_d05.yaml')


def _sum(profile):
    return sum(row['wall_seconds'] for row in profile['stages'].values())


def test_nested_stages_are_attributed_exclusively():
    with stage_profile.session() as profiler:
        with stage_profile.stage('search'):
            time.sleep(0.03)
            with stage_profile.stage('validation'):
                time.sleep(0.02)
                with stage_profile.stage('graph_build'):
                    time.sleep(0.3)
                    stage_profile.count('graph_build', graphs=1, nodes=5, edges=7)
                time.sleep(0.01)
            with stage_profile.stage('model_build'):
                stage_profile.count('model_build', models=1, variables=3, constraints=4)
                time.sleep(0.02)
    profile = profiler.result()
    stages = profile['stages']
    assert set(stage_profile.REQUIRED_STAGES) <= set(stages) <= {*stage_profile.REQUIRED_STAGES, 'bound', 'publication'}
    assert abs(profile['total_wall_seconds'] - _sum(profile)) <= profile['tolerance_seconds']
    # Innermost stage wins: the graph's 0.3 s is not also in validation or search.
    assert stages['graph_build']['wall_seconds'] >= 0.3
    assert 0.03 <= stages['validation']['wall_seconds'] < 0.3
    assert 0.03 <= stages['search']['wall_seconds'] < 0.3
    assert stages['graph_build']['graphs'] == 1 and stages['graph_build']['edges'] == 7
    assert stages['model_build']['variables'] == 3 and stages['model_build']['constraints'] == 4
    assert all(0 < row['peak_rss_bytes'] <= profile['peak_rss_bytes'] for row in stages.values())
    assert not stage_profile.active()


def test_profiler_is_inactive_without_a_session():
    assert not stage_profile.active()
    calls = []
    wrapped = stage_profile.profiled('graph_build')(lambda x: calls.append(x) or x)
    with stage_profile.stage('search'):
        stage_profile.count('model_build', models=1)
        assert wrapped(3) == 3
    assert calls == [3] and not stage_profile.active()
    with stage_profile.session(enabled=False) as profiler:
        assert profiler is None and not stage_profile.active()


def test_stage_profile_rejects_non_spatial_profiles(tmp_path, capsys):
    out = tmp_path / 'out'
    code = cli(['solve', '--profile', 'processing', '--stage-profile', '--instance', D05, '--out', str(out)])
    assert code == 2
    assert 'stage-profile applies to spatial profiles' in capsys.readouterr().err
    assert not out.exists()


def test_stage_profile_keeps_plan_hash_and_outputs_on_d05(tmp_path):
    outs = {}
    for tag, extra in (('plain', []), ('profiled', ['--stage-profile'])):
        outs[tag] = tmp_path / tag
        assert cli(['solve', '--profile', 'auto', *extra, '--instance', D05, '--out', str(outs[tag])]) == 0
    report = {tag: json.loads((out / 'spatial_report.json').read_text()) for tag, out in outs.items()}
    assert report['plain']['plan_hash'] and report['plain']['plan_hash'] == report['profiled']['plan_hash']
    for name in ('spatial_report.json', 'trace.json', 'trajectories.json'):
        assert (outs['plain'] / name).read_bytes() == (outs['profiled'] / name).read_bytes(), name
    plain = json.loads((outs['plain'] / 'metrics.json').read_text())
    profiled = json.loads((outs['profiled'] / 'metrics.json').read_text())
    assert 'stage_profile' not in plain
    profile = profiled.pop('stage_profile')
    assert profiled == plain
    assert profile['schema_version'] == '1'
    stages = profile['stages']
    assert all(stages[name]['wall_seconds'] > 0 for name in stage_profile.REQUIRED_STAGES)
    assert stages['graph_build']['graphs'] > 0
    assert min(stages['model_build'][key] for key in ('models', 'variables', 'constraints')) > 0
    assert abs(profile['total_wall_seconds'] - _sum(profile)) <= profile['tolerance_seconds']
    assert profile['tolerance_seconds'] <= max(1.0, 0.05 * profile['total_wall_seconds'])
