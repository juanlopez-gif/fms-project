"""P13-T08: evaluación emparejada S0–S3 sobre las mismas realizaciones de perturbación (driver versionado).

Uso (cwd = raíz del árbol, sin state/):
  run_evaluation.py --python PY --out DIR --work WORK [--jobs N]

Diseño congelado (contrato P13-T08): 3 instancias × 2 perfiles de retraso × 4 estrategias × (semillas 0..8 con
repeat=1 + semilla 0 con repeat=2) = 240 ejecuciones. Un plan nominal por instancia (`fms solve --profile
spatial-portfolio --portfolio-strategy portfolio`), compartido por las 4 estrategias y todas las semillas.
Cada ejecución corre en un subproceso `PY` con PYTHONPATH=<árbol>/src y se guarda en
WORK/<commit>/<instancia>__<perfil>__<semilla>__<estrategia>__<repeat>.json; las ya guardadas (TIMEOUT y
errores incluidos) no se repiten. Al completar las 240 escribe DIR/manifest.json.
Solo stdlib. No modifica src/, instances/ ni las estrategias.
"""
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCHEMA = 'p13-evaluation-v1'
DRIVER = 'tools/p13_evaluation/run_evaluation.py'
INSTANCES = {'cell': 'instances/demo/cell.yaml', 'expanded': 'instances/demo/expanded.yaml',
             'portable_cell': 'instances/perturbations/portable_cell.json'}
STRATEGIES = ['S0', 'S1', 'S2', 'S3']


def _uniform(a, b):
    return {'distribution': 'uniform', 'minimum': a, 'maximum': b}


PROFILES = {
    'delay_low': {'process': _uniform(0, 2), 'handling': _uniform(0, 1), 'transport': _uniform(0, 1)},
    'delay_high': {'process': _uniform(0, 5), 'handling': _uniform(0, 2), 'transport': _uniform(0, 3)},
}
SEEDS = list(range(9))
REPEAT_SEED = 0
MAX_PARALLEL = 6
PER_RUN_TIMEOUT = 1800
DESIGN = {'instances': INSTANCES, 'strategies': STRATEGIES, 'profiles': PROFILES, 'seeds': SEEDS,
          'repeat_seed': REPEAT_SEED, 'realization_key': 'job_sequence', 's1_max_seconds': 120.0,
          'max_events': 100000, 'code_snapshot': None,
          'nominal_solve_args': ['solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio'],
          'per_run_timeout_seconds': PER_RUN_TIMEOUT, 'max_parallel': MAX_PARALLEL,
          'h1_instances': ['cell', 'expanded'], 'h1_min_paired': 18}
PLAN_EXCLUDED = ('metadata', 'runtime', 'build_runtime', 'code_snapshot', 'data_project_snapshot')

# Subproceso de una ejecución: argv = árbol, instancia, plan, estrategia, config JSON. Imprime una línea JSON.
WORKER = r'''
import hashlib, json, sys
tree = sys.argv[1]
import fms
assert fms.__file__.startswith(tree + '/src/'), fms.__file__
from fms.cli import load_instance
from fms.simulation.strategies import run_strategy
instance = load_instance(sys.argv[2])
with open(sys.argv[3]) as fh:
    plan = json.load(fh)
strategy, config = sys.argv[4], json.loads(sys.argv[5])
out = {'error': None}
try:
    r = run_strategy(instance, plan, config, strategy, max_seconds=120.0, max_events=100000, code_snapshot=None)
    m = r['strategy_metrics']
    body = {'status': r['status'], 'executable': bool(r.get('executable', False)),
            'strategy_metrics': m, 'events': r['actual_trace']['events']}
    if strategy in ('S0', 'S2'):
        st = 0.0
    elif strategy == 'S1':
        st = None
    else:
        st = round(sum(x['budget']['deterministic_time'] for x in r['replans'] if x.get('budget')), 6)
    out.update(status=r['status'], executable=bool(r.get('executable', False)), makespan=m['makespan'],
               completion_delay_sum=m['completion_delay']['sum'], completion_delay_max=m['completion_delay']['max'],
               reconciliations=m['reconciliations'], replanifications=m['stability']['replanifications'],
               start_changes=m['stability']['start_changes'], abs_start_shift=m['stability']['abs_start_shift'],
               solver_deterministic_time=st,
               run_digest=hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
except Exception as exc:  # registrada tal cual, sin reinterpretar
    out['error'] = f'{type(exc).__name__}: {exc}'
print(json.dumps(out))
'''
METRIC_KEYS = ('status', 'executable', 'makespan', 'completion_delay_sum', 'completion_delay_max', 'reconciliations',
               'replanifications', 'start_changes', 'abs_start_shift', 'solver_deterministic_time', 'run_digest')
