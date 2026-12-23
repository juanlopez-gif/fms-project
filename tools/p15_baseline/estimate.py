"""P15-T03a: declaración de coste (AGENTS.md §13.3) del protocolo a partir del piloto medido.

Uso (desde la raíz):  python tools/p15_baseline/estimate.py experiments/p15_baseline.yaml PILOT/runs.jsonl

Regla (sin constantes por instancia): la pared de una ejecución (fms solve + fms verify) a presupuesto W se
estima escalando linealmente la del piloto a 30 s con la primera semilla, min(wall_cap(W), pared_30 · W / 30).
Cada tramo dura max(suma de sus ejecuciones / processes, su ejecución más larga); el total es la suma de los
tramos, que se lanzan uno tras otro. El peor caso supone que todas las ejecuciones agotan su wall_cap_seconds. Imprime el bloque `cost` y la relación pared/nominal.
"""
import json
import math
import sys
from pathlib import Path

import yaml

MEMORY_FACTOR = 4  # margen declarado para 1800 s sobre el pico del piloto


def estimate(protocol, rows):
    seeds, procs = protocol['seeds'], protocol['processes']
    pilot = {r['instance_path']: r['wall_seconds'] + (r.get('verify_wall_seconds') or 0.0)
             for r in rows if r['seed'] == seeds[0] and r['budget_wall_seconds'] == 30}
    per, longest = {}, {}
    for b in protocol['budgets']:
        w = b['wall_seconds']
        walls = [min(b['wall_cap_seconds'], pilot[e['path']] * w / 30) for e in protocol['instances']]
        per[w], longest[w] = sum(walls), max(walls)
    n = len(protocol['instances'])
    worst = sum(b['wall_cap_seconds'] for b in protocol['budgets']) * n * len(seeds) / procs
    peak_kib = max(r['peak_rss_kib'] for r in rows if type(r['peak_rss_kib']) is int)
    # a segment lasts at least its longest run (critical path) and at least its total work over `processes`
    seg = lambda w, k: math.ceil(max(per[w] * k / procs, longest[w]))
    segments = [dict(id='b30', runs=n * len(seeds), estimated_seconds=seg(30, len(seeds))),
                dict(id='b300', runs=n * len(seeds), estimated_seconds=seg(300, len(seeds)))]
    segments += [dict(id=f'b1800_s{s}', runs=n, estimated_seconds=seg(1800, 1)) for s in seeds]
    total = sum(s['estimated_seconds'] for s in segments)
    return dict(runs=n * len(seeds) * len(protocol['budgets']), estimated_total_seconds=math.ceil(total),
                worst_case_seconds=math.ceil(worst), peak_memory_mb_per_process=math.ceil(peak_kib / 1024) * MEMORY_FACTOR,
                pilot_peak_rss_mb=math.ceil(peak_kib / 1024), segments=segments)


def wall_per_nominal(rows):
    out = {}
    for r in rows:
        used, ups = r.get('budget_used_units'), r.get('budget_units_per_nominal_second')
        if used and ups:
            out[r['run_id']] = round(r['wall_seconds'] / (used / ups), 3)
    return out


def main(argv):
    protocol = yaml.safe_load(Path(argv[0]).read_text())
    rows = [json.loads(line) for line in Path(argv[1]).read_text().splitlines() if line.strip()]
    print(json.dumps(dict(cost=estimate(protocol, rows), wall_per_nominal=wall_per_nominal(rows)), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
