"""P14-T01a: `fms experiment run CONFIG --out DIR` over the frozen P14 battery.

Runs instances x methods x seeds through `fms solve` and `fms verify` in subprocesses, records every
attempt (failed ones too) and writes manifest.json, raw_runs.csv, summary.csv, tables/, figures/, logs/.
The solve status is copied verbatim; the runner only adds ERROR (non-zero exit or non-JSON output) and
TIMEOUT. A run is executable only if `fms solve` says so AND `fms verify` exits 0 (INV-007, INV-011).
Nothing is written under ROOT; wall-clock times live only in raw_runs.csv and logs (INV-012).
P14-T01b: with a `simulation` section, the nominal plan of `plan_method` is executed under every D-04 strategy and
seeded perturbation through `fms simulate --strategy`, each run is re-checked with `fms verify-perturbation`, and
sim_runs.csv, sim_summary.csv, tables/simulation.md and perturbations/ are written (status copied verbatim; the runner
only adds NO_NOMINAL_PLAN, ERROR and TIMEOUT).
P14-T03: every raw run records its effective budget (budget_seconds, budget_iterations, resolved from the battery
instance and the method; empty when unknown) and comparability.csv + tables/comparability.md declare per instance
the methods, budgets, measured wall time and seeds with an automatic verdict (COMPARABLE / NOT_COMPARABLE with
reasons / SINGLE_METHOD), derived only from raw_runs.csv. The verdict never changes a status or the exit code.
P14-T04c (D-06 point 6): the `fleet` profile is accepted (budget = CP-SAT limit per pass x passes). Runs of instances
listed with a reference_makespan in the MANIFEST.json of their directory (external benchmark) also go to
external_runs.csv, external_summary.csv and tables/external.md: C_proc against the published value, which is
reported as a difference, never as a bound or gap. Campaigns without external instances write none of them.
"""
import csv
import hashlib
import importlib
import inspect
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

from fms.domain.schemas import load_instance
from fms.experiments.battery_config import load_battery, load_experiment_config

STATUSES = ('OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNKNOWN', 'MODEL_INVALID', 'UNSUPPORTED', 'ERROR', 'TIMEOUT')
RAW_COLUMNS = ('run_id', 'instance_path', 'instance_content_hash', 'variant_path', 'variant_content_hash',
               'method_id', 'profile', 'portfolio_strategy', 'seed', 'solve_exit_code', 'status', 'executable',
               'verify_exit_code', 'objective', 'makespan', 'best_bound', 'bound_method', 'gap',
               'loaded_movement', 'empty_movement', 'wall_seconds', 'plan_sha256', 'budget_seconds',
               'budget_iterations')
SIM_COLUMNS = ('sim_run_id', 'plan_run_id', 'instance_path', 'variant_content_hash', 'plan_method_id', 'seed',
               'plan_sha256', 'strategy', 'perturbation_id', 'realization_seed', 'perturbation_sha256',
               'simulate_exit_code', 'status', 'executable', 'verify_exit_code', 'makespan', 'completion_delay_sum',
               'completion_delay_max', 'reconciliations', 'replanifications', 'wall_seconds')
SIM_SUMMARY_COLUMNS = ('instance_path', 'plan_method_id', 'strategy', 'perturbation_id', 'runs', 'status_counts',
                       'executable', 'makespan_median', 'completion_delay_sum_median', 'replanifications_median')
SIM_METRICS = ('makespan', 'completion_delay_sum', 'completion_delay_max', 'reconciliations', 'replanifications')
COMPARABILITY_COLUMNS = ('instance_path', 'method_id', 'profile', 'budget_seconds', 'budget_iterations', 'runs',
                         'wall_seconds_median', 'wall_seconds_max', 'over_budget_runs', 'verdict', 'reasons')
SPATIAL_SOLVERS = {'spatial-decomposed': 'fms.routing.decomposed', 'spatial-parallel': 'fms.routing.parallel',
                   'spatial-missions': 'fms.routing.parallel_missions', 'spatial-portfolio': 'fms.routing.portfolio'}
EXTERNAL_COLUMNS = ('run_id', 'instance_path', 'instance_id', 'method_id', 'seed', 'status', 'valid', 'cmax_seconds',
                    'best_bound_seconds', 'gap', 'c_proc_seconds', 'reference_makespan', 'reference_status',
                    'diff_vs_published', 'below_published_optimal')
