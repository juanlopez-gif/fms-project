"""Tests de tools/p15_analysis/regenerate.py (P15-T13)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "p15_analysis" / "regenerate.py"
DIRS = ["p15_baseline", "p15_reference", "p15_final", "p15_cores",
        "p15_relaxation_solvers"]


def _run(out, *extra):
    r = subprocess.run([sys.executable, str(SCRIPT), str(out), *extra],
                       capture_output=True, text=True, cwd=str(out.parent))
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "{}"
    return r, json.loads(last) if last.startswith("{") else {}


def _copy(tmp_path):
    c = tmp_path / "res"
    c.mkdir()
    for d in DIRS:
        shutil.copytree(ROOT / "results" / d, c / d)
    return c


def test_clean_case(tmp_path):
    r, j = _run(tmp_path / "out")
    assert r.returncode == 0, r.stderr
    assert j["all_match"] is True
    assert j["mismatches"] == []


def test_altered_table(tmp_path):
    c = _copy(tmp_path)
    with open(c / "p15_reference" / "comparison.md", "a") as f:
        f.write("\nx\n")
    r, j = _run(tmp_path / "out", "--results", str(c))
    assert r.returncode == 1
    assert j["all_match"] is False
    assert "p15_reference/comparison.md" in j["mismatches"]


def test_missing_published_file(tmp_path):
    c = _copy(tmp_path)
    (c / "p15_cores" / "summary.md").unlink()
    r, j = _run(tmp_path / "out", "--results", str(c))
    assert r.returncode == 1
    assert "p15_cores/summary.md" in j["mismatches"]


def test_extra_published_file(tmp_path):
    c = _copy(tmp_path)
    (c / "p15_final" / "extra.md").write_text("extra\n")
    r, j = _run(tmp_path / "out", "--results", str(c))
    assert r.returncode == 1
    assert "p15_final/extra.md" in j["mismatches"]


def test_out_dir_not_empty(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "x").write_text("a")
    r, _ = _run(out)
    assert r.returncode == 2
    assert [p.name for p in out.iterdir()] == ["x"]
