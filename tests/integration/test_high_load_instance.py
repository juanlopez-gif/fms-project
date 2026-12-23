"""Instancia simulada de carga alta (instances/stress/two_alviks_high_load.yaml, P15-T01)."""
import json
import subprocess
import sys
from pathlib import Path

from fms.domain.schemas import load_instance

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances' / 'stress' / 'two_alviks_high_load.yaml'
CONTENT_HASH = 'de03bfa9de821c80052177802f2f22947bc26c3697dae7ca56874a19587f275f'


def test_high_load_instance_loads_with_expected_hash_and_structure():
    instance = load_instance(INSTANCE)
    assert instance.instance_id == 'two_alviks_high_load'
    assert instance.content_hash() == CONTENT_HASH
    assert len(instance.machines) == 8
    assert len(instance.vehicles) == 2
    assert len(instance.jobs) == 24
    assert sum(len(job.operations) for job in instance.jobs) == 80


def test_high_load_instance_passes_validate_instance_with_arm_separation():
    done = subprocess.run(
        [sys.executable, '-m', 'fms.cli', 'validate-instance', '--instance', str(INSTANCE)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert report['valid'] is True
    assert report['arm_separation'] == 'PASS'
    assert report['instance_hash'] == CONTENT_HASH
