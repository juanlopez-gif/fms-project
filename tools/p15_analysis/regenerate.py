"""Regenera con un comando las tablas derivadas de results/p15_* y las compara
byte a byte con lo publicado. Solo biblioteca estándar.

    python tools/p15_analysis/regenerate.py OUT_DIR [--results DIR]

Exit 0 si todo coincide, 1 si algo no coincide, 2 por error de uso.
Nunca escribe en --results.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIRS = ["p15_baseline", "p15_reference", "p15_final", "p15_cores",
        "p15_relaxation_solvers"]
RAW = {"runs.jsonl", "manifest.json"}


def _commands(res: Path, out: Path):
    t = ROOT / "tools"
    cmds = []
    for d in ("p15_baseline", "p15_reference", "p15_final"):
        cmds.append((d, [str(t / "p15_baseline" / "summarize.py"),
                         "--runs", str(res / d / "runs.jsonl"),
                         "--out", str(out / d)]))
    cmds.append(("p15_reference", [
        str(t / "p15_reference" / "compare.py"),
        "--baseline", str(res / "p15_baseline" / "summary.csv"),
        "--reference", str(res / "p15_reference" / "summary.csv"),
        "--out", str(out / "p15_reference")]))
    cmds.append(("p15_final", [
        str(t / "p15_final" / "analyze.py"),
        "--baseline", str(res / "p15_baseline" / "runs.jsonl"),
        "--final", str(res / "p15_final" / "runs.jsonl"),
        "--out", str(out / "p15_final")]))
    cmds.append(("p15_cores", [
        str(t / "p15_cores" / "analyze.py"),
        "--results", str(res / "p15_cores"),
        "--out", str(out / "p15_cores")]))
    cmds.append(("p15_relaxation_solvers", [
        str(t / "p15_relaxation_solvers" / "report.py"),
        "--runs", str(res / "p15_relaxation_solvers" / "runs.jsonl"),
        "--out", str(out / "p15_relaxation_solvers" / "summary.md")]))
    return cmds


def _top_files(d: Path, skip=()):
    if not d.is_dir():
        return set()
    return {p.name for p in d.iterdir() if p.is_file() and p.name not in skip}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out_dir")
    ap.add_argument("--results", default=str(ROOT / "results"))
    args = ap.parse_args(argv)
    out = Path(args.out_dir).resolve()
    res = Path(args.results).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        print(f"OUT_DIR no está vacío o no es un directorio: {out}", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    for d in DIRS:
        (out / d).mkdir(exist_ok=True)

    failed = []
    for d, cmd in _commands(res, out):
        r = subprocess.run([sys.executable, *cmd], cwd=str(ROOT),
                           capture_output=True, text=True)
        if r.returncode != 0:
            failed.append(f"{d}/{Path(cmd[0]).parent.name}/{Path(cmd[0]).name}")
            sys.stderr.write(f"{cmd[0]} salió con {r.returncode}\n{r.stderr[-2000:]}\n")

    mismatches = []
    for d in DIRS:
        pub = _top_files(res / d, RAW)
        gen = _top_files(out / d)
        for name in sorted(pub | gen):
            a, b = out / d / name, res / d / name
            if name not in pub or name not in gen or a.read_bytes() != b.read_bytes():
                mismatches.append(f"{d}/{name}")
    all_match = not mismatches and not failed
    print(json.dumps({"all_match": all_match, "mismatches": mismatches,
                      "script_failures": failed}, sort_keys=True))
    return 0 if all_match else 1


if __name__ == "__main__":
    sys.exit(main())
