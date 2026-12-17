# P14-T01a — Runner de campaña `fms experiment run` (métodos de planificación estática)

## Uso

```sh
fms [--root ROOT] experiment run CONFIG --out DIR
```

- `CONFIG`: YAML o JSON (posicional). `--root` es el global de siempre: raíz contra la que se resuelven la
  batería y las instancias (por defecto, el directorio actual).
- `DIR` no debe existir o debe estar vacío. Nada se escribe dentro de `ROOT`.
- Exit 0 si la campaña termina, aunque haya ejecuciones `ERROR`/`TIMEOUT`. Exit 2 (mensaje JSON en stderr y
  sin `raw_runs.csv`) si la config no valida, `DIR` no está vacío, una instancia no está en la batería o su
  `content_hash` difiere del registrado.

Código: `src/fms/experiments/battery_config.py` (modelo de config y lectura de la batería) y
`src/fms/experiments/battery_runner.py` (ejecución y artefactos). El benchmark de P8
(`fms.experiments.runner`/`config`) no cambia.

## Formato de config (`schema_version: '1'`, campos extra prohibidos)

| Campo | Regla |
|---|---|
| `experiment_id` | identificador (`[A-Za-z0-9][A-Za-z0-9_.-]*`) |
| `battery` | ruta relativa a ROOT de una batería con el formato de `experiments/p14_battery.yaml` |
| `instances` | opcional; lista no vacía sin duplicados de rutas de la batería (por defecto todas, en su orden) |
| `methods` | lista no vacía, ids únicos: `{id, profile ∈ {auto, spatial-decomposed, spatial-parallel, spatial-missions, spatial-portfolio}, portfolio_strategy? (solo spatial-portfolio), routing_seconds? > 0, max_iterations? ≥ 1}` |
| `seeds` | lista no vacía de enteros ≥ 0 sin duplicados |
| `timeout_seconds` | > 0; tope de pared por llamada a `fms solve` |

Ejemplo versionado: `experiments/p14_runner_smoke.yaml` (3 instancias × 2 métodos × 2 semillas).

## Ejecución

Por instancia y semilla se escribe `DIR/instances/<stem>__s<seed>.json`: la instancia de la batería con
`solver_config.random_seed = seeds.solver = seed` y nada más cambiado. Por método,
`run_id = <stem>__<method_id>__s<seed>`; se lanza en subproceso
`python -m fms.cli --root ROOT solve --profile P --instance <variante> --out DIR/runs/<run_id>` (más
`--portfolio-strategy`, `--routing-seconds`, `--max-iterations` si el método los declara) con
`timeout_seconds`, y si queda `plan.json`, `fms verify` sobre la variante. stdout+stderr en
`DIR/logs/<run_id>.solve.log` y `.verify.log`.

## Salida

- `raw_runs.csv`: una fila por ejecución (también las fallidas) con `run_id, instance_path,
  instance_content_hash, variant_path, variant_content_hash, method_id, profile, portfolio_strategy, seed,
  solve_exit_code, status, executable, verify_exit_code, objective, makespan, best_bound, bound_method, gap,
  loaded_movement, empty_movement, wall_seconds, plan_sha256`. `status` = el de `fms solve` si sale con 0;
  `TIMEOUT` si se agota el tope; `ERROR` si sale con otro código o no da JSON. `executable` = `true` solo si
  `fms solve` dice `executable: true` y `fms verify` sale con 0. `objective/best_bound/bound_method/gap` de la
  salida de `fms solve`; `makespan/loaded_movement/empty_movement` de `runs/<run_id>/metrics.json`.
- `summary.csv`: una fila por (instance_path, method_id), ordenada, con recuentos por estado, ejecutables,
  makespan min/mediana/máx sobre ejecutables, `best_bound_max`, `bound_methods` (unidos con `;`) y
  `gap_median`; se recalcula desde `raw_runs.csv`.
- `tables/summary.md` (estados por columna), `figures/makespan_median.png` (matplotlib, Agg).
- `manifest.json` (`schema = p14-experiment-v1`): experimento, config y su sha256, batería (ruta, id,
  sha256), commit y `dirty` de ROOT, versiones de Python y OR-Tools, sha256 de `requirements.lock`, semillas,
  métodos, `timeout_seconds`, instancias con `content_hash`, número de ejecuciones, `status_counts` y
  `artifacts` (sha256 de `raw_runs.csv`, `summary.csv`, `tables/`, `figures/` e `instances/`). Los tiempos de
  pared solo están en `raw_runs.csv` y en los logs.

## Evidencia

Oráculo del Decisor (`check_t01a.py`, desde la raíz del árbol en el commit de la tarea):

```
ORACLE PASS (12 runs, summary recomputed, manifest and artifacts consistent, plans re-verified, rejections ok)
```

Suite completa (`~/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider`), línea final:

```
1943 passed in 1502.47s (0:25:02)
```

## Limitaciones

- Con la regla de R4, un `fms solve` que sale con 4 o 5 (p. ej. `INFEASIBLE`/`UNKNOWN`/`MODEL_INVALID`,
  o un plan `FEASIBLE` no ejecutable) se registra como `ERROR`; su `solve_exit_code` y el log conservan lo
  que devolvió. Hoy los perfiles espaciales solo salen con 0 si el plan es ejecutable.
- Las ejecuciones son secuenciales y no reanudables (la campaña larga de P14-T05 se lanzará por tramos).
- Métodos de simulación/replanificación y perturbaciones: P14-T01b.
