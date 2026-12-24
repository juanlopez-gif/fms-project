"""P15-T03a/P15-T03a2: runner reanudable de la línea base de P15 (protocolo experiments/p15_baseline.yaml).

Uso (desde la raíz del árbol):

    python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out DIR \
        [--budgets 30,300] [--seeds 0] [--instances PATH,...] [--processes N] [--root TREE] [--pid-file F]

Por cada (instancia, semilla, presupuesto) seleccionados ejecuta, en subproceso y con el fms DEL ÁRBOL
(PYTHONPATH=<árbol>/src), `fms solve --profile <método> --routing-seconds R --max-iterations I
--bound-seconds B --stage-profile` sobre una variante de la instancia con la semilla fijada, y después
`fms verify` del plan publicado. Un tope de pared (wall_cap_seconds) por ejecución mata el subproceso y
deja la fila en TIMEOUT (executable false, sin makespan). La memoria máxima es ru_maxrss del subproceso de
`fms solve` (os.wait4).

Cada ejecución terminada escribe <out>/runs/<run_id>.json de forma atómica; al reanudar, una fila completa
no se repite y una incompleta (ausente o ilegible) sí. Al final escribe <out>/runs.jsonl (todas las filas de
<out>/runs, ordenadas por run_id) y <out>/manifest.json. Planes y logs quedan en <out>/work y <out>/logs.
El estado lo dice `fms solve`; el runner solo añade ERROR (sin salida JSON con estado) y TIMEOUT. Solo es
executable un plan que `fms solve` declara executable Y `fms verify` acepta (exit 0) (INV-007, INV-011).

Relojes (P15-T03a2). La curva de mejora [{wall_seconds, makespan}] y first_valid_wall_seconds son PARED:
salen de incumbent_history[].elapsed_seconds / first_validated_seconds del plan, que fms mide con
perf_counter (routing/parallel.py elapsed(), work_budget.wall()); son telemetría NO reproducible y dependen
de la carga (procesos simultáneos). Lo determinista y reproducible es el límite y el consumo del reloj de
trabajo: budget_limit_units, budget_used_units y budget_units_per_nominal_second, copiados tal cual de la
metadata del plan (el runner nunca los calcula ni los convierte en tiempos de curva).

Protocolos con perfil sin presupuesto iterativo (P15-T09a, experiments/p15_reference.yaml, spatial-reference).
Con un perfil que `fms solve` no acepta con --max-iterations / --bound-seconds, el runner no los pasa y la
fila los deja en null. Si el presupuesto declara solver_seconds, se escribe en solver_config.max_time_seconds
de la variante (límite de pared de CADA pasada CP-SAT) y, si el protocolo declara solver_workers, en
solver_config.workers. Si el protocolo declara memory_cap_mb, el runner suma VmRSS de /proc de todos los
procesos del grupo de la ejecución en cada vuelta del bucle de espera y mata el grupo al superarlo: la fila
queda en MEMOUT (estado del runner, no del solver; el de fms, si lo hubo, queda en solve_status). También es
MEMOUT una ejecución cuyo ru_maxrss final supera el tope aunque el muestreo no lo viera. Esas filas añaden
solver_seconds, memory_cap_mb, solver_workers y peak_group_rss_kib (máximo de la suma muestreada). Un protocolo sin esas claves
(la línea base) da las mismas órdenes y filas que antes.
"""
import argparse
import datetime
import hashlib
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
ROW_FIELDS = ('run_id', 'instance_path', 'instance_content_hash', 'seed', 'budget_wall_seconds', 'routing_seconds',
              'max_iterations', 'bound_seconds', 'wall_cap_seconds', 'solve_exit_code', 'status', 'executable',
              'verify_exit_code', 'first_valid_wall_seconds', 'makespan', 'best_bound', 'bound_method', 'gap',
              'peak_rss_kib', 'wall_seconds', 'curve', 'plan_sha256', 'budget_used_units', 'budget_limit_units',
              'budget_units_per_nominal_second')
POLL_SECONDS = 0.05
MEMOUT = 'MEMOUT'
_LOCK = threading.Lock()


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_write(path, text):
    path = Path(path)
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    tmp.write_text(text)
    os.replace(tmp, path)


