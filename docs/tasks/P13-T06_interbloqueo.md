# P13-T06 — Interbloqueo (P-26) en la ejecución con controlador

Tipo FEATURE, riesgo HIGH. Invariante afectado: INV-011 (honestidad de estados).

## Qué se cambió

- `src/fms/experiments/local.py::dispatch`: en la rama en que ninguna intención es admisible y `wait()`
  devuelve `False` (sin release/ready futuros, sin fin de calendario, sin ventana sembrada que reanude el
  mundo), si el estado sería `UNKNOWN` (no `TIMEOUT`), hay controlador, **no quedan observaciones
  pendientes** y no queda ningún `NEW_JOB` por llegar, se construye el grafo de esperas del estado físico del
  motor en ese tick con `diagnostics.classify_dispatch_wait`. Si certifica un conjunto cerrado, el estado pasa
  a `DEADLOCK` y el certificado se añade como último elemento de `receipt['diagnostics']`. En otro caso el
  estado sigue siendo `UNKNOWN` (o `TIMEOUT`), exactamente como antes.
- `src/fms/simulation/diagnostics.py::classify_dispatch_wait`: parámetro opcional `exclude` (por defecto
  vacío, así que el modo policy no cambia). El despachador residual excluye los trabajos cancelados: nunca
  esperan ni se certifican.
- `controller.run` y `cli.py` no necesitaron cambios: ya propagan cualquier estado distinto de `FEASIBLE` a
  `actual_trace.status`, registran la retención segura (`safe_stops`, `verify_hold`) y el checkpoint final, y
  la CLI sale con código 4.

## Modelo del certificado y su alcance

Certificado (`wait_for`, `cycle`, `closed_jobs`, `alternatives`, `alternatives_exhausted=True`, `scope`):

- Nodos `piece:<id>`, `machine:<id>`, `buffer:<id>`, `vehicle:<id>`. Aristas pieza→recurso que necesita su
  siguiente transición y recurso→piezas que lo retienen.
- Alternativas por etapa, sobre el estado físico (igual al último snapshot de `actual_trace`):
  - `C_source`/`C` (recogida): cada vehículo compatible con la clase de carga; retenido por su `cargo`.
  - `L` (carga en máquina): la máquina asignada; retenida por la pieza que la ocupa.
  - `U` (descarga a OUT): el buffer OUT de la máquina; retenido solo si está **lleno** (sus reservas).
  - `D` (descarga a IN): los buffers IN de las alternativas de máquina cuyo dock es el del vehículo;
    retenidos solo si están llenos.
- Conjunto cerrado = mayor punto fijo de piezas no terminadas cuyas alternativas están **todas** retenidas
  por piezas del propio conjunto. Un recurso libre en alguna alternativa (vehículo vacío, buffer con hueco,
  máquina libre) saca a la pieza del conjunto.
- No modela (y por tanto deja el resultado en `UNKNOWN`): piezas en `MOVE`, `PROCESS` o `D_sink`, brazos,
  docks, indisponibilidades, rutas bloqueadas, la admisión `advance` y cualquier otra condición que impida
  usar un recurso libre. Describe esta política serial de despacho; no es una prueba de infactibilidad y no
  se emite `INFEASIBLE`.
- Solo se emite tras entregar todas las observaciones (`pending_observations == []`) y sin eventos futuros.

## Salida del oráculo

```
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T06/check_deadlock.py "$PWD"
n4 4 DEADLOCK
n4obs 4 DEADLOCK
n2 0 FEASIBLE
n1down 4 UNKNOWN
ORACLE PASS
```

En la base (6d22687) daba `ORACLE FAIL (3)` (n4 y n4obs en `UNKNOWN`).

## Tests nuevos (`tests/integration/test_controller_deadlock.py`)

- `test_replan_four_jobs_reaches_deadlock`: `run()` y CLI con 4 copias del trabajo: `DEADLOCK`, rc 4, ciclo
  cerrado con aristas en `wait_for`.
- `test_deadlock_certificate_matches_final_snapshot`: cada recurso del grafo retenido según el último
  snapshot; también un `NEW_JOB` que completa el mismo ciclo (J0, J1, J2, J9).
- `test_deadlock_waits_for_pending_observations`: retraso de observación sembrado (3): `DEADLOCK` con
  `pending_observations` vacío y certificado coherente.
- `test_blocked_without_cycle_is_not_deadlock`: M0 indisponible, AMR0 indisponible y ruta bloqueada hasta
  pasado el horizonte → `UNKNOWN` sin ciclo; 4 trabajos con uno cancelado → `FEASIBLE`.
- `test_no_deadlock_runs_unchanged`: N=2, N=3, `delays.json` sobre `portable_cell.json` y N=4 con un
  cancelado siguen `FEASIBLE` con el mismo `plan_digest` y makespan medidos en la base 6d22687.
- `test_deadlock_hold_is_valid`: `safe_stop_report` válido, `safe_stops` con razón `DEADLOCK`, checkpoint.

Resultado: 6 passed. Tests existentes de AC3 (`test_audit_simulation.py`, `test_simulation.py`,
`test_unavailability.py`, `test_new_job.py`, `test_independent_history.py`): 138 passed.

## Suite completa

`~/fms_prompts/fms/tools/run_suite.sh` (árbol de la rama): **1669 passed** en 774 s (base: 1663 + 6 nuevos).

## Limitaciones

- El certificado solo cubre custodia de máquinas, buffers y vehículos en las etapas listadas; un ciclo que
  pase por una pieza en movimiento o en proceso, por brazos o docks, queda en `UNKNOWN`.
- Con dos AMR y cuatro trabajos la ejecución termina hoy en `TIMEOUT` (presupuesto de rutas) y sigue así.
- No se previene ni resuelve el interbloqueo (P13-T07) ni se cubre la ejecución de planes fijos (`--plan`).
