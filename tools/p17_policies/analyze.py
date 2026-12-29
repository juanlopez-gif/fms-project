"""Análisis emparejado de la campaña de políticas de operación (P17-T06c).

Uso: python tools/p17_policies/analyze.py --manifest MANIFIESTO --out DIR

Solo biblioteca estándar. Escribe DIR/counts.csv, DIR/pairs.csv, DIR/effects.json y DIR/analysis.md con las reglas
congeladas de experiments/p17_policies.yaml (analysis). Salida determinista: sin fechas ni rutas absolutas.
"""
import argparse
import csv
import hashlib
import json
import os
import random
import statistics
import sys

CONFIGS = ['S1_oldest_nearest', 'S1_oldest_earliest', 'S1_blocking_nearest', 'S1_blocking_earliest',
           'S0', 'S2', 'S3_event', 'S3_periodic']
PERTS = ['nominal', 'delay_low', 'delay_high']
STATUSES = ['FEASIBLE', 'DEADLOCK', 'TIMEOUT', 'ERROR', 'UNKNOWN', 'NO_NOMINAL_PLAN']
METRICS = ['makespan', 'dock_wait', 'machine_blocked', 'empty_trips', 'mission_changes', 'decision_time']
COUNTS_HEADER = ['instance', 'configuration', 'runs', 'executable', 'complete'] + STATUSES + ['other']
PAIRS_HEADER = ['comparison', 'instance', 'perturbation', 'realization_seed', 'a_configuration',
                'b_configuration', 'a_status', 'b_status', 'both_executable'] + ['d_' + m for m in METRICS]
COMPARISONS = [
    ('H17-1', [('S1_oldest_nearest', 'S1_blocking_nearest'), ('S1_oldest_earliest', 'S1_blocking_earliest')],
     PERTS, 'machine_blocked'),
    ('H17-2', [('S1_oldest_nearest', 'S1_oldest_earliest'), ('S1_blocking_nearest', 'S1_blocking_earliest')],
     PERTS, 'makespan'),
    ('H17-3', [('S0', 'S3_event')], ['delay_low', 'delay_high'], 'makespan'),
]
DESCRIPTIONS = {
    'H17-1': 'blocking_buffer_first − oldest_request en S1 (ambos vehículos)',
    'H17-2': 'earliest_completion − nearest_free en S1 (ambas recogidas)',
    'H17-3': 'S3_event − S0 con perturbaciones',
}
MIN_PAIRS = 10
RESAMPLES = 10000
RNG_SEED = 17
INNER = {'dock_wait': 'total', 'machine_blocked': 'total', 'empty_trips': 'time',
         'mission_changes': 'total', 'decision_time': 'ticks'}


def metric(row, name):
    if row['executable'] is not True:
        return None
    if name == 'makespan':
        return row['makespan']
    om = row.get('operation_metrics')
    if om is None or om.get(name) is None:
        return None
    return om[name][INNER[name]]


def bootstrap(d):
    rng = random.Random(RNG_SEED)
    n = len(d)
    meds = sorted(statistics.median([d[rng.randrange(n)] for _ in range(n)]) for _ in range(RESAMPLES))
    return meds[250], meds[9749]


def verdict(n, lo, hi):
    if n >= MIN_PAIRS and hi < 0:
        return 'POSITIVE'
    if n >= MIN_PAIRS and lo > 0:
        return 'NEGATIVE'
    return 'INCONCLUSIVE'


