"""P14-T06: tamaños de efecto con intervalos para H1-H3 de la campaña P14.

Uso (desde la raíz del repo):  python tools/p14_analysis/effects.py [OUT_DIR]
Solo biblioteca estándar; determinista (sin aleatoriedad, fechas ni rutas absolutas).
"""

import csv
import hashlib
import json
import math
import os
import statistics
import sys

STATIC = "results/p14_campaign/static/raw_runs.csv"
SIM = "results/p14_campaign/simulation/sim_runs.csv"
EXT_A = "results/p14_campaign/external_a/external_runs.csv"
EXT_B = "results/p14_campaign/external_b/external_runs.csv"
DEFAULT_OUT = "results/p14_campaign/analysis"
Z = 1.959963984540054
EXTERNAL_BUDGET_S = 120


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def binom_cdf_half(n, m):
    """P(Bin(n, 0.5) <= m), exacta."""
    if m < 0:
        return 0.0
    return sum(math.comb(n, i) for i in range(0, m + 1)) / 2**n


def order_stat_ci(values):
    """IC por estadísticos de orden de la mediana (binomial, 95 % nominal)."""
    x = sorted(values)
    n = len(x)
    k = 0
    for cand in range(1, n + 1):
        if binom_cdf_half(n, cand - 1) <= 0.025:
            k = cand
        else:
            break
    if k < 1:
        return {"estimate": statistics.median(x) if n else None,
                "ci_low": None, "ci_high": None, "ci_coverage_exact": None}
    return {
        "estimate": statistics.median(x),
        "ci_low": x[k - 1],
        "ci_high": x[n - k],
        "ci_coverage_exact": 1 - 2 * binom_cdf_half(n, k - 1),
    }


def wilson(k, n):
    p = k / n
    d = 1 + Z**2 / n
    centro = (p + Z**2 / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2)) / d
    return centro - h, centro + h


def count_status(rows, keyname):
    out = {}
    for r in rows:
        d = out.setdefault(r[keyname], {})
        d[r["status"]] = d.get(r["status"], 0) + 1
    return out


def unique_value(vals, what):
    s = sorted(set(vals))
    if len(s) != 1:
        raise SystemExit("valor no único para %s: %s" % (what, s))
    return s[0]


def h1(raw):
    methods = ("decomposed", "portfolio")
    rows = [r for r in raw if r["method_id"] in methods]
    seeds = sorted({int(r["seed"]) for r in raw})
    insts = sorted({r["instance_path"] for r in rows})
    per, rel = {}, []
    for ip in insts:
        mine = [r for r in rows if r["instance_path"] == ip]
        ok = {m: [float(r["makespan"]) for r in mine
                  if r["method_id"] == m and r["executable"] == "true"]
              for m in methods}
        if not ok["decomposed"] or not ok["portfolio"]:
            continue
        md = statistics.median(ok["decomposed"])
        mp = statistics.median(ok["portfolio"])
        per[ip] = {
            "median_decomposed": md,
            "median_portfolio": mp,
            "rel_diff": (mp - md) / md,
            "status_counts": count_status(mine, "method_id"),
            "budget_seconds": float(unique_value([r["budget_seconds"] for r in mine], "budget_seconds")),
            "budget_iterations": int(unique_value([r["budget_iterations"] for r in mine], "budget_iterations")),
        }
        rel.append(per[ip]["rel_diff"])
    inst = sorted(per)
    k = sum(1 for ip in inst if per[ip]["median_portfolio"] < per[ip]["median_decomposed"])
    lo, hi = wilson(k, len(inst))
    return {
        "instances": inst,
        "n": len(inst),
        "seeds": seeds,
        "per_instance": per,
        "effect": order_stat_ci(rel),
        "wins": {"k": k, "n": len(inst), "proportion": k / len(inst),
                 "wilson_low": lo, "wilson_high": hi},
    }


def h2(sim):
    s0 = {}
    for r in sim:
        if r["strategy"] == "S0" and r["executable"] == "true":
            s0.setdefault((r["instance_path"], r["perturbation_id"]), {})[
                (r["seed"], r["realization_seed"])] = float(r["completion_delay_sum"])
    pairs = []
    for key in sorted(s0):
        strategies = {}
        for strat in ("S1", "S2", "S3"):
            other = {}
            for r in sim:
                if (r["strategy"] == strat and r["executable"] == "true"
                        and (r["instance_path"], r["perturbation_id"]) == key):
                    other[(r["seed"], r["realization_seed"])] = float(r["completion_delay_sum"])
            deltas = [other[sr] - s0[key][sr] for sr in sorted(s0[key]) if sr in other]
            if not deltas:
                continue
            e = order_stat_ci(deltas)
            e.update({
                "n_paired": len(deltas),
                "n_less": sum(1 for d in deltas if d < 0),
                "n_equal": sum(1 for d in deltas if d == 0),
                "n_greater": sum(1 for d in deltas if d > 0),
            })
            strategies[strat] = e
        pairs.append({"instance_path": key[0], "perturbation_id": key[1],
                      "strategies": strategies})
    return {"pairs": pairs}


def h3(ext):
    seeds = sorted({int(r["seed"]) for r in ext})
    insts = sorted({r["instance_id"] for r in ext if r["valid"] == "true"})
    per, diffs = {}, []
    for iid in insts:
        mine = [r for r in ext if r["instance_id"] == iid]
        valid = [r for r in mine if r["valid"] == "true"]
        per[iid] = {
            "median_diff_vs_published": statistics.median([float(r["diff_vs_published"]) for r in valid]),
            "median_gap": statistics.median([float(r["gap"]) for r in valid]),
            "status_counts": {},
        }
        for r in mine:
            sc = per[iid]["status_counts"]
            sc[r["status"]] = sc.get(r["status"], 0) + 1
        diffs.append(per[iid]["median_diff_vs_published"])
    return {"instances": insts, "n": len(insts), "seeds": seeds,
            "per_instance": per, "effect": order_stat_ci(diffs),
            "budget_seconds": EXTERNAL_BUDGET_S}


