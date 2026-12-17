# P14-T04c — Benchmark externo Bilge-Ulusoy en el runner de P14 (D-06 punto 6)

- **Tipo / riesgo:** FEATURE / HIGH. Base: `main` en `0911094c3832c4936ef973e4dc53cc75fa7e345c`.
- **ADR:** `docs/decisions/D-06-benchmark-externo.md` («Validación» punto 6; no se ha modificado).
- **Invariantes:** INV-011 (estado del solver copiado tal cual; el valor publicado nunca es cota ni gap) e
  INV-012 (cada fila externa ligada a `run_id`, instancia y `content_hash` de la batería).

## Qué se ha hecho

1. `src/fms/experiments/battery_config.py`: `fleet` entra en `PROFILES` y en el `Literal` de
   `MethodSpec.profile`. Con `profile: fleet`, `routing_seconds` o `max_iterations` dan error de validación
   (`method <id>: <campo> does not apply to the fleet profile`); `portfolio_strategy` ya estaba restringido.
2. `src/fms/experiments/battery_runner.py`:
   - `effective_budget`: para `fleet` (explícito o `auto` con `default_solver_profile: fleet`) devuelve
     `(solver_config.max_time_seconds × len(FLEET_OBJECTIVES), '')`, calculado antes de resolver.
   - `external_references(root, paths)`: una instancia es externa si el `MANIFEST.json` de su directorio la
     lista (`instances[*].path` igual a su ruta) con `reference_makespan`.
   - `_execute` devuelve además `valid` (campo `valid` del JSON de `fms verify`; `false` sin plan).
   - `_external_row`, `summarize_external`, `write_external`: escriben `external_runs.csv`,
     `external_summary.csv` y `tables/external.md` con las columnas exactas del contrato (R4, R5). El resumen y
     la tabla se derivan **solo** de `external_runs.csv` releído (mismo camino que `reproduce`).
   - `manifest.json`: `artifacts` incluye los sha256 de los tres ficheros y `external_runs` = número de filas.
     Sin instancias externas no se escribe ningún fichero ni clave nuevos (los artefactos de las campañas
     existentes no cambian; `tests/integration/test_experiment_reproduce.py:35` sigue en verde).
   - `RAW_COLUMNS` no cambia.
3. `src/fms/experiments/battery_reproduce.py`: si `manifest.artifacts` tiene `external_runs.csv`, comprueba
   que existe y que su sha256 coincide (si no, exit 2 sin escribir nada) y regenera `external_summary.csv` y
   `tables/external.md` solo desde él, comparándolos como los demás derivados.
4. `experiments/p14_external_battery.yaml` (nuevo): batería congelada `p14_external_bilge_ulusoy` (D-06,
   `frozen_on: 2026-12-17`) con exactamente las 40 rutas de `instances/external/bilge_ulusoy/MANIFEST.json` y
   `content_hash = load_instance(path).content_hash()`. Comentario de cabecera: conjunto separado de la
   batería propia. `experiments/p14_battery.yaml` no cambia.
5. `tests/integration/test_experiment_external.py` (nuevo, 6 tests, ≈7 s): perfil fleet aceptado y
   `routing_seconds`/`max_iterations` rechazados; batería = MANIFEST con hashes y disjunta de la propia;
   presupuesto fleet de EX11 = 120 s; campaña fleet real (copia de EX11 con 2 s por pasada en un ROOT
   temporal) con `external_runs.csv` recalculado desde el plan, resumen, tabla, manifest y `reproduce` byte a
   byte, rechazo de `external_runs.csv` alterado o ausente; ejecución TIMEOUT con celdas numéricas vacías y
   `valid=false`; campaña sin instancias externas sin artefactos `external_*`; `below_published_optimal=true`
   con un plan sintético.

## Fuente del presupuesto fleet (R2)

`budget_seconds = instance.solver_config.max_time_seconds × len(FLEET_OBJECTIVES)`, `budget_iterations = ''`.

- Límite por pasada: `src/fms/scheduling/fleet_model.py:127`
  (`solver.parameters.max_time_in_seconds=instance.solver_config.max_time_seconds`), leído de la instancia.
- Número de pasadas: una por objetivo lexicográfico, makespan (`fleet_model.py:137`) y, si hay incumbente,
  movimiento con el makespan fijado (`fleet_model.py:139-140`); `src/fms/domain/fleet_solution.py:112` exige
  2 pasadas con incumbente y 1 sin él. No hay constante exportada con ese número: el runner la nombra
  (`FLEET_OBJECTIVES = ('makespan', 'movement')`, `battery_runner.py:63`) con la cita a esas líneas.
