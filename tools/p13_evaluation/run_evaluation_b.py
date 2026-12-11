"""P13-T08b: repetición de la evaluación emparejada S0–S3 con la batería congelada de P13-T08 y recibos guardados.

Uso (cwd = raíz del árbol, sin state/):
  run_evaluation_b.py --python PY --out DIR --work WORK --nominal-dir NOMINAL [--jobs N]

Mismo diseño congelado que P13-T08 (DESIGN, unidades, config, run_digest, summarize y hypothesis_h1 se importan de
run_evaluation.py sin modificarlo). No resuelve planes nominales: lee NOMINAL/<instancia>.json y aborta si su sha256
no es el congelado o si su schedule_digest difiere del manifiesto de P13-T08 (results/p13_evaluation/manifest.json).
Cada ejecución corre en un subproceso PY con PYTHONPATH=<árbol>/src (tope de pared 3600 s), guarda el recibo COMPLETO
de run_strategy en RECEIPTS/<instancia>__<perfil>__<semilla>__<estrategia>__<repeat>.json, con
RECEIPTS = ~/fms_project/artifacts/p13_evaluation_b/<commit>/receipts, y juzga su completitud con
completeness.run_verdict sobre el recibo guardado. La fila de cada unidad se guarda en WORK/<commit>/rows/; las ya
guardadas (TIMEOUT y errores incluidos) no se repiten. Al completar las 240 escribe DIR/manifest.json.
Solo stdlib. No modifica src/, instances/, run_evaluation.py ni completeness.py.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_evaluation as t08  # noqa: E402  (diseño, unidades y reglas congeladas de P13-T08)

SCHEMA = 'p13-evaluation-b-v1'
DRIVER = 'tools/p13_evaluation/run_evaluation_b.py'
T08_MANIFEST = 'results/p13_evaluation/manifest.json'
PER_RUN_TIMEOUT = 3600
FROZEN_PLAN_SHA256 = {
    'cell': 'b4c5795460b5532963e82752aeb01cde7cc8135d431333ea5ba672a2db26f782',
    'expanded': '3acd520883cfbda12606dae912c5400dc8b9c6cf9cc2358fae5c00dd7832f1dc',
    'portable_cell': '240a74ea83dbe86986ff380d22ab1d2c2057313a19217caeadd28de0248ce252',
}
USAGE = 'uso: run_evaluation_b.py --python PY --out DIR --work WORK --nominal-dir NOMINAL [--jobs N]'

# Subproceso de una ejecución: argv = árbol, instancia, plan, estrategia, config JSON, recibo. Imprime una línea JSON.
# run_digest: la MISMA fórmula del WORKER de P13-T08, aplicada al recibo guardado (releído del disco).
WORKER = r'''
import hashlib, json, os, sys
tree = sys.argv[1]
sys.path.insert(0, tree + '/tools/p13_evaluation')
import fms
assert fms.__file__.startswith(tree + '/src/'), fms.__file__
from fms.cli import load_instance
from fms.simulation.strategies import run_strategy
import completeness
assert completeness.__file__.startswith(tree + '/tools/p13_evaluation/'), completeness.__file__
instance = load_instance(sys.argv[2])
with open(sys.argv[3]) as fh:
    plan = json.load(fh)
strategy, config, receipt_path = sys.argv[4], json.loads(sys.argv[5]), sys.argv[6]
out = {'error': None}
try:
    r = run_strategy(instance, plan, config, strategy, max_seconds=120.0, max_events=100000, code_snapshot=None)
    tmp = receipt_path + '.tmp'
    with open(tmp, 'w') as fh:
        json.dump(json.loads(json.dumps(r)), fh, sort_keys=True)
    os.replace(tmp, receipt_path)
    with open(receipt_path, 'rb') as fh:
        raw = fh.read()
    r = json.loads(raw)
    m = r['strategy_metrics']
    body = {'status': r['status'], 'executable': bool(r.get('executable', False)),
            'strategy_metrics': m, 'events': r['actual_trace']['events']}
    if strategy in ('S0', 'S2'):
        st = 0.0
    elif strategy == 'S1':
        st = None
    else:
        st = round(sum(x['budget']['deterministic_time'] for x in r['replans'] if x.get('budget')), 6)
    try:
        complete, reason = completeness.run_verdict(instance, None, r)
    except Exception as exc:  # error del comprobador: no completa (como completeness.evaluate)
        complete, reason = False, 'error: ' + repr(exc)[:200]
    out.update(status=r['status'], executable=bool(r.get('executable', False)), makespan=m['makespan'],
               completion_delay_sum=m['completion_delay']['sum'], completion_delay_max=m['completion_delay']['max'],
               reconciliations=m['reconciliations'], replanifications=m['stability']['replanifications'],
               start_changes=m['stability']['start_changes'], abs_start_shift=m['stability']['abs_start_shift'],
               solver_deterministic_time=st,
               run_digest=hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
               receipt_sha256=hashlib.sha256(raw).hexdigest(), complete=complete is True, complete_reason=reason)
except Exception as exc:  # registrada tal cual, sin reinterpretar
    out['error'] = f'{type(exc).__name__}: {exc}'
print(json.dumps(out))
'''

# Sonda: plan_digest de los planes congelados y S1_WORK_BUDGET del árbol medido.
PROBE = r'''
import json, sys
from fms.validation.spacetime import plan_digest
from fms.simulation.strategies import S1_WORK_BUDGET
print(json.dumps({'s1_work_budget': S1_WORK_BUDGET,
                  'plan_digest': {n: plan_digest(json.load(open(p))) for n, p in json.loads(sys.argv[1]).items()}}))
'''


def parse_args(argv):
    opts = {'--python': None, '--out': None, '--work': None, '--nominal-dir': None, '--jobs': str(t08.MAX_PARALLEL)}
    argv = list(argv)
    while argv:
        tok = argv.pop(0)
        if tok not in opts or not argv:
            sys.exit(f'{USAGE} ({tok})')
        opts[tok] = argv.pop(0)
    if not (opts['--python'] and opts['--out'] and opts['--work'] and opts['--nominal-dir']):
        sys.exit(USAGE)
    if not opts['--jobs'].isdigit() or not 1 <= int(opts['--jobs']) <= t08.MAX_PARALLEL:
        sys.exit(f'--jobs debe estar entre 1 y {t08.MAX_PARALLEL}')
    return (opts['--python'], Path(opts['--out']), Path(opts['--work']), Path(opts['--nominal-dir']),
            int(opts['--jobs']))


def frozen_nominal(tree, nominal_dir, t08_instances, name):
    """Plan nominal congelado de una instancia: sha256 congelado y schedule_digest de P13-T08 (si no, aborta)."""
    plan_path = (nominal_dir / f'{name}.json').resolve()
    if not plan_path.is_file():
        sys.exit(f'falta el plan nominal congelado {plan_path}: parar (condición de parada)')
    plan_sha = t08.sha256(plan_path)
    if plan_sha != FROZEN_PLAN_SHA256[name]:
        sys.exit(f'plan nominal {name}: sha256 {plan_sha} != congelado {FROZEN_PLAN_SHA256[name]}: parar')
    plan = json.loads(plan_path.read_text())
    digest = t08.schedule_digest(plan)
    if digest != t08_instances[name]['nominal_schedule_digest']:
        sys.exit(f'plan nominal {name}: schedule_digest {digest} != P13-T08 '
                 f'{t08_instances[name]["nominal_schedule_digest"]}: parar')
    if plan.get('status') not in ('OPTIMAL', 'FEASIBLE'):
        sys.exit(f'plan nominal de {name} con estado {plan.get("status")}: parar')
    entry = dict(path=t08.INSTANCES[name], sha256=t08.sha256(tree / t08.INSTANCES[name]), nominal_status=plan['status'],
                 nominal_makespan=plan['objective'], nominal_schedule_digest=digest, nominal_plan_sha256=plan_sha)
    return entry, plan_path


def run_unit(tree, python, env, work, receipts, plan_paths, unit):
    inst, prof, seed, strategy, repeat = unit
    cfg = t08.config_for(prof, seed)
    name = t08.unit_name(unit)
    rec = dict(instance=inst, profile=prof, seed=seed, strategy=strategy, repeat=repeat,
               config_sha256=t08.canon_sha(cfg), **{k: None for k in t08.METRIC_KEYS}, wall_seconds=None,
               timed_out=False, error=None, receipt=None, receipt_sha256=None, complete=False, complete_reason=None)
    rec['executable'] = False
    cmd = [python, '-c', WORKER, str(tree), str(tree / t08.INSTANCES[inst]), str(plan_paths[inst]), strategy,
           json.dumps(cfg, sort_keys=True), str(receipts / name)]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=PER_RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        rec.update(timed_out=True, error='per-run timeout', wall_seconds=round(time.perf_counter() - t0, 3),
                   complete_reason='error: per-run timeout')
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
        rec.update({k: res[k] for k in t08.METRIC_KEYS})
        rec.update(receipt=f'receipts/{name}', receipt_sha256=res['receipt_sha256'], complete=res['complete'],
                   complete_reason=res['complete_reason'])
    if rec['error'] is not None:
        rec.update(executable=False, complete=False, complete_reason='error: ' + rec['error'][:200])
    return rec


def completeness_summary(runs):
    out = {}
    for inst in t08.INSTANCES:
        for st in t08.STRATEGIES:
            rows = [r for r in runs if r['instance'] == inst and r['strategy'] == st]
            out.setdefault(inst, {})[st] = {'complete': sum(r['complete'] is True for r in rows), 'total': len(rows)}
    return out


def dump_manifest(manifest):
    """JSON con claves ordenadas: una clave de primer nivel por línea y una fila de runs por línea."""
    parts = []
    for key in sorted(manifest):
        if key == 'runs':
            value = '[\n' + ',\n'.join(json.dumps(r, sort_keys=True) for r in manifest['runs']) + '\n]'
        else:
            value = json.dumps(manifest[key], sort_keys=True)
        parts.append(json.dumps(key) + ': ' + value)
    text = '{\n' + ',\n'.join(parts) + '\n}\n'
    assert json.loads(text) == manifest
    return text


def main():
    python, out, work_root, nominal_dir, jobs = parse_args(sys.argv[1:])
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

    t08_instances = json.loads((tree / T08_MANIFEST).read_text())['instances']
    instances, plan_paths = {}, {}
    for name in t08.INSTANCES:
        instances[name], plan_paths[name] = frozen_nominal(tree, nominal_dir, t08_instances, name)
    probe = subprocess.run([python, '-c', PROBE, json.dumps({n: str(p) for n, p in plan_paths.items()})],
                           cwd=tree, env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        sys.exit(f'sonda plan_digest/S1_WORK_BUDGET falló: {probe.stderr[-300:]}')
    probed = json.loads(probe.stdout.strip().splitlines()[-1])
    for name in t08.INSTANCES:
        instances[name]['nominal_plan_digest'] = probed['plan_digest'][name]

    work = work_root / commit / 'rows'
    receipts = Path.home() / 'fms_project' / 'artifacts' / 'p13_evaluation_b' / commit / 'receipts'
    work.mkdir(parents=True, exist_ok=True)
    receipts.mkdir(parents=True, exist_ok=True)
    units = t08.design_units()
    pending = [u for u in units if not (work / t08.unit_name(u)).is_file()]
    # Primero lo más caro (S3/S1 de las demos) para equilibrar la carga de los procesos.
    cost = {'S3': 0, 'S1': 1, 'S2': 2, 'S0': 3}
    pending.sort(key=lambda u: (u[0] == 'portable_cell', u[0] != 'expanded', cost[u[3]]))
    print(f'[campaña] commit {commit[:12]}: {len(units) - len(pending)} guardadas, {len(pending)} pendientes, '
          f'{jobs} procesos; recibos en {receipts}', flush=True)
    lock, done = threading.Lock(), [0]

    def task(unit):
        rec = run_unit(tree, python, env, work, receipts, plan_paths, unit)
        t08.write_json(work / t08.unit_name(unit), rec)
        with lock:
            done[0] += 1
            print(f'[{done[0]}/{len(pending)}] {t08.unit_name(unit)[:-5]} status={rec["status"]} '
                  f'makespan={rec["makespan"]} complete={rec["complete"]} wall={rec["wall_seconds"]}s '
                  f'error={rec["error"]}', flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for fut in [pool.submit(task, u) for u in pending]:
            fut.result()

    runs = [json.loads((work / t08.unit_name(u)).read_text()) for u in units]
    design = dict(t08.DESIGN, per_run_timeout_seconds=PER_RUN_TIMEOUT, s1_work_budget=probed['s1_work_budget'],
                  nominal_source={n: {'file': f'{n}.json', 'sha256': FROZEN_PLAN_SHA256[n],
                                      'origin': 'planes nominales congelados de P13-T08 '
                                                '(artifacts/p13_evaluation/83d5453…/nominal/<instancia>/plan.json)'}
                                  for n in t08.INSTANCES})
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = dict(schema=SCHEMA, commit=commit, driver=DRIVER, driver_sha256=t08.sha256(tree / DRIVER),
                    requirements_lock_sha256=t08.sha256(tree / 'requirements.lock'), ortools=ortools_version,
                    python=python_version, design=design, receipts_dir=str(receipts), instances=instances, runs=runs,
                    summary=t08.summarize(runs), completeness=completeness_summary(runs),
                    h1=t08.hypothesis_h1(runs))
    (out / 'manifest.json').write_text(dump_manifest(manifest))
    print(f'[manifiesto] {out / "manifest.json"}  completos={manifest["completeness"]}  H1={manifest["h1"]}',
          flush=True)


if __name__ == '__main__':
    main()