EXTERNAL_SUMMARY_COLUMNS = ('instance_path', 'instance_id', 'method_id', 'runs', 'n_OPTIMAL', 'n_FEASIBLE',
                            'n_UNKNOWN', 'n_other', 'valid_runs', 'c_proc_min', 'c_proc_median', 'reference_makespan',
                            'reference_status', 'diff_vs_published_median', 'gap_median',
                            'below_published_optimal_runs')
# `fms solve --profile fleet` runs one CP-SAT pass per lexicographic objective (makespan, then movement), each with
# max_time_in_seconds = solver_config.max_time_seconds (fms/scheduling/fleet_model.py:127,137-140); FleetSolution
# admits at most these passes (fms/domain/fleet_solution.py:112).
FLEET_OBJECTIVES = ('makespan', 'movement')
SUMMARY_COLUMNS = (('instance_path', 'method_id', 'runs') + tuple(f'n_{s}' for s in STATUSES)
                   + ('executable', 'makespan_min', 'makespan_median', 'makespan_max', 'best_bound_max',
                      'bound_methods', 'gap_median'))


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _cell(value):
    return '' if value is None else value


def _git(root, *args):
    try:
        done = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True)
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _text(value):
    if value is None:
        return ''
    return value.decode(errors='replace') if isinstance(value, bytes) else value


def prepare(config_path, out, root):
    """Validate everything before writing: config, battery membership, content hashes, empty --out."""
    root = Path(root).resolve()
    config = load_experiment_config(config_path)
    battery_file = root / config.battery
    battery_id, battery = load_battery(battery_file)
    paths = list(config.instances) if config.instances is not None else list(battery)
    instances = []
    for path in paths:
        if path not in battery:
            raise ValueError(f'instance {path} is not in the battery {config.battery}')
        instance = load_instance(root / path)
        if instance.content_hash() != battery[path]:
            raise ValueError(f'instance {path}: content_hash {instance.content_hash()} differs from the '
                             f'battery ({battery[path]})')
        instances.append((path, instance))
    stems = [Path(path).stem for path, _ in instances]
    if len(stems) != len(set(stems)):
        raise ValueError('two instances share a file stem; run ids would collide')
    out = Path(out)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f'--out {out} exists and is not empty; choose a fresh directory')
    return root, config, battery_file, battery_id, battery, instances


def effective_budget(instance, method):
    """(budget_seconds, budget_iterations) the solve call actually gets; ('', '') if the profile has no known budget.

    Time: --routing-seconds, else the default allowance shared by the four spatial profiles. Iterations:
    --max-iterations, else the default of the profile's `solve` (read from its signature, never duplicated)."""
    profile = instance.default_solver_profile if method.profile == 'auto' else method.profile
    if profile == 'fleet':  # no iteration budget in CP-SAT; the limit per pass is read from the instance
        return float(instance.solver_config.max_time_seconds * len(FLEET_OBJECTIVES)), ''
    if profile not in SPATIAL_SOLVERS:
        return '', ''
    seconds = method.routing_seconds
    if seconds is None:
        seconds = (instance.spatial_config.max_search_seconds * max(1, len(instance.jobs))
                   + instance.solver_config.max_time_seconds)
    iterations = method.max_iterations
    if iterations is None:
        solve = importlib.import_module(SPATIAL_SOLVERS[profile]).solve
        iterations = inspect.signature(solve).parameters['max_iterations'].default
    return float(seconds), int(iterations)


def _variant(instance, seed):
    return instance.model_copy(update=dict(
        solver_config=instance.solver_config.model_copy(update=dict(random_seed=seed)),
        seeds=instance.seeds.model_copy(update=dict(solver=seed))))


def _solve_command(root, method, variant_path, run_dir):
    cmd = [sys.executable, '-m', 'fms.cli', '--root', str(root), 'solve', '--profile', method.profile,
           '--instance', str(variant_path), '--out', str(run_dir)]
    if method.portfolio_strategy is not None:
        cmd += ['--portfolio-strategy', method.portfolio_strategy]
    if method.routing_seconds is not None:
        cmd += ['--routing-seconds', repr(method.routing_seconds)]
    if method.max_iterations is not None:
        cmd += ['--max-iterations', str(method.max_iterations)]
    return cmd


