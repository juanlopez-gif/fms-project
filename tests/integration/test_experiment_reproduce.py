"""P14-T02: `fms experiment reproduce` regenerates summary.csv, tables/ and figures/ from manifest.json +
raw_runs.csv only, byte-identical to the runner, and writes reproduce.json (all_match)."""
import json
import shutil
from pathlib import Path

import yaml

from fms.cli import main

ROOT = Path(__file__).resolve().parents[2]


def _campaign(tmp_path):
    config = tmp_path / 'config.yaml'
    config.write_text(yaml.safe_dump(dict(
        schema_version='1', experiment_id='t02_test', battery='experiments/p14_battery.yaml',
        instances=['instances/tiny/p6_joint_d05.json'], methods=[dict(id='decomposed', profile='spatial-decomposed')],
        seeds=[3], timeout_seconds=300)))
    out = tmp_path / 'run'
    assert main(['--root', str(ROOT), 'experiment', 'run', str(config), '--out', str(out)]) == 0
    only = tmp_path / 'only'
    only.mkdir()
    for name in ('manifest.json', 'raw_runs.csv'):
        shutil.copy(out / name, only / name)
    return out, only


def test_reproduce_matches_runner_byte_for_byte_and_rejects_bad_input(tmp_path, capsys):
    run, only = _campaign(tmp_path)
    out = tmp_path / 'out'
    assert main(['--root', str(ROOT), 'experiment', 'reproduce', str(only), '--out', str(out)]) == 0
    report = json.loads((out / 'reproduce.json').read_text())
    assert report['schema'] == 'p14-reproduce-v1' and report['all_match'] is True
    assert set(report['artifacts']) == {'summary.csv', 'tables/summary.md', 'figures/makespan_median.png', 'comparability.csv', 'tables/comparability.md'}
    for name in report['artifacts']:
        assert (out / name).read_bytes() == (run / name).read_bytes()
        assert report['artifacts'][name]['match'] is True
    assert sorted(p.name for p in out.iterdir()) == ['comparability.csv', 'figures', 'reproduce.json', 'summary.csv', 'tables']
    # tampered raw_runs.csv -> exit 2, nothing written
    raw = only / 'raw_runs.csv'
    raw.write_text(raw.read_text().replace('FEASIBLE', 'OPTIMAL', 1))
    bad = tmp_path / 'bad_out'
    assert main(['--root', str(ROOT), 'experiment', 'reproduce', str(only), '--out', str(bad)]) == 2
    assert not bad.exists()
    # wrong hash in the manifest -> exit 1 and reproduce.json says so
    shutil.copy(run / 'raw_runs.csv', raw)
    manifest = json.loads((only / 'manifest.json').read_text())
    manifest['artifacts']['summary.csv'] = '0' * 64
    (only / 'manifest.json').write_text(json.dumps(manifest))
    wrong = tmp_path / 'wrong_out'
    assert main(['--root', str(ROOT), 'experiment', 'reproduce', str(only), '--out', str(wrong)]) == 1
    report = json.loads((wrong / 'reproduce.json').read_text())
    assert report['all_match'] is False and report['artifacts']['summary.csv']['match'] is False
    # non-empty --out -> exit 2
    assert main(['--root', str(ROOT), 'experiment', 'reproduce', str(only), '--out', str(out)]) == 2
