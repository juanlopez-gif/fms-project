# P13-T07a — Realizaciones emparejadas entre estrategias (`realization_key=job_sequence`)

## Definición de la clave

`PerturbationConfig` tiene un campo opcional `realization_key: "action" | "job_sequence"` (por defecto
`"action"`). Con el valor por defecto el campo **no aparece** en el volcado (`model_dump`), así que la
configuración y su hash son los de antes, y todos los sorteos siguen indexados por el id de la acción.

Con `realization_key="job_sequence"` el evento de sorteo de los retrasos de duración (categorías
`process`, `handling` y `transport`) es:

- `job/<job_id>/<type>/<k>` si la acción tiene `job_id`;
- `vehicle/<vehicle_id>/<type>/<k>` si no lo tiene (EMPTY_MOVE);

donde `k` (0, 1, …) es el número de acciones del mismo trabajo (o vehículo) y el mismo tipo que empezaron
antes en la ejecución. El retraso es `minimum + int(sha256("<seed>:<categoría>:<evento>"),16) % (maximum-minimum+1)`
(la misma función `draw`). Los demás sorteos (latencia de observación, ventanas, bloqueos, cancelaciones,
trabajos nuevos, fallos) no cambian.

Así la misma operación física (trabajo, tipo, ordinal) recibe el mismo retraso tanto si la ejecuta el
plan (S0, ids `action:[…]`) como el despachador voraz (S1, ids `policy/<n>`).

## Implementación

- `simulation/perturbations.py`: el campo, `duration_delay(config, action, ordinal=None)` (con
  `job_sequence` exige un ordinal entero ≥ 0, si no `ValueError`), `realize_movement(..., ordinal=None)`,
  `realization_owner` y `realization_ordinals(events)`.
- `simulation/engine.py`: `Engine.next_ordinal(a)` cuenta las acciones iniciadas (activas o completadas
  en el estado físico, que se revierte con cada transacción) del mismo dueño y tipo; `actual_duration` lo
  usa con `job_sequence`.
- `simulation/controller.py` y `simulation/plan_execution.py`: `prepare`, el movimiento realizado y las
  métricas (`process_delay`, `handling_delay`) usan el ordinal de cada acción (orden de los START de la
  traza). En un mismo lote de `run_plan`, un miembro anterior del mismo dueño y tipo cuenta como iniciado
  antes (orden del lote: start, id).
- Reanudación (`scheduling/replan.restore`): sin cambios de código; el motor reanudado se reconstruye
  reproduciendo la traza verificada, de modo que su estado físico da los mismos ordinales que la
  ejecución ininterrumpida (lo comprueba `test_checkpoint_resume_with_job_sequence`).
- Validación independiente: `validation/history.History._delay` calcula el ordinal con sus propios START
  reproducidos y `validation/perturbations.realization_event/realization_events/expected_delay` calculan
  el evento sin importar el motor ni el productor (el test AST de P13-T05 sigue pasando). `verify_execution`
  comprueba las duraciones del plan con los eventos de la traza (`KeyedDelays`), y rechaza una ejecución
  cuyas duraciones no corresponden a la clave declarada en la configuración del bundle.

## Límites

- Los EMPTY_MOVE se indexan por vehículo (`vehicle/<vehicle_id>/EMPTY_MOVE/<k>`): su número y orden
  dependen de la estrategia, así que entre estrategias su emparejamiento es solo por ordinal, no por
  operación física.
- Dos acciones del mismo dueño y tipo que empiezan en el mismo tick se ordenan por el orden de inicio del
  motor (START de la traza); `run_plan` asigna ordinales en orden (start, id) dentro del lote. Si ambos
  órdenes difirieran, el validador independiente rechazaría la ejecución (no se acepta en silencio).
- El validador con `job_sequence` cuenta los START previos en O(n) por acción (solo con esta clave).

## Evidencia

Oráculo del Decisor (`check_paired_realizations.py`, árbol del commit de la tarea):

```
PASS A1 default dump omits realization_key (hash unchanged)
PASS A2 default draw keyed by action id
PASS B1 job_sequence kept in dump
PASS B2 unknown realization_key rejected
PASS B3 PROCESS draw = job/<job>/PROCESS/<k>, independent of action id
PASS B4 EMPTY_MOVE draw = vehicle/<vehicle>/EMPTY_MOVE/<k>
PASS B5 job_sequence without ordinal raises ValueError
PASS C0 nominal plan solved
PASS C1 S1 FEASIBLE and executable
PASS C2 independent verify_execution accepts S1
PASS C3 S1 process_delay = sum of keyed draws
PASS C4 S1 handling_delay = sum of keyed draws
PASS C5 S0 completed at least one service action
PASS C6 S0 service durations = planned + keyed draw
PASS C7 S0 and S1 share keyed events with different action ids (paired realization)
PASS D0 scenario discriminates action-id and job_sequence draws
PASS D1 verify_execution rejects a bundle whose key was dropped
ORACLE PASS
```

Modo `--harness` (clave por defecto): `ORACLE PASS` (incluye H1: con la clave histórica S0 y S1 no
comparten eventos).

Los 12 oráculos de no regresión de P13 (T02c…T06): `ORACLE PASS`.

Test nuevo `tests/unit/test_paired_realizations.py`: 4 passed. Una mutación del validador (ordinal global
por tipo en vez de por trabajo) hace fallar 3 de los 4.

Suite completa (`~/fms_prompts/fms/tools/run_suite.sh`): `1673 passed in 795.85s`.
