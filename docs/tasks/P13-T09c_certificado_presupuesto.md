# P13-T09c — certificado `order_wait` en la parada de S0/S2 y presupuesto determinista de S1

Tarea FEATURE, riesgo HIGH. Base `main` `ed0fdd3`. Semántica: D-04, Enmiendas P13-T09, P13-T09b y la nueva
**Enmienda P13-T09c** (añadida al final de `docs/decisions/D-04-estrategias-replanificacion.md`).

## Qué cambió

- `src/fms/simulation/plan_execution.py`: en la parada de `ShiftExecution` (S0) sin certificado de custodia,
  se construye el certificado `order_wait` (plan nominal, `plan_digest`, `tick`, `completed`, `active`,
  `pending`, testigos (i)/(ii) `resource`/`chain`, (a) `interlock` y (c) `clearance`, `scope`).
  `execution_receipt` llama a `verify_order_deadlock` sobre el checkpoint del propio recibo: si acepta,
  `status = DEADLOCK`, `certificate` = el `order_wait`, el certificado de custodia previo pasa a
  `custody_certificate` y el diagnóstico declara el alcance de la política (sin la palabra INFEASIBLE). Si
  no acepta, el recibo queda como antes (UNKNOWN con certificado de custodia). La ejecución no cambia.
- La habilitación es por clase exacta (`ShiftExecution._order_wait_strategy`): `ShiftExecution` → `S0`,
  `LocalRepairExecution` (S2) → `S2`, con el plan NOMINAL (no el retemporizado). S3
  (`ReoptimizationExecution`, subclase de S2; `reoptimization.py` no se toca) no lo emite.
- `src/fms/simulation/strategies.py`: `S1_WORK_BUDGET = 20_000_000`; `run_strategy(..., work_budget=None)`.
- `src/fms/simulation/controller.py`: `run(..., work_budget=None)` lo pasa a `dispatch`.
- `src/fms/experiments/local.py`: `dispatch(..., work_budget=None)`. Con presupuesto, el reloj es el
  contador de `fms.routing.work_budget` (dentro de `session()`, relativo al inicio de `dispatch`, una unidad
  por iteración del bucle de decisión), límite de búsquedas `limit − 8` (reserva), grafos sin caché entre
  ejecuciones, TIMEOUT decidido solo por el contador, `max_seconds` no decide nada y `budget = {type:
  'deterministic', unit: 'work_units', limit, used, max_events}` en todos los caminos de retorno (con
  `used` medido; si superase `limit` se lanza error en vez de publicar). Sin `work_budget`, sin cambios.
- Tests: nuevo `tests/integration/test_p13_t09c_completeness.py`; actualizado
  `tests/integration/test_plan_execution_shift.py::_honest_stop` (DEADLOCK con `order_wait` aceptado por
  `verify_order_deadlock`, o certificado de custodia; `verify_hold` válido en ambos casos).

## Presupuesto de S1

`S1_WORK_BUDGET = 20 000 000` unidades de trabajo (`fms.routing.work_budget`, 5 500 unidades por segundo
nominal). Medido: `portable_cell` delay_low/0 con `max_seconds=0.0` → FEASIBLE con `used = 110`; `cell` con
`work_budget=150000` → TIMEOUT con `used = 149993 ≤ 150000`; dos ejecuciones idénticas en el mismo proceso.
Nota: S1 en `cell` previsiblemente sigue en TIMEOUT también con `S1_WORK_BUDGET` (P13-T09a-NF1); qué hacer
con ello lo decide P13-T08b y, en su caso, el usuario. Esta tarea no cambia el algoritmo de S1.

## Medición informativa de `expanded` (delay_low, semilla 0, plan nominal congelado del Decisor)

| Estrategia | Estado | Tick | Pendientes | Testigos resource / interlock / clearance |
|---|---|---|---|---|
| S0 | DEADLOCK | 277 | 205 | 323 / 2848 / 1 |
| S2 | DEADLOCK | 300 | 205 | 323 / 2848 / 1 |

La única pendiente cubierta solo por holgura (c) es `action:["J11",null,"MOVE",2]`, con testigo
`{kind: 'clearance', vehicle: 'AMR4', release: 'action:["J2","J2_O0","C"]'}`; `verify_order_deadlock`
acepta ambos certificados sin diagnósticos.

## Salida completa del oráculo (`check_t09c.py <árbol> all`)

