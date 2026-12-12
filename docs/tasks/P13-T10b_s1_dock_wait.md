# P13-T10b — S1: atajo GOAL_HELD, parada clasificada por su tick y certificado dock_wait

Fecha: 2026-12-12. Tipo FEATURE, riesgo CRITICAL. Especificación: D-04, «Enmienda P13-T10 — atasco de S1 y
parada certificada». Base: `main` `1de291e`.

## Qué cambió

- `src/fms/experiments/local.py`
  - `goal_held(instance, vehicle_id, goal, segments, tick)`: verdadero si la posición del extremo de destino
    está a distancia ≤ `r_v + r_w + tolerancia` (radio+margen de cada AMR; tolerancia = la de
    `ReservationTable`) de un tramo estacionario de **otro** AMR que empieza en o antes de `tick` y termina en
    el horizonte (`end >= instance.horizon`). Es una prueba: cualquier llegada en `T ∈ [tick, H]` acaba con una
    retención en el destino que se cruza con esa en un intervalo cerrado común, así que `route` no puede dar
    `FOUND`.
  - `route_duration` (en `_dispatch`): **solo con `work_budget`**, antes de construir el grafo y de llamar a
    `route`, si `goal_held` sobre las retenciones de los demás AMR (las mismas que se pasan a la tabla de
    reservas) y la posición de `endpoint_positions`, la búsqueda se registra con estado `GOAL_HELD`, 0
    expansiones, y cuesta exactamente 1 unidad (`fms.routing.work_budget.charge(1)`). Sin `work_budget` no se
    evalúa (nada cambia en `simulate --replan`). Las decisiones del despachador no cambian: la respuesta sigue
    siendo «no encontrada».
  - Clasificación de la parada (P13-T10a-NF2), con la condición de parada sin cambios: `TIMEOUT` si el
    presupuesto (o el plazo de reloj sin `work_budget`) está agotado o si alguna búsqueda **del tick de parada**
    acabó `BUDGET_EXHAUSTED`; si no, el certificado de custodia (`classify_dispatch_wait`); si no lo da, el
    certificado `dock_wait`, que solo se acepta si `verify_dock_deadlock` lo acepta sobre
    `controller.checkpoint()`; si no, `UNKNOWN` (con el diagnóstico `DOCK_WAIT_REJECTED`).
  - El recibo publica el certificado aceptado (custodia o `dock_wait`) en `receipt['certificate']` con estado
    `DEADLOCK` (P13-T10a-NF1); la prueba sigue también en `diagnostics`.
- `src/fms/simulation/diagnostics.py`: `dock_wait_certificate(engine, instance, positions, pending, exclude=…)`
  (lado productor) construye `{kind: 'dock_wait', schema_version: 1, strategy: 'S1', tick, completed, active,
  pending_jobs, closed, alternatives, scope}` con el alcance de D-04.
- `src/fms/validation/order_deadlock.py`: `verify_dock_deadlock(instance, certificate, checkpoint)`, implementación
  independiente del productor (no importa `Engine`, `fms.experiments`, `fms.simulation.diagnostics`, `controller`
  ni `strategies`): (1) autentica y repite con `verify_hold`/`replay_prefix` (`_replay`, como los otros dos);
  (2) exige `tick` = checkpoint, nada en curso (estado repetido y `active` declarado vacíos) y ningún evento
  futuro ≤ horizonte (fin de ventana, fin de calendario, `ready` futuro de pieza o AMR, llegada `NEW_JOB`,
  cancelación efectiva pendiente, fin de `PATH_BLOCKED`, observación pendiente); (3) recalcula las elecciones
  de cada pieza pendiente (no terminada ni cancelada) y de cada AMR con las reglas de D-04 desde el estado
  repetido, `checkpoint['positions']` y la posición de los docks de la instancia; (4) calcula el mayor conjunto
  cerrado y acepta solo si contiene todas las pendientes (no vacías), coincide con `closed` declarado y las
  `alternatives` declaradas coinciden con las recalculadas. Códigos: `CHECKPOINT_INVALID`, `HOLD_INVALID`,
  `DOCK_WAIT_ACTIVE`, `DOCK_WAIT_FUTURE_EVENT`, `DOCK_WAIT_OPEN`, `DOCK_WAIT_CLOSED_SET_MISMATCH`,
  `CERTIFICATE_MALFORMED`; nunca lanza. `verify_order_deadlock` y `verify_custody_deadlock` no cambian.