def load_protocol(path):
    import yaml
    protocol = yaml.safe_load(Path(path).read_text())
    if not isinstance(protocol, dict):
        raise ValueError('protocol is not a mapping')
    for key in ('method', 'instances', 'seeds', 'budgets', 'processes'):
        if key not in protocol:
            raise ValueError(f'protocol lacks {key}')
    if not isinstance(protocol['method'], dict) or not str(protocol['method'].get('profile', '')).startswith(
            ('auto', 'spatial-')):
        raise ValueError('method.profile must be auto or a spatial profile')
    reference = _is_extended(protocol)
    required = ('wall_seconds', 'routing_seconds', 'solver_seconds', 'wall_cap_seconds') if reference else \
        ('wall_seconds', 'routing_seconds', 'max_iterations', 'bound_seconds_max', 'wall_cap_seconds')
    for budget in protocol['budgets']:
        for key in required:
            if key not in budget:
                raise ValueError(f'budget lacks {key}')
        if not budget['wall_cap_seconds'] > 0:
            raise ValueError('wall_cap_seconds must be positive')
        if 'solver_seconds' in budget and not (_number(budget['solver_seconds']) and budget['solver_seconds'] > 0):
            raise ValueError('solver_seconds must be a positive number (solver_config.max_time_seconds)')
    if 'memory_cap_mb' in protocol and not (isinstance(protocol['memory_cap_mb'], int)
                                            and not isinstance(protocol['memory_cap_mb'], bool)
                                            and protocol['memory_cap_mb'] > 0):
        raise ValueError('memory_cap_mb must be a positive integer')
    if 'solver_workers' in protocol and not (isinstance(protocol['solver_workers'], int)
                                             and not isinstance(protocol['solver_workers'], bool)
                                             and protocol['solver_workers'] >= 1):
        raise ValueError('solver_workers must be a positive integer')
    return protocol


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_extended(protocol):
    """P15-T09a protocol keys present (memory cap or per-pass solver seconds): rows carry the extra fields."""
    return 'memory_cap_mb' in protocol or any('solver_seconds' in b for b in protocol['budgets'])


def iteration_limits(profile):
    """(accepts --max-iterations, accepts --bound-seconds) for `fms solve --profile <profile>` (same sets as fms).

    `auto` keeps the baseline behaviour (both flags passed, fms resolves the profile)."""
    from fms.cli import ITERATIVE_SPATIAL_PROFILES
    from fms.layout.config import BUDGETED_SPATIAL_PROFILES
    if profile == 'auto':
        return True, True
    return profile in ITERATIVE_SPATIAL_PROFILES, profile in BUDGETED_SPATIAL_PROFILES


def accepts_iteration_limits(profile):
    """Whether `fms solve --profile <profile>` accepts both --max-iterations and --bound-seconds."""
    return all(iteration_limits(profile))


def run_id_of(path, seed, wall_seconds):
    return f'{Path(path).stem}__s{seed}__b{wall_seconds:g}'


def row_complete(file):
    """A row is complete if its file parses and carries every field; anything else is re-run."""
    try:
        row = json.loads(Path(file).read_text())
    except (OSError, ValueError):
        return False
    return isinstance(row, dict) and all(field in row for field in ROW_FIELDS)


def group_rss_kib(pgid):
    """Sum of VmRSS (KiB) of every live process whose process group is pgid (Linux /proc)."""
    total = 0
    for entry in os.scandir('/proc'):
        if not entry.name.isdigit():
            continue
        try:
            with open(f'/proc/{entry.name}/stat') as f:
                stat = f.read()
            if int(stat[stat.rindex(')') + 2:].split()[2]) != pgid:
                continue
            with open(f'/proc/{entry.name}/status') as f:
                for line in f:
                    if line.startswith('VmRSS:'):
                        total += int(line.split()[1])
                        break
        except (OSError, ValueError, IndexError):
            continue
    return total


def _run_measured(cmd, cwd, env, log_path, cap, memory_cap_kib=None, memory=None):
    """Run cmd with its output to log_path; kill its process group past cap seconds.

    With memory_cap_kib, the summed VmRSS of the process group is sampled on every poll and the group is killed
    once it exceeds the cap; `memory` (a dict) then receives hit=True and peak_group_kib (the sampled maximum).
    Returns (exit_code or None on timeout / memory kill, wall_seconds, ru_maxrss_kib or None, stdout_text)."""
    out_path = Path(str(log_path) + '.stdout')
    memory = {} if memory is None else memory
    memory.update(hit=False, peak_group_kib=None)
    with open(out_path, 'w') as out, open(log_path, 'w') as err:
        started = time.monotonic()
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=err, start_new_session=True)
        killed, status, usage = False, None, None
        while True:
            pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
            if pid:
                break
            over_memory = False
            if memory_cap_kib is not None:
                rss = group_rss_kib(proc.pid)
                memory['peak_group_kib'] = max(rss, memory['peak_group_kib'] or 0)
                over_memory = rss > memory_cap_kib
            if over_memory or time.monotonic() - started > cap:
                killed = True
                memory['hit'] = over_memory
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                _, status, usage = os.wait4(proc.pid, 0)
                break
            time.sleep(POLL_SECONDS)
        wall = time.monotonic() - started
        proc.returncode = os.waitstatus_to_exitcode(status)
        if killed:  # leftovers of the group (grandchildren) must not survive the run
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    stdout = out_path.read_text(errors='replace')
    peak = int(usage.ru_maxrss) if usage is not None and usage.ru_maxrss > 0 else None
    return (None if killed else proc.returncode), wall, peak, stdout


