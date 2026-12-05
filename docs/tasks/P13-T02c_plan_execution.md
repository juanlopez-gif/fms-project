# P13-T02c — Ejecución de un plan espacial: retención insegura tras una desviación

Continúa la rama de P13-T02b (commit `60bed4d`, adoptado). Ese trabajo ya ejecutaba un plan FLEET_SPATIAL con
el controlador simulado (`fms simulate --plan P --perturbations C`), reproducía el plan sin retrasos y,
ante una desviación, drenaba sin apropiación y publicaba una retención autenticada. Esta tarea corrige el
único caso que quedaba sin tratar: **la retención insegura**. El resto de P13-T02b no se rehace (véase
`docs/tasks/P13-T02b_plan_execution.md`).

## Qué corrige respecto a P13-T02b

En `60bed4d`, si el motor rechazaba con `Violation` un paso del drenado, la excepción escapaba de `run_plan`:
la CLI salía 2 (como si fuera un rechazo de entrada) y no publicaba nada. Una parada insegura quedaba sin
registrar. Con `handling` uniforme en [0,2], 21 de 40 semillas acababan así.

Cambio (`src/fms/simulation/plan_execution.py`):

- `PlanExecution._hold` captura el `Violation` del motor en el bucle de drenado. Como `Engine.advance` es
  transaccional, el estado queda en el último instante aceptado; el drenado se detiene ahí y las acciones que
  no pudieron terminar siguen en `state.active`.
- El paso previo a la retención (completar lo que termina en el instante de la desviación) también puede
  lanzar `Violation`; se captura igual y se pasa a `_hold`.
- El registro `PLAN_DEVIATION` de `safe_stops` se conserva y recoge el diagnóstico: campo
  `engine_violation` (código, detalle, acción, recurso, instante) y un sufijo en `reason`
  (`drain rejected by the engine: LOCATION_CAPACITY ...`). Se añade `drained` (true/false); `drained_at` y
  `retained_state` son los del último estado aceptado.
- `run_plan` toma el checkpoint final con `pending_segments` = segmentos de los movimientos aún activos
  (vacío si el drenado terminó) y se lo pasa sin alterar a `verify_hold`. Si `valid=false`, el estado es
  `SAFE_STOP_FAILED` (lógica ya existente).
- `export_run` no cambia: publica `checkpoint.json` solo si `verify_checkpoint` lo acepta, y si no
  `rejected_checkpoint.json`; `replay_report.json` es el informe de `verify_hold` tal cual. La CLI sale 4.

## Semántica

Desviación: una acción sigue en curso en su `end` planificado. Desde ese instante no arranca nada y no se
reprograma nada; lo empezado se drena sin apropiación. La traza nunca es COMPLETED, no hay bundle
executable y la CLI sale 4. El desenlace lo decide el comprobador independiente (`verify_hold`):

- **4a — retención segura**: el drenado termina y `verify_hold` da `valid=true`. Se publica
  `checkpoint.json` (drenado, `state.active` vacío) y `replay_report.json` válido; traza `SAFE_STOP`.
  Sin cambios respecto a P13-T02b.
- **4b — retención insegura**: el motor rechaza un paso del drenado, o el drenado termina y `verify_hold` da
  `valid=false`. Se publica el checkpoint del último estado aceptado (en la práctica `rejected_checkpoint.json`),
  `replay_report.json` con `valid=false`, `actual_trace.json` con estado `SAFE_STOP_FAILED`, `safe_stops.jsonl`,
  `commands.jsonl` y `observations.jsonl`. Nunca se publica `valid=true`, nunca se fabrica un informe propio,
  nunca se apropia ni se reprograma, nunca se sale con 2.

## Por qué 4b es inevitable sin replanificación (ejemplo del dock)