- `tools/p13_evaluation/completeness.py`: `run_verdict` despacha explícitamente por `certificate['kind']`:
  `'order_wait'` → `verify_order_deadlock`; `'dock_wait'` → `verify_dock_deadlock`; sin clave `kind` (el
  certificado de custodia actual de `classify_dispatch_wait` no lleva `kind`) → `verify_custody_deadlock`;
  cualquier otro `kind` (incluido `'custody'`, `None` o no textual) → no completo. Las funciones se resuelven en
  el momento de la llamada desde el módulo `fms.validation.order_deadlock`.
- Tests: `tests/unit/test_s1_dock_wait.py` (nuevo) y
  `tests/integration/test_p13_t09c_completeness.py::test_s1_exhausted_work_budget_is_timeout_and_repeatable`
  (presupuesto 60 000 → 1 000: con el atajo la ejecución termina certificada en 2 001 unidades; además exige que
  un `TIMEOUT` no publique certificado).

Representación de los testigos: `alternatives[nodo] = [{choice, blocked_by}]`, con nodos `piece:<id>` y
`vehicle:<id>`. Elecciones de pieza: `C_source`/`C` → `vehicle:<v>` por cada AMR compatible, bloqueada por su
pieza a bordo o, si no está ya en el dock de recogida, por el primer AMR (orden de id) cuya pose retiene ese
dock; `MOVE` → `dock:<d>` por cada dock de destino, bloqueada por el AMR que lo retiene; `L`/`D`/`U` → máquina o
buffer como `classify_dispatch_wait`; otra etapa → `stage:<etapa>` libre. AMR cargado → `piece:<carga>`; vacío →
`pickup:<pieza>` por cada recogida compatible, bloqueada por el AMR que retiene ese dock; vacío sin recogidas →
sin elecciones (no se mueve en S1). Una pieza sin elecciones nunca se cierra.

## Oráculo del Decisor (`check_t10b.py all`, salida completa)

```text
[selftest]
  barrido contra oráculo perezoso: 2 mutantes aceptados (detectado)
[P] portable_cell S1 run_digest
  delay_low/0 status=FEASIBLE run_digest=96a4717f56d0e191891026bc2165e581cb6681a7e0d1844a308f66f26ccc2d94
  delay_high/0 status=FEASIBLE run_digest=10e6827a60de3e2afcaf2a332135c24ba86c611708c262322af54dd05d31d439
[R] completeness sobre recibos guardados de P13-T08b
  cell__delay_low__0__S0__1.json: True DEADLOCK: verify_order_deadlock accepts the saved certificate
  cell__delay_low__0__S3__1.json: True DEADLOCK: verify_order_deadlock accepts the saved certificate
  portable_cell__delay_low__0__S1__1.json: True FEASIBLE: verify_execution accepts the saved bundle
  cell__delay_low__0__S1__1.json: False status TIMEOUT is not complete
[A] S1 cell delay_low/0
  work_budget=200000: status=DEADLOCK budget={'limit': 200000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 2001}
  presupuesto por defecto: status=DEADLOCK budget={'limit': 20000000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 2001} run_digest=df5e1a75d778b87f9d4de8a7ef0964345a5c6e206f3bc7e202a0d11b57fd5966 cert={'kind': 'dock_wait', 'strategy': 'S1', 'tick': 175, 'closed': ['J1', 'J2', 'J3', 'J4', 'J5']}
  presupuesto por defecto: status=DEADLOCK budget={'limit': 20000000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 2001} run_digest=df5e1a75d778b87f9d4de8a7ef0964345a5c6e206f3bc7e202a0d11b57fd5966 cert={'kind': 'dock_wait', 'strategy': 'S1', 'tick': 175, 'closed': ['J1', 'J2', 'J3', 'J4', 'J5']}
  verify_dock_deadlock con Engine/experiments/diagnostics inutilizados: {'valid': True, 'diagnostics': '[]'}
[E] S1 expanded delay_low/0
  status=DEADLOCK budget={'limit': 20000000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 13031} run_digest=aaeb88490e43f461c5ac7aa11b3a01855b494545d341ddc92af82a8f48f7cbf8
  verify_dock_deadlock con Engine/experiments/diagnostics inutilizados: {'valid': True, 'diagnostics': '[]'}
ORACLE PASS (0 fallos)

real	1m58.726s
```