def _execute(root, out, config, method, seed, path, instance_hash, variant_path, variant_hash, budget):
    stem = Path(path).stem
    run_id = f'{stem}__{method.id}__s{seed}'
    run_dir = out / 'runs' / run_id
    started = time.perf_counter()
    result = None
    try:
        solve = subprocess.run(_solve_command(root, method, variant_path, run_dir), cwd=out,
                               capture_output=True, text=True, timeout=config.timeout_seconds)
        wall = time.perf_counter() - started
        exit_code, log = solve.returncode, solve.stdout + solve.stderr
        status = 'ERROR'
        if exit_code == 0:
            try:
                result = json.loads(solve.stdout)
            except ValueError:
                result = None
            if type(result) is dict and isinstance(result.get('status'), str):
                status = result['status']
            else:
                result = None
    except subprocess.TimeoutExpired as exc:
        wall = time.perf_counter() - started
        exit_code, status = '', 'TIMEOUT'
        log = _text(exc.stdout) + _text(exc.stderr) + f'\nTIMEOUT after {config.timeout_seconds} s\n'
    (out / 'logs' / f'{run_id}.solve.log').write_text(log)
    plan = run_dir / 'plan.json'
    verify_code, valid = '', False
    if plan.is_file():
        verify = subprocess.run([sys.executable, '-m', 'fms.cli', '--root', str(root), 'verify',
                                 '--instance', str(variant_path), '--plan', str(plan)],
                                cwd=out, capture_output=True, text=True)
        (out / 'logs' / f'{run_id}.verify.log').write_text(verify.stdout + verify.stderr)
        verify_code = verify.returncode
        try:
            report = json.loads(verify.stdout)
        except ValueError:
            report = None
        valid = type(report) is dict and report.get('valid') is True
    result = result or {}
    metrics_file = run_dir / 'metrics.json'
    metrics = json.loads(metrics_file.read_text()) if metrics_file.is_file() else {}
    if type(metrics) is not dict:
        metrics = {}
    executable = result.get('executable') is True and verify_code == 0
    return valid, dict(
        run_id=run_id, instance_path=path, instance_content_hash=instance_hash,
        variant_path=variant_path.relative_to(out).as_posix(), variant_content_hash=variant_hash,
        method_id=method.id, profile=method.profile, portfolio_strategy=_cell(method.portfolio_strategy),
        seed=seed, solve_exit_code=exit_code, status=status, executable='true' if executable else 'false',
        verify_exit_code=verify_code, objective=_cell(result.get('objective')),
        makespan=_cell(metrics.get('makespan')), best_bound=_cell(result.get('best_bound')),
        bound_method=_cell(result.get('bound_method')), gap=_cell(result.get('gap')),
        loaded_movement=_cell(metrics.get('loaded_movement')), empty_movement=_cell(metrics.get('empty_movement')),
        wall_seconds=round(wall, 3), plan_sha256=_sha256(plan) if plan.is_file() else '',
        budget_seconds=budget[0], budget_iterations=budget[1])


def summarize(rows):
    """One row per (instance_path, method_id), sorted; derived only from raw_runs rows."""
    summary = []
    for path, method_id in sorted({(r['instance_path'], r['method_id']) for r in rows}):
        sel = [r for r in rows if r['instance_path'] == path and r['method_id'] == method_id]
        ex = [r for r in sel if r['executable'] == 'true']
        spans = [float(r['makespan']) for r in ex if r['makespan'] != '']
        bounds = [float(r['best_bound']) for r in sel if r['best_bound'] != '']
        gaps = [float(r['gap']) for r in ex if r['gap'] != '']
        row = dict(instance_path=path, method_id=method_id, runs=len(sel),
                   **{f'n_{s}': sum(r['status'] == s for r in sel) for s in STATUSES}, executable=len(ex),
                   makespan_min=min(spans) if spans else '', makespan_median=statistics.median(spans) if spans else '',
                   makespan_max=max(spans) if spans else '', best_bound_max=max(bounds) if bounds else '',
                   bound_methods=';'.join(sorted({str(r['bound_method']) for r in sel if r['bound_method'] != ''})),
                   gap_median=statistics.median(gaps) if gaps else '')
        summary.append(row)
    return summary


