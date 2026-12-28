"""P17-T06a: runner de la campaña emparejada de políticas de operación (protocolo experiments/p17_policies.yaml).

Uso (cwd = raíz del árbol; el fms usado es el de <árbol>/src):
  python tools/p17_policies/run.py [--protocol P] [--work WORK] [--out MANIFEST] [--processes N] [--python PY]
                                   [--pilot] [--instances PATH,...]

Unidad = (instancia, perturbación, semilla de realización, configuración); nominal solo con la semilla 0.
* Plan nominal: `fms solve --profile spatial-portfolio --portfolio-strategy portfolio` una vez por instancia, en
  WORK/<src>/nominal/<instancia>/ (presupuesto determinista por defecto); sha256 de los bytes de plan.json.
* Cada unidad corre en un subproceso PY (PYTHONPATH=<árbol>/src, sesión propia) con el tope de pared
  timeout_seconds del protocolo; al superarlo se mata el grupo y la fila queda TIMEOUT. Hasta N a la vez.
* La fila de cada unidad se guarda en WORK/<src>/rows/<unidad>.json y el recibo completo (gzip) en
  WORK/<src>/receipts/. Reanudable: una fila guardada con la misma clave de entrada (unit_key: instancia, plan,
  config, configuración, tope, max_events, runner) no se repite (TIMEOUT y ERROR incluidos).
* Al final escribe MANIFEST (una fila por línea): schema, protocol_sha256, commit, python, ortools, rows, ...
<src> = id del árbol git de src/ en HEAD (identidad del código medido). WORK debe estar fuera del repositorio o
bajo artifacts/. src/, instances/ y tools/p17_policies/ deben estar sin cambios sin commitear.
Estados tal cual del recibo; el runner solo añade TIMEOUT, ERROR y NO_NOMINAL_PLAN. Solo stdlib (+ PyYAML, que es
dependencia de fms, para leer el protocolo) y el paquete fms del árbol. No modifica src/ ni las estrategias.
"""
import argparse
import gzip
import hashlib
import json
import os
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCHEMA = 'p17-policies-v1'
RUNNER = 'tools/p17_policies/run.py'
PILOT_INSTANCES = ('instances/demo/cell_d05.yaml', 'instances/stress/two_alviks_high_load.yaml')
PILOT_REALIZATIONS = (('nominal', 0), ('delay_high', 0))
NO_PLAN = 'NO_NOMINAL_PLAN'
# Sonda del intérprete de los subprocesos: fms del árbol, versiones y content_hash de las instancias.
PROBE = ('import fms, json, ortools, sys; from fms.cli import load_instance; print(json.dumps([fms.__file__, '
         'ortools.__version__, sys.version.split()[0], [load_instance(p).content_hash() for p in sys.argv[1:]]]))')
COST_ORDER = {'S3': 0, 'S1': 1, 'S2': 2, 'S0': 3}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def canon_sha(obj):
    return sha256_bytes(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode())


# ---------------------------------------------------------------------------------------------------------------
# Ejecución de una unidad (en proceso; la usan el subproceso trabajador y los tests).
# ---------------------------------------------------------------------------------------------------------------

def unit_config(perturbation, seed):
    """config efectivo de una unidad: el de la perturbación con seed = semilla de realización."""
    return dict(perturbation.get('config') or {}, seed=seed)


def _receipt(instance, plan, configuration, config, max_events):
    from fms.simulation.strategies import S1_WORK_BUDGET, run_strategy, strategy_metrics
    strategy = configuration['strategy']
    if strategy == 'S1':
        from fms.simulation.controller import run
        receipt = run(instance, config, max_seconds=10., max_events=max_events, code_snapshot=None,
                      work_budget=S1_WORK_BUDGET, pick_policy=configuration.get('pick_policy', 'oldest_request'),
                      vehicle_policy=configuration.get('vehicle_policy', 'nearest_free'))
        receipt['strategy'] = 'S1'
        # S1 decide sin plan; el plan nominal solo es la referencia de strategy_metrics (como run_strategy).
        receipt['strategy_metrics'] = strategy_metrics('S1', receipt, plan) if plan is not None else None
        return receipt
    kw = {} if configuration.get('replan') is None else dict(replan=dict(configuration['replan']))
    return run_strategy(instance, plan, config, strategy, max_events=max_events, **kw)


def _trace_makespan(events):
    ends = [ev['timestamp'] for ev in events if ev['type'] == 'END' and ev['action'].get('type') == 'D_sink']
    return max(ends) if ends else None