def _curve(plan, makespan, solve_wall):
    """incumbent_history as [{wall_seconds, makespan}] (WALL clock, perf_counter inside fms; not reproducible).

    Without incumbent_history: a single point at the plan's first_validated_seconds (also wall) or, if absent,
    at the wall time of `fms solve` measured by the runner (an honest upper bound). Deterministic work units
    are never turned into a curve time."""
    metadata = plan.get('metadata') or {}
    history = metadata.get('incumbent_history')
    if isinstance(history, list) and history:
        return [dict(wall_seconds=float(e['elapsed_seconds']), makespan=int(e['objective'])) for e in history], \
            'incumbent_history'
    first = metadata.get('first_validated_seconds')
    if first is not None:
        return [dict(wall_seconds=float(first), makespan=makespan)], 'single_point_first_validated'
    return [dict(wall_seconds=float(solve_wall), makespan=makespan)], 'single_point_solve_wall'


def solve_arguments(method, budget, instance_max_time_seconds, variant_path, work):
    """`fms solve` arguments of one run, with the max_iterations / bound_seconds it carries (None if not passed)."""
    iterative, budgeted = iteration_limits(method['profile'])
    max_iterations = budget['max_iterations'] if iterative else None
    bound_seconds = float(min(budget['bound_seconds_max'], instance_max_time_seconds)) if budgeted else None
    args = ['solve', '--profile', method['profile'], '--instance', str(variant_path), '--out', str(work),
            '--routing-seconds', repr(float(budget['routing_seconds']))]
    if iterative:
        args += ['--max-iterations', str(int(max_iterations))]
    if budgeted:
        args += ['--bound-seconds', repr(bound_seconds)]
    if method.get('portfolio_strategy') and method['profile'] == 'spatial-portfolio':
        args += ['--portfolio-strategy', method['portfolio_strategy']]
    if method.get('stage_profile', True):
        args += ['--stage-profile']
    return args, max_iterations, bound_seconds


