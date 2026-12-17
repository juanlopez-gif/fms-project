# P14-T01b — `fms experiment run` con sección `simulation`

## Diseño

- **Config** (`src/fms/experiments/battery_config.py`): campo opcional `simulation` (`SimulationSpec`, estricto):
  `plan_method` (debe ser un id de `methods`), `strategies` ⊆ {S0,S1,S2,S3} sin duplicados, `perturbations`
  `[{id, config}]` con ids únicos y sin clave `seed` en `config`, `realization_seeds` únicos en 0..2147483647 y
  `timeout_seconds` > 0. Una config inválida sale con exit 2 antes de escribir nada.
- **Runner** (`battery_runner.py`): después de las ejecuciones de planificación escribe
  `perturbations/<id>__r<seed>.json` (config + `seed`) y, para cada instancia × semilla × estrategia ×
  perturbación × realization_seed (orden de la config), lanza `fms simulate --strategy` sobre
  `runs/<plan_run_id>/plan.json` y, si existe `perturbation_bundle.json`, `fms verify-perturbation`, ambas
  llamadas con `simulation.timeout_seconds`. El status impreso se copia tal cual con exit 0 o 4 (INV-011); el
  runner solo añade NO_NOMINAL_PLAN (plan nominal no ejecutable, sin llamada), ERROR y TIMEOUT. Una fila es
  `executable` solo con simulate exit 0, `executable: true` y verify-perturbation exit 0 (INV-007). Las métricas
  salen de `receipt.json → strategy_metrics`; las que faltan quedan vacías, nunca 0.
- **Artefactos**: `sim_runs.csv`, `sim_summary.csv` (medianas solo sobre filas ejecutables),
  `tables/simulation.md`; el manifest añade `simulation`, `sim_runs` y los sha256 de esos ficheros y de
  `perturbations/*.json` (INV-012). Sin `simulation` la salida es la misma que antes.
- **Reproduce** (`battery_reproduce.py`): si el manifest lista `sim_runs.csv`, comprueba su sha256 (si no
  coincide, exit 2 y no escribe nada) y regenera `sim_summary.csv` y `tables/simulation.md` con las mismas
  funciones del runner, sin volver a simular.

## Resultados

- `check_t01b.py`: `ORACLE PASS (16 simulation rows: 14 executable, 2 not)`
- `check_t01a.py`: `ORACLE PASS (12 runs, summary recomputed, manifest and artifacts consistent, plans re-verified, rejections ok)`
- `check_t02.py`: `ORACLE PASS (base_run and fresh_run reproduced byte-identical from manifest + raw_runs only; rejections ok)`
- Suite completa (`run_suite.sh -p no:cacheprovider -q`, exit 0): 1948 passed, 0 failed.
  `run_suite.sh` ya pasa `-q` y el `-q` añadido da `-qq`, que quita la línea de resumen de pytest. El total
  sale de contar los puntos de progreso (1948, sin F/E/s/x).
