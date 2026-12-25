"""Comparación caso a caso de la referencia compacta con la línea base P15 (solo biblioteca estándar).

Uso: python tools/p15_reference/compare.py --baseline BASE_SUMMARY.csv --reference REF_SUMMARY.csv --out DIR
Escribe DIR/comparison.csv y DIR/comparison.md. Salida determinista (sin fechas ni rutas absolutas).
Plan, cota y coste se comparan por separado y sin combinarlas.
"""
import argparse
import csv
import sys
from pathlib import Path

HEADER = ['instance_path', 'budget_seconds', 'baseline_status_counts', 'reference_status_counts',
          'baseline_makespan_best', 'reference_makespan_best', 'plan_verdict',
          'baseline_best_bound', 'baseline_bound_method', 'reference_best_bound', 'reference_bound_method',
          'bound_verdict', 'baseline_first_valid_wall_seconds_median',
          'reference_first_valid_wall_seconds_median', 'baseline_peak_rss_kib_max',
          'reference_peak_rss_kib_max']


def read_summary(path):
    with open(path, newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    return rows


def verdict(base, ref, lower_is_better, none_both, ref_none):
    if base == '' and ref == '':
        return none_both
    if ref == '':
        return ref_none
    if base == '':
        return 'REFERENCE_ONLY'
    b, r = int(base), int(ref)
    if b == r:
        return 'EQUAL'
    better = r < b if lower_is_better else r > b
    return 'REFERENCE_BETTER' if better else 'REFERENCE_WORSE'


def compare(base_rows, ref_rows):
    key = lambda r: (r['instance_path'], r['budget_seconds'])
    bd = {key(r): r for r in base_rows}
    rkeys = [key(r) for r in ref_rows]
    if len(bd) != len(base_rows) or len(set(rkeys)) != len(rkeys) or set(rkeys) != set(bd):
        raise SystemExit('error: los resúmenes no tienen exactamente los mismos casos (instance_path, budget_seconds)')
    out = []
    for r in ref_rows:
        b = bd[key(r)]
        out.append([r['instance_path'], r['budget_seconds'], b['status_counts'], r['status_counts'],
                    b['makespan_best'], r['makespan_best'],
                    verdict(b['makespan_best'], r['makespan_best'], True, 'NO_PLAN_BOTH', 'REFERENCE_NO_PLAN'),
                    b['best_bound'], b['bound_method'], r['best_bound'], r['bound_method'],
                    verdict(b['best_bound'], r['best_bound'], False, 'NO_BOUND_BOTH', 'REFERENCE_NO_BOUND'),
                    b['first_valid_wall_seconds_median'], r['first_valid_wall_seconds_median'],
                    b['peak_rss_kib_max'], r['peak_rss_kib_max']])
    return out


def render_md(body):
    ix = {h: i for i, h in enumerate(HEADER)}
    cell = lambda v: v if v != '' else '-'
    lines = ['# Comparación referencia compacta frente a línea base (P15-T09c)', '',
             'Una fila por caso (instancia × presupuesto de pared en segundos). Plan, cota y coste van en',
             'columnas separadas y no se combinan. Plan: menor makespan es mejor. Cota: mayor es mejor.', '',
             'Las cotas de la referencia son la cota dual que informa CP-SAT del modelo conjunto, SIN certificado',
             'verificable con verify-bound: la comparación de cotas es numérica y descriptiva, no una cota demostrada.',
             'El primer plan válido es tiempo de PARED (no reproducible). Los estados se publican tal cual.', '']
    sections = [
        ('Plan (makespan_best)', ['instance_path', 'budget_seconds', 'baseline_status_counts',
                                  'reference_status_counts', 'baseline_makespan_best',
                                  'reference_makespan_best', 'plan_verdict']),
        ('Cota (best_bound)', ['instance_path', 'budget_seconds', 'baseline_best_bound', 'baseline_bound_method',
                               'reference_best_bound', 'reference_bound_method', 'bound_verdict']),
        ('Coste (primer plan válido: PARED, no reproducible; memoria máxima en KiB)',
         ['instance_path', 'budget_seconds', 'baseline_first_valid_wall_seconds_median',
          'reference_first_valid_wall_seconds_median', 'baseline_peak_rss_kib_max',
          'reference_peak_rss_kib_max']),
    ]
    for title, cols in sections:
        lines += [f'## {title}', '', '| ' + ' | '.join(cols) + ' |', '|' + '|'.join(['---'] * len(cols)) + '|']
        for row in body:
            lines.append('| ' + ' | '.join(cell(row[ix[c]]) for c in cols) + ' |')
        lines.append('')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--baseline', required=True)
    ap.add_argument('--reference', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    body = compare(read_summary(a.baseline), read_summary(a.reference))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'comparison.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(body)
    with open(out / 'comparison.md', 'w', newline='', encoding='utf-8') as fh:
        fh.write(render_md(body))
    return 0


if __name__ == '__main__':
    sys.exit(main())