def run_digest(receipt):
    body = {'status': receipt['status'], 'executable': bool(receipt.get('executable', False)),
            'strategy_metrics': receipt.get('strategy_metrics'), 'events': receipt['actual_trace']['events']}
    return canon_sha(body)


def _completeness():
    """tools/p13_evaluation/completeness.py del mismo árbol (regla de completitud D-04, run_verdict)."""
    here = str(Path(__file__).resolve().parents[2] / 'tools' / 'p13_evaluation')
    if here not in sys.path:
        sys.path.insert(0, here)
    import completeness
    assert completeness.__file__.startswith(here + os.sep), completeness.__file__
    return completeness


def judge(instance, plan, configuration, receipt):
    """Campos de la fila juzgados sobre el recibo con los comprobadores independientes."""
    from fms.validation.operation_metrics import operation_metrics
    from fms.validation.perturbations import verify_execution
    completeness = _completeness()
    out = dict(status=receipt['status'], verify_exit_code=None, notes=[])
    bundle = receipt.get('bundle')
    if isinstance(bundle, dict):
        try:
            out['verify_exit_code'] = 0 if verify_execution(instance, bundle).get('executable') is True else 1
        except Exception as exc:  # el comprobador no acepta lo que no puede leer
            out['verify_exit_code'] = 1
            out['notes'].append(f'verify_execution: {type(exc).__name__}: {exc}'[:300])
    out['executable'] = receipt['status'] == 'FEASIBLE' and out['verify_exit_code'] == 0
    try:
        complete, reason = completeness.run_verdict(instance, None, receipt)
    except Exception as exc:  # error del comprobador: no completa (como completeness.evaluate)
        complete, reason = False, 'error: ' + repr(exc)[:200]
    out.update(complete=complete is True, complete_reason=reason)
    sm = receipt.get('strategy_metrics')
    events = receipt['actual_trace']['events']
    makespan = sm['makespan'] if sm is not None else _trace_makespan(events)
    out['makespan'] = int(makespan) if out['executable'] and makespan is not None else None
    if out['executable'] and out['makespan'] is None:
        out['notes'].append('executable without makespan')
    try:
        out['operation_metrics'] = operation_metrics(instance, receipt['actual_trace'],
                                                     None if configuration['strategy'] == 'S1' else plan,
                                                     receipt.get('replans'))
    except Exception as exc:  # traza incompleta (p. ej. START sin END en una parada): sin métricas
        out['operation_metrics'] = None
        out['notes'].append(f'operation_metrics: {type(exc).__name__}: {exc}'[:300])
    out.update(policies=receipt.get('policies'), replan_config=receipt.get('replan_config'), strategy_metrics=sm,
               run_digest=run_digest(receipt))
    return out


def execute_unit(instance, plan, configuration, config, max_events=100000):
    """Ejecuta una configuración sobre una realización; devuelve (recibo, campos juzgados de la fila)."""
    receipt = _receipt(instance, plan, configuration, config, max_events)
    receipt = json.loads(json.dumps(receipt))  # el recibo tal como se guarda (JSON)
    return receipt, judge(instance, plan, configuration, receipt)