def execute(root, out, protocol, case):
    """One (instance, seed, budget) run; returns its row (never raises for a solver outcome)."""
    from fms.domain.schemas import load_instance
    path, content_hash, seed, budget = case
    run_id = run_id_of(path, seed, budget['wall_seconds'])
    instance = load_instance(root / path)
    extended = _is_extended(protocol)
    solver_update = dict(random_seed=seed)
    if 'solver_seconds' in budget:
        solver_update['max_time_seconds'] = float(budget['solver_seconds'])
    if 'solver_workers' in protocol:
        solver_update['workers'] = int(protocol['solver_workers'])
    variant = instance.model_copy(update=dict(
        solver_config=instance.solver_config.model_copy(update=solver_update),
        seeds=instance.seeds.model_copy(update=dict(solver=seed))))
    type(variant).model_validate(variant.model_dump(mode='json'))  # schema limits of the instance (fails loudly)
    suffix = f'__b{budget["wall_seconds"]:g}' if 'solver_seconds' in budget else ''
    variant_path = out / 'instances' / f'{Path(path).stem}__s{seed}{suffix}.json'
    with _LOCK:
        if not variant_path.is_file():
            atomic_write(variant_path, json.dumps(variant.model_dump(mode='json'), indent=1, sort_keys=True) + '\n')
    work = out / 'work' / run_id
    if work.exists():
        shutil.rmtree(work)
    work.parent.mkdir(parents=True, exist_ok=True)
    method = protocol['method']
    cap = float(budget['wall_cap_seconds'])
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [str(root / 'src')] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])))
    fms = [sys.executable, '-m', 'fms.cli', '--root', str(root)]
    solve_args, max_iterations, bound_seconds = solve_arguments(
        method, budget, instance.solver_config.max_time_seconds, variant_path, work)
    cmd = fms + solve_args
    logs = out / 'logs'
    memory_cap_kib = int(protocol['memory_cap_mb']) * 1024 if 'memory_cap_mb' in protocol else None
    memory = {}
    code, wall, peak, stdout = _run_measured(cmd, out, env, logs / f'{run_id}.solve.log', cap, memory_cap_kib, memory)
    memout = memory['hit']
    result = None
    if code is not None:
        try:
            result = json.loads(stdout)
        except ValueError:
            result = None
        if not (isinstance(result, dict) and isinstance(result.get('status'), str)):
            result = None
    solve_status = (MEMOUT if memout else 'TIMEOUT') if code is None else result['status'] if result else 'ERROR'
    if memory_cap_kib is not None and peak is not None and peak > memory_cap_kib and not memout:
        memout = True  # cap exceeded between samples (final ru_maxrss): the run broke the protocol
    plan_file = work / 'plan.json'
    verify_code, verify_wall = None, 0.0
    if code is not None and not memout and plan_file.is_file():
        left = max(cap - wall, 1.0)
        verify_memory = {}
        verify_code, verify_wall, _, _ = _run_measured(
            fms + ['verify', '--instance', str(variant_path), '--plan', str(plan_file)], out, env,
            logs / f'{run_id}.verify.log', left, memory_cap_kib, verify_memory)
        if verify_code is None:
            if verify_memory['hit']:
                memout = True
            else:
                solve_status = 'TIMEOUT'
    executable = bool(result and result.get('executable') is True and code == 0 and verify_code == 0
                      and solve_status != 'TIMEOUT' and not memout)
    plan = json.loads(plan_file.read_text()) if plan_file.is_file() else {}
    metrics_file = work / 'metrics.json'
    metrics = json.loads(metrics_file.read_text()) if metrics_file.is_file() else {}
    best_bound = result.get('best_bound') if result else None
    bound_method = result.get('bound_method') if result else None
    makespan = gap = plan_sha = None
    curve, curve_source, first = [], None, None
    if executable:
        makespan = int(metrics['makespan']) if metrics.get('makespan') is not None else int(plan['objective'])
        curve, curve_source = _curve(plan, makespan, round(wall, 3))
        first = curve[0]['wall_seconds']
        plan_sha = sha256_file(plan_file)
        if best_bound is not None and makespan > 0:
            gap = (makespan - best_bound) / makespan
    status = solve_status
    if status == 'OPTIMAL' and not (executable and best_bound == makespan):
        status = 'FEASIBLE'  # OPTIMAL only with best_bound == validated makespan (INV-011); verbatim in solve_status
    if memout:
        status = MEMOUT  # runner status (memory cap); whatever fms said, if anything, stays in solve_status
    meta = plan.get('metadata') or {}
    stage = metrics.get('stage_profile') if isinstance(metrics, dict) else None
    row = dict(
        run_id=run_id, instance_path=path, instance_content_hash=content_hash, seed=seed,
        budget_wall_seconds=budget['wall_seconds'], routing_seconds=budget['routing_seconds'],
        max_iterations=max_iterations, bound_seconds=bound_seconds, wall_cap_seconds=budget['wall_cap_seconds'],
        solve_exit_code=code, status=status, executable=executable, verify_exit_code=verify_code,
        first_valid_wall_seconds=first, makespan=makespan, best_bound=best_bound, bound_method=bound_method,
        gap=gap, peak_rss_kib=peak, wall_seconds=round(wall, 3), curve=curve, plan_sha256=plan_sha,
        solve_status=solve_status, profile=method['profile'], resolved_profile=result.get('profile') if result else None,
        curve_source=curve_source, verify_wall_seconds=round(verify_wall, 3),
        stop_reason=meta.get('stop_reason'), winning_stage=meta.get('winning_stage'),
        budget_limit_units=meta.get('budget_limit_units'), budget_used_units=meta.get('budget_used_units'),
        budget_units_per_nominal_second=meta.get('budget_units_per_nominal_second'),
        wall_safety_cap_hit=meta.get('wall_safety_cap_hit'), planner_peak_rss_kib=meta.get('process_peak_rss_kib'),
        nominal_per_wall=(round(meta['budget_used_units'] / meta['budget_units_per_nominal_second'] / wall, 4)
                          if meta.get('budget_used_units') is not None and meta.get('budget_units_per_nominal_second')
                          and wall > 0 else None),
        stage_profile=stage)
    if extended:
        row.update(solver_seconds=budget.get('solver_seconds'), memory_cap_mb=protocol.get('memory_cap_mb'),
                   solver_workers=protocol.get('solver_workers'), peak_group_rss_kib=memory['peak_group_kib'])
    return row


def _split(text, cast=str):
    return None if text is None else [cast(x) for x in text.split(',') if x.strip()]


