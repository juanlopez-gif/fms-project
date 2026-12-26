"""fms move-machine: exit codes, JSON output and --out handling."""
import hashlib
import json
import shutil
from pathlib import Path

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.layout.move import move_machine

ROOT = Path(__file__).resolve().parents[2]
HIGH = ROOT / 'instances/stress/two_alviks_high_load.yaml'


def run(args, capsys):
    code = main(['--root', str(ROOT), 'move-machine', *args])
    return code, capsys.readouterr()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_accepted_writes_out_equal_to_api(tmp_path, capsys):
    out = tmp_path / 'new.json'
    code, cap = run(['--instance', str(HIGH), '--machine', 'M3', '--x', '17.5', '--y', '14.0', '--out', str(out)], capsys)
    assert code == 0
    doc = json.loads(cap.out)
    assert doc['status'] == 'ACCEPTED' and doc['reasons'] == []
    expected = move_machine(load_instance(HIGH), 'M3', [17.5, 14.0])['instance']
    assert load_instance(out).model_dump() == expected.model_dump()


def test_rejected_has_no_out(tmp_path, capsys):
    out = tmp_path / 'new.json'
    code, cap = run(['--instance', str(HIGH), '--machine', 'M3', '--x', '19.5', '--y', '13', '--out', str(out)], capsys)
    assert code == 3
    doc = json.loads(cap.out)
    assert doc['status'] == 'REJECTED' and 'ARM_REACH' in {r['code'] for r in doc['reasons']}
    assert not out.exists()


def test_unknown_machine_exit_3(tmp_path, capsys):
    out = tmp_path / 'new.json'
    code, cap = run(['--instance', str(HIGH), '--machine', 'NOPE', '--x', '1', '--y', '1', '--out', str(out)], capsys)
    assert code == 3 and not out.exists()
    assert json.loads(cap.out)['reasons'][0]['code'] == 'UNKNOWN_MACHINE'


def test_out_same_as_instance_rejected(tmp_path, capsys):
    inp = tmp_path / 'in.yaml'
    shutil.copy(HIGH, inp)
    h = sha(inp)
    (tmp_path / 'sub').mkdir()
    for alias in (inp, tmp_path / 'sub' / '..' / 'in.yaml'):
        code, _ = run(['--instance', str(inp), '--machine', 'M3', '--x', '17.5', '--y', '14.0', '--out', str(alias)], capsys)
        assert code != 0
        assert sha(inp) == h