## S1 en cell y expanded, delay_low semilla 0 (`S1_WORK_BUDGET`, planes nominales congelados)

| instancia | estado | unidades usadas | tick de parada | búsquedas | FOUND | GOAL_HELD | BUDGET_EXHAUSTED | reconciliaciones | pared |
|---|---|---|---|---|---|---|---|---|---|
| cell | DEADLOCK (`dock_wait`) | 2 001 | 175 | 336 | 90 | 246 | 0 | 52 | 6,7 s |
| expanded | DEADLOCK (`dock_wait`) | 13 031 | 545 | 2 472 | 615 | 1 857 | 0 | 127 | 66,3 s |

Los tiempos de pared son informativos (una ejecución en esta máquina, sin otra carga salvo la suite), para
dimensionar los pilotos de P13-T08e; no deciden nada. Con `work_budget=200000` la traza y el certificado de
`cell` son idénticos a los de `S1_WORK_BUDGET` (parte A del oráculo).

Certificado `cell` (tick 175): `pending_jobs` = `closed` = J1, J2, J3, J4, J5. Testigos:
J1 `dock:sink_dock` ← AMR0; J3 `dock:dock_M2` ← AMR2; J4 `dock:dock_M1` ← AMR1; J2 y J5 (recogida en
`source_dock`): AMR0 ← AMR3 (retiene el dock), AMR1 ← J3, AMR2 ← J1, AMR3 ← J4 (a bordo); AMR0 vacío: recogidas
J2/J5 ← AMR3; AMR1/AMR2/AMR3 cargados con J3/J1/J4. Es el ciclo de docks de D-04 (AMR0 necesita `source_dock`,
que ocupa AMR3 con J4; J4 necesita `dock_M1`, que ocupa AMR1 con J3; …).

Certificado `expanded` (tick 545): `pending_jobs` = `closed` = J0, J1, J2, J4, J5, J6, J7, J8, J9, J10, J11 (J3
entregada). Piezas en `MOVE`: J0 `sink_dock` ← AMR2; J4 y J6 `dock_M4` ← AMR5; J7 `dock_M3` ← AMR3; J9 y J11
`dock_M5` ← AMR1. Piezas por recoger (J1, J2, J5, J8, J10): cada AMR cargado ← su pieza a bordo; AMR2 y AMR7
(vacíos) ← AMR3, AMR0 o AMR4 según el dock de recogida. AMR0, 1, 3, 4, 5 y 6 cargados con J11, J7, J9, J6, J0 y
J4.

## portable_cell

S1 `delay_low`/0 `run_digest` `96a4717f56d0e191891026bc2165e581cb6681a7e0d1844a308f66f26ccc2d94` y `delay_high`/0
`10e6827a60de3e2afcaf2a332135c24ba86c611708c262322af54dd05d31d439`: los de `results/p13_evaluation_b/manifest.json`
(parte P del oráculo).

## Tests y mutaciones

`tests/unit/test_s1_dock_wait.py`:
- `GOAL_HELD` actúa con retención hasta el horizonte (y más allá), en el umbral y dentro de la tolerancia; no
  actúa con retención que termina antes del horizonte, AMR a distancia mayor que el umbral, el propio AMR, una
  retención que empieza después del tick, un tramo en movimiento, ni sin `work_budget` (la función ni se
  evalúa; ningún intento `GOAL_HELD`).
- En la ejecución `cell` con 200 000 unidades: cada `GOAL_HELD` cuesta exactamente 1 unidad y su destino nunca
  se busca con `route` en ese tick.
- M8: el mutante «el atajo ignora el fin de la retención» hace fallar el contraejemplo de la retención que
  termina antes del horizonte.