USAGE = 'uso: run_evaluation.py --python PY --out DIR --work WORK [--jobs N]'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canon_sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def config_for(profile, seed):
    return dict(PROFILES[profile], seed=seed, realization_key='job_sequence')


def schedule_digest(plan):
    return canon_sha({k: v for k, v in plan.items() if k not in PLAN_EXCLUDED})


def parse_args(argv):
    opts = {'--python': None, '--out': None, '--work': None, '--jobs': str(MAX_PARALLEL)}
    argv = list(argv)
    while argv:
        tok = argv.pop(0)
        if tok not in opts or not argv:
            sys.exit(f'{USAGE} ({tok})')
        opts[tok] = argv.pop(0)
    if not (opts['--python'] and opts['--out'] and opts['--work']):
        sys.exit(USAGE)
    if not opts['--jobs'].isdigit() or not 1 <= int(opts['--jobs']) <= MAX_PARALLEL:
        sys.exit(f'--jobs debe estar entre 1 y {MAX_PARALLEL}')
    return opts['--python'], Path(opts['--out']), Path(opts['--work']), int(opts['--jobs'])


def design_units():
    units = [(i, p, s, st, 1) for i in INSTANCES for p in PROFILES for s in SEEDS for st in STRATEGIES]
    units += [(i, p, REPEAT_SEED, st, 2) for i in INSTANCES for p in PROFILES for st in STRATEGIES]
    assert len(units) == 240
    return units


def unit_name(unit):
    return '__'.join(str(x) for x in unit) + '.json'


def write_json(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, sort_keys=True) + '\n')
    tmp.replace(path)


def nominal(tree, python, env, work, name):
    """Plan nominal de una instancia (resuelto una vez y guardado en WORK)."""
    out = work / 'nominal' / name
    plan_path = out / 'plan.json'
    if not plan_path.is_file():
        cmd = [python, '-m', 'fms.cli', '--root', str(tree), *DESIGN['nominal_solve_args'],
               '--instance', str(tree / INSTANCES[name]), '--out', str(out)]
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True)
        if proc.returncode != 0 or not plan_path.is_file():
            sys.exit(f'solve nominal {name} falló (exit {proc.returncode}): {proc.stderr[-500:]}')
        print(f'[nominal] {name} {time.perf_counter() - t0:.1f}s', flush=True)
    plan = json.loads(plan_path.read_text())
    if plan.get('status') not in ('OPTIMAL', 'FEASIBLE'):
        sys.exit(f'plan nominal de {name} con estado {plan.get("status")}: parar (condición de parada)')
    entry = dict(path=INSTANCES[name], sha256=sha256(tree / INSTANCES[name]), nominal_status=plan['status'],
                 nominal_makespan=plan['objective'], nominal_schedule_digest=schedule_digest(plan))
    return entry, plan_path