Plan canónico de `instances/demo/cell.yaml`, escenario `{"seed":1,"handling":{"distribution":"uniform","minimum":1,"maximum":1}}`:
AMR0 está en `source_dock` haciendo `C_source` de J3 (planificada hasta t=5, real hasta t=6). Mientras tanto
AMR1 ya vuela (`EMPTY_MOVE timeline:18`, planificado 0→6) hacia ese mismo dock, de capacidad 1. En t=5 se
detecta la desviación; en t=6 la llegada de AMR1 dejaría dos vehículos en el dock y el motor la rechaza
(`LOCATION_CAPACITY`). Sin frenar o desviar a AMR1 (apropiación o replanificación, que son P13-T07) ninguna
ejecución evita el conflicto. `verify_hold` del checkpoint de t=5 (con el EMPTY_MOVE aún activo y su
segmento pendiente) da `valid=false` (`CHECKPOINT_INVALID`, colisión AMR0/AMR1 en t=6); se publica
`rejected_checkpoint.json` y la CLI sale 4.

## Tests

`tests/integration/test_plan_execution.py` conserva las cuatro pruebas de P13-T02b sin cambios y añade:

- `test_unsafe_hold_is_detected_and_published_invalid`: caso de referencia; `SAFE_STOP_FAILED`, registro
  `PLAN_DEVIATION` de la acción `action:["J3",null,"C_source"]` en t=5, `engine_violation` LOCATION_CAPACITY en
  t=6, ningún START reprogramado ni posterior a la desviación, checkpoint en t=5 con la acción desviada aún en
  `state.active` y los segmentos de los movimientos activos, `safe_stop_report` igual a `verify_hold`
  independiente (`valid=false`), y determinismo.
- `test_cli_publishes_unsafe_hold_with_exit_4`: por la CLI, salida 4, `rejected_checkpoint.json` sin
  `checkpoint.json`, sin bundle, traza `SAFE_STOP_FAILED`, `replay_report.json` igual a `verify_hold`
  independiente, y ficheros idénticos byte a byte entre dos ejecuciones.

Comprobación adicional (fuera de los tests): handling uniforme [0,2], semillas 8–39 → 16 `SAFE_STOP` y
16 `SAFE_STOP_FAILED`, ninguna excepción sin capturar y `valid=false` en todas las inseguras.

## Limitaciones

- No hay replanificación ni reparación: con retrasos de manipulación la mitad de las desviaciones acaban en
  retención insegura. Evitarla (frenar, desviar o reprogramar) es P13-T07.
- Cuando el drenado se detiene con dos movimientos activos, el checkpoint no es restaurable
  (`check_prefix_geometry` asigna todos los `pending_segments` a cada movimiento activo); se publica como
  `rejected_checkpoint.json`, que es justamente lo exigido.
- El drenado se detiene en el primer `Violation`; las acciones que habrían terminado después en otros
  recursos no se completan en la simulación (quedan en `state.active`).
- El fallo de `spatial-portfolio` en `p5_spatial.yaml` sigue sin corregir (hallazgo de P13-T02b).

## Comandos de aceptación (rama `task/P13-T02c-unsafe-hold`)

```
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T02c/check_plan_execution.py "$PWD"
129 PASS, 0 FAIL (secciones A, B, C, D y E)
PASS [D] checkpoint rechazado publicado como rejected_checkpoint.json; no hay checkpoint.json restaurable
PASS [D] la causa física (colisión / capacidad del dock) consta en replay_report.json o safe_stops.jsonl
PASS [D] actual_trace.json / safe_stops.jsonl / rejected_checkpoint.json / replay_report.json idénticos
  [E] desenlaces observados: ['False', 'True']
PASS [E] el barrido incluye al menos una retención insegura detectada
ORACLE PASS

$ env PYTHONPATH="$PWD/src" ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_plan_execution.py
6 passed in 44.47s

$ grep -q 'SAFE_STOP_FAILED' tests/integration/test_plan_execution.py   # exit 0

$ ~/fms_prompts/fms/tools/run_suite.sh
1455 passed in 597.89s (0:09:57)
```