def comparability(rows):
    """One row per (instance_path, method_id) in first-appearance order, derived only from raw_runs.csv rows
    (string cells). The verdict uses only the declared budgets, never the measured wall time."""
    result = []
    for path in dict.fromkeys(r['instance_path'] for r in rows):
        per = []
        for method_id in dict.fromkeys(r['method_id'] for r in rows if r['instance_path'] == path):
            sel = [r for r in rows if r['instance_path'] == path and r['method_id'] == method_id]
            walls = [float(r['wall_seconds']) for r in sel]
            seconds, iterations = sel[0]['budget_seconds'], sel[0]['budget_iterations']
            per.append(dict(instance_path=path, method_id=method_id, profile=sel[0]['profile'],
                            budget_seconds=seconds, budget_iterations=iterations, runs=len(sel),
                            wall_seconds_median=statistics.median(walls), wall_seconds_max=max(walls),
                            over_budget_runs='' if seconds == '' else sum(w > float(seconds) for w in walls)))
        reasons = set()
        if len(per) > 1:
            if any(p['budget_seconds'] == '' or p['budget_iterations'] == '' for p in per):
                reasons.add('UNKNOWN_BUDGET')
            if len({float(p['budget_seconds']) for p in per if p['budget_seconds'] != ''}) > 1:
                reasons.add('UNEQUAL_TIME_BUDGET')
            if len({int(p['budget_iterations']) for p in per if p['budget_iterations'] != ''}) > 1:
                reasons.add('UNEQUAL_ITERATION_BUDGET')
            verdict = 'NOT_COMPARABLE' if reasons else 'COMPARABLE'
        else:
            verdict = 'SINGLE_METHOD'
        for p in per:
            p.update(verdict=verdict, reasons=';'.join(sorted(reasons)))
        result += per
    return result


def _write_comparability_table(path, rows, seeds):
    head = ['instance', 'method', 'profile', 'budget seconds', 'budget iterations', 'runs', 'wall seconds median',
            'wall seconds max', 'over budget runs', 'verdict', 'reasons']
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for r in rows:
        lines.append('| ' + ' | '.join(str(r[k]) for k in COMPARABILITY_COLUMNS) + ' |')
    path.write_text('# Comparabilidad del presupuesto efectivo\n\n'
                    'Semillas: ' + ', '.join(str(s) for s in sorted({int(s) for s in seeds})) + '\n\n'
                    'Veredicto por instancia calculado solo con el presupuesto declarado (budget_seconds, '
                    'budget_iterations): COMPARABLE, NOT_COMPARABLE (UNKNOWN_BUDGET, UNEQUAL_TIME_BUDGET, '
                    'UNEQUAL_ITERATION_BUDGET) o SINGLE_METHOD. El tiempo de pared es medido e informativo.\n\n'
                    + '\n'.join(lines) + '\n')


def write_comparability(out, rows):
    """comparability.csv and tables/comparability.md from raw_runs.csv rows (runner and reproduce)."""
    table = comparability(rows)
    _write_csv(out / 'comparability.csv', COMPARABILITY_COLUMNS, table)
    _write_comparability_table(out / 'tables' / 'comparability.md', table, [r['seed'] for r in rows])


def _write_csv(path, columns, rows):
    with open(path, 'w', newline='') as handle:
        writer = csv.DictWriter(handle, list(columns))
        writer.writeheader()
        writer.writerows(rows)


def _write_table(path, summary):
    head = ['instance', 'method', 'runs'] + list(STATUSES) + ['executable', 'makespan median', 'best bound max',
                                                              'bound methods', 'gap median']
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for s in summary:
        cells = [s['instance_path'], s['method_id'], s['runs'], *(s[f'n_{k}'] for k in STATUSES), s['executable'],
                 s['makespan_median'], s['best_bound_max'], s['bound_methods'], s['gap_median']]
        lines.append('| ' + ' | '.join(str(c) for c in cells) + ' |')
    path.write_text('# Resumen de la campaña\n\nEstados copiados de `fms solve`; ERROR/TIMEOUT los añade el runner.\n\n'
                    + '\n'.join(lines) + '\n')


