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

## Protocolo de la referencia compacta (P15-T09a)

`experiments/p15_reference.yaml` (perfil `spatial-reference`, misma batería, semillas y presupuestos de usuario
que la línea base; informe `docs/tasks/P15-T09a_protocolo.md`) se ejecuta con el mismo `run.py`:

```sh
python tools/p15_baseline/run.py --protocol experiments/p15_reference.yaml --out DIR [--budgets 30] [--seeds 0]
```

- Con un perfil que `fms solve` no acepta con `--max-iterations` / `--bound-seconds` (`spatial-reference`),
  el runner no los pasa y la fila los deja en `null`. `--routing-seconds` es el plazo de construcción.
- `solver_seconds` del presupuesto se escribe en `solver_config.max_time_seconds` de la variante (pared de
  cada pasada CP-SAT) y `solver_workers` del protocolo en `solver_config.workers`; la variante se llama
  `DIR/instances/<instancia>__s<semilla>__b<W>.json`.
- `memory_cap_mb`: en cada vuelta del bucle de espera se suma `VmRSS` de `/proc` de todo el grupo de procesos
  de la ejecución; al superar el tope se mata el grupo y la fila queda en `MEMOUT` (estado del runner; el de
  fms, si lo hubo, queda en `solve_status`). También es `MEMOUT` una ejecución cuyo `ru_maxrss` final supera el
  tope. Estas filas añaden `solver_seconds`, `memory_cap_mb`, `solver_workers` y `peak_group_rss_kib`.
- Un protocolo sin `memory_cap_mb` ni `solver_seconds` (la línea base) da las mismas órdenes y filas que antes.

## Protocolo del motor final (P15-T12a)

`experiments/p15_final.yaml` (misma batería, semillas, presupuestos de usuario, topes de pared y p4w1 que la
línea base; informe `docs/tasks/P15-T12a_protocolo.md`) declara `method.budget_selection: {decision: both}`:

```sh
python tools/p15_baseline/run.py --protocol experiments/p15_final.yaml --out DIR [--budgets 30] [--seeds 0]
```

- Orden: `fms solve --instance <variante> --out <work> --budget-seconds W --decision both [--stage-profile]`
  (perfil `auto` implícito), con W = `wall_seconds` tal cual; después `fms verify` como siempre. El protocolo no
  lleva `routing_seconds`, `max_iterations` ni `bound_seconds_max` (`load_protocol` los rechaza): los elige la
  tabla versionada de fms (P15-T10a).
- La fila añade `budget_seconds`, `decision`, `budget_table_version`, `winner_plan`, `winner_bound`,
  `certified_lower_bound` y `certified_bound_name` (de `<work>/budget_selection.json`), más
  `uncertified_lower_bound` / `uncertified_bound_name` (relajación analítica sin certificado, solo informativa),
  `wall_tolerance_seconds` (1,2 W), `within_wall_tolerance` y `selection_gap`. `routing_seconds` y
  `max_iterations` son los que eligió la selección; `bound_seconds` es `null`.
- `best_bound`, `bound_method` y `gap` usan solo la cota CERTIFICADA ganadora (el gap nombra su cota); la
  relajación sin certificado nunca entra en el gap.
- Sin `budget_selection.json` (exit 2 en instancias sin modelo espacial, p. ej. `p1_alternatives`) la fila queda
  con su estado tal cual (`ERROR`) y los campos de la selección en `null`.
- El manifiesto añade `budget_selection`, `budget_table_version` y `lock_sha256`. Los protocolos sin
  `budget_selection` dan las mismas órdenes, filas y manifiesto que antes.

## summarize.py (P15-T03c)

```sh
python tools/p15_baseline/summarize.py --runs results/p15_baseline/runs.jsonl --out results/p15_baseline
```

Solo biblioteca estándar. Escribe `summary.csv` (una fila por instancia × presupuesto), `curves.csv` (un punto
de curva por fila, tiempos de pared) y `summary.md`. Salida determinista: la misma entrada da los mismos bytes.