- S1 `cell` `delay_low`/0 con 200 000 unidades → `DEADLOCK` `dock_wait` aceptado por `verify_dock_deadlock` y por
  `completeness.run_verdict`, `verify_hold` válido, < 1 000 000 unidades.
- M6: mover la pose de un AMR bloqueante (su dock queda libre). Con el checkpoint re-firmado (digest
  recalculado), la autenticación lo rechaza (`CHECKPOINT_INVALID`: `verify_checkpoint` recalcula la pose de
  despacho desde las trayectorias, así que no se puede construir un checkpoint con la pose movida que pase la
  autenticación sin reescribir también las trayectorias y la traza). Para probar el cierre en sí, el test
  sustituye la repetición por la del checkpoint genuino y entrega las posiciones movidas: el comprobador
  responde `DOCK_WAIT_OPEN`.
- M7: `active` declarado no vacío y un checkpoint intermedio con una acción en curso → `DOCK_WAIT_ACTIVE`; un
  evento futuro antes del horizonte (fin de un `PATH_BLOCKED` inyectado) → `DOCK_WAIT_FUTURE_EVENT`.
- `closed` parcial o vacío, `alternatives` alterados, tick distinto, traza manipulada y entradas mal formadas →
  rechazo sin excepción.
- M5: con `verify_dock_deadlock` sustituido por uno que rechaza, `run_verdict` lo llama una vez y no da completo;
  `kind` desconocido (`dock_wait_v0`, `custody`, `None`, lista) → no completo; despacho por `kind` a cada
  comprobador.
- NF2: una búsqueda agotada en un tick anterior ya no convierte la parada certificada en `TIMEOUT`; una del tick
  de parada sí.

## Límites

- Rutas bloqueadas a mitad de pasillo no se modelan: dejan la elección libre y el resultado `UNKNOWN`.
- La nueva clasificación de la parada (solo búsquedas del tick de parada; certificado `dock_wait`) también se
  aplica sin `work_budget`, como dice la especificación («o el plazo de reloj, solo sin `work_budget`»); el
  atajo `GOAL_HELD` solo con `work_budget`.
- Un `DEADLOCK` de S1 es de la política S1 (alcance publicado en `scope`), nunca `INFEASIBLE` de la instancia.

## P13-T10c (continuación en P13-T10d)

### Defecto de contrato y corrección

P13-T10b se abortó por un defecto de contrato comprobado por el Decisor: `tests/integration/test_strategies.py`
fijaba en `test_two_jobs_s1_honest_status` (línea 107) el estado `UNKNOWN` de S1 en `parallel_two_jobs`,
pero ese fichero no estaba permitido, así que la suite completa (AC10) y el alcance (AC2) no podían cumplirse a
la vez. P13-T10c se reemitió como P13-T10d con la precondición corregida y el fichero de test en el alcance.
Esta tarea parte de a958cf1 sin cambiar su implementación y solo cambia esa función de test.

### Cambio de `test_two_jobs_s1_honest_status`

Antes:

```python
    r = _run(two, cfg, 'S1', snap)
    m = r['strategy_metrics']
    assert r['status'] == m['status'] == 'UNKNOWN'
```

Después (el resto de las aserciones, la parametrización `unperturbed` / `all3_seed4` y `_same_as_direct` siguen
iguales; docstring actualizado):

```python
    from fms.validation.order_deadlock import verify_dock_deadlock
    r = _run(two, cfg, 'S1', snap)
    m = r['strategy_metrics']
    assert r['status'] == m['status'] == 'DEADLOCK'
    assert r['certificate']['kind'] == 'dock_wait'
    assert r['certificate']['closed'] == r['certificate']['pending_jobs'] == ['J1']
    assert verify_dock_deadlock(two[0], r['certificate'], r['checkpoint']) == {'valid': True, 'diagnostics': []}
```

### Certificado `dock_wait` de `parallel_two_jobs`

