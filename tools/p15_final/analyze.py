"""Análisis emparejado de P15-T12 (solo biblioteca estándar; no importa fms).

Uso: python tools/p15_final/analyze.py --baseline BASE_RUNS.jsonl --final FINAL_RUNS.jsonl --out DIR
Escribe DIR/pairs.csv, DIR/effects.json y DIR/analysis.md. Salida determinista.
Plan de análisis congelado en experiments/p15_final.yaml (P15-T12a).
"""
import argparse
import csv
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

RESAMPLES = 10000
CONFIDENCE = 0.95
RNG_SEED = 20261225
LO_IDX, HI_IDX = 250, 9749  # percentiles 2,5 y 97,5 de 10000 estadísticos ordenados
MIN_CASES = 12
HEADER = ['run_id', 'instance_path', 'seed', 'budget_seconds', 'baseline_status', 'final_status',
          'baseline_makespan', 'final_makespan', 'outcome', 'd', 'baseline_bound', 'baseline_bound_method',
          'baseline_gap', 'final_bound', 'final_bound_method', 'final_gap', 'gap_diff',
          'baseline_gap_certified', 'baseline_first_valid_wall_seconds', 'final_first_valid_wall_seconds']


def load(path):
    with open(path, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def makespan(row):
    """Makespan validado de la fila, o None si no hay plan ejecutable."""
    if row.get('executable') is True and row.get('makespan') is not None:
        return row['makespan']
    return None


def key_of(row):
    return (row['instance_path'], int(row['seed']), int(row['budget_wall_seconds']))


def f6(x):
    return '' if x is None else f'{x:.6f}'


def f3(x):
    return '' if x is None else f'{x:.3f}'


def txt(x):
    return '' if x is None else str(x)


def outcome_of(mb, mf):
    if mb is None and mf is None:
        return 'NO_CASE'
    if mb is None:
        return 'WIN'
    if mf is None:
        return 'LOSS'
    if mf < mb:
        return 'WIN'
    if mf > mb:
        return 'LOSS'
    return 'TIE'


def build_pairs(base_rows, final_rows):
    base = {key_of(r): r for r in base_rows}
    final = {key_of(r): r for r in final_rows}
    pairs, missing = [], 0
    for k in sorted(set(base) | set(final), key=lambda k: (k[0], k[2], k[1])):
        b, f = base.get(k), final.get(k)
        if b is None or f is None:
            missing += 1
            continue
        mb, mf = makespan(b), makespan(f)
        bb = b.get('best_bound') if mb is not None else None
        fb = f.get('best_bound') if mf is not None else None
        d = (mb - mf) / mb if mb is not None and mf is not None else None
        gb = (mb - bb) / mb if mb is not None and bb is not None else None
        gf = (mf - fb) / mf if mf is not None and fb is not None else None
        gd = gb - gf if gb is not None and gf is not None else None
        cert = f.get('certified_lower_bound')
        gc = (mb - cert) / mb if mb is not None and cert is not None else None
        p = {'key': k, 'outcome': outcome_of(mb, mf), 'd': d, 'gap_diff': gd, 'mb': mb, 'mf': mf,
             'gb': gb, 'gf': gf, 'gc': gc,
             'fvb': b.get('first_valid_wall_seconds') if mb is not None else None,
             'fvf': f.get('first_valid_wall_seconds') if mf is not None else None,
             'bm': b.get('bound_method') if bb is not None else None,
             'fm': f.get('bound_method') if fb is not None else None}
        p['csv'] = [f['run_id'], k[0], str(k[1]), str(k[2]), txt(b.get('status')), txt(f.get('status')),
                    txt(mb), txt(mf), p['outcome'], f6(d), txt(bb), txt(p['bm']), f6(gb), txt(fb),
                    txt(p['fm']), f6(gf), f6(gd), f6(gc), f3(p['fvb']), f3(p['fvf'])]
        pairs.append(p)
    return pairs, missing


def bootstrap(values, stat):
    """Punto e intervalo [st[250], st[9749]]; rng nuevo por estadístico."""
    if not values:
        return None, [None, None]
    rng = random.Random(RNG_SEED)
    n = len(values)
    st = sorted(stat([values[rng.randrange(n)] for _ in range(n)]) for _ in range(RESAMPLES))
    return round(stat(values), 6), [round(st[LO_IDX], 6), round(st[HI_IDX], 6)]


def proportion(values):
    return sum(values) / len(values)


def verdict_h1(cases, wins, ci_hi):
    if cases < MIN_CASES:
        return 'INCONCLUSIVE'
    if wins * 2 > cases:
        return 'POSITIVE'
    if ci_hi is not None and ci_hi < 0.5:
        return 'NEGATIVE'
    return 'INCONCLUSIVE'


def verdict_h2(n, lo, hi):
    if n < MIN_CASES or lo is None:
        return 'INCONCLUSIVE'
    if lo > 0:
        return 'POSITIVE'
    if hi <= 0:
        return 'NEGATIVE'
    return 'INCONCLUSIVE'


def effects(pairs, missing, base_rows, final_rows):
    w = [p for p in pairs if p['key'][2] == 300]
    cases = [p for p in w if p['outcome'] != 'NO_CASE']
    wins = sum(p['outcome'] == 'WIN' for p in cases)
    prop, prop_ci = bootstrap([1 if p['outcome'] == 'WIN' else 0 for p in cases], proportion)
    dvals = [p['d'] for p in w if p['d'] is not None]
    dmed, dci = bootstrap(dvals, statistics.median)
    gvals = [p['gap_diff'] for p in pairs if p['gap_diff'] is not None]
    gmed, gci = bootstrap(gvals, statistics.median)

    def methods(rows):
        return sorted({r['bound_method'] for r in rows if makespan(r) is not None
                       and r.get('best_bound') is not None and r.get('bound_method') is not None})

    by_budget = {}
    for bud in sorted({p['key'][2] for p in pairs}):
        bp = [p for p in pairs if p['key'][2] == bud]
        gv = [p['gap_diff'] for p in bp if p['gap_diff'] is not None]
        by_budget[str(bud)] = {
            'pairs': len(bp), 'wins': sum(p['outcome'] == 'WIN' for p in bp),
            'losses': sum(p['outcome'] == 'LOSS' for p in bp), 'ties': sum(p['outcome'] == 'TIE' for p in bp),
            'no_case': sum(p['outcome'] == 'NO_CASE' for p in bp),
            'd_median': round(statistics.median([p['d'] for p in bp if p['d'] is not None]), 6)
            if any(p['d'] is not None for p in bp) else None,
            'gap_diff_pairs': len(gv),
            'gap_diff_median': round(statistics.median(gv), 6) if gv else None}
    return {
        'pairs': len(pairs), 'missing_pairs': missing,
        'bootstrap': {'resamples': RESAMPLES, 'confidence': CONFIDENCE, 'rng_seed': RNG_SEED},
        'H15-1': {'budget_seconds': 300, 'cases': len(cases), 'wins': wins,
                  'losses': sum(p['outcome'] == 'LOSS' for p in cases),
                  'ties': sum(p['outcome'] == 'TIE' for p in cases),
                  'win_proportion': prop, 'win_proportion_ci': prop_ci,
                  'd_pairs': len(dvals), 'd_median': dmed, 'd_ci': dci,
                  'verdict': verdict_h1(len(cases), wins, prop_ci[1])},
        'H15-2': {'pairs': len(gvals), 'gap_diff_median': gmed, 'gap_diff_ci': gci,
                  'baseline_bound_methods': methods(base_rows), 'final_bound_methods': methods(final_rows),
                  'verdict': verdict_h2(len(gvals), gci[0], gci[1])},
        'by_budget': by_budget,
    }


def med3(vals):
    return f'{statistics.median(vals):.3f}' if vals else '-'


def med6(vals):
    return f'{statistics.median(vals):.4f}' if vals else '-'


def fmt_ci(ci):
    return '-' if ci[0] is None else f'[{ci[0]}, {ci[1]}]'


def analysis_md(pairs, eff):
    h1, h2 = eff['H15-1'], eff['H15-2']
    L = ['# P15-T12: motor final frente a la línea base (análisis emparejado)', '',
         'Generado por `tools/p15_final/analyze.py` con el plan de análisis congelado en '
         '`experiments/p15_final.yaml`. Cada par es (instancia, semilla, presupuesto). Las tres magnitudes '
         '(primer plan válido, mejor plan, cota y brecha) van por separado y no se combinan. «Mejor» '
         'significa mejor plan encontrado, no demostrado.', '',
         '## Cotas', '',
         f'- Línea base: {", ".join("`" + m + "`" for m in h2["baseline_bound_methods"]) or "-"}. Es una '
         'relajación CP-SAT que no tiene certificado: su brecha es una referencia, no una demostración.',
         f'- Motor final: {", ".join("`" + m + "`" for m in h2["final_bound_methods"]) or "-"}. Solo la cota '
         'del motor final está certificada (P15-T07); `uncertified_lower_bound` no entra en ningún cálculo.',
         '- `gap = (makespan - cota) / makespan` de cada lado con su propia cota; `gap_diff = gap_base - '
         'gap_final`. Las dos cotas son de distinta naturaleza.', '']
    for bud in sorted({p['key'][2] for p in pairs}):
        bp = [p for p in pairs if p['key'][2] == bud]
        L += [f'## Presupuesto {bud} s', '',
              '| instancia | pares | V | D | E | sin caso | primer plan válido PARED (no reproducible) base / final (s, mediana) '
              '| mejor plan base / final (makespan, mediana) | d mediana | gap base / final (mediana) '
              '| gap base con cota certificada (mediana) |',
              '|---|---|---|---|---|---|---|---|---|---|---|']
        byi = defaultdict(list)
        for p in bp:
            byi[p['key'][0]].append(p)
        for inst in sorted(byi):
            ps = byi[inst]
            c = lambda o: sum(p['outcome'] == o for p in ps)
            L.append(
                f'| {inst} | {len(ps)} | {c("WIN")} | {c("LOSS")} | {c("TIE")} | {c("NO_CASE")} '
                f'| {med3([p["fvb"] for p in ps if p["fvb"] is not None])} / '
                f'{med3([p["fvf"] for p in ps if p["fvf"] is not None])} '
                f'| {med3([p["mb"] for p in ps if p["mb"] is not None])} / '
                f'{med3([p["mf"] for p in ps if p["mf"] is not None])} '
                f'| {med6([p["d"] for p in ps if p["d"] is not None])} '
                f'| {med6([p["gb"] for p in ps if p["gb"] is not None])} / '
                f'{med6([p["gf"] for p in ps if p["gf"] is not None])} '
                f'| {med6([p["gc"] for p in ps if p["gc"] is not None])} |')
        L.append('')
    L += ['## Recuento por presupuesto', '',
          '| presupuesto_s | pares | victorias | derrotas | empates | sin caso | d mediana | pares con gap_diff '
          '| gap_diff mediana |', '|---|---|---|---|---|---|---|---|---|']
    for bud, v in eff['by_budget'].items():
        L.append(f'| {bud} | {v["pairs"]} | {v["wins"]} | {v["losses"]} | {v["ties"]} | {v["no_case"]} '
                 f'| {txt(v["d_median"])} | {v["gap_diff_pairs"]} | {txt(v["gap_diff_median"])} |')
    L += ['', f'Pares completos: {eff["pairs"]}; pares incompletos: {eff["missing_pairs"]}.', '',
          '## Tamaños de efecto (bootstrap pareado)', '',
          f'{RESAMPLES} remuestras, confianza {CONFIDENCE}, semilla {RNG_SEED}; intervalo percentil '
          '(posiciones 250 y 9749 de los estadísticos ordenados).', '',
          f'- H15-1 (W = 300 s): casos {h1["cases"]}, victorias {h1["wins"]}, derrotas {h1["losses"]}, '
          f'empates {h1["ties"]}; proporción de victorias {txt(h1["win_proportion"])} '
          f'IC {fmt_ci(h1["win_proportion_ci"])}.',
          f'- d mediana (W = 300 s, {h1["d_pairs"]} pares): {txt(h1["d_median"])} IC {fmt_ci(h1["d_ci"])}.',
          f'- H15-2 (tres presupuestos, {h2["pairs"]} pares con gap en ambos lados): mediana de '
          f'gap_base - gap_final = {txt(h2["gap_diff_median"])} IC {fmt_ci(h2["gap_diff_ci"])}.', '',
          '## Veredictos', '',
          f'- H15-1: {h1["verdict"]} (victorias {h1["wins"]}/{h1["cases"]})',
          f'- H15-2: {h2["verdict"]} ({h2["pairs"]} pares)', '',
          'Reglas: H15-1 POSITIVE si victorias x 2 > casos; si no, NEGATIVE si el extremo superior del IC de la '
          'proporción es < 0,5; INCONCLUSIVE en el resto o con menos de 12 casos. H15-2 POSITIVE si el extremo '
          'inferior del IC de la mediana es > 0; NEGATIVE si el superior es <= 0; INCONCLUSIVE en el resto o con '
          'menos de 12 pares. H15-3 no se decide aquí.', '']
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--baseline', required=True)
    ap.add_argument('--final', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    base_rows, final_rows = load(a.baseline), load(a.final)
    pairs, missing = build_pairs(base_rows, final_rows)
    eff = effects(pairs, missing, base_rows, final_rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'pairs.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(p['csv'] for p in pairs)
    (out / 'effects.json').write_text(json.dumps(eff, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    (out / 'analysis.md').write_text(analysis_md(pairs, eff), encoding='utf-8')


if __name__ == '__main__':
    main()