def _write_figure(path, summary):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    labels = [f"{Path(s['instance_path']).stem}\n{s['method_id']}" for s in summary]
    values = [float(s['makespan_median']) if s['makespan_median'] != '' else 0.0 for s in summary]
    fig, ax = plt.subplots(figsize=(max(4, 1.2 * len(summary)), 4))
    ax.bar(range(len(summary)), values)
    ax.set_xticks(range(len(summary)), labels, fontsize=7)
    ax.set_ylabel('makespan median (executable runs; 0 = none)')
    fig.tight_layout()
    fig.savefig(path, format='png')
    plt.close(fig)


def _sim_metrics(receipt_file):
    """strategy_metrics of the simulation receipt; None or missing -> '' (never 0)."""
    try:
        receipt = json.loads(receipt_file.read_text()) if receipt_file.is_file() else {}
    except ValueError:
        receipt = {}
    sm = receipt.get('strategy_metrics') if type(receipt) is dict else None
    sm = sm if type(sm) is dict else {}
    delay = sm.get('completion_delay') if type(sm.get('completion_delay')) is dict else {}
    stability = sm.get('stability') if type(sm.get('stability')) is dict else {}
    return dict(makespan=_cell(sm.get('makespan')), completion_delay_sum=_cell(delay.get('sum')),
                completion_delay_max=_cell(delay.get('max')), reconciliations=_cell(sm.get('reconciliations')),
                replanifications=_cell(stability.get('replanifications')))


def _simulate(root, out, sim, plan_row, strategy, perturbation, realization_seed, perturbation_file):
    """One D-04 run: status copied from `fms simulate` (exit 0 or 4); executable needs verify-perturbation 0."""
    plan_run_id = plan_row['run_id']
    sim_run_id = f'{plan_run_id}__{strategy}__{perturbation.id}__r{realization_seed}'
    row = dict(sim_run_id=sim_run_id, plan_run_id=plan_run_id, instance_path=plan_row['instance_path'],
               variant_content_hash=plan_row['variant_content_hash'], plan_method_id=sim.plan_method,
               seed=plan_row['seed'], plan_sha256=plan_row['plan_sha256'], strategy=strategy,
               perturbation_id=perturbation.id, realization_seed=realization_seed,
               perturbation_sha256=_sha256(perturbation_file), simulate_exit_code='', status='NO_NOMINAL_PLAN',
               executable='false', verify_exit_code='', **{m: '' for m in SIM_METRICS}, wall_seconds=0.0)
    if plan_row['executable'] != 'true':
        return row
    run_dir = out / 'sim_runs' / sim_run_id
    cmd = [sys.executable, '-m', 'fms.cli', '--root', str(root), 'simulate', '--instance',
           str(out / plan_row['variant_path']), '--plan', str(out / 'runs' / plan_run_id / 'plan.json'),
           '--strategy', strategy, '--perturbations', str(perturbation_file), '--out', str(run_dir)]
    started = time.perf_counter()
    printed = {}
    try:
        done = subprocess.run(cmd, cwd=out, capture_output=True, text=True, timeout=sim.timeout_seconds)
        wall = time.perf_counter() - started
        exit_code, log, status = done.returncode, done.stdout + done.stderr, 'ERROR'
        if exit_code in (0, 4):
            try:
                printed = json.loads(done.stdout)
            except ValueError:
                printed = None
            if type(printed) is dict and isinstance(printed.get('status'), str):
                status = printed['status']
            else:
                printed = {}
    except subprocess.TimeoutExpired as exc:
        wall = time.perf_counter() - started
        exit_code, status = '', 'TIMEOUT'
        log = _text(exc.stdout) + _text(exc.stderr) + f'\nTIMEOUT after {sim.timeout_seconds} s\n'
    (out / 'logs' / f'{sim_run_id}.simulate.log').write_text(log)
    verify_code = ''
    bundle = run_dir / 'perturbation_bundle.json'
    if bundle.is_file():
        try:
            verify = subprocess.run([sys.executable, '-m', 'fms.cli', '--root', str(root), 'verify-perturbation',
                                     '--bundle', str(bundle)], cwd=out, capture_output=True, text=True,
                                    timeout=sim.timeout_seconds)
            verify_log, verify_code = verify.stdout + verify.stderr, verify.returncode
        except subprocess.TimeoutExpired as exc:
            verify_log = _text(exc.stdout) + _text(exc.stderr) + f'\nTIMEOUT after {sim.timeout_seconds} s\n'
        (out / 'logs' / f'{sim_run_id}.verify.log').write_text(verify_log)
    executable = exit_code == 0 and printed.get('executable') is True and verify_code == 0
    row.update(simulate_exit_code=exit_code, status=status, executable='true' if executable else 'false',
               verify_exit_code=verify_code, wall_seconds=round(wall, 3))
    if exit_code != '':
        row.update(_sim_metrics(run_dir / 'receipt.json'))
    return row


