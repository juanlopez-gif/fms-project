#!/usr/bin/env python3
"""P15-T08: deterministic summary of the relaxation-solver runs (standard library only, no fms import).

Usage:

    python tools/p15_relaxation_solvers/report.py --runs results/p15_relaxation_solvers/runs.jsonl \
        --out results/p15_relaxation_solvers/summary.md \
        [--manifest results/p15_relaxation_solvers/manifest.json --protocol experiments/p15_relaxation_solvers.yaml]

The summary depends only on --runs: the same runs file gives the same bytes. Wall times appear only as
medians rounded to 3 decimals (telemetry, not reproducible across executions). With --manifest it also writes
{"files": {path: sha256}} of the runs, the summary and the protocol (never itself), plus commit,
ortools_version, lock_sha256 (taken from the rows) and the regeneration commands.
"""

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

FAMILIES = ("machine_load", "vehicle_load", "dock_load")
SOLVERS = ("CP_SAT", "SCIP", "HIGHS")


def _order(values, preferred):
    return [v for v in preferred if v in values] + sorted(v for v in values if v not in preferred)


def _fmt(value):
    return "—" if value is None else str(value)


def summarize(rows):
    instances = sorted({r["instance_path"] for r in rows})
    families = _order({r["family"] for r in rows}, FAMILIES)
    solvers = _order({r["solver"] for r in rows}, SOLVERS)
    budgets = sorted({r["budget_wall_seconds"] for r in rows})
    seeds = sorted({r["seed"] for r in rows})
    by = {}
    for r in rows:
        by.setdefault((r["instance_path"], r["family"], r["solver"]), []).append(r)
    out = ["# P15-T08 — Relajación de asignación: CP-SAT, SCIP y HiGHS", "",
           "Generado por `tools/p15_relaxation_solvers/report.py` a partir de `runs.jsonl` (determinista).",
           "OPTIMAL es el óptimo de la RELAJACIÓN, no un óptimo del FMS (INV-011). «Certificado» = OPTIMAL e igual",
           "a la cota T07 de la familia (cubierto por `fms verify-bound`); un valor no certificado no es una cota",
           "publicada ni entra en un gap.", "",
           f"Filas: {len(rows)}. Presupuestos (s): {', '.join(map(str, budgets))}. "
           f"Semillas: {', '.join(map(str, seeds))}.", "",
           "## Calidad de la cota por instancia y familia", "",
           "Valor = objective_ticks [best_bound_ticks] (estados) sobre todos los presupuestos y semillas de cada solver.",
           "", "| Instancia | Familia | Cota T07 | " + " | ".join(solvers) + " | ¿Supera T07? | Certificado |",
           "|---|---|---|" + "---|" * len(solvers) + "---|---|"]
    for inst in instances:
        for fam in families:
            cells, t07s, above, certs = [], set(), False, []
            for s in solvers:
                rs = by.get((inst, fam, s), [])
                for r in rs:
                    t07s.add(r["t07_family_bound_ticks"])
                    certs.append(r["certified"])
                    if r["status"] == "OPTIMAL" and r["objective_ticks"] is not None \
                            and r["t07_family_bound_ticks"] is not None \
                            and r["objective_ticks"] > r["t07_family_bound_ticks"]:
                        above = True
                vals = sorted({f"{_fmt(r['objective_ticks'])} [{_fmt(r['best_bound_ticks'])}]" for r in rs})
                states = sorted({r["status"] for r in rs})
                counts = ", ".join(f"{st}×{sum(1 for r in rs if r['status'] == st)}" for st in states)
                cells.append(f"{' / '.join(vals) or '—'} ({counts})")
            t07 = " / ".join(_fmt(v) for v in sorted(t07s, key=lambda v: (v is None, v)))
            cert = "sí" if certs and all(certs) else ("no" if not any(certs) else "parcial")
            out.append(f"| `{inst}` | {fam} | {t07} | " + " | ".join(cells)
                       + f" | {'sí' if above else 'no'} | {cert} |")
    out += ["", "## Estados por solver y presupuesto", "",
            "| Solver | Presupuesto (s) | Filas | OPTIMAL | FEASIBLE | UNKNOWN | UNSUPPORTED | otros |",
            "|---|---|---|---|---|---|---|---|"]
    for s in solvers:
        for b in budgets:
            rs = [r for r in rows if r["solver"] == s and r["budget_wall_seconds"] == b]
            n = {k: sum(1 for r in rs if r["status"] == k) for k in ("OPTIMAL", "FEASIBLE", "UNKNOWN", "UNSUPPORTED")}
            other = len(rs) - sum(n.values())
            out.append(f"| {s} | {b} | {len(rs)} | {n['OPTIMAL']} | {n['FEASIBLE']} | {n['UNKNOWN']} | "
                       f"{n['UNSUPPORTED']} | {other} |")
    out += ["", "## Tiempo por solver y presupuesto (telemetría de pared, no reproducible)", "",
            "Mediana y máximo de wall_seconds de las filas resueltas (sin UNSUPPORTED), redondeados a 3 decimales.",
            "", "| Solver | Presupuesto (s) | Resoluciones | Mediana (s) | Máximo (s) |", "|---|---|---|---|---|"]
    for s in solvers:
        for b in budgets:
            ws = [r["wall_seconds"] for r in rows if r["solver"] == s and r["budget_wall_seconds"] == b
                  and r["status"] != "UNSUPPORTED"]
            med = f"{statistics.median(ws):.3f}" if ws else "—"
            mx = f"{max(ws):.3f}" if ws else "—"
            out.append(f"| {s} | {b} | {len(ws)} | {med} | {mx} |")
    out += ["", "## Procedencia", ""]
    for k in ("commit", "ortools_version", "lock_sha256"):
        out.append(f"- {k}: {', '.join(sorted({str(r.get(k)) for r in rows}))}")
    seeded = {s: sorted({r["seed_applied"] for r in rows if r["solver"] == s and r["status"] != "UNSUPPORTED"})
              for s in solvers}
    out.append("- seed_applied por solver: " + "; ".join(f"{s}={seeded[s]}" for s in solvers))
    out.append("")
    return "\n".join(out)


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/p15_relaxation_solvers/report.py",
                                     description=__doc__.split("\n\n")[0])
    parser.add_argument("--runs", type=Path, required=True, help="runs JSONL")
    parser.add_argument("--out", type=Path, required=True, help="summary Markdown to write")
    parser.add_argument("--manifest", type=Path, help="also write this manifest JSON")
    parser.add_argument("--protocol", type=Path, help="protocol YAML listed in the manifest")
    args = parser.parse_args(argv)
    rows = [json.loads(line) for line in args.runs.read_text(encoding="utf-8").splitlines() if line.strip()]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(summarize(rows), encoding="utf-8")
    if args.manifest:
        if args.protocol is None:
            raise SystemExit("--manifest needs --protocol")
        files = {p.as_posix(): sha256_file(p) for p in (args.runs, args.out, args.protocol)}
        if args.manifest.as_posix() in files:
            raise SystemExit("the manifest cannot list itself")

        def single(key):
            values = sorted({str(r.get(key)) for r in rows})
            return values[0] if len(values) == 1 else values

        manifest = dict(
            files=files, rows=len(rows), commit=single("commit"), ortools_version=single("ortools_version"),
            lock_sha256=single("lock_sha256"),
            command=[f"PYTHONPATH=src python tools/p15_relaxation_solvers/run.py --protocol {args.protocol.as_posix()}"
                     f" --out {args.runs.as_posix()}",
                     f"python tools/p15_relaxation_solvers/report.py --runs {args.runs.as_posix()} --out "
                     f"{args.out.as_posix()} --manifest {args.manifest.as_posix()} --protocol "
                     f"{args.protocol.as_posix()}"])
        args.manifest.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
