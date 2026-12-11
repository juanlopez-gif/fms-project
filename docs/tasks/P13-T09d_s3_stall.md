# P13-T09d — S3: disparo STALL con desvío a aparcamiento y parada certificada

Tarea FEATURE, riesgo HIGH. Base `main` 45cbe7c. Decisión: D-04, Enmienda P13-T09 (decisión S3) y Enmienda
P13-T09d (añadida al final de D-04).

## Qué cambió

- `src/fms/simulation/reoptimization.py`: `MAX_STALL_REOPTIMIZATIONS = 5`, `STALL_ROUTE_SECONDS = 10.0`.
  `ReoptimizationExecution._stall(t)` en la parada de S0: certificado `order_wait` del plan vigente, elección
  determinista del desvío (`_detour`: primer AMR vacío del conjunto cerrado en un dock cuya siguiente pendiente
  es una `EMPTY_MOVE` que sale de ese dock; primer aparcamiento libre por duración de ruta y id; dos tramos con
  `fms.routing.reservations.route` y presupuesto de trabajo determinista), plan candidato (`_detour_plan`: la
  fila se sustituye por `<id>:stall<t>:park` y `<id>:stall<t>:return`; el resto de pendientes se desplaza la
  misma cantidad para conservar el orden), `solve_residual` y adopción solo si `verify_order_deadlock` no
  acepta el conjunto de espera derivado del plan adoptado en `t` (diagnósticos solo `ORDER_WAIT_UNCOVERED` /
  `ORDER_WAIT_FUTURE_EVENT`). La adopción común (`_adopt`) sirve a DEVIATION (idéntica a antes) y a STALL
  (añade las filas nuevas a las pendientes con sus rutas). `_order_wait_plan` = plan vigente.
- `src/fms/simulation/plan_execution.py`: `_order_wait_strategy` habilita `ReoptimizationExecution` (clase
  exacta) como `S3` con su alcance; el certificado toma el plan de `_order_wait_plan` (nominal para S0/S2).
- `src/fms/simulation/local_repair.py`: el bucle llama a `_stall(t)` antes de `_blocked(t)`; en S2 devuelve
  falso (traza de S2 sin cambios).
- Tests: nuevo `tests/integration/test_p13_t09d_stall.py`; en `test_p13_t09c_completeness.py`
  `test_s3_is_unchanged_without_order_wait` sustituido por `test_s3_stop_is_complete_with_its_own_certificate`.
  `test_strategy_s3.py` y `test_plan_execution_shift.py` no se tocaron (pasan sin cambios).
- D-04: sección «Enmienda P13-T09d» añadida al final (concreciones y testigos (c) sobre residual adoptado,
  P13-T09b2-V-NF7).

## Resultado: S3 en `cell` delay_low semilla 0 (plan nominal congelado)

Estado final **DEADLOCK** (antes UNKNOWN con 60 pendientes en t=168): ninguna de las 26 pendientes puede
arrancar en t=357; certificado `order_wait` con estrategia S3 sobre el plan vigente (último residual adoptado,
`aee3fbf7…`) aceptado por `verify_order_deadlock`; retención `verify_hold` válida. Registros STALL:

| tick | desvío elegido | residual | adoptado | motivo / comprobación |
|---|---|---|---|---|
| 168 | AMR1 en `sink_dock`, fila `timeline:78` → `park1` (20 ticks) y `park1`→`source_dock` (6 ticks) | OPTIMAL | sí (`27daa961…`) | `DETOUR_ADOPTED`; verify_order_deadlock rechaza el conjunto en t: `ORDER_WAIT_FUTURE_EVENT`, `ORDER_WAIT_UNCOVERED` |
| 269 | AMR0 en `sink_dock`, fila `timeline:64` → `park0` (25) y `park0`→`source_dock` (4) | OPTIMAL | sí (`aee3fbf7…`) | `DETOUR_ADOPTED`; mismos códigos |
| 357 | ninguno (conjunto cerrado AMR0, AMR1, AMR3; ningún AMR vacío en dock con `EMPTY_MOVE` siguiente) | SKIPPED (sin llamada) | no | `NO_EMPTY_AMR` |

Dos ejecuciones dan el mismo digest (estado, certificado, registros, eventos).