def run_simulations(root, out, config, instances, plan_rows):
    """Instances x seeds x strategies x perturbations x realization seeds, in config order."""
    sim = config.simulation
    (out / 'perturbations').mkdir(parents=True, exist_ok=True)
    files = {}
    for perturbation in sim.perturbations:
        for r in sim.realization_seeds:
            file = out / 'perturbations' / f'{perturbation.id}__r{r}.json'
            file.write_text(json.dumps(dict(perturbation.config, seed=r), indent=1, sort_keys=True) + '\n')
            files[perturbation.id, r] = file
    by_id = {row['run_id']: row for row in plan_rows}
    rows = []
    for path, _ in instances:
        for seed in config.seeds:
            plan_row = by_id[f'{Path(path).stem}__{sim.plan_method}__s{seed}']
            for strategy in sim.strategies:
                for perturbation in sim.perturbations:
                    for r in sim.realization_seeds:
                        rows.append(_simulate(root, out, sim, plan_row, strategy, perturbation, r,
                                              files[perturbation.id, r]))
    return rows


def _median(rows, key):
    values = [float(r[key]) for r in rows if r[key] != '']
    return statistics.median(values) if values else ''


def summarize_simulation(rows):
    """One row per (instance_path, plan_method_id, strategy, perturbation_id), sorted; only from sim_runs rows."""
    summary = []
    for key in sorted({(r['instance_path'], r['plan_method_id'], r['strategy'], r['perturbation_id']) for r in rows}):
        sel = [r for r in rows if (r['instance_path'], r['plan_method_id'], r['strategy'], r['perturbation_id']) == key]
        ex = [r for r in sel if r['executable'] == 'true']
        counts = {}
        for r in sel:
            counts[r['status']] = counts.get(r['status'], 0) + 1
        summary.append(dict(zip(SIM_SUMMARY_COLUMNS[:4], key), runs=len(sel),
                            status_counts=';'.join(f'{k}={n}' for k, n in sorted(counts.items())),
                            executable=len(ex), makespan_median=_median(ex, 'makespan'),
                            completion_delay_sum_median=_median(ex, 'completion_delay_sum'),
                            replanifications_median=_median(ex, 'replanifications')))
    return summary


def _write_sim_table(path, summary):
    head = ['instance', 'plan method', 'strategy', 'perturbation', 'runs', 'statuses', 'executable',
            'makespan median', 'completion delay sum median', 'replanifications median']
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for s in summary:
        lines.append('| ' + ' | '.join(str(s[k]) for k in SIM_SUMMARY_COLUMNS) + ' |')
    path.write_text('# Simulación con perturbaciones (estrategias D-04)\n\nEstados copiados de `fms simulate`; '
                    'NO_NOMINAL_PLAN/ERROR/TIMEOUT los añade el runner. Medianas solo sobre ejecuciones ejecutables '
                    '(verificadas con `fms verify-perturbation`).\n\n' + '\n'.join(lines) + '\n')


def external_references(root, paths):
    """{path: MANIFEST.json entry} for the paths listed with a reference_makespan in the MANIFEST.json of their
    directory (D-06 external benchmark); other paths are absent."""
    manifests, refs = {}, {}
    for path in paths:
        directory = (Path(root) / path).parent
        if directory not in manifests:
            file = directory / 'MANIFEST.json'
            try:
                data = json.loads(file.read_text()) if file.is_file() else {}
            except ValueError:
                data = {}
            entries = data.get('instances') if type(data) is dict else None
            manifests[directory] = {e['path']: e for e in entries or () if type(e) is dict and 'path' in e}
        entry = manifests[directory].get(path)
        if entry is not None and entry.get('reference_makespan') is not None:
            refs[path] = entry
    return refs