def build(man):
    insts = [i['path'] for i in man['instances']]
    idx = {}
    for r in man['rows']:
        k = (r['instance'], r['perturbation'], r['realization_seed'], r['configuration'])
        if k in idx:
            raise SystemExit('fila duplicada: %s' % (k,))
        idx[k] = r
    counts = [COUNTS_HEADER]
    for inst in insts:
        for c in CONFIGS:
            rs = [r for r in man['rows'] if r['instance'] == inst and r['configuration'] == c]
            st = [sum(1 for r in rs if r['status'] == s) for s in STATUSES]
            counts.append([inst, c, str(len(rs)), str(sum(1 for r in rs if r['executable'] is True)),
                           str(sum(1 for r in rs if r['complete'] is True))] + [str(x) for x in st]
                          + [str(len(rs) - sum(st))])
    pairs = [PAIRS_HEADER]
    effects = {}
    for cid, abs_, perts, prim in COMPARISONS:
        diffs = {m: [] for m in METRICS}
        units = both = 0
        for inst in insts:
            for p in perts:
                for s in ([0] if p == 'nominal' else range(10)):
                    for a, b in abs_:
                        ra, rb = idx.get((inst, p, s, a)), idx.get((inst, p, s, b))
                        if ra is None or rb is None:
                            raise SystemExit('fila ausente: %s' % ((inst, p, s, a if ra is None else b),))
                        units += 1
                        be = ra['executable'] is True and rb['executable'] is True
                        both += be
                        line = [cid, inst, p, str(s), a, b, ra['status'], rb['status'], 'true' if be else 'false']
                        for m in METRICS:
                            va, vb = metric(ra, m), metric(rb, m)
                            if be and va is not None and vb is not None:
                                diffs[m].append(vb - va)
                                line.append(str(vb - va))
                            else:
                                line.append('')
                        pairs.append(line)
        ms = {}
        for m in METRICS:
            d = diffs[m]
            if d:
                lo, hi = bootstrap(d)
                ms[m] = {'n': len(d), 'median': statistics.median(d), 'ci_low': lo, 'ci_high': hi}
            else:
                ms[m] = {'n': 0, 'median': None, 'ci_low': None, 'ci_high': None}
        pm = ms[prim]
        effects[cid] = {'units': units, 'pairs_executable': both, 'lost_pair_rate': (units - both) / units,
                        'primary_metric': prim, 'metrics': ms,
                        'verdict': verdict(pm['n'], pm['ci_low'], pm['ci_high'])}
    return counts, pairs, effects


def fmt(x):
    return 'n/d' if x is None else ('%g' % x)


