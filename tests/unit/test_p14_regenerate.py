"""Tests de tools/p14_analysis/regenerate.py (P14-T08)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "p14_analysis" / "regenerate.py"
CAMP = ROOT / "results" / "p14_campaign"


def _run(out, *extra):
    r = subprocess.run([sys.executable, str(SCRIPT), str(out), *extra],
                       capture_output=True, text=True, cwd=str(out.parent))
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "{}"
    return r, json.loads(last) if last.startswith("{") else {}


def _copy(tmp_path):
    c = tmp_path / "camp"
    shutil.copytree(CAMP, c)
    return c


def test_clean_case(tmp_path):
    r, j = _run(tmp_path / "out")
    assert r.returncode == 0, r.stderr
    assert j["all_match"] is True


def test_altered_table(tmp_path):
    c = _copy(tmp_path)
    with open(c / "static" / "tables" / "summary.md", "a") as f:
        f.write("\nx\n")
    r, j = _run(tmp_path / "out", "--campaign", str(c))
    assert r.returncode == 1
    assert j["all_match"] is False
    assert "tables/summary.md" in j["tramos"]["static"]["mismatches"]


def test_altered_analysis(tmp_path):
    c = _copy(tmp_path)
    with open(c / "analysis" / "effects.md", "a") as f:
        f.write("\nx\n")
    r, j = _run(tmp_path / "out", "--campaign", str(c))
    assert r.returncode == 1
    assert "effects.md" in j["analysis"]["mismatches"]


def test_out_dir_not_empty(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "x").write_text("a")
    r, _ = _run(out)
    assert r.returncode == 2
    assert [p.name for p in out.iterdir()] == ["x"]