def _external_row(out, row, valid, instance, ref):
    """One external_runs.csv row: C_proc and Cmax in seconds from the run's plan, published value from MANIFEST.json.
    The published value is compared as a difference only; best_bound and gap are CP-SAT's (INV-011)."""
    plan_file = out / 'runs' / row['run_id'] / 'plan.json'
    try:
        plan = json.loads(plan_file.read_text()) if plan_file.is_file() else {}
    except ValueError:
        plan = {}
    plan = plan if type(plan) is dict else {}
    unit = plan.get('time_unit') if type(plan.get('time_unit')) is dict else {}
    spt = float(unit.get('seconds_per_tick', instance.time_unit.seconds_per_tick))
    ends = [a['end'] for a in plan.get('actions') or () if type(a) is dict and a.get('type') == 'PROCESS'
            and a.get('presence', True) is not False]
    c_proc = max(ends) * spt if ends else None
    reference = float(ref['reference_makespan'])
    objective, bound = plan.get('objective'), plan.get('best_bound')
    below = c_proc is not None and c_proc < reference and ref.get('reference_status') == 'OPTIMAL'
    return dict(run_id=row['run_id'], instance_path=row['instance_path'], instance_id=ref.get('instance_id', ''),
                method_id=row['method_id'], seed=row['seed'], status=row['status'],
                valid='true' if valid else 'false',
                cmax_seconds=_cell(None if objective is None else objective * spt),
                best_bound_seconds=_cell(None if bound is None else bound * spt), gap=_cell(plan.get('gap')),
                c_proc_seconds=_cell(c_proc), reference_makespan=reference,
                reference_status=_cell(ref.get('reference_status')),
                diff_vs_published=_cell(None if c_proc is None else (c_proc - reference) / reference),
                below_published_optimal='true' if below else 'false')


def summarize_external(rows):
    """One row per (instance_path, method_id), sorted; derived only from external_runs.csv rows (string cells)."""
    summary = []
    for path, method_id in sorted({(r['instance_path'], r['method_id']) for r in rows}):
        sel = [r for r in rows if r['instance_path'] == path and r['method_id'] == method_id]
        counts = {s: sum(r['status'] == s for r in sel) for s in ('OPTIMAL', 'FEASIBLE', 'UNKNOWN')}
        procs = [float(r['c_proc_seconds']) for r in sel if r['c_proc_seconds'] != '']
        summary.append(dict(instance_path=path, instance_id=sel[0]['instance_id'], method_id=method_id, runs=len(sel),
                            **{f'n_{s}': n for s, n in counts.items()}, n_other=len(sel) - sum(counts.values()),
                            valid_runs=sum(r['valid'] == 'true' for r in sel),
                            c_proc_min=min(procs) if procs else '', c_proc_median=_median(sel, 'c_proc_seconds'),
                            reference_makespan=sel[0]['reference_makespan'],
                            reference_status=sel[0]['reference_status'],
                            diff_vs_published_median=_median(sel, 'diff_vs_published'),
                            gap_median=_median(sel, 'gap'),
                            below_published_optimal_runs=sum(r['below_published_optimal'] == 'true' for r in sel)))
    return summary


def _write_external_table(path, summary):
    head = ['instance', 'id', 'method', 'runs', 'OPTIMAL', 'FEASIBLE', 'UNKNOWN', 'other', 'valid',
            'C_proc min (s)', 'C_proc median (s)', 'published (s)', 'published status',
            'diferencia con el valor publicado (mediana)', 'gap median (best_bound)', 'below published OPTIMAL']
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for s in summary:
        lines.append('| ' + ' | '.join(str(s[k]) for k in EXTERNAL_SUMMARY_COLUMNS) + ' |')
    path.write_text('# Benchmark externo (D-06): comparación con el valor publicado\n\n'
                    'Conjunto separado de la batería propia. Estados OPTIMAL / FEASIBLE / UNKNOWN copiados de '
                    '`fms solve`; los demás van en `other`. El gap es (Cmax - best_bound) / Cmax con la cota '
                    '`best_bound` de CP-SAT del perfil fleet. C_proc es el fin de la última operación de proceso; '
                    'la «diferencia con el valor publicado» es (C_proc - publicado) / publicado y no es un gap ni una '
                    'cota: el valor publicado procede de otro modelo (D-06). `below published OPTIMAL` > 0 es un '
                    'hallazgo que revisar (posible error de conversión), no un resultado.\n\n' + '\n'.join(lines) + '\n')


