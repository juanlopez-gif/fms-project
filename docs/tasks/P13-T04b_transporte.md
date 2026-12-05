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
--portfolio-strategy portfolio`), con `{"seed":0,"transport":{"distribution":"constant","minimum":1,"maximum":1}}`:
**SAFE_STOP_FAILED** honesto. Traza: `START 0 timeline:0 EMPTY_MOVE (AMR0, plan 0–4, real 0–5)`,
`START 0 timeline:18 EMPTY_MOVE (AMR1, plan 0–6, real 0–7)`, `END 5 timeline:0`. En t=4 `timeline:0` sigue
en curso → PLAN_DEVIATION. El drenado de `timeline:18` (fin real 7) lleva a AMR1 a `source_dock`, donde
sigue AMR0, y el motor lo rechaza (`LOCATION_CAPACITY ('dock','source_dock') has 2 vehicles`, t=7): queda
registrado en `engine_violation` del PLAN_DEVIATION. `verify_hold` sobre el checkpoint retenido es inválido
por causa física (`CHECKPOINT_INVALID: VEHICLE_COLLISION ... AMR0/AMR1`). Se publica
`rejected_checkpoint.json`, nunca un bundle executable.

### Corrección de la afirmación del ciclo 1 y desenlace multivehículo tras P13-T04v
El informe del ciclo 1 de P13-T04b afirmaba que la causa del rechazo **nunca** era
`ACTION_LINK`/`ACTION_COVERAGE`. Era falso en general: solo valía con a lo sumo un movimiento activo
retenido. Con dos o más movimientos activos (p. ej. `{"seed":4,"transport":uniform 0–3}`: `timeline:0` de
AMR0 con d=2 y `timeline:18` de AMR1, ambos en curso en t=4), el validador de entonces
(`check_prefix_geometry`) asignaba todos los `pending_segments` a cada movimiento activo y añadía
`CONTINUITY`, `ACTION_LINK` y `ACTION_COVERAGE` falsos junto a la causa física (defecto de contrato de
P13-T04b, verificador del ciclo 1: 6 de 100 escenarios multivehículo).

**P13-T04v** (merge `3a9b7fd`) corrigió el validador: cada movimiento activo recibe solo los
`pending_segments` de su vehículo y se rechazan los huérfanos. Esta rama (P13-T04b2) adopta el trabajo de
P13-T04b (`a49743b`) y fusiona `main` con esa corrección, sin tocar `src/fms/validation/**`. Resultado
actual con `--plan` en `cell.yaml` y `transport` uniforme 0–3:

- Semilla 4 (el caso del defecto): **SAFE_STOP_FAILED** con causa física solamente:
  `CHECKPOINT_INVALID: VEHICLE_COLLISION AMR0/AMR1 t=6.0` (`timeline/timeline:0` contra
  `timeline/timeline:18`); el motor rechaza el drenado por `LOCATION_CAPACITY ('dock','source_dock')
  has 2 vehicles` (t=6). Sin `ACTION_LINK`, `ACTION_COVERAGE` ni `CONTINUITY`.
- Semillas 0–39 (oráculo `P13-T04b2/check_multi_vehicle_plan.py`): 40 desenlaces honestos, 30
  SAFE_STOP_FAILED todos por `VEHICLE_COLLISION` y el resto retenciones válidas por `verify_hold`;
  4 escenarios retienen dos o más movimientos activos.
- Test `test_plan_multi_vehicle_outcome_is_honest` (semillas 0–7): falla sobre `a49743b` sin la
  corrección (semilla 4) y pasa sobre la rama.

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
- AC1 `P13-T04b/check_transport_delay.py`: `ORACLE PASS` (A, T_portable, T_narrow, L_portable, R y P en PASS;
  P: `simulate --plan` sale 4, SAFE_STOP_FAILED con `VEHICLE_COLLISION`, NO VACUO).
- AC2 `pytest tests/integration/test_transport_delay.py`: `23 passed` (15 del ciclo 1 + 8 multivehículo).
- AC3 `P13-T03b/check_revealed_durations.py`: `ORACLE PASS`.
- AC4 `P13-T04a2/check_unavailability.py`: `ORACLE PASS`.
- AC5 `P13-T03a/check_observation_basis.py`: `ORACLE PASS`.
- AC6 `P13-T02c/check_plan_execution.py`: `ORACLE PASS`.
- AC7 `run_suite.sh` (rama P13-T04b2, con `main` fusionado): `1528 passed in 689.53s`, salida 0.
- AC9 `P13-T04b2/check_multi_vehicle_plan.py`: `ORACLE PASS` (40 semillas; 30 SAFE_STOP_FAILED por
  `VEHICLE_COLLISION`, 10 retenciones válidas; 4 con dos o más movimientos activos).
- AC10 `P13-T04v/check_two_active_moves.py`: `ORACLE PASS`.
- AC11 la rama contiene `a49743b` y `3a9b7fd`; `src/fms/validation` idéntico a `3a9b7fd`.