def worker(spec_path):
    """Subproceso: ejecuta la unidad de spec_path y escribe su resultado (y el recibo) de forma atómica."""
    import resource
    spec = json.loads(Path(spec_path).read_text())
    tree = spec['tree']
    import fms
    assert fms.__file__.startswith(os.path.join(tree, 'src') + os.sep), fms.__file__
    assert _completeness().__file__.startswith(os.path.join(tree, 'tools', 'p13_evaluation') + os.sep)
    from fms.cli import load_instance
    instance = load_instance(spec['instance_file'])
    plan = json.loads(Path(spec['plan_file']).read_text()) if spec['plan_file'] else None
    res = {'error': None}
    try:
        receipt, fields = execute_unit(instance, plan, spec['configuration'], spec['config'], spec['max_events'])
        tmp = spec['receipt_file'] + '.tmp'
        with gzip.open(tmp, 'wt') as fh:
            json.dump(receipt, fh, sort_keys=True)
        os.replace(tmp, spec['receipt_file'])
        res.update(fields)
    except Exception as exc:  # registrada tal cual, sin reinterpretar
        res['error'] = f'{type(exc).__name__}: {exc}'[:500]
    res['peak_rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    tmp = spec['result_file'] + '.tmp'
    Path(tmp).write_text(json.dumps(res, sort_keys=True))
    os.replace(tmp, spec['result_file'])


# ---------------------------------------------------------------------------------------------------------------
# Orquestación (proceso padre: solo stdlib + PyYAML).
# ---------------------------------------------------------------------------------------------------------------

def load_protocol(path):
    import yaml
    raw = Path(path).read_bytes()
    return yaml.safe_load(raw), sha256_bytes(raw)


def design_units(protocol, pilot=False, only=None):
    """Unidades en el orden del protocolo: instancia, perturbación, semilla, configuración."""
    perts = {p['id']: p for p in protocol['perturbations']}
    reals = [(p['id'], s) for p in protocol['perturbations']
             for s in ([protocol['realization_seeds'][0]] if p['id'] == 'nominal' else protocol['realization_seeds'])]
    units = []
    for inst in protocol['instances']:
        path = inst['path']
        if (pilot and path not in PILOT_INSTANCES) or (only and path not in only):
            continue
        for pid, seed in reals:
            if pilot and (pid, seed) not in PILOT_REALIZATIONS:
                continue
            for conf in protocol['configurations']:
                units.append(dict(instance=path, perturbation=pid, realization_seed=seed, configuration=conf['id'],
                                  conf=conf, config=unit_config(perts[pid], seed)))
    return units


def unit_name(u):
    stem = Path(u['instance']).stem
    return f"{stem}__{u['perturbation']}__{u['realization_seed']}__{u['configuration']}"


def nominal_plan(tree, python, env, work, protocol, inst):
    """Plan nominal de una instancia (resuelto una vez y guardado en WORK); devuelve su entrada de manifiesto."""
    np_ = protocol['nominal_plan']
    out = work / 'nominal' / Path(inst['path']).stem
    plan_file, meta_file = out / 'plan.json', out / 'nominal.json'
    if not meta_file.is_file():
        cmd = [python, '-m', 'fms.cli', '--root', str(tree), 'solve', '--profile', np_['profile'],
               '--portfolio-strategy', np_['portfolio_strategy'], '--instance', str(tree / inst['path']),
               '--out', str(out)]
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True)
        wall = round(time.perf_counter() - t0, 3)
        plan = json.loads(plan_file.read_text()) if plan_file.is_file() else None
        status = plan.get('status') if isinstance(plan, dict) else None
        usable = proc.returncode == 0 and status in ('OPTIMAL', 'FEASIBLE')
        meta = dict(solve_exit=proc.returncode, solve_wall_seconds=wall, plan_status=status, usable=usable,
                    plan_sha256=sha256_bytes(plan_file.read_bytes()) if usable else None,
                    plan_objective=plan.get('objective') if usable else None,
                    stderr_tail=proc.stderr[-300:] if not usable else '')
        out.mkdir(parents=True, exist_ok=True)
        meta_file.write_text(json.dumps(meta, sort_keys=True))
        print(f"[nominal] {inst['path']} exit={proc.returncode} status={status} {wall}s", flush=True)
    meta = json.loads(meta_file.read_text())
    if meta['usable'] and sha256_bytes(plan_file.read_bytes()) != meta['plan_sha256']:
        sys.exit(f"plan nominal de {inst['path']} cambiado en la caché: abortando")
    return dict(meta, path=inst['path'], content_hash=inst['content_hash']), (plan_file if meta['usable'] else None)


def unit_key(u, plan_sha, timeout, max_events, runner_sha):
    return canon_sha(dict(instance=u['instance'], configuration=u['conf'], config=u['config'], plan_sha256=plan_sha,
                          timeout_seconds=timeout, max_events=max_events, runner_sha256=runner_sha))


def base_row(u, plan_sha, key):
    return dict(instance=u['instance'], perturbation=u['perturbation'], realization_seed=u['realization_seed'],
                configuration=u['configuration'], strategy=u['conf']['strategy'], config=u['config'],
                plan_sha256=plan_sha, unit_key=key, status=None, executable=False, verify_exit_code=None,
                complete=False, complete_reason=None, makespan=None, operation_metrics=None, policies=None,
                replan_config=None, strategy_metrics=None, run_digest=None, wall_seconds=None, peak_rss_kib=None,
                error=None, notes=[])


