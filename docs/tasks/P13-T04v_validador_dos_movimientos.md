# P13-T04v — Validador de checkpoints con dos movimientos activos

Tipo: BUGFIX · Riesgo: CRITICAL · Hallazgo de origen: P13-T04b-NF1 (defecto de contrato de P13-T04b).

## Causa raíz

`fms.validation.perturbations.check_prefix_geometry` reconstruye la trayectoria del prefijo de un
checkpoint añadiendo, para cada movimiento activo (`MOVE`/`EMPTY_MOVE` con `vehicle_id`), los
`pending_segments` del checkpoint enlazados a esa acción. El bucle recorría **todos** los
`pending_segments` para **cada** movimiento activo, sin filtrar por `vehicle_id`, y los reetiquetaba con
el `action_id`/`job_id` de ese movimiento. Con dos movimientos activos (vehículos distintos) cada
segmento quedaba duplicado y atribuido también a la acción del otro vehículo, de modo que
`validation/spatial.verify` informaba causas falsas (`ACTION_LINK`, `ACTION_COVERAGE`, `CONTINUITY`,
`MOVE_ENDPOINT`) y un estado seguro con dos movimientos activos nunca podía aceptarse. Además, si no había
ningún movimiento activo, los `pending_segments` se ignoraban en silencio.

## Semántica nueva

1. Cada movimiento activo recibe exactamente los `pending_segments` cuyo `vehicle_id` es el suyo,
   enlazados a su acción como antes (`action_id` = id para `MOVE`, `'timeline/'+id` para `EMPTY_MOVE`;
   `job_id` de la acción para `MOVE`, `None` para `EMPTY_MOVE`). Ningún segmento se duplica.
2. Todo `pending_segment` cuyo `vehicle_id` no sea el de un movimiento activo rechaza el checkpoint con
   `ValueError('pending segment without an active movement of its vehicle')`, también cuando no hay
   ningún movimiento activo.
3. Con cero o un movimiento activo y segmentos solo de ese vehículo, el resultado es idéntico al anterior
   (la comprobación nueva no se dispara y el filtro no descarta nada).
4. El resto de comprobaciones (cobertura de la línea de tiempo completada, relleno estacionario hasta el
   horizonte, `verify` con `check_terminal=False`) no cambia.
5. El resultado no depende del orden de `pending_segments` ni de las acciones activas (los segmentos se
   ordenan por vehículo y tiempo antes de rellenar huecos, y `verify` es independiente del orden).

Cambio: 4 líneas en `check_prefix_geometry` (conjunto de vehículos en movimiento, rechazo de segmentos
huérfanos, filtro por vehículo en el bucle). Ninguna otra función tocada.

## Por qué no debilita el validador

- Todo lo que antes se rechazaba por una causa verdadera se sigue rechazando: la trayectoria que falta de
  un movimiento activo da `ACTION_COVERAGE` (ya no la tapa el segmento del otro vehículo), un drenado
  físicamente inseguro da `VEHICLE_COLLISION`, un destino incorrecto da su causa física.
- Lo único que pasa a aceptarse es lo que solo se rechazaba por la duplicación (causas falsas).
- Caso nuevo rechazado: segmento pendiente de un vehículo sin movimiento activo (antes se ignoraba con
  cero movimientos activos, o se atribuía a la acción de otro vehículo).
- Un segmento reetiquetado con el `vehicle_id` de otro vehículo en movimiento sigue rechazándose (la
  trayectoria del vehículo real queda sin cubrir y la del otro es discontinua).

## Test de regresión

`tests/integration/test_two_active_moves.py` con la fixture `tests/fixtures/checkpoint_two_active_moves.json`
(copia exacta de la del Decisor). Antes de la corrección: 6 fallos de 9. Después: 9 pasan.

## Salida de los comandos de aceptación

- AC1 `check_two_active_moves.py`: `ORACLE PASS` (en main: `ORACLE FAIL (8)`).
- AC2 `pytest tests/integration/test_two_active_moves.py`: `9 passed`.
- AC3 `cmp` de la fixture: igual.
- AC4 `check_unavailability.py`: `ORACLE PASS`.
- AC5 `check_revealed_durations.py`: `ORACLE PASS`.
- AC6 `check_observation_basis.py`: `ORACLE PASS`.
- AC7 `check_plan_execution.py`: `ORACLE PASS`.
- Tests obligatorios (6 ficheros de integración): `252 passed`.
- AC8 `run_suite.sh`: `1505 passed`, salida 0.

## Siguiente paso

P13-T04b (TRANSPORT_DELAY) se re-emitirá adoptando su rama (commit `a49743b`), que con esta corrección
del validador debe dar en `--plan` `SAFE_STOP_FAILED` solo con causa física.