```text
[cell/S0] status=DEADLOCK diagnostics=['DEADLOCK: policy S0 (right-shift, no replanning): assignment, nominal order and routes fixed, no bets; none of the 60 pending actions can start at tick 144 and nothing is in progress or due; closed order wait accepted by verify_order_deadlock (certificate order_wait). A stop of the policy, not a s
ok   cell/S0: status DEADLOCK (base: UNKNOWN)
ok   cell/S0: certificado order_wait
ok   cell/S0: certificate.strategy == cell/S0
ok   cell/S0: el plan del certificado es el nominal (ancla plan_digest cca06f636380)
ok   cell/S0: scope declara la política cell/S0
ok   cell/S0: verify_order_deadlock acepta []
ok   cell/S0: retención verify_hold válida
ok   cell/S0: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   cell/S0: dos ejecuciones, mismo certificado
ok   cell/S0: control — testigo quitado no es completo
ok   cell/S0: control — UNKNOWN no es completo
[cell/S2] status=DEADLOCK diagnostics=['DEADLOCK: policy S2 (local repair): assignment and nominal order fixed, only retiming; none of the 60 pending actions can start at tick 144 and nothing is in progress or due; closed order wait accepted by verify_order_deadlock (certificate order_wait). A stop of the policy, not a statement about t
ok   cell/S2: status DEADLOCK (base: UNKNOWN)
ok   cell/S2: certificado order_wait
ok   cell/S2: certificate.strategy == cell/S2
ok   cell/S2: el plan del certificado es el nominal (ancla plan_digest cca06f636380)
ok   cell/S2: scope declara la política cell/S2
ok   cell/S2: verify_order_deadlock acepta []
ok   cell/S2: retención verify_hold válida
ok   cell/S2: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   cell/S2: dos ejecuciones, mismo certificado
ok   cell/S2: control — testigo quitado no es completo
ok   cell/S2: control — UNKNOWN no es completo
ok   S1_WORK_BUDGET == 20 000 000 en fms.simulation.strategies
[B1] status=FEASIBLE budget={'type': 'deterministic', 'unit': 'work_units', 'limit': 20000000, 'used': 110, 'max_events': 100000}
ok   B1: portable_cell S1 con max_seconds=0.0 FEASIBLE ejecutable (el reloj de pared no decide)
ok   B1: budget.type deterministic / unit work_units ({'type': 'deterministic', 'unit': 'work_units'})
ok   B1: budget.limit == 20000000 (es 20000000)
ok   B1: 0 < budget.used <= limit (used=110)
ok   B1: dos ejecuciones, mismo digest
[B2] status=TIMEOUT budget={'type': 'deterministic', 'unit': 'work_units', 'limit': 150000, 'used': 149993, 'max_events': 100000}
ok   B2: cell S1 con work_budget=150000 termina TIMEOUT
ok   B2: budget.type deterministic / unit work_units ({'type': 'deterministic', 'unit': 'work_units'})
ok   B2: budget.limit == 150000 (es 150000)
ok   B2: 0 < budget.used <= limit (used=149993)
ok   B2: checkpoint con retención verify_hold válida
ok   B2: dos ejecuciones, mismo digest
[expanded/S0] status=DEADLOCK diagnostics=['DEADLOCK: policy S0 (right-shift, no replanning): assignment, nominal order and routes fixed, no bets; none of the 205 pending actions can start at tick 277 and nothing is in progress or due; closed order wait accepted by verify_order_deadlock (certificate order_wait). A stop of the policy, not a 
ok   expanded/S0: status DEADLOCK (base: UNKNOWN)
ok   expanded/S0: certificado order_wait
ok   expanded/S0: certificate.strategy == expanded/S0
ok   expanded/S0: el plan del certificado es el nominal (ancla plan_digest 749ae83d7979)
ok   expanded/S0: scope declara la política expanded/S0
ok   expanded/S0: verify_order_deadlock acepta []
ok   expanded/S0: retención verify_hold válida
ok   expanded/S0: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   expanded/S0: dos ejecuciones, mismo certificado
ok   expanded/S0: control — testigo quitado no es completo
ok   expanded/S0: control — UNKNOWN no es completo
[expanded/S2] status=DEADLOCK diagnostics=['DEADLOCK: policy S2 (local repair): assignment and nominal order fixed, only retiming; none of the 205 pending actions can start at tick 300 and nothing is in progress or due; closed order wait accepted by verify_order_deadlock (certificate order_wait). A stop of the policy, not a statement about 
ok   expanded/S2: status DEADLOCK (base: UNKNOWN)
ok   expanded/S2: certificado order_wait
ok   expanded/S2: certificate.strategy == expanded/S2
ok   expanded/S2: el plan del certificado es el nominal (ancla plan_digest 749ae83d7979)
ok   expanded/S2: scope declara la política expanded/S2
ok   expanded/S2: verify_order_deadlock acepta []
ok   expanded/S2: retención verify_hold válida
ok   expanded/S2: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   expanded/S2: dos ejecuciones, mismo certificado
ok   expanded/S2: control — testigo quitado no es completo
ok   expanded/S2: control — UNKNOWN no es completo
[D] S3 status=UNKNOWN certificate.kind=None
ok   D: S3 cell delay_low/0 sigue UNKNOWN sin certificado order_wait (S3 es P13-T09d)
ORACLE PASS
exit=0
```