def render_md(man, sha, counts, effects):
    rows = counts[1:]
    L = ['# Análisis emparejado de la campaña de políticas de operación (P17-T06c)', '']
    L += ['## Procedencia', '',
          '- Commit de la campaña: `%s` (a693548); árbol de `src`: `%s`.' % (man['commit'], man['src_tree']),
          '- Protocolo congelado `%s` (sha256 `%s`), con base_commit c530d0a; runner `%s` (sha256 `%s`).'
          % (man['protocol'], man['protocol_sha256'], man['runner'], man['runner_sha256']),
          '- Manifiesto de la campaña: sha256 `%s`, %d unidades.' % (sha, man['units']),
          '- Python %s, OR-Tools %s, tope de pared por ejecución %d s, max_events %d.'
          % (man['python'], man['ortools'], man['timeout_seconds'], man['max_events']),
          '- Bootstrap pareado percentil de la mediana de B − A: %d remuestras, confianza 0,95, semilla %d, '
          'mínimo %d pares executable.' % (RESAMPLES, RNG_SEED, MIN_PAIRS), '']
    L += ['## Recuentos por configuración', '',
          '| configuración | runs | executable | complete | ' + ' | '.join(STATUSES) + ' | other |',
          '|---|' + '---|' * (4 + len(STATUSES)) ]
    for c in CONFIGS:
        rs = [r for r in rows if r[1] == c]
        tot = [sum(int(r[i]) for r in rs) for i in range(2, len(COUNTS_HEADER))]
        L.append('| %s | %s |' % (c, ' | '.join(str(t) for t in tot)))
    L += ['', '## Recuentos por instancia', '',
          '| instancia | runs | executable | complete | ' + ' | '.join(STATUSES) + ' | other |',
          '|---|' + '---|' * (4 + len(STATUSES))]
    for inst in [i['path'] for i in man['instances']]:
        rs = [r for r in rows if r[0] == inst]
        tot = [sum(int(r[i]) for r in rs) for i in range(2, len(COUNTS_HEADER))]
        L.append('| %s | %s |' % (inst, ' | '.join(str(t) for t in tot)))
    L += ['', 'El detalle por (instancia, configuración) está en `counts.csv`.', '']
    L += ['## Comparaciones emparejadas', '']
    for cid, _, _, prim in COMPARISONS:
        e = effects[cid]
        L += ['### %s — %s' % (cid, DESCRIPTIONS[cid]), '',
              '- Unidades: %d; pares executable: %d; tasa de pares perdidos: %.4f.'
              % (e['units'], e['pairs_executable'], e['lost_pair_rate']),
              '- Métrica primaria: %s.' % prim, '',
              '| métrica | n | mediana | IC95 bajo | IC95 alto |', '|---|---|---|---|---|']
        for m in METRICS:
            x = e['metrics'][m]
            L.append('| %s | %d | %s | %s | %s |' % (m, x['n'], fmt(x['median']), fmt(x['ci_low']),
                                                    fmt(x['ci_high'])))
        L += ['', '%s: %s' % (cid, e['verdict']), '']
    errs = {}
    for r in man['rows']:
        if r['status'] == 'ERROR':
            k = (r['instance'], str(r.get('error')).split('\n')[0][:120])
            errs[k] = errs.get(k, 0) + 1
    L += ['## ERROR publicados tal cual', '', '| instancia | filas | mensaje |', '|---|---|---|']
    for (inst, msg), n in sorted(errs.items()):
        L.append('| %s | %d | `%s` |' % (inst, n, msg.replace('|', '/')))
    L += ['', '## Amenazas a la validez', '',
          '- El piloto se midió en c530d0a y la campaña en a693548, que añade P17-NF1 (el comprobador compara el '
          'yaw módulo 2π); el manifiesto registra commit y `src_tree` (P17-NF1).',
          '- Los TIMEOUT de pared (tope de %d s) pueden deberse a ventanas de carga ajena de la máquina (4 CPU '
          'saturadas por la campaña, más verificación, documentación y suite completa del controlador); las '
          'ventanas están en `docs/tasks/P17-T06b_lanzamiento.md`. No se repiten ni se corrigen.'
          % man['timeout_seconds'],
          '- Los ERROR (84 de `tiny/p1_alternatives` con «TypeError: can only concatenate str (not "NoneType") '
          'to str» y 7 de `expanded_d05` con «IndexError: absl::container_internal::raw_hash_map<>::at»), los '
          'UNKNOWN y los NO_NOMINAL_PLAN se publican tal cual, sin imputar ni reinterpretar (INV-011).',
          '- La mayoría de los pares de S1 se pierden por DEADLOCK/UNKNOWN: solo los pares con ambos lados '
          'executable entran en un tamaño de efecto, y las conclusiones valen para esa submuestra.',
          '- Los veredictos se refieren a lo observado en esta campaña (mejor observado en esta campaña), con el '
          'plan de análisis congelado y sin estadísticos añadidos.', '']
    return '\n'.join(L)


def write_csv(path, table):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows(table)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    with open(args.manifest, 'rb') as f:
        raw = f.read()
    sha = hashlib.sha256(raw).hexdigest()
    man = json.loads(raw.decode('utf-8'))
    counts, pairs, effects = build(man)
    os.makedirs(args.out, exist_ok=True)
    write_csv(os.path.join(args.out, 'counts.csv'), counts)
    write_csv(os.path.join(args.out, 'pairs.csv'), pairs)
    doc = {'schema': 'p17-analysis-v1', 'manifest_sha256': sha,
           'bootstrap': {'resamples': RESAMPLES, 'confidence': 0.95, 'rng_seed': RNG_SEED},
           'comparisons': effects}
    with open(os.path.join(args.out, 'effects.json'), 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write('\n')
    with open(os.path.join(args.out, 'analysis.md'), 'w', encoding='utf-8') as f:
        f.write(render_md(man, sha, counts, effects) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