def run_unit(tree, python, env, work, plan_paths, unit):
    inst, prof, seed, strategy, repeat = unit
    cfg = config_for(prof, seed)
    rec = dict(instance=inst, profile=prof, seed=seed, strategy=strategy, repeat=repeat, config_sha256=canon_sha(cfg),
               **{k: None for k in METRIC_KEYS}, wall_seconds=None, timed_out=False, error=None)
    rec['executable'] = False
    cmd = [python, '-c', WORKER, str(tree), str(tree / INSTANCES[inst]), str(plan_paths[inst]), strategy,
           json.dumps(cfg, sort_keys=True)]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=PER_RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        rec.update(timed_out=True, error='per-run timeout', wall_seconds=round(time.perf_counter() - t0, 3))
        return rec
    rec['wall_seconds'] = round(time.perf_counter() - t0, 3)
    lines = proc.stdout.strip().splitlines()
    try:
        res = json.loads(lines[-1]) if proc.returncode == 0 and lines else None
    except ValueError:
        res = None
    if res is None:
        rec['error'] = f'WorkerExit: exit {proc.returncode}: {proc.stderr.strip()[-300:]}'
    elif res['error'] is not None:
        rec['error'] = res['error']
    else:
        rec.update({k: res[k] for k in METRIC_KEYS})
    return rec


def stat(values):
    if not values:
        return {'mean': None, 'median': None}
    return {'mean': round(statistics.fmean(values), 3), 'median': statistics.median(values)}


def summarize(runs):
    idx = {(r['instance'], r['profile'], r['seed'], r['strategy'], r['repeat']): r for r in runs}
    summary = {}
    for inst in INSTANCES:
        summary[inst] = {}
        for prof in PROFILES:
            counts, mk, dl, rep = {}, {}, {}, {}
            paired = [s for s in SEEDS if all(idx[(inst, prof, s, st, 1)]['executable'] for st in STRATEGIES)]
            for st in STRATEGIES:
                c = {}
                for s in SEEDS:
                    key = idx[(inst, prof, s, st, 1)]['status'] or 'null'
                    c[key] = c.get(key, 0) + 1
                counts[st] = dict(sorted(c.items()))
                mk[st] = stat([idx[(inst, prof, s, st, 1)]['makespan'] for s in paired])
                dl[st] = stat([idx[(inst, prof, s, st, 1)]['completion_delay_sum'] for s in paired])
                a, b = idx[(inst, prof, REPEAT_SEED, st, 1)], idx[(inst, prof, REPEAT_SEED, st, 2)]
                if a['run_digest'] is None or b['run_digest'] is None or 'TIMEOUT' in (a['status'], b['status']):
                    rep[st] = None
                else:
                    rep[st] = a['run_digest'] == b['run_digest']
            summary[inst][prof] = {'status_counts': counts, 'paired_seeds': paired, 'makespan': mk,
                                   'completion_delay_sum': dl, 'reproducible': rep}
    return summary


def hypothesis_h1(runs):
    """H1: S3 menor makespan que S1 en la mayoría de las realizaciones de las demos (regla congelada)."""
    idx = {(r['instance'], r['profile'], r['seed'], r['strategy'], r['repeat']): r for r in runs}
    paired = s3b = s1b = ties = 0
    for inst in DESIGN['h1_instances']:
        for prof in PROFILES:
            for s in SEEDS:
                a, b = idx[(inst, prof, s, 'S1', 1)], idx[(inst, prof, s, 'S3', 1)]
                if not (a['executable'] and b['executable']):
                    continue
                paired += 1
                if b['makespan'] < a['makespan']:
                    s3b += 1
                elif a['makespan'] < b['makespan']:
                    s1b += 1
                else:
                    ties += 1
    if paired < DESIGN['h1_min_paired']:
        verdict = 'INCONCLUSIVE'
    elif 2 * s3b > paired:
        verdict = 'POSITIVE'
    else:
        verdict = 'NEGATIVE'
    return {'instances': DESIGN['h1_instances'], 'realizations': len(DESIGN['h1_instances']) * len(PROFILES) * len(SEEDS),
            'paired': paired, 's3_better': s3b, 's1_better': s1b, 'ties': ties, 'verdict': verdict}