- Es el máximo ex ante: si la primera pasada no encuentra incumbente solo hay una (60 s en EX11). La
  concesión real puede reducirse si un libro de presupuesto de solver la limita (`budgeted_solve`); en el
  ámbito `development` (sin `state/`) coincide.
- EX11: `max_time_seconds = 60` → 120.0 s, igual a la suma de `optimization_passes[*].effective_solver_time_limit`.

## Salida real del oráculo

```text
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P14-T04c/check_t04c.py
measured: status=FEASIBLE c_proc=104.17 ref=96.0 diff=0.08510416666666669 gap=0.22381786339754817
ORACLE PASS (external battery 40/40, fleet run, external_runs/external_summary recomputed, manifest, reproduce byte-identical, tampered input rejected)
```

`check_t01a.py`: `ORACLE PASS (12 runs, summary recomputed, manifest and artifacts consistent, plans re-verified, rejections ok)`
(con el árbol limpio; con cambios sin commit sale `manifest.dirty=True`, como está diseñado).
`check_t03.py`: `ORACLE PASS (5 configs: budgets recomputed, verdicts COMPARABLE/NOT_COMPARABLE/SINGLE_METHOD, reproduce recomputes comparability, old fixture unchanged)`.

## Muestra EX11–EX14 (semilla 0, runner, directorio `/tmp/t04c_sample/run`, fuera del repositorio)

Config: batería `experiments/p14_external_battery.yaml`, método `fleet` (`profile: fleet`), `seeds: [0]`,
`timeout_seconds: 900`; commit `327e8ce`. Presupuesto 120 s por instancia (2 × 60 s).

| Instancia | Estado | Cmax_FMS (s) | best_bound (s) | gap (best_bound CP-SAT) | C_proc (s) | Publicado (s, estado) | Diferencia con el publicado | válido |
|---|---|---|---|---|---|---|---|---|
| EX11 | FEASIBLE | 114.20 | 88.59 | 0.224 | 104.16 | 96 (OPTIMAL) | +8.50 % | true |
| EX12 | OPTIMAL | 90.15 | 90.15 | 0.000 | 82.12 | 82 (OPTIMAL) | +0.15 % | true |
| EX13 | OPTIMAL | 98.19 | 98.19 | 0.000 | 88.15 | 84 (OPTIMAL) | +4.94 % | true |
| EX14 | FEASIBLE | 146.23 | 103.97 | 0.289 | 115.22 | 103 (OPTIMAL) | +11.86 % | true |

Ninguna instancia da `below_published_optimal=true`. El gap es (Cmax − best_bound)/Cmax con la cota
`best_bound` de CP-SAT del perfil fleet; la diferencia con el publicado es (C_proc − publicado)/publicado y
**no** es un gap ni una cota. Que EX12 y EX13 sean OPTIMAL en el modelo FMS y queden por encima del publicado
es coherente con que los modelos difieren (más abajo), no una contradicción.

La medición de EX11 no es determinista entre ejecuciones con límite de tiempo y varios trabajadores: el
oráculo midió C_proc = 104.17 s y la muestra 104.16 s (ambos FEASIBLE).

## Amenazas a la validez (D-06, repetidas)

1. **Transcripción no contrastada.** Las instancias proceden de la transcripción de Oussama et al. (2025) de
   Bilge y Ulusoy (1995); no se ha contrastado con el artículo original.
2. **Modelo distinto.** El FMS añade docks, brazos, carga/descarga y buffers que el modelo CPLEX publicado no
   tiene; C_proc (fin de la última operación de proceso) es la magnitud más cercana, no la misma.
3. **El valor publicado no es una cota.** Es el makespan de otro modelo; se publica solo como diferencia.
   Un C_proc por debajo de un publicado OPTIMAL se trataría como hallazgo (posible error de conversión), no
   como resultado.

## Suite completa

```text
$ ~/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider
(…puntos de progreso…)
2001 passed, 1 skipped in 1508.42s (0:25:08)
exit=0   # commit 327e8ce (código y tests de esta tarea)
```

## Límites conocidos

- El presupuesto fleet es el máximo ex ante (2 pasadas); si la primera pasada no da incumbente la concesión
  real es la mitad. El oráculo lo compara con las pasadas del plan, que en EX11 son 2.
- `budget_iterations` vacío para fleet (CP-SAT no tiene presupuesto de iteraciones): un veredicto de
  comparabilidad de fleet contra otro método sale NOT_COMPARABLE con `UNKNOWN_BUDGET`, como define P14-T03.
- `wall_seconds` incluye construcción del modelo, arranque y escritura: EX11 y EX14 (121.1 s) superan los
  120 s declarados y cuentan como `over_budget_runs=1` en `comparability.csv`, sin cambiar ningún estado.
- No se ejecutan las 40 instancias (P14-T05).
