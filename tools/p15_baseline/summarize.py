"""Resumen regenerable de la línea base P15 (solo biblioteca estándar).

Uso: python tools/p15_baseline/summarize.py --runs RUNS.jsonl --out DIR
Escribe DIR/summary.csv, DIR/curves.csv y DIR/summary.md. Salida determinista.
"""
import argparse
import collections
import csv
import json
import statistics
from pathlib import Path

SUMMARY_HEADER = ['instance_path', 'budget_seconds', 'runs', 'executable_runs', 'status_counts',
                  'first_valid_wall_seconds_median', 'makespan_best', 'makespan_median', 'makespan_worst',
                  'best_bound', 'bound_method', 'gap_best', 'budget_used_units_median', 'budget_limit_units',
                  'peak_rss_kib_max']
CURVES_HEADER = ['run_id', 'instance_path', 'seed', 'budget_seconds', 'point', 'wall_seconds', 'makespan']


def _int(v):
    return '' if v is None else str(int(v))


def _med(vals, nd):
    return f'{statistics.median(vals):.{nd}f}' if vals else ''


def load_rows(path):
    with open(path, encoding='utf-8') as fh:
        return [json.loads(line) for line in fh if line.strip()]


def summary_rows(rows):
    cases = collections.defaultdict(list)
    for r in rows:
        cases[(r['instance_path'], int(r['budget_wall_seconds']))].append(r)
    out = []
    for (path, budget) in sorted(cases):
        rs = cases[(path, budget)]
        ex = [r for r in rs if r['executable'] is True]
        mk = [r['makespan'] for r in ex if r['makespan'] is not None]
        fv = [r['first_valid_wall_seconds'] for r in ex if r['first_valid_wall_seconds'] is not None]
        bounds = [r['best_bound'] for r in rs if r['best_bound'] is not None]
        bb = max(bounds) if bounds else None
        methods = sorted({r['bound_method'] for r in rs if r['best_bound'] is not None
                          and r['best_bound'] == bb and r['bound_method'] is not None})
        mbest = min(mk) if mk else None
        gap = f'{(mbest - bb) / mbest:.4f}' if (mbest is not None and bb is not None) else ''
        used = [r['budget_used_units'] for r in rs if r['budget_used_units'] is not None]
        limits = sorted({_int(r['budget_limit_units']) for r in rs if r['budget_limit_units'] is not None})
        rss = [r['peak_rss_kib'] for r in rs if r['peak_rss_kib'] is not None]
        counts = collections.Counter(r['status'] for r in rs)
        out.append([path, str(budget), str(len(rs)), str(len(ex)),
                    ';'.join(f'{s}={n}' for s, n in sorted(counts.items())),
                    _med(fv, 3), _int(mbest), _med(mk, 3), _int(max(mk) if mk else None),
                    _int(bb), ';'.join(methods), gap, _med(used, 3), ';'.join(limits),
                    _int(max(rss) if rss else None)])
    return out


def curve_rows(rows):
    out = []
    for r in rows:
        for i, p in enumerate(r.get('curve') or []):
            out.append([r['run_id'], r['instance_path'], str(int(r['seed'])), str(int(r['budget_wall_seconds'])),
                        str(i), str(p['wall_seconds']), str(int(p['makespan']))])
    return out


def write_csv(path, header, body):
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(body)


def md_table(header, body):
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '|'.join(['---'] * len(header)) + '|']
    lines += ['| ' + ' | '.join(c if c != '' else '-' for c in row) + ' |' for row in body]
    return lines


def render_md(body):
    idx = {h: i for i, h in enumerate(SUMMARY_HEADER)}

    def pick(names):
        return [[row[idx[n]] for n in names] for row in body]
    lines = ['# Línea base P15: resumen por caso (instancia × presupuesto)', '',
             'Generado por `tools/p15_baseline/summarize.py` a partir de `runs.jsonl`. Las tres magnitudes '
             '(primer plan válido, mejor plan, cota) van en columnas separadas y no se combinan. '
             '«Mejor» significa mejor plan encontrado, no demostrado.', '',
             '## Primer plan válido — PARED (no reproducible)', '']
    lines += md_table(['instancia', 'presupuesto_s', 'ejecuciones', 'executable', 'estados',
                       'primer_valido_pared_s (mediana)'],
                      pick(['instance_path', 'budget_seconds', 'runs', 'executable_runs', 'status_counts',
                            'first_valid_wall_seconds_median']))
    lines += ['', '## Mejor plan encontrado (makespan)', '']
    lines += md_table(['instancia', 'presupuesto_s', 'mejor', 'mediana', 'peor'],
                      pick(['instance_path', 'budget_seconds', 'makespan_best', 'makespan_median',
                            'makespan_worst']))
    lines += ['', '## Cota y brecha (gap_best = (mejor − cota)/mejor, con la cota nombrada)', '']
    lines += md_table(['instancia', 'presupuesto_s', 'cota', 'método de la cota', 'gap_best'],
                      pick(['instance_path', 'budget_seconds', 'best_bound', 'bound_method', 'gap_best']))
    lines += ['', '## Consumo determinista (reproducible) y memoria', '']
    lines += md_table(['instancia', 'presupuesto_s', 'budget_used_units (mediana)', 'budget_limit_units',
                       'peak_rss_kib (máx.)'],
                      pick(['instance_path', 'budget_seconds', 'budget_used_units_median',
                            'budget_limit_units', 'peak_rss_kib_max']))
    lines += ['', 'Las curvas de mejora (PARED, no reproducibles) están en `curves.csv`.', '']
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--runs', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    rows = load_rows(args.runs)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    body = summary_rows(rows)
    write_csv(out / 'summary.csv', SUMMARY_HEADER, body)
    write_csv(out / 'curves.csv', CURVES_HEADER, curve_rows(rows))
    with open(out / 'summary.md', 'w', newline='', encoding='utf-8') as fh:
        fh.write(render_md(body))


if __name__ == '__main__':
    main()
