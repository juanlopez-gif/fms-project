# tools/p15_baseline — línea base de P15 (P15-T03)

`run.py` ejecuta el protocolo congelado `experiments/p15_baseline.yaml` (P15-T03a). Informe y declaración de
coste: `docs/tasks/P15-T03a_protocolo.md`.

```sh
# desde la raíz del árbol (el fms usado es el de <árbol>/src)
python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out DIR \
    [--budgets 30,300,1800] [--seeds 0,1,2] [--instances PATH,...] [--processes N] [--root ÁRBOL] \
    [--pid-file FICHERO]
```

- Por (instancia, semilla, presupuesto): `fms solve --profile spatial-portfolio --routing-seconds R
  --max-iterations I --bound-seconds B --stage-profile` sobre una variante con la semilla fijada
  (`DIR/instances/`), y `fms verify` del plan publicado. Tope de pared `wall_cap_seconds` → `TIMEOUT`.
- Memoria: `peak_rss_kib` = `ru_maxrss` del subproceso de `fms solve` (`os.wait4`).
- Reanudable: cada ejecución terminada escribe `DIR/runs/<run_id>.json` de forma atómica. Al relanzar el
  mismo comando, las filas completas no se repiten; las ausentes o ilegibles sí.
- Al final: `DIR/runs.jsonl` (todas las filas de `DIR/runs/`, ordenadas por `run_id`) y `DIR/manifest.json`
  (`commit`, `protocol_sha256`, `runs_sha256`, `command`, `ortools_version`, `started`, `finished`, …).
- Planes y logs: `DIR/work/<run_id>/` y `DIR/logs/`. Nunca bajo el repositorio.
- Estados: los de `fms solve` tal cual (`solve_status`); el runner solo añade `ERROR` (sin JSON con estado) y
  `TIMEOUT`. `status` = `solve_status` salvo `OPTIMAL` sin `best_bound == makespan`, que queda `FEASIBLE`.
  `executable` = `fms solve` executable **y** `fms verify` con salida 0; si no, `makespan`, `gap` y
  `plan_sha256` son `null`.
- Relojes (P15-T03a2, `curve_clock: wall`): la curva `[{wall_seconds, makespan}]` y `first_valid_wall_seconds`
  son de **pared** (`incumbent_history[].elapsed_seconds` / `first_validated_seconds` de fms, `perf_counter`):
  telemetría no reproducible que depende de los procesos simultáneos. Sin `incumbent_history`, la curva es un
  punto en `first_validated_seconds` o, si falta, en la pared de `fms solve` medida por el runner (cota superior).
  Lo reproducible es `budget_limit_units` (= `routing_seconds` × `budget_units_per_nominal_second`) y
  `budget_used_units`, copiados de la metadata del plan; nunca se convierten en tiempos de curva.
- `--pid-file F` escribe en `F` el PID del propio proceso `run.py` (`os.getpid()`) antes de empezar. Para detener
  la campaña: matar ese PID y el grupo de procesos de cada `fms solve` en curso (cada uno tiene sesión propia).

## summarize.py (P15-T03c)

```sh
python tools/p15_baseline/summarize.py --runs results/p15_baseline/runs.jsonl --out results/p15_baseline
```

Solo biblioteca estándar. Escribe `summary.csv` (una fila por instancia × presupuesto), `curves.csv` (un punto
de curva por fila, tiempos de pared) y `summary.md`. Salida determinista: la misma entrada da los mismos bytes.