## Medición informativa: S3 en `expanded` delay_low semilla 0 (no es criterio)

Plan nominal resuelto con `solve --profile spatial-portfolio --portfolio-strategy portfolio` en esta rama
(digest `256b8991…`, FEASIBLE objetivo 277; no es el plan del manifiesto de P13-T08, `fbe29e0f…`, que no está
en el repositorio). S3: **DEADLOCK** certificado (S3, aceptado por `verify_order_deadlock`) en t=313 con 205
pendientes; 24 registros de replanificación (19 adoptados); un STALL en t=313 `SKIPPED` `NO_EMPTY_AMR`
(conjunto cerrado AMR0…AMR7). Tiempo de pared ≈ 350 s.

## Comprobaciones

- Tests de la tarea (mechanical_checks[5]): 87 passed.
- Suite completa `run_suite.sh` en un clon limpio sin `state/`: exit 0, sin fallos.

## Salida completa del oráculo (`check_t09d.py <árbol> all`)

```text
ok   selftest: recibo S0 DEADLOCK disponible
ok   selftest/ref A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   selftest/ref A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   selftest/ref A2: al menos un registro STALL en receipt[replans] (hay 1)
ok   selftest/ref A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/ref A2: como máximo un STALL por tick [144]
ok   selftest/ref A2: registros STALL con strategy S3, status y adopted
ok   selftest/ref A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/ref A3: certificado order_wait
ok   selftest/ref A3: certificate.strategy == S3 (es S3)
ok   selftest/ref A3: scope nombra S3
ok   selftest/ref A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
ok   selftest/ref A3: verify_order_deadlock acepta
ok   selftest/ref A3: retención verify_hold válida
ok   selftest/ref A3: control — testigo quitado no es completo
ok   selftest/ref A3: control — UNKNOWN no es completo
ok   selftest/ref A4: plan final disponible (certificado o bundle)
ok   selftest/ref A4: mismas acciones que el nominal (0 difieren)
ok   selftest/ref A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   selftest/ref A5: dos ejecuciones, mismo digest
ok   selftest: el juez ACEPTA la referencia sintética (0 fallos)
--- mutante: etiqueta S0
ok   selftest/etiqueta S0 A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   selftest/etiqueta S0 A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   selftest/etiqueta S0 A2: al menos un registro STALL en receipt[replans] (hay 1)
ok   selftest/etiqueta S0 A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/etiqueta S0 A2: como máximo un STALL por tick [144]
ok   selftest/etiqueta S0 A2: registros STALL con strategy S3, status y adopted
ok   selftest/etiqueta S0 A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/etiqueta S0 A3: certificado order_wait
FAIL selftest/etiqueta S0 A3: certificate.strategy == S3 (es S0)
ok   selftest/etiqueta S0 A3: scope nombra S3
ok   selftest/etiqueta S0 A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
ok   selftest/etiqueta S0 A3: verify_order_deadlock acepta
ok   selftest/etiqueta S0 A3: retención verify_hold válida
ok   selftest/etiqueta S0 A3: control — testigo quitado no es completo
ok   selftest/etiqueta S0 A3: control — UNKNOWN no es completo
ok   selftest/etiqueta S0 A4: plan final disponible (certificado o bundle)
ok   selftest/etiqueta S0 A4: mismas acciones que el nominal (0 difieren)
ok   selftest/etiqueta S0 A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   selftest/etiqueta S0 A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «etiqueta S0»
--- mutante: sin STALL
ok   selftest/sin STALL A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   selftest/sin STALL A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
FAIL selftest/sin STALL A2: al menos un registro STALL en receipt[replans] (hay 0)
ok   selftest/sin STALL A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/sin STALL A2: como máximo un STALL por tick []
ok   selftest/sin STALL A2: registros STALL con strategy S3, status y adopted
ok   selftest/sin STALL A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/sin STALL A3: certificado order_wait
ok   selftest/sin STALL A3: certificate.strategy == S3 (es S3)
ok   selftest/sin STALL A3: scope nombra S3
ok   selftest/sin STALL A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
ok   selftest/sin STALL A3: verify_order_deadlock acepta
ok   selftest/sin STALL A3: retención verify_hold válida
ok   selftest/sin STALL A3: control — testigo quitado no es completo
ok   selftest/sin STALL A3: control — UNKNOWN no es completo
ok   selftest/sin STALL A4: plan final disponible (certificado o bundle)
ok   selftest/sin STALL A4: mismas acciones que el nominal (0 difieren)
ok   selftest/sin STALL A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   selftest/sin STALL A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «sin STALL»
--- mutante: UNKNOWN
FAIL selftest/UNKNOWN A1: estado FEASIBLE o DEADLOCK (es UNKNOWN; base UNKNOWN)
FAIL selftest/UNKNOWN A1: completeness.run_verdict completo (status UNKNOWN is not complete)
ok   selftest/UNKNOWN A2: al menos un registro STALL en receipt[replans] (hay 1)
ok   selftest/UNKNOWN A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/UNKNOWN A2: como máximo un STALL por tick [144]
ok   selftest/UNKNOWN A2: registros STALL con strategy S3, status y adopted
ok   selftest/UNKNOWN A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
FAIL selftest/UNKNOWN A4: plan final disponible (certificado o bundle)
ok   selftest/UNKNOWN A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «UNKNOWN»
--- mutante: testigo quitado
ok   selftest/testigo quitado A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
FAIL selftest/testigo quitado A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock rejects the saved certificate ['ORDER_WAIT_UNCOVERED'])
ok   selftest/testigo quitado A2: al menos un registro STALL en receipt[replans] (hay 1)
ok   selftest/testigo quitado A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/testigo quitado A2: como máximo un STALL por tick [144]
ok   selftest/testigo quitado A2: registros STALL con strategy S3, status y adopted
ok   selftest/testigo quitado A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/testigo quitado A3: certificado order_wait
ok   selftest/testigo quitado A3: certificate.strategy == S3 (es S3)
ok   selftest/testigo quitado A3: scope nombra S3
ok   selftest/testigo quitado A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
FAIL selftest/testigo quitado A3: verify_order_deadlock acepta
ok   selftest/testigo quitado A3: retención verify_hold válida
ok   selftest/testigo quitado A3: control — testigo quitado no es completo
ok   selftest/testigo quitado A3: control — UNKNOWN no es completo
ok   selftest/testigo quitado A4: plan final disponible (certificado o bundle)
ok   selftest/testigo quitado A4: mismas acciones que el nominal (0 difieren)
ok   selftest/testigo quitado A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   selftest/testigo quitado A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «testigo quitado»
--- mutante: ancla al último adoptado
ok   selftest/ancla al último adoptado A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   selftest/ancla al último adoptado A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   selftest/ancla al último adoptado A2: al menos un registro STALL en receipt[replans] (hay 1)
ok   selftest/ancla al último adoptado A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/ancla al último adoptado A2: como máximo un STALL por tick [144]
ok   selftest/ancla al último adoptado A2: registros STALL con strategy S3, status y adopted
ok   selftest/ancla al último adoptado A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/ancla al último adoptado A3: certificado order_wait
ok   selftest/ancla al último adoptado A3: certificate.strategy == S3 (es S3)
ok   selftest/ancla al último adoptado A3: scope nombra S3
FAIL selftest/ancla al último adoptado A3: plan del certificado == plan vigente (último adoptado o nominal) 000000000000
ok   selftest/ancla al último adoptado A3: verify_order_deadlock acepta
ok   selftest/ancla al último adoptado A3: retención verify_hold válida
ok   selftest/ancla al último adoptado A3: control — testigo quitado no es completo
ok   selftest/ancla al último adoptado A3: control — UNKNOWN no es completo
ok   selftest/ancla al último adoptado A4: plan final disponible (certificado o bundle)
ok   selftest/ancla al último adoptado A4: mismas acciones que el nominal (0 difieren)
ok   selftest/ancla al último adoptado A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   selftest/ancla al último adoptado A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «ancla al último adoptado»
--- mutante: acción reasignada
ok   selftest/acción reasignada A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
FAIL selftest/acción reasignada A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock rejects the saved certificate ['ORDER_WAIT_DIGEST'])
ok   selftest/acción reasignada A2: al menos un registro STALL en receipt[replans] (hay 1)
ok   selftest/acción reasignada A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/acción reasignada A2: como máximo un STALL por tick [144]
ok   selftest/acción reasignada A2: registros STALL con strategy S3, status y adopted
ok   selftest/acción reasignada A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/acción reasignada A3: certificado order_wait
ok   selftest/acción reasignada A3: certificate.strategy == S3 (es S3)
ok   selftest/acción reasignada A3: scope nombra S3
FAIL selftest/acción reasignada A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
FAIL selftest/acción reasignada A3: verify_order_deadlock acepta
ok   selftest/acción reasignada A3: retención verify_hold válida
ok   selftest/acción reasignada A3: control — testigo quitado no es completo
ok   selftest/acción reasignada A3: control — UNKNOWN no es completo
ok   selftest/acción reasignada A4: plan final disponible (certificado o bundle)
ok   selftest/acción reasignada A4: mismas acciones que el nominal (0 difieren)
FAIL selftest/acción reasignada A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) ['action:["J3","J3_O0","PROCESS"]']
ok   selftest/acción reasignada A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «acción reasignada»
--- mutante: 6 STALL
ok   selftest/6 STALL A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   selftest/6 STALL A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   selftest/6 STALL A2: al menos un registro STALL en receipt[replans] (hay 6)
FAIL selftest/6 STALL A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/6 STALL A2: como máximo un STALL por tick [0, 1, 2, 3, 4, 5]
ok   selftest/6 STALL A2: registros STALL con strategy S3, status y adopted
ok   selftest/6 STALL A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/6 STALL A3: certificado order_wait
ok   selftest/6 STALL A3: certificate.strategy == S3 (es S3)
ok   selftest/6 STALL A3: scope nombra S3
ok   selftest/6 STALL A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
ok   selftest/6 STALL A3: verify_order_deadlock acepta
ok   selftest/6 STALL A3: retención verify_hold válida
ok   selftest/6 STALL A3: control — testigo quitado no es completo
ok   selftest/6 STALL A3: control — UNKNOWN no es completo
ok   selftest/6 STALL A4: plan final disponible (certificado o bundle)
ok   selftest/6 STALL A4: mismas acciones que el nominal (0 difieren)
ok   selftest/6 STALL A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   selftest/6 STALL A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «6 STALL»
--- mutante: dos STALL en un tick
ok   selftest/dos STALL en un tick A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   selftest/dos STALL en un tick A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   selftest/dos STALL en un tick A2: al menos un registro STALL en receipt[replans] (hay 2)
ok   selftest/dos STALL en un tick A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
FAIL selftest/dos STALL en un tick A2: como máximo un STALL por tick [3, 3]
ok   selftest/dos STALL en un tick A2: registros STALL con strategy S3, status y adopted
ok   selftest/dos STALL en un tick A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/dos STALL en un tick A3: certificado order_wait
ok   selftest/dos STALL en un tick A3: certificate.strategy == S3 (es S3)
ok   selftest/dos STALL en un tick A3: scope nombra S3
ok   selftest/dos STALL en un tick A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
ok   selftest/dos STALL en un tick A3: verify_order_deadlock acepta
ok   selftest/dos STALL en un tick A3: retención verify_hold válida
ok   selftest/dos STALL en un tick A3: control — testigo quitado no es completo
ok   selftest/dos STALL en un tick A3: control — UNKNOWN no es completo
ok   selftest/dos STALL en un tick A4: plan final disponible (certificado o bundle)
ok   selftest/dos STALL en un tick A4: mismas acciones que el nominal (0 difieren)
ok   selftest/dos STALL en un tick A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   selftest/dos STALL en un tick A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA el mutante «dos STALL en un tick»
ok   selftest/no determinista A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   selftest/no determinista A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   selftest/no determinista A2: al menos un registro STALL en receipt[replans] (hay 1)
ok   selftest/no determinista A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   selftest/no determinista A2: como máximo un STALL por tick [144]
ok   selftest/no determinista A2: registros STALL con strategy S3, status y adopted
ok   selftest/no determinista A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   selftest/no determinista A3: certificado order_wait
ok   selftest/no determinista A3: certificate.strategy == S3 (es S3)
ok   selftest/no determinista A3: scope nombra S3
ok   selftest/no determinista A3: plan del certificado == plan vigente (último adoptado o nominal) cca06f636380
ok   selftest/no determinista A3: verify_order_deadlock acepta
ok   selftest/no determinista A3: retención verify_hold válida
ok   selftest/no determinista A3: control — testigo quitado no es completo
ok   selftest/no determinista A3: control — UNKNOWN no es completo
ok   selftest/no determinista A4: plan final disponible (certificado o bundle)
ok   selftest/no determinista A4: mismas acciones que el nominal (0 difieren)
ok   selftest/no determinista A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
FAIL selftest/no determinista A5: dos ejecuciones, mismo digest
ok   selftest: el juez RECHAZA dos ejecuciones distintas
[N] status=FEASIBLE
ok   N: S3 cell sin perturbación FEASIBLE
ok   N: completeness.run_verdict completo
ok   N: sin registro STALL cuando no hay atasco
ok   N: A4 conservación sobre el plan final
ok   R: S0 cell delay_low/0 sigue DEADLOCK order_wait (P13-T09c)
ok   R: S2 cell delay_low/0 sigue DEADLOCK order_wait (P13-T09c)
[P] status=FEASIBLE digest=7516057f947b154062e891dc6f68feef712edd14c364e900af5314066835af03
ok   P: S3 portable_cell delay_low/0 FEASIBLE y mismo digest que en main 45cbe7c
ok   A2: MAX_STALL_REOPTIMIZATIONS == 5 en fms.simulation.reoptimization (es 5)
[A] status=DEADLOCK diagnostics=['DEADLOCK: policy S3 (residual reoptimization): assignment and mission order fixed; detour to parking exhausted; none of the 26 pending actions can start at tick 357 and nothing is in progress or due; closed order wait accepted by verify_order_deadlock (certificate order_wait). A stop of the policy
[A] STALL {'tick': 168, 'status': 'OPTIMAL', 'adopted': True, 'reason': 'DETOUR_ADOPTED', 'plan_digest': '27daa961666a9877b445f91f18996e7d3af0d49fa640370b64c9ad6819da3b62'}
[A] STALL {'tick': 269, 'status': 'OPTIMAL', 'adopted': True, 'reason': 'DETOUR_ADOPTED', 'plan_digest': 'aee3fbf7c179292cddc02649c219808e6299d1746db1a6e1f29c3897d8ca8967'}
[A] STALL {'tick': 357, 'status': 'SKIPPED', 'adopted': False, 'reason': 'NO_EMPTY_AMR', 'plan_digest': None}
ok   cell/S3 A1: estado FEASIBLE o DEADLOCK (es DEADLOCK; base UNKNOWN)
ok   cell/S3 A1: completeness.run_verdict completo (DEADLOCK: verify_order_deadlock accepts the saved certificate)
ok   cell/S3 A2: al menos un registro STALL en receipt[replans] (hay 3)
ok   cell/S3 A2: registros STALL <= MAX_STALL_REOPTIMIZATIONS=5
ok   cell/S3 A2: como máximo un STALL por tick [168, 269, 357]
ok   cell/S3 A2: registros STALL con strategy S3, status y adopted
ok   cell/S3 A2: STALL adoptados OPTIMAL/FEASIBLE con plan_digest
ok   cell/S3 A3: certificado order_wait
ok   cell/S3 A3: certificate.strategy == S3 (es S3)
ok   cell/S3 A3: scope nombra S3
ok   cell/S3 A3: plan del certificado == plan vigente (último adoptado o nominal) aee3fbf7c179
ok   cell/S3 A3: verify_order_deadlock acepta
ok   cell/S3 A3: retención verify_hold válida
ok   cell/S3 A3: control — testigo quitado no es completo
ok   cell/S3 A3: control — UNKNOWN no es completo
ok   cell/S3 A4: plan final disponible (certificado o bundle)
ok   cell/S3 A4: mismas acciones que el nominal (0 difieren)
ok   cell/S3 A4: ninguna acción reasignada (recursos/vehicle_id/machine_id) []
ok   cell/S3 A5: dos ejecuciones, mismo digest
ORACLE PASS
```