def main():
    python, out, work_root, jobs = parse_args(sys.argv[1:])
    tree = Path.cwd().resolve()
    if (tree / 'state').exists():
        sys.exit('abortando: el árbol contiene state/')
    git = lambda *a: subprocess.run(['git', *a], cwd=tree, capture_output=True, text=True)  # noqa: E731
    commit = git('rev-parse', 'HEAD').stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        sys.exit('no se pudo obtener git rev-parse HEAD')
    dirty = git('status', '--porcelain', '--', 'src', 'instances', 'tools/p13_evaluation', 'requirements.lock')
    if dirty.returncode != 0 or dirty.stdout.strip():
        sys.exit('src/instances/tools/p13_evaluation/requirements.lock con cambios sin commitear: abortando')
    work_root = work_root.resolve()
    if work_root.is_relative_to(tree) and not work_root.is_relative_to(tree / 'artifacts'):
        sys.exit('WORK debe estar fuera del repositorio o bajo artifacts/')
    env = dict(os.environ, PYTHONPATH=str(tree / 'src'))
    probe = subprocess.run([python, '-c', 'import fms,ortools,sys;print(fms.__file__);print(ortools.__version__);'
                            'print(sys.version.split()[0])'], cwd=tree, env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        sys.exit(f'no se pudo importar fms/ortools con {python}: {probe.stderr[-300:]}')
    fms_file, ortools_version, python_version = probe.stdout.split()
    if (tree / 'src') not in Path(fms_file).resolve().parents:
        sys.exit(f'fms se importa fuera de {tree}/src: {fms_file}')

    work = work_root / commit
    (work / 'nominal').mkdir(parents=True, exist_ok=True)
    instances, plan_paths = {}, {}
    for name in INSTANCES:
        instances[name], plan_paths[name] = nominal(tree, python, env, work, name)

    units = design_units()
    pending = [u for u in units if not (work / unit_name(u)).is_file()]
    # Primero lo más caro (S3/S1 de las demos) para equilibrar la carga de los procesos.
    cost = {'S3': 0, 'S1': 1, 'S2': 2, 'S0': 3}
    pending.sort(key=lambda u: (u[0] == 'portable_cell', u[0] != 'expanded', cost[u[3]]))
    print(f'[campaña] commit {commit[:12]}: {len(units) - len(pending)} guardadas, {len(pending)} pendientes, '
          f'{jobs} procesos', flush=True)
    lock, done = threading.Lock(), [0]

    def task(unit):
        rec = run_unit(tree, python, env, work, plan_paths, unit)
        write_json(work / unit_name(unit), rec)
        with lock:
            done[0] += 1
            print(f'[{done[0]}/{len(pending)}] {unit_name(unit)[:-5]} status={rec["status"]} '
                  f'makespan={rec["makespan"]} wall={rec["wall_seconds"]}s error={rec["error"]}', flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for fut in [pool.submit(task, u) for u in pending]:
            fut.result()

    runs = [json.loads((work / unit_name(u)).read_text()) for u in units]
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    files = {str(f.relative_to(out)): sha256(f) for f in sorted(out.rglob('*')) if f.is_file() and f.name != 'manifest.json'}
    manifest = dict(schema=SCHEMA, commit=commit, driver=DRIVER, driver_sha256=sha256(tree / DRIVER),
                    requirements_lock_sha256=sha256(tree / 'requirements.lock'), ortools=ortools_version,
                    python=python_version, design=DESIGN, instances=instances, runs=runs, summary=summarize(runs),
                    h1=hypothesis_h1(runs), files=files)
    (out / 'manifest.json').write_text(json.dumps(manifest, sort_keys=True) + '\n')
    print(f'[manifiesto] {out / "manifest.json"}  H1={manifest["h1"]}', flush=True)


if __name__ == '__main__':
    main()
