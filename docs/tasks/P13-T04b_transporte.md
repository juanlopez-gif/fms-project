# P13-T04b — Retraso de transporte sembrado (TRANSPORT_DELAY)

Segunda parte de P13-T04 (perturbaciones). PROCESS_DELAY ya existía (categoría `process`, P13-T03b).
Esta tarea añade la categoría sembrada `transport`, aplicada por el mundo simulado a MOVE y EMPTY_MOVE.
PATH_BLOCKED, NEW_JOB y JOB_CANCELLED quedan para P13-T04c.

## Semántica
- **Esquema** (`fms.simulation.perturbations.PerturbationConfig`): nuevo campo `transport: Delay`
  (mismo modelo que `process`/`handling`: `constant` o `uniform`, cotas enteras `>= 0`, sin claves
  extra; por defecto constante 0). Si `transport` es el valor por defecto (ausente o constante 0), el
  serializador lo omite: el volcado y el `config_hash` de las configuraciones existentes no cambian.
- **Sorteo**: `duration_delay(config, a)` devuelve `draw(config, 'transport', a['id'])` para MOVE y
  EMPTY_MOVE (antes 0). Los sorteos de `process` y `handling` no cambian (claves por categoría).
- **Realización** (`realize_movement(config, a, segmentos)`, función única usada por
  `Controller.execute` y `PlanExecution._movement`): con retraso `d > 0`, el movimiento se realiza como
  una retención estacionaria del vehículo en su pose de origen (misma posición y orientación; segmento
  del mismo tipo que el primer segmento de la ruta, con su `action_id`/`job_id`/`loaded`) durante
  `[start, start+d]`, seguida de los segmentos nominales de la ruta desplazados `d` ticks. El fin
  realizado es el fin nominal + `d` (lo aplica `Controller.prepare`, como los retrasos de proceso).
  Con `d = 0` los segmentos son los nominales, sin cambios.

## Cómo se revela al despachador
El despachador residual (`experiments/local.py`) reserva la ruta y decide con la duración nominal
(el ensayo de decisión de `Controller.execute` se hace sin perturbaciones). El mundo aplica `d` justo
antes del arranque físico; la comprobación geométrica previa, `pending_segments`, las poses y los
checkpoints usan los segmentos realizados. El despachador solo conoce el fin real al recibir la
observación capturada en la llegada (con latencia de observación si la hay). Tras `execute`, el
controlador expone `realized_movement`, y el despachador registra en `paths` esos segmentos (no los
nominales de `routes[key]`): la trayectoria publicada (`paths`, checkpoints, `trajectories.json`) es la
realizada y el checkpoint vivo cubre exactamente cada acción. Sin controlador el comportamiento es
idéntico al de antes.

## Comportamiento en `--plan`
`PlanExecution._movement` devuelve los segmentos realizados, tanto los pendientes (poses y
checkpoints) como los registrados al terminar. Un movimiento retrasado sigue activo en su fin
planificado: se trata como los retrasos de proceso, **PLAN_DEVIATION**, ninguna acción nueva arranca,
nada se reprograma, el trabajo empezado se drena sin expropiar y la CLI sale con 4.

Desenlace observado en `instances/demo/cell.yaml` (plan `solve --profile spatial-portfolio
--portfolio-strategy portfolio`), con `{"seed":0,"transport":{"distribution":"constant","minimum":1,"maximum":1}}`
(y con todas las semillas 0–5 probadas, constante 1 y uniforme 1–3): **SAFE_STOP_FAILED** honesto.
Traza: `START 0 timeline:0 EMPTY_MOVE (AMR0, plan 0–4, real 0–5)`, `START 0 timeline:18 EMPTY_MOVE
(AMR1, plan 0–6, real 0–7)`, `END 5 timeline:0`. En t=4 `timeline:0` sigue en curso → PLAN_DEVIATION.
El drenado de `timeline:18` (fin real 7) lleva a AMR1 a `source_dock`, donde sigue AMR0, y el motor lo
rechaza (`LOCATION_CAPACITY ('dock','source_dock') has 2 vehicles`, t=7): queda registrado en
`engine_violation` del PLAN_DEVIATION. `verify_hold` sobre el checkpoint retenido (t=5) es inválido por
causa física: `CHECKPOINT_INVALID: VEHICLE_COLLISION ... AMR0/AMR1 t=7.0, other_action_id
timeline/timeline:18`. Se publica `rejected_checkpoint.json`, nunca un bundle executable, y la causa
nunca es `ACTION_LINK`/`ACTION_COVERAGE` (la trayectoria realizada es coherente con las acciones).

## Límites conocidos
- El validador (`src/fms/validation/**`, sin tocar) reproduce el motor y comprueba la geometría y la
  cobertura de la trayectoria, pero **no** comprueba que la duración de un movimiento espacial
  corresponda al sorteo de `transport`: queda para el comprobador independiente P13-T05.
- Solo se modela la retención en el origen: no hay retrasos a mitad de ruta ni cambios de ruta.
- `metrics.json` no gana claves (no hay `transport_delay`); el retraso se ve en la traza y la trayectoria.
- `--plan` no reacciona a la desviación (reprogramar es P13-T07).
- Ninguna instancia de `instances/perturbations/` genera EMPTY_MOVE en el despachador residual; el
  EMPTY_MOVE retrasado se prueba con `Controller.execute` directo y en `--plan` sobre la celda demo.

## Salida de los comandos de aceptación
Ejecutados desde la raíz del árbol de la rama:

- `fms simulate --instance instances/perturbations/portable_cell.json --perturbations C --replan --out O`
  con `C={"seed":3,"transport":{"distribution":"constant","minimum":3,"maximum":3}}`: sale 0,
  `{"status": "FEASIBLE", "executable": true}` (antes salía 2 por campo extra).
- AC1 `check_transport_delay.py`: `ORACLE PASS` (A, T_portable, T_narrow, L_portable, R y P en PASS;
  P: `simulate --plan` sale 4, SAFE_STOP_FAILED con `VEHICLE_COLLISION`, NO VACUO).
- AC2 `pytest tests/integration/test_transport_delay.py`: `15 passed`.
- AC3 `P13-T03b/check_revealed_durations.py`: `ORACLE PASS`.
- AC4 `P13-T04a2/check_unavailability.py`: `ORACLE PASS`.
- AC5 `P13-T03a/check_observation_basis.py`: `ORACLE PASS`.
- AC6 `P13-T02c/check_plan_execution.py`: `ORACLE PASS`.
- AC7 `run_suite.sh`: `1511 passed in 650.48s`, salida 0.