def _git_commit(root):
    done = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def main(argv=None):
    parser = argparse.ArgumentParser(prog='tools/p15_baseline/run.py', description=__doc__.split('\n\n')[0])
    parser.add_argument('--protocol', type=Path, required=True, help='frozen protocol YAML')
    parser.add_argument('--out', type=Path, required=True, help='output directory (resumable)')
    parser.add_argument('--budgets', help='comma-separated wall budgets to run (default: all)')
    parser.add_argument('--seeds', help='comma-separated seeds to run (default: all)')
    parser.add_argument('--instances', help='comma-separated instance paths to run (default: all)')
    parser.add_argument('--processes', type=int, help='simultaneous runs (default: protocol processes)')
    parser.add_argument('--root', type=Path, default=DEFAULT_ROOT, help='tree whose src/ and instances/ are used')
    parser.add_argument('--pid-file', type=Path,
                        help='write the PID of this run.py process (os.getpid()) to this file before running')
    args = parser.parse_args(argv)
    if args.pid_file is not None:
        atomic_write(args.pid_file, f'{os.getpid()}\n')
    root = args.root.resolve()
    if str(root / 'src') not in sys.path:
        sys.path.insert(0, str(root / 'src'))
    from fms.domain.schemas import load_instance
    protocol = load_protocol(args.protocol)
    budgets = _split(args.budgets, float)
    seeds = _split(args.seeds, int)
    paths = _split(args.instances)
    known = [e['path'] for e in protocol['instances']]
    for p in paths or []:
        if p not in known:
            parser.error(f'instance {p} is not in the protocol')
    for s in seeds or []:
        if s not in protocol['seeds']:
            parser.error(f'seed {s} is not in the protocol')
    for b in budgets or []:
        if b not in [float(x['wall_seconds']) for x in protocol['budgets']]:
            parser.error(f'budget {b:g} is not in the protocol')
    processes = args.processes or int(protocol['processes'])
    if processes < 1:
        parser.error('--processes must be positive')
    for entry in protocol['instances']:
        actual = load_instance(root / entry['path']).content_hash()
        if actual != entry['content_hash']:
            raise SystemExit(f'{entry["path"]}: content_hash {actual} differs from the protocol')
    cases = [(e['path'], e['content_hash'], seed, budget)
             for budget in protocol['budgets'] if budgets is None or float(budget['wall_seconds']) in budgets
             for e in protocol['instances'] if paths is None or e['path'] in paths
             for seed in protocol['seeds'] if seeds is None or seed in seeds]
    out = args.out.resolve()
    for sub in ('runs', 'logs', 'instances', 'work'):
        (out / sub).mkdir(parents=True, exist_ok=True)
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    pending = [c for c in cases if not row_complete(out / 'runs' / f'{run_id_of(c[0], c[2], c[3]["wall_seconds"])}.json')]
    print(f'{len(cases)} selected runs, {len(cases) - len(pending)} already complete, {len(pending)} to run '
          f'with {processes} processes', flush=True)

    def task(case):
        row = execute(root, out, protocol, case)
        atomic_write(out / 'runs' / f'{row["run_id"]}.json', json.dumps(row, indent=1, sort_keys=True) + '\n')
        print(f'{row["run_id"]}: {row["status"]} executable={row["executable"]} makespan={row["makespan"]} '
              f'wall={row["wall_seconds"]}', flush=True)
        return row

    with ThreadPoolExecutor(max_workers=processes) as pool:
        for _ in pool.map(task, pending):
            pass
    rows = []
    for file in sorted((out / 'runs').glob('*.json')):
        if row_complete(file):
            rows.append(json.loads(file.read_text()))
    rows.sort(key=lambda r: r['run_id'])
    runs = out / 'runs.jsonl'
    atomic_write(runs, ''.join(json.dumps(r, sort_keys=True) + '\n' for r in rows))
    try:
        from ortools import __version__ as ortools_version
    except ImportError:
        ortools_version = None
    manifest = dict(
        commit=_git_commit(root), protocol_sha256=sha256_file(args.protocol), runs_sha256=sha256_file(runs),
        command=shlex.join([sys.argv[0] if argv is None else 'tools/p15_baseline/run.py']
                           + (sys.argv[1:] if argv is None else list(argv))),
        ortools_version=ortools_version, python_version='.'.join(map(str, sys.version_info[:3])),
        processes=processes, rows=len(rows), selected_runs=len(cases), executed_runs=len(pending),
        started=started, finished=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'))
    atomic_write(out / 'manifest.json', json.dumps(manifest, indent=1, sort_keys=True) + '\n')
    print(f'{len(rows)} rows in {runs}', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