| caso | estado | tick | closed = pending_jobs | retraso J0 / J1 | verify_dock_deadlock |
|---|---|---|---|---|---|
| sin perturbar | DEADLOCK | 66 | ['J1'] | 28 / None | valid, sin diagnósticos |
| ALL3 semilla 4 | DEADLOCK | 85 | ['J1'] | 47 / None | valid, sin diagnósticos |

`alternatives` (igual en los dos casos):
`{"piece:J1": [{"choice": "dock:sink_dock", "blocked_by": ["vehicle:AMR0"]}], "vehicle:AMR0": [],
"vehicle:AMR1": [{"choice": "piece:J1", "blocked_by": ["piece:J1"]}]}`. J1 va a bordo de AMR1 y solo puede ir a
`sink_dock`, que retiene AMR0 parado y vacío (J0 terminada, sin recogidas pendientes); en S1 AMR0 no se mueve.
Los retrasos de J0 (28 y 47) son los de main: la parada es la misma, solo cambia su clasificación.

### Clasificación de la parada y `work_budget`

La clasificación de la parada (TIMEOUT / custodia / `dock_wait` / UNKNOWN) no depende de `work_budget`; solo el
atajo `GOAL_HELD` actúa con él. `_same_as_direct` compara `run_strategy` (con presupuesto) con `controller.run`
directo (sin él) y coinciden en estado, diagnósticos y traza.

### check_t10c.py

```
selftest: referencia aceptada, base rechazada, 11 mutantes PASS
static: PASS
dynamic: PASS
ORACLE PASS
```

### check_t10b.py (vuelto a ejecutar sobre esta rama)

```
[selftest]
  barrido contra oráculo perezoso: 2 mutantes aceptados (detectado)
[P] portable_cell S1 run_digest
  delay_low/0 status=FEASIBLE run_digest=96a4717f56d0e191891026bc2165e581cb6681a7e0d1844a308f66f26ccc2d94
  delay_high/0 status=FEASIBLE run_digest=10e6827a60de3e2afcaf2a332135c24ba86c611708c262322af54dd05d31d439
[R] completeness sobre recibos guardados de P13-T08b
  cell__delay_low__0__S0__1.json: True DEADLOCK: verify_order_deadlock accepts the saved certificate
  cell__delay_low__0__S3__1.json: True DEADLOCK: verify_order_deadlock accepts the saved certificate
  portable_cell__delay_low__0__S1__1.json: True FEASIBLE: verify_execution accepts the saved bundle
  cell__delay_low__0__S1__1.json: False status TIMEOUT is not complete
[A] S1 cell delay_low/0
  work_budget=200000: status=DEADLOCK budget={'limit': 200000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 2001}
  presupuesto por defecto: status=DEADLOCK budget={'limit': 20000000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 2001} run_digest=df5e1a75d778b87f9d4de8a7ef0964345a5c6e206f3bc7e202a0d11b57fd5966 cert={'kind': 'dock_wait', 'strategy': 'S1', 'tick': 175, 'closed': ['J1', 'J2', 'J3', 'J4', 'J5']}
  presupuesto por defecto: status=DEADLOCK budget={'limit': 20000000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 2001} run_digest=df5e1a75d778b87f9d4de8a7ef0964345a5c6e206f3bc7e202a0d11b57fd5966 cert={'kind': 'dock_wait', 'strategy': 'S1', 'tick': 175, 'closed': ['J1', 'J2', 'J3', 'J4', 'J5']}
  verify_dock_deadlock con Engine/experiments/diagnostics inutilizados: {'valid': True, 'diagnostics': '[]'}
[E] S1 expanded delay_low/0
  status=DEADLOCK budget={'limit': 20000000, 'max_events': 100000, 'type': 'deterministic', 'unit': 'work_units', 'used': 13031} run_digest=aaeb88490e43f461c5ac7aa11b3a01855b494545d341ddc92af82a8f48f7cbf8
  verify_dock_deadlock con Engine/experiments/diagnostics inutilizados: {'valid': True, 'diagnostics': '[]'}
ORACLE PASS (0 fallos)
```

### Suite completa

`~/fms_prompts/fms/tools/run_suite.sh` desde la raíz de un worktree limpio de la rama (sin `state/`):
`1818 passed in 1172.54s (0:19:32)`, exit 0.