def fmt(v):
    if v is None:
        return "null"
    if isinstance(v, float):
        return "%.6g" % v
    return str(v)


def render_md(res):
    H1, H2, H3 = res["H1"], res["H2"], res["H3"]
    L = ["# P14-T06: tamaños de efecto (generado por tools/p14_analysis/effects.py)", ""]
    L += ["Método: IC por estadísticos de orden (order_statistic_binomial, 95 % nominal, cobertura exacta "
          "publicada) y Wilson 95 % para proporciones. Descriptivo: no cambia los veredictos.", ""]
    L += ["Entradas (sha256):", ""]
    for p, h in sorted(res["inputs"].items()):
        L.append("- `%s`: `%s`" % (p, h))
    L += ["", "## H1: portfolio vs decomposed (static)", ""]
    L += ["Instancias: %d, las de `static/raw_runs.csv` con filas executable=true en ambos métodos. "
          "Semillas: %s. Presupuesto efectivo: por instancia, igual entre métodos (columnas "
          "budget_seconds y budget_iterations)." % (H1["n"], ", ".join(str(x) for x in H1["seeds"])), ""]
    L += ["| instancia | mediana decomposed | mediana portfolio | rel_diff | estados decomposed | "
          "estados portfolio | presupuesto (s) | presupuesto (iter) |", "|---|---|---|---|---|---|---|---|"]
    for ip in H1["instances"]:
        d = H1["per_instance"][ip]
        sc = d["status_counts"]
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            ip, fmt(d["median_decomposed"]), fmt(d["median_portfolio"]), fmt(d["rel_diff"]),
            json.dumps(sc.get("decomposed", {}), sort_keys=True),
            json.dumps(sc.get("portfolio", {}), sort_keys=True),
            fmt(d["budget_seconds"]), fmt(d["budget_iterations"])))
    e, w = H1["effect"], H1["wins"]
    L += ["", "Efecto global (mediana de rel_diff, n=%d): %s, IC [%s, %s], cobertura exacta %s." % (
        H1["n"], fmt(e["estimate"]), fmt(e["ci_low"]), fmt(e["ci_high"]), fmt(e["ci_coverage_exact"])), ""]
    L += ["Victorias de portfolio: %d/%d = %s, Wilson 95 %% [%s, %s]." % (
        w["k"], w["n"], fmt(w["proportion"]), fmt(w["wilson_low"]), fmt(w["wilson_high"])), ""]
    L += ["## H2: estrategias S1-S3 frente a S0 (simulation)", ""]
    L += ["Pares (instancia, perturbación) con alguna fila S0 executable=true: %d, de "
          "`simulation/sim_runs.csv`. Semillas de plan y realization_seed emparejadas; "
          "δ = completion_delay_sum(S) − completion_delay_sum(S0). Presupuesto: sin solver "
          "(simulación sobre el plan nominal)." % len(H2["pairs"]), ""]
    L += ["| instancia | perturbación | estrategia | n_paired | mediana δ | IC bajo | IC alto | cobertura | "
          "n_less | n_equal | n_greater |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in H2["pairs"]:
        for s in sorted(p["strategies"]):
            d = p["strategies"][s]
            L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                p["instance_path"], p["perturbation_id"], s, d["n_paired"], fmt(d["estimate"]),
                fmt(d["ci_low"]), fmt(d["ci_high"]), fmt(d["ci_coverage_exact"]),
                d["n_less"], d["n_equal"], d["n_greater"]))
    L += ["", "## H3: externo (external_a + external_b)", ""]
    L += ["Instancias: %d (instance_id con filas valid=true). Semillas: %s. Presupuesto efectivo: %d s "
          "por ejecución. La cota del gap es best_bound_seconds (gap = (Cmax − LB)/Cmax)." % (
              H3["n"], ", ".join(str(x) for x in H3["seeds"]), H3["budget_seconds"]), ""]
    L += ["| instancia | mediana diff_vs_published | mediana gap (cota best_bound_seconds) | estados |",
          "|---|---|---|---|"]
    for iid in H3["instances"]:
        d = H3["per_instance"][iid]
        L.append("| %s | %s | %s | %s |" % (iid, fmt(d["median_diff_vs_published"]), fmt(d["median_gap"]),
                                            json.dumps(d["status_counts"], sort_keys=True)))
    e = H3["effect"]
    L += ["", "Efecto global (mediana de las medianas, n=%d): %s, IC [%s, %s], cobertura exacta %s." % (
        H3["n"], fmt(e["estimate"]), fmt(e["ci_low"]), fmt(e["ci_high"]), fmt(e["ci_coverage_exact"])), ""]
    return "\n".join(L)


def main(argv):
    out = argv[1] if len(argv) > 1 else DEFAULT_OUT
    paths = [STATIC, SIM, EXT_A, EXT_B]
    res = {
        "inputs": {p: sha256_file(p) for p in paths},
        "H1": h1(read_csv(STATIC)),
        "H2": h2(read_csv(SIM)),
        "H3": h3(read_csv(EXT_A) + read_csv(EXT_B)),
    }
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "effects.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(res, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    with open(os.path.join(out, "effects.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_md(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
