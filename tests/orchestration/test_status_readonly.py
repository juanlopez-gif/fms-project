import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from fms.orchestration.schemas import Budget
from fms.orchestration.supervisor import Supervisor

REPO = Path(__file__).resolve().parents[2]


def _env():
    env = {k: v for k, v in os.environ.items() if k not in {"FMS_SOLVER_LEDGERS", "FMS_SOLVER_LEDGER_AUTODETECT"}}
    env["PYTHONPATH"] = str(REPO / "src")
    return env


def _run(args, cwd):
    return subprocess.run([sys.executable, "-m", "fms.cli", *args], cwd=cwd, env=_env(),
                          capture_output=True, text=True)


def _hash(root):
    digest = hashlib.sha256()
    for path in sorted(Path(root).rglob("*")):
        rel = path.relative_to(root).as_posix()
        digest.update(f"{'d' if path.is_dir() else 'f'} {path.stat().st_mode & 0o7777:o} {rel}\n".encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _init(path):
    Supervisor(path, Budget()).initialize()
    return path


def test_status_cli_leaves_state_byte_identical(tmp_path):
    p = _init(tmp_path / "p")
    before = _hash(p)
    r = _run(["--root", str(p), "status"], tmp_path)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert "current_acceptance" in out and out["read_only"] is True
    assert _hash(p) == before
    r = _run(["status"], p)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["read_only"] is True
    assert _hash(p) == before


def test_status_cli_does_not_create_state_dir(tmp_path):
    e = tmp_path / "empty"
    e.mkdir()
    r = _run(["--root", str(e), "status"], tmp_path)
    assert r.returncode == 2
    assert list(e.iterdir()) == []


def test_status_cli_does_not_create_missing_ledger(tmp_path):
    p = _init(tmp_path / "p")
    (p / "state/solver_budget.json").unlink()
    before = _hash(p)
    r = _run(["--root", str(p), "status"], tmp_path)
    assert r.returncode == 0, r.stderr
    assert not (p / "state/solver_budget.json").exists()
    assert _hash(p) == before


def test_status_cli_does_not_import_host_usage(tmp_path):
    p = _init(tmp_path / "p")
    (p / "state/host_session_usage.json").write_text(json.dumps({"sessions_and_turns": {"s1": 3}, "agent_turns_total": 3}))
    lines = len((p / "state/events.jsonl").read_text().splitlines())
    before = _hash(p)
    r = _run(["--root", str(p), "status"], tmp_path)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["resources"]["agent_calls"] == 3
    assert _hash(p) == before
    assert len((p / "state/events.jsonl").read_text().splitlines()) == lines


def test_readonly_verdict_matches_mutating_status(tmp_path):
    a = _init(tmp_path / "a")
    shutil.copytree(a, tmp_path / "b")
    ro = Supervisor(a, Budget()).inspect()
    mut = Supervisor(tmp_path / "b", Budget()).status()
    for key in ("status", "phases", "tasks"):
        assert ro[key] == mut[key]
    strip = lambda v: {k: x for k, x in v.items() if k != "checked_at"}
    assert strip(ro["current_acceptance"]) == strip(mut["current_acceptance"])


def test_orchestrate_status_path_unchanged(tmp_path):
    p = _init(tmp_path / "p")
    (p / "state/host_session_usage.json").write_text(json.dumps({"sessions_and_turns": {"s1": 3}, "agent_turns_total": 3}))
    Supervisor(p, Budget()).status()
    saved = json.loads((p / "state/project_state.json").read_text())
    assert saved["resources"]["agent_calls"] == 3