def write_external(out, rows):
    """external_summary.csv and tables/external.md from external_runs.csv rows (runner and reproduce)."""
    summary = summarize_external(rows)
    _write_csv(out / 'external_summary.csv', EXTERNAL_SUMMARY_COLUMNS, summary)
    _write_external_table(out / 'tables' / 'external.md', summary)


def run_experiment(config_path, out, root):
    root, config, battery_file, battery_id, battery, instances = prepare(config_path, out, root)
    out = Path(out).resolve()
    for sub in ('instances', 'runs', 'logs', 'tables', 'figures'):
        (out / sub).mkdir(parents=True, exist_ok=True)
    refs = external_references(root, [path for path, _ in instances])
    rows, external = [], []
    for path, instance in instances:
        for seed in config.seeds:
            variant = _variant(instance, seed)
            variant_path = out / 'instances' / f'{Path(path).stem}__s{seed}.json'
            variant_path.write_text(json.dumps(variant.model_dump(mode='json'), indent=1, sort_keys=True) + '\n')
            variant_hash = load_instance(variant_path).content_hash()
            for method in config.methods:
                valid, row = _execute(root, out, config, method, seed, path, battery[path], variant_path,
                                      variant_hash, effective_budget(instance, method))
                rows.append(row)
                if path in refs:
                    external.append(_external_row(out, row, valid, instance, refs[path]))
    _write_csv(out / 'raw_runs.csv', RAW_COLUMNS, rows)
    if external:
        _write_csv(out / 'external_runs.csv', EXTERNAL_COLUMNS, external)
        with open(out / 'external_runs.csv', newline='') as handle:
            write_external(out, list(csv.DictReader(handle)))
    with open(out / 'raw_runs.csv', newline='') as handle:
        write_comparability(out, list(csv.DictReader(handle)))
    summary = summarize(rows)
    _write_csv(out / 'summary.csv', SUMMARY_COLUMNS, summary)
    _write_table(out / 'tables' / 'summary.md', summary)
    _write_figure(out / 'figures' / 'makespan_median.png', summary)
    sim_rows = None
    if config.simulation is not None:
        sim_rows = run_simulations(root, out, config, instances, rows)
        _write_csv(out / 'sim_runs.csv', SIM_COLUMNS, sim_rows)
        sim_summary = summarize_simulation(sim_rows)
        _write_csv(out / 'sim_summary.csv', SIM_SUMMARY_COLUMNS, sim_summary)
        _write_sim_table(out / 'tables' / 'simulation.md', sim_summary)
    import ortools
    lock = root / 'requirements.lock'
    commit = _git(root, 'rev-parse', 'HEAD')
    porcelain = _git(root, 'status', '--porcelain') if commit is not None else None
    artifacts = {name: _sha256(out / name) for name in ('raw_runs.csv', 'summary.csv', 'comparability.csv')}
    if sim_rows is not None:
        artifacts.update({name: _sha256(out / name) for name in ('sim_runs.csv', 'sim_summary.csv')})
    if external:
        artifacts.update({name: _sha256(out / name) for name in ('external_runs.csv', 'external_summary.csv')})
    for sub in ('tables', 'figures', 'instances') + (('perturbations',) if sim_rows is not None else ()):
        for file in sorted((out / sub).rglob('*')):
            if file.is_file():
                artifacts[file.relative_to(out).as_posix()] = _sha256(file)
    manifest = dict(
        schema='p14-experiment-v1', experiment_id=config.experiment_id, config_path=str(config_path),
        config_sha256=_sha256(config_path), battery_path=config.battery, battery_id=battery_id,
        battery_sha256=_sha256(battery_file), commit=commit, dirty=bool(porcelain),
        python_version=platform.python_version(), ortools_version=ortools.__version__,
        requirements_lock_sha256=_sha256(lock) if lock.is_file() else None, seeds=list(config.seeds),
        methods=[m.model_dump() for m in config.methods], timeout_seconds=config.timeout_seconds,
        instances=[dict(path=path, content_hash=battery[path]) for path, _ in instances], runs=len(rows),
        status_counts={s: n for s in STATUSES if (n := sum(r['status'] == s for r in rows))}, artifacts=artifacts)
    if sim_rows is not None:
        manifest.update(simulation=config.simulation.model_dump(), sim_runs=len(sim_rows))
    if external:
        manifest.update(external_runs=len(external))
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n')
    return manifest
