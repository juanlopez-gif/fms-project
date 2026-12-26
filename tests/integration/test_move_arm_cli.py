"""fms move-arm: exit codes, JSON output and --out handling (ARM_SEPARATION)."""
import hashlib
import json
import shutil
from pathlib import Path

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.move import move_arm

ROOT = Path(__file__).resolve().parents[2]
HIGH = ROOT / 'instances/stress/two_alviks_high_load.yaml'


def run(command, args, capsys):
    code = main(['--root', str(ROOT), command, *args])
    return code, capsys.readouterr()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_accepted_writes_out_equal_to_api(tmp_path, capsys):
    out = tmp_path / 'new.json'
    code, cap = run('move-arm', ['--instance', str(HIGH), '--arm', 'R_M2', '--x', '9.7', '--y', '12.2', '--out', str(out)], capsys)
    assert code == 0
    doc = json.loads(cap.out)
    assert doc['status'] == 'ACCEPTED' and doc['reasons'] == []
    expected = move_arm(load_instance(HIGH), 'R_M2', [9.7, 12.2])['instance']
    assert load_instance(out).model_dump() == expected.model_dump()


def test_arm_separation_boundary_rejected_no_out(tmp_path, capsys):
    out = tmp_path / 'new.json'
    code, cap = run('move-arm', ['--instance', str(HIGH), '--arm', 'R_M2', '--x', '9.6', '--y', '12.2', '--out', str(out)], capsys)
    assert code == 3
    doc = json.loads(cap.out)
    assert doc['status'] == 'REJECTED' and {r['code'] for r in doc['reasons']} == {'ARM_SEPARATION'}
    assert not out.exists()


def test_unknown_arm_exit_3(tmp_path, capsys):
    out = tmp_path / 'new.json'
    code, cap = run('move-arm', ['--instance', str(HIGH), '--arm', 'NOPE', '--x', '1', '--y', '1', '--out', str(out)], capsys)
    assert code == 3 and not out.exists()
    assert json.loads(cap.out)['reasons'][0]['code'] == 'UNKNOWN_ARM'


def test_out_same_as_instance_rejected(tmp_path, capsys):
    inp = tmp_path / 'in.yaml'
    shutil.copy(HIGH, inp)
    h = sha(inp)
    code, _ = run('move-arm', ['--instance', str(inp), '--arm', 'R_M2', '--x', '9.7', '--y', '12.2', '--out', str(inp)], capsys)
    assert code != 0 and sha(inp) == h


def test_move_machine_exit_3_on_violating_instance(tmp_path, capsys):
    bad = apply_candidate(load_instance(HIGH), LayoutCandidate(id='x', arm_positions={'R_M2': [9.6, 12.2]}))
    inp = tmp_path / 'bad.json'
    inp.write_text(json.dumps(bad.model_dump(mode='json')))
    out = tmp_path / 'new.json'
    code, cap = run('move-machine', ['--instance', str(inp), '--machine', 'M3', '--x', '17.5', '--y', '14.0', '--out', str(out)], capsys)
    assert code == 3 and not out.exists()
    assert 'ARM_SEPARATION' in {r['code'] for r in json.loads(cap.out)['reasons']}
