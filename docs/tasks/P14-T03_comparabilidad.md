# P14-T03 — Comparabilidad del presupuesto efectivo (P-17)

## Diseño
- `battery_runner.effective_budget(instance, method)`: con la instancia ORIGINAL de la batería y el método,
  resuelve el perfil (`auto` → `instance.default_solver_profile`). Para los cuatro perfiles espaciales
  (decomposed, parallel, missions, portfolio): `budget_seconds` = `routing_seconds` si está fijado; si no,
  `spatial_config.max_search_seconds * max(1, len(jobs)) + solver_config.max_time_seconds` (la asignación por
  defecto que usan los cuatro, decomposed.py:221, parallel.py:310, parallel_missions.py:373, portfolio.py:364).
  `budget_iterations` = `max_iterations` si está fijado; si no, el valor por defecto del parámetro
  `max_iterations` de `solve` del perfil, leído con `inspect.signature` (hoy 3, 4, 8, 8). Otro perfil
  (p. ej. `processing`): ambas celdas vacías. Se calcula también para ejecuciones ERROR/TIMEOUT.
- `raw_runs.csv`: columnas nuevas al final `budget_seconds`, `budget_iterations`; las demás sin cambios.
- `comparability(rows)` / `write_comparability(out, rows)`: se calculan SOLO a partir de las filas de
  `raw_runs.csv` (el runner relee el CSV que acaba de escribir, igual que `reproduce`), y escriben
  `comparability.csv` y `tables/comparability.md` (con la línea `Semillas: …`). El manifest registra el sha256
  de ambos.
- `fms experiment reproduce`: si `raw_runs.csv` tiene las columnas de presupuesto, regenera ambos ficheros con
  las mismas funciones, sin leer instancias, y `comparability.csv` cuenta como derivado en `reproduce.json`.
  Campañas antiguas sin esas columnas se reproducen exactamente como antes.

## Reglas del veredicto (por instancia, igual en todas sus filas)
- Un solo método: `SINGLE_METHOD`, `reasons` vacío.
- Dos o más: `reasons` = conjunto de `UNKNOWN_BUDGET` (algún presupuesto desconocido), `UNEQUAL_TIME_BUDGET`
  (más de un `budget_seconds` conocido distinto), `UNEQUAL_ITERATION_BUDGET` (más de un `budget_iterations`
  conocido distinto), unidos por `;` en orden alfabético; `COMPARABLE` si está vacío, si no `NOT_COMPARABLE`.
- `wall_seconds_median`, `wall_seconds_max` y `over_budget_runs` son medidos e informativos: no entran en el
  veredicto. El veredicto nunca cambia un status, `executable` ni el código de salida.

## Resultados
- `check_t03.py`: `ORACLE PASS (5 configs: budgets recomputed, verdicts COMPARABLE/NOT_COMPARABLE/SINGLE_METHOD, reproduce recomputes comparability, old fixture unchanged)`
- `check_t01a.py`: `ORACLE PASS (12 runs, summary recomputed, manifest and artifacts consistent, plans re-verified, rejections ok)`
- `check_t01b.py`: `ORACLE PASS (16 simulation rows: 14 executable, 2 not)`
- Suite completa (`run_suite.sh -p no:cacheprovider`): `1950 passed in 1500.63s (0:25:00)`

## Notas
- El oráculo de P14-T02 (`check_t02.py`) fija el conjunto de derivados de una campaña nueva; para eso queda
  sustituido por `check_t03.py`, que comprueba también que la fixture antigua de P14-T02 (sin columnas de
  presupuesto) se reproduce como antes.
- Con la config por defecto los métodos NO son comparables (decomposed 3 iteraciones, portfolio 8): igualar es
  decisión de la config de la campaña (P14-T05). P-17 en la ruta de P12 (`analysis.py`/`runner.py`) queda
  para su propia tarea.
