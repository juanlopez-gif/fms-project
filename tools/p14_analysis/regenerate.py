"""Regenera todas las tablas y figuras de la campaña P14 con un comando y las
compara byte a byte con lo publicado. Solo biblioteca estándar.

    python tools/p14_analysis/regenerate.py OUT_DIR [--campaign DIR]

Exit 0 si todo coincide, 1 si algo no coincide, 2 por error de uso.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRAMOS = ["static", "simulation", "external_a", "external_b"]


def _diff(out: Path, pub: Path, skip=()):
    bad = []
    for f in sorted(p for p in out.rglob("*") if p.is_file()):
        rel = f.relative_to(out).as_posix()
        if rel in skip:
            continue
        g = pub / rel
        if not g.is_file() or g.read_bytes() != f.read_bytes():
            bad.append(rel)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out_dir")
    ap.add_argument("--campaign", default=str(ROOT / "results" / "p14_campaign"))
    args = ap.parse_args(argv)
    out = Path(args.out_dir).resolve()
    camp = Path(args.campaign).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        print(f"OUT_DIR no está vacío o no es un directorio: {out}", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)

    tramos = {}
    for t in TRAMOS:
        r = subprocess.run(
            [sys.executable, "-m", "fms.cli", "experiment", "reproduce",
             str(camp / t), "--out", str(out / t)],
            capture_output=True, text=True)
        ok = False
        try:
            ok = json.loads((out / t / "reproduce.json").read_text()).get("all_match") is True
        except (OSError, ValueError, AttributeError):
            pass
        ok = ok and r.returncode == 0
        mism = _diff(out / t, camp / t, skip=("reproduce.json",)) if (out / t).is_dir() else []
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-2000:])
        tramos[t] = {"reproduce_all_match": ok, "mismatches": mism}

    ana_out = out / "analysis"
    r = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "p14_analysis" / "effects.py"), str(ana_out)],
        cwd=str(ROOT), capture_output=True, text=True)
    amis = []
    for name in ("effects.json", "effects.md"):
        a, b = ana_out / name, camp / "analysis" / name
        if not a.is_file() or not b.is_file() or a.read_bytes() != b.read_bytes():
            amis.append(name)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-2000:])
    analysis = {"mismatches": amis, "returncode": r.returncode}

    all_match = (all(v["reproduce_all_match"] and not v["mismatches"] for v in tramos.values())
                 and not amis and r.returncode == 0)
    print(json.dumps({"all_match": all_match, "tramos": tramos, "analysis": analysis},
                     sort_keys=True))
    return 0 if all_match else 1


if __name__ == "__main__":
    sys.exit(main())
