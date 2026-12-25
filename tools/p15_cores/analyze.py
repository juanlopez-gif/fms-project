"""P15-T11: resumen del reparto de núcleos (solo biblioteca estándar; salida determinista).

Uso: python tools/p15_cores/analyze.py --results results/p15_cores --out DIR
Lee <results>/<brazo>/{main,repeat_s0}/{runs.jsonl,manifest.json} y escribe DIR/summary.json y DIR/summary.md.
"""
import argparse
import datetime
import json
import statistics
import sys
from pathlib import Path

ARMS = {'p1w4': 4, 'p2w2': 2, 'p4w1': 1}  # brazo -> solver_workers
REF = 'p4w1'
TOL = 0.02
KEYS = ('status', 'executable', 'makespan', 'budget_used_units')


def _rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load(results):
    data = {}
    for arm in ARMS:
        got = {}
        for d in ('main', 'repeat_s0'):
            base = results / arm / d
            for n in ('runs.jsonl', 'manifest.json'):
                if not (base / n).is_file():
                    raise FileNotFoundError(f'falta {base / n}')
            got[d] = (_rows(base / 'runs.jsonl'), json.loads((base / 'manifest.json').read_text()))
        data[arm] = got
    return data


def summarize(data):
    ref_rows = {r['run_id']: r for r in data[REF]['main'][0]}
    ref_exec = sum(1 for r in ref_rows.values() if r['executable'])
    arms = {}
    for arm, got in data.items():
        rows, man = got['main']
        wall = int((datetime.datetime.fromisoformat(man['finished'])
                    - datetime.datetime.fromisoformat(man['started'])).total_seconds())
        n = len(rows)
        ex = sum(1 for r in rows if r['executable'])
        counts = {}
        for r in rows:
            counts[r['status']] = counts.get(r['status'], 0) + 1
        peaks = [r['peak_rss_kib'] for r in rows if r.get('peak_rss_kib') is not None]
        by = {r['run_id']: r for r in rows}
        nondet = sorted(r['run_id'] for r in got['repeat_s0'][0]
                        if [r.get(k) for k in KEYS] != [by[r['run_id']].get(k) for k in KEYS])
        rel = [(by[i]['makespan'] - ref_rows[i]['makespan']) / ref_rows[i]['makespan']
               for i in sorted(by) if by[i]['executable'] and i in ref_rows and ref_rows[i]['executable']]
        med = round(statistics.median(rel), 6) if rel else None
        elig = (not nondet) and ex >= ref_exec and (arm == REF or (med is not None and med <= TOL))
        arms[arm] = {
            'processes': man['processes'], 'solver_workers': ARMS[arm], 'rows': n, 'executable': ex,
            'status_counts': counts, 'wall_seconds': wall,
            'evaluations_per_hour': round(n * 3600 / wall, 3) if wall > 0 else None,
            'executable_per_hour': round(ex * 3600 / wall, 3) if wall > 0 else None,
            'peak_rss_kib_max': max(peaks) if peaks else None,
            'memory_upper_kib': man['processes'] * max(peaks) if peaks else None,
            'deterministic': not nondet, 'nondeterministic_runs': nondet, 'pairs': len(rel),
            'median_rel_makespan_vs_ref': med, 'eligible': elig}
    cands = sorted((a for a in ARMS if arms[a]['eligible']),
                   key=lambda a: (-(arms[a]['executable_per_hour'] if arms[a]['executable_per_hour'] is not None
                                    else -1), ARMS[a]))
    rec = cands[0] if cands else None
    verdict = 'INCONCLUSIVE' if rec is None else ('POSITIVE' if rec == REF else 'NEGATIVE')
    return {'arms': arms, 'reference_arm': REF, 'quality_tolerance': TOL, 'recommended': rec,
            'hypothesis': 'H-T11', 'verdict': verdict}


def render_md(s):
    cols = ['processes', 'solver_workers', 'rows', 'executable', 'wall_seconds', 'evaluations_per_hour',
            'executable_per_hour', 'deterministic', 'median_rel_makespan_vs_ref', 'peak_rss_kib_max',
            'memory_upper_kib', 'eligible']
    out = ['# P15-T11: reparto de núcleos (W = 30 s, 4 núcleos)', '',
           'La pared y las tasas por hora NO son reproducibles (máquina compartida, planificación del SO). '
           'Los makespans son «mejor encontrado», nunca óptimos demostrados; la diferencia relativa es '
           f'pareada frente a {s["reference_arm"]} (tolerancia {s["quality_tolerance"]}).', '',
           '| brazo | ' + ' | '.join(cols) + ' |', '|' + '---|' * (len(cols) + 1)]
    for arm, a in s['arms'].items():
        out.append(f'| {arm} | ' + ' | '.join(str(a[c]) for c in cols) + ' |')
    out.append('')
    for arm, a in s['arms'].items():
        out.append(f'- {arm}: status_counts {json.dumps(a["status_counts"], sort_keys=True)}; '
                   f'no deterministas {a["nondeterministic_runs"]}; pares {a["pairs"]}')
    out += ['', f'recommended: {s["recommended"] or "none"}', f'H-T11: {s["verdict"]}', '']
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--results', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        s = summarize(load(args.results))
    except (OSError, ValueError, KeyError) as e:
        print(f'analyze.py: {e}', file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'summary.json').write_text(json.dumps(s, indent=1, sort_keys=True) + '\n')
    (args.out / 'summary.md').write_text(render_md(s))
    return 0


if __name__ == '__main__':
    sys.exit(main())
