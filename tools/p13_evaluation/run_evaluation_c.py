"""P13-T08e: repetición de S1 (tras P13-T10d) con la batería congelada de P13-T08, en un directorio nuevo.

Uso (cwd = raíz del árbol, sin state/):
  run_evaluation_c.py --python PY --out DIR --work WORK --nominal-dir NOMINAL [--jobs N]

Ejecuta SOLO las 60 unidades S1 (3 instancias × 2 perfiles × semillas 0..8 rep 1 + semilla 0 rep 2) con el WORKER,
run_unit y frozen_nominal de run_evaluation_b.py (sin modificarlo). Recibos en
~/fms_project/artifacts/p13_evaluation_c/<commit>/receipts; filas en WORK/<commit>/rows (reanudable). La vista
combinada para la puerta toma S0/S2/S3 tal cual de results/p13_evaluation_b/manifest.json (sha256 congelado) y S1
de esta campaña: summary, completeness_combined y h1 (regla congelada de P13-T08) se calculan sobre esa unión.
Solo stdlib. No modifica src/, instances/, run_evaluation.py, run_evaluation_b.py ni completeness.py.
"""
import json
import os
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_evaluation as t08  # noqa: E402
import run_evaluation_b as tb  # noqa: E402

SCHEMA = 'p13-evaluation-c-v1'
DRIVER = 'tools/p13_evaluation/run_evaluation_c.py'
B_MANIFEST = 'results/p13_evaluation_b/manifest.json'
B_MANIFEST_SHA256 = 'bd4252a77b4dc2c093b873132d435faada1a63456d51ce0acfab89bdb1f45d04'
RECEIPTS_ROOT = Path.home() / 'fms_project' / 'artifacts' / 'p13_evaluation_c'


def main():
    python, out, work_root, nominal_dir, jobs = tb.parse_args(sys.argv[1:])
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
    if t08.sha256(tree / B_MANIFEST) != B_MANIFEST_SHA256:
        sys.exit(f'{B_MANIFEST} no es el congelado: parar')
    env = dict(os.environ, PYTHONPATH=str(tree / 'src'))
    probe = subprocess.run([python, '-c', 'import fms,ortools,sys;print(fms.__file__);print(ortools.__version__);'
                            'print(sys.version.split()[0])'], cwd=tree, env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        sys.exit(f'no se pudo importar fms/ortools con {python}: {probe.stderr[-300:]}')
    fms_file, ortools_version, python_version = probe.stdout.split()
    if (tree / 'src') not in Path(fms_file).resolve().parents:
        sys.exit(f'fms se importa fuera de {tree}/src: {fms_file}')
    t08_instances = json.loads((tree / tb.T08_MANIFEST).read_text())['instances']
    instances, plan_paths = {}, {}
    for name in t08.INSTANCES:
        instances[name], plan_paths[name] = tb.frozen_nominal(tree, nominal_dir, t08_instances, name)
    probe = subprocess.run([python, '-c', tb.PROBE, json.dumps({n: str(p) for n, p in plan_paths.items()})],
                           cwd=tree, env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        sys.exit(f'sonda plan_digest/S1_WORK_BUDGET falló: {probe.stderr[-300:]}')
    probed = json.loads(probe.stdout.strip().splitlines()[-1])
    for name in t08.INSTANCES:
        instances[name]['nominal_plan_digest'] = probed['plan_digest'][name]

    work = work_root / commit / 'rows'
    receipts = RECEIPTS_ROOT / commit / 'receipts'
    work.mkdir(parents=True, exist_ok=True)
    receipts.mkdir(parents=True, exist_ok=True)
    units = [u for u in t08.design_units() if u[3] == 'S1']
    assert len(units) == 60
    pending = [u for u in units if not (work / t08.unit_name(u)).is_file()]
    pending.sort(key=lambda u: (u[0] == 'portable_cell', u[0] != 'expanded'))
    print(f'[campaña S1] commit {commit[:12]}: {len(units) - len(pending)} guardadas, {len(pending)} pendientes, '
          f'{jobs} procesos; recibos en {receipts}', flush=True)
    lock, done = threading.Lock(), [0]

    def task(unit):
        rec = tb.run_unit(tree, python, env, work, receipts, plan_paths, unit)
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
    b_runs = [r for r in json.loads((tree / B_MANIFEST).read_text())['runs'] if r['strategy'] != 'S1']
    combined = b_runs + runs
    design = dict(t08.DESIGN, strategies=['S1'], per_run_timeout_seconds=tb.PER_RUN_TIMEOUT,
                  s1_work_budget=probed['s1_work_budget'],
                  combined_with={'manifest': B_MANIFEST, 'sha256': B_MANIFEST_SHA256, 'strategies': ['S0', 'S2', 'S3']},
                  nominal_source={n: {'file': f'{n}.json', 'sha256': tb.FROZEN_PLAN_SHA256[n]} for n in t08.INSTANCES})
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    s1_complete = {i: {'S1': {'complete': sum(r['complete'] is True for r in runs if r['instance'] == i),
                              'total': sum(1 for r in runs if r['instance'] == i)}} for i in t08.INSTANCES}
    manifest = dict(schema=SCHEMA, commit=commit, driver=DRIVER, driver_sha256=t08.sha256(tree / DRIVER),
                    requirements_lock_sha256=t08.sha256(tree / 'requirements.lock'), ortools=ortools_version,
                    python=python_version, design=design, receipts_dir=str(receipts), instances=instances, runs=runs,
                    summary=t08.summarize(combined), completeness=s1_complete,
                    completeness_combined=tb.completeness_summary(combined), h1=t08.hypothesis_h1(combined))
    (out / 'manifest.json').write_text(tb.dump_manifest(manifest))
    print(f'[manifiesto] {out / "manifest.json"}  S1={s1_complete}  combinada={manifest["completeness_combined"]}  '
          f'H1={manifest["h1"]}', flush=True)


if __name__ == '__main__':
    main()
