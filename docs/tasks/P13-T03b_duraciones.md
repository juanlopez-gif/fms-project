# P13-T03b — Duraciones reveladas al completar

## Frontera decisión/mundo
- **Decisión** (`dispatch.commit` y el preflight de `Controller.execute`): solo maneja la duración
  **nominal**. `commit` ya no llama a `prepare`; el preflight usa un motor de prueba con
  `perturbations=None`.
- **Mundo** (`Controller.execute`): tras el preflight nominal aplica la duración realizada
  (`self.prepare`: nominal + `duration_delay`) justo antes del arranque físico, ensaya la acción realizada
  sin efectos en hardware (un rechazo sigue siendo `Violation` sin orden emitida), emite la orden y el
  evento START con la acción realizada y **devuelve la acción física realizada** (también con duración 0).
- `commit` usa la acción devuelta para timelines, paths y decisiones. Como la ejecución es serial, el
  despachador solo conoce la duración realizada cuando la acción ha terminado.
- `controller=None`, `plan_execution.py` y el replay nominal no cambian.

## Límite conocido (para BACKLOG, P13-T04/T05)
- La orden registrada (`HardwareCommand.payload`) y la instantánea del motor llevan la duración realizada
  desde el arranque, porque `check_adapter_history` exige payload == acción del START. Cambiarlo toca el
  validador (CRITICAL): anotado para P13-T05.
- El rechazo del mundo de una acción realizada que no cabe en calendario u horizonte se conoce al arrancar
  (modelado como perturbación en P13-T04, MACHINE_UNAVAILABLE).

## Aceptación
Resultados verificados (informe de verificación, commit `57de84b`):
- `check_revealed_durations.py`: ORACLE PASS (S y E).
- `tests/integration/test_revealed_durations.py` más `test_observation_basis`, `test_perturbations` y `test_plan_execution`: 217 passed.
- Oráculos de P13-T03a y P13-T02c: ORACLE PASS.
- Suite completa (`run_suite.sh`): 1469 passed, salida 0.
- Equivalencia con la base `841a896` en 10 escenarios adversariales adicionales del Verificador: artefactos idénticos.