def run_unit(tree, python, env, work, u, plan_file, plan_sha, key, timeout, max_events):
    row = base_row(u, plan_sha, key)
    name = unit_name(u)
    if u['conf']['strategy'] != 'S1' and plan_file is None:
        row.update(status=NO_PLAN, run_digest=canon_sha({'status': NO_PLAN}), wall_seconds=0.0)
        return row
    spec = dict(tree=str(tree), instance_file=str(tree / u['instance']),
                plan_file=str(plan_file) if plan_file is not None else None, configuration=u['conf'],
                config=u['config'], max_events=max_events, receipt_file=str(work / 'receipts' / f'{name}.json.gz'),
                result_file=str(work / 'tmp' / f'{name}.result.json'))
    spec_file = work / 'tmp' / f'{name}.spec.json'
    spec_file.write_text(json.dumps(spec, sort_keys=True))
    Path(spec['result_file']).unlink(missing_ok=True)
    t0 = time.perf_counter()
    proc = subprocess.Popen([python, str(tree / RUNNER), '--worker', str(spec_file)], cwd=work, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        _, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        row.update(status='TIMEOUT', wall_seconds=round(time.perf_counter() - t0, 3),
                   run_digest=canon_sha({'status': 'TIMEOUT'}), error=f'wall timeout {timeout} s')
        return row
    row['wall_seconds'] = round(time.perf_counter() - t0, 3)
    result_file = Path(spec['result_file'])
    res = json.loads(result_file.read_text()) if result_file.is_file() else None
    if res is None:
        row.update(status='ERROR', run_digest=canon_sha({'status': 'ERROR'}),
                   error=f'WorkerExit: exit {proc.returncode}: {err.strip()[-300:]}')
    elif res['error'] is not None:
        row.update(status='ERROR', run_digest=canon_sha({'status': 'ERROR'}), error=res['error'],
                   peak_rss_kib=res['peak_rss_kib'])
    else:
        row.update({k: res[k] for k in ('status', 'executable', 'verify_exit_code', 'complete', 'complete_reason',
                                        'makespan', 'operation_metrics', 'policies', 'replan_config',
                                        'strategy_metrics', 'run_digest', 'peak_rss_kib', 'notes')})
    result_file.unlink(missing_ok=True)
    spec_file.unlink(missing_ok=True)
    return row


def write_manifest(path, head, rows):
    """JSON válido con una fila por línea (diff legible)."""
    lines = ['{']
    for k in sorted(head):
        lines.append(f'  {json.dumps(k)}: {json.dumps(head[k], sort_keys=True, ensure_ascii=False)},')
    lines.append('  "rows": [')
    for i, r in enumerate(rows):
        lines.append('    ' + json.dumps(r, sort_keys=True, ensure_ascii=False) + (',' if i < len(rows) - 1 else ''))
    lines += ['  ]', '}']
    tmp = Path(str(path) + '.tmp')
    tmp.write_text('\n'.join(lines) + '\n')
    tmp.replace(path)


def git(tree, *args):
    return subprocess.run(['git', *args], cwd=tree, capture_output=True, text=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--protocol', default='experiments/p17_policies.yaml')
    ap.add_argument('--work', default='artifacts/p17_policies')
    ap.add_argument('--out', default=None, help='manifiesto (por defecto WORK/<src>/manifest.json)')
    ap.add_argument('--processes', type=int, default=None, help='por defecto cost.processes del protocolo')
    ap.add_argument('--python', default=sys.executable)
    ap.add_argument('--pilot', action='store_true', help='solo las 32 unidades del piloto P17-T06a')
    ap.add_argument('--instances', default=None, help='limitar a estas instancias (paths del protocolo, con comas)')
    ap.add_argument('--worker', default=None, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.worker:
        return worker(args.worker)

    tree = Path.cwd().resolve()
    if (tree / 'state').exists():
        sys.exit('abortando: el árbol contiene state/')
    commit = git(tree, 'rev-parse', 'HEAD').stdout.strip()
    src_tree = git(tree, 'rev-parse', 'HEAD:src').stdout.strip()
    if len(commit) != 40 or len(src_tree) != 40:
        sys.exit('no se pudo obtener el commit / el árbol de src')
    dirty = git(tree, 'status', '--porcelain', '--', 'src', 'instances', 'tools/p17_policies', 'tools/p13_evaluation')
    if dirty.returncode != 0 or dirty.stdout.strip():
        sys.exit('src/, instances/ o tools/ del runner con cambios sin commitear: abortando')
    protocol, protocol_sha = load_protocol(tree / args.protocol)
    if protocol.get('protocol_id') != 'p17_policies':
        sys.exit('protocolo inesperado')
    timeout, max_events = protocol['timeout_seconds'], protocol['max_events']
    processes = args.processes or protocol['cost']['processes']
    if not 1 <= processes <= 6:
        sys.exit('--processes debe estar entre 1 y 6')
    work_root = (tree / args.work).resolve() if not os.path.isabs(args.work) else Path(args.work).resolve()
    if work_root.is_relative_to(tree) and not work_root.is_relative_to(tree / 'artifacts'):
        sys.exit('WORK debe estar fuera del repositorio o bajo artifacts/')
    env = dict(os.environ, PYTHONPATH=str(tree / 'src'))
    probe = subprocess.run([args.python, '-c', PROBE, *[str(tree / i['path']) for i in protocol['instances']]],
                           cwd=tree, env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        sys.exit(f'no se pudo importar fms/ortools con {args.python}: {probe.stderr[-300:]}')
    fms_file, ortools_version, python_version, hashes = json.loads(probe.stdout)
    for inst, actual in zip(protocol['instances'], hashes):
        if actual != inst['content_hash']:
            sys.exit(f"content_hash de {inst['path']} ({actual}) no coincide con el protocolo")
    if (tree / 'src') not in Path(fms_file).resolve().parents:
        sys.exit(f'fms se importa fuera de {tree}/src: {fms_file}')
    runner_sha = sha256_bytes((tree / RUNNER).read_bytes())

    work = work_root / src_tree
    for d in ('nominal', 'rows', 'receipts', 'tmp'):
        (work / d).mkdir(parents=True, exist_ok=True)
    only = set(args.instances.split(',')) if args.instances else None
    units = design_units(protocol, pilot=args.pilot, only=only)
    nominal, plans = {}, {}
    for inst in protocol['instances']:
        if any(u['instance'] == inst['path'] for u in units):
            nominal[inst['path']], plans[inst['path']] = nominal_plan(tree, args.python, env, work, protocol, inst)

    keys, pending = {}, []
    for u in units:
        plan_sha = nominal[u['instance']]['plan_sha256']
        keys[unit_name(u)] = (plan_sha, unit_key(u, plan_sha, timeout, max_events, runner_sha))
        f = work / 'rows' / f'{unit_name(u)}.json'
        if not (f.is_file() and json.loads(f.read_text()).get('unit_key') == keys[unit_name(u)][1]):
            pending.append(u)
    # Primero lo más caro (instancia de carga alta, S3, S1) para equilibrar los procesos.
    pending.sort(key=lambda u: (u['instance'] != PILOT_INSTANCES[1], COST_ORDER[u['conf']['strategy']]))
    print(f'[campaña] commit {commit[:12]} src {src_tree[:12]}: {len(units) - len(pending)} guardadas, '
          f'{len(pending)} pendientes, {processes} procesos', flush=True)
    lock, done = threading.Lock(), [0]

    def task(u):
        plan_sha, key = keys[unit_name(u)]
        row = run_unit(tree, args.python, env, work, u, plans[u['instance']], plan_sha, key, timeout, max_events)
        f = work / 'rows' / f'{unit_name(u)}.json'
        tmp = Path(str(f) + '.tmp')
        tmp.write_text(json.dumps(row, sort_keys=True))
        tmp.replace(f)
        with lock:
            done[0] += 1
            print(f"[{done[0]}/{len(pending)}] {unit_name(u)} status={row['status']} exec={row['executable']} "
                  f"makespan={row['makespan']} wall={row['wall_seconds']}s rss={row['peak_rss_kib']}", flush=True)

    with ThreadPoolExecutor(max_workers=processes) as pool:
        for fut in [pool.submit(task, u) for u in pending]:
            fut.result()

    rows = [json.loads((work / 'rows' / f'{unit_name(u)}.json').read_text()) for u in units]
    out = Path(args.out).resolve() if args.out else work / 'manifest.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    head = dict(schema=SCHEMA, protocol=args.protocol, protocol_sha256=protocol_sha, commit=commit, src_tree=src_tree,
                runner=RUNNER, runner_sha256=runner_sha, python=python_version, ortools=ortools_version,
                timeout_seconds=timeout, max_events=max_events, pilot=args.pilot,
                instances=[nominal[p] for p in sorted(nominal, key=[i['path'] for i in protocol['instances']].index)],
                units=len(units))
    write_manifest(out, head, rows)
    counts = {}
    for r in rows:
        counts[r['status']] = counts.get(r['status'], 0) + 1
    print(f'[manifiesto] {out} filas={len(rows)} estados={dict(sorted(counts.items()))}', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
