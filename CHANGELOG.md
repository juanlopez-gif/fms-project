# CHANGELOG

Solo lo integrado en `main` (un merge `--no-ff` por tarea, hecho por el controlador). El trabajo no
integrado no aparece aquí. Detalle de cada tarea: `docs/BACKLOG.md` y `git log --first-parent main`.

## P13 — Ejecución simulada y replanificación

- **P13-T07a** — (verificada PASS en el ciclo 1, commit verificado `e16a3bc`; pendiente de merge): realizaciones emparejadas entre estrategias. Campo opcional `PerturbationConfig.realization_key` (`"action"` por defecto, `"job_sequence"`): con `action` el volcado y el hash de la configuración y todos los sorteos son idénticos a los de `main`; con `job_sequence` los retrasos de duración (process, handling, transport) se sortean con el evento `job/<job_id>/<tipo>/<k>` (o `vehicle/<vehicle_id>/<tipo>/<k>` para EMPTY_MOVE), con `k` = acciones del mismo trabajo (o vehículo) y tipo iniciadas antes, de modo que la misma operación recibe el mismo retraso en S0 y S1. `duration_delay(config, action, ordinal=None)`; ordinal calculado por el motor, el controlador y `run_plan`; la reanudación desde checkpoint da los mismos sorteos (`replan.py` sin cambios). El comprobador independiente (`validation/perturbations.py`, `validation/history.py`) recalcula el evento desde la traza y rechaza una clave que no corresponda (test AST de P13-T05 en verde). 8 ficheros (+390/−23; neto 367/700 LOC): `perturbations.py`, `engine.py`, `controller.py`, `plan_execution.py` (simulación), `validation/perturbations.py`, `validation/history.py`, `tests/unit/test_paired_realizations.py` (4 tests) y `docs/tasks/P13-T07a_realizaciones_emparejadas.md`; 0 dependencias, 0 flags, ninguno en `forbidden_paths`. Oráculo del Decisor y modo `--harness` PASS (FAIL (2) en la base), 12 oráculos de P13 PASS, suite completa 1673 passed, 18 ejecuciones idénticas a `main` b95ff80 con la clave por defecto. Límites: los EMPTY_MOVE se emparejan solo por ordinal (su número y orden dependen de la estrategia); `run_plan` se detiene en la primera desviación (SAFE_STOP), lo que acota la muestra emparejada S0/S1 con retrasos amplios. INV-007 e INV-012 PASS. Resultado científico: NOT_APPLICABLE.
- **P13-T06** — (verificada PASS en el ciclo 1, commit verificado `9a4340f`; pendiente de merge): interbloqueo (P-26). En `simulate --replan` con controlador, cuando el despachador residual no tiene intención admisible ni evento futuro y el estado sería `UNKNOWN` (sin observaciones pendientes ni `NEW_JOB` por llegar), se llama a `classify_dispatch_wait` sobre el estado físico del motor (excluyendo trabajos cancelados; parámetro opcional `exclude=()`, el modo policy no cambia); si certifica un conjunto cerrado el estado es `DEADLOCK` y el certificado (`wait_for`, `cycle`, `closed_jobs`, `alternatives`, `alternatives_exhausted`, `scope`) es el último elemento de `receipt['diagnostics']`. Los bloqueos sin ciclo (M0, AMR0, ruta bloqueada) siguen en `UNKNOWN` y las ejecuciones `FEASIBLE` no cambian; `controller.run` y `cli.py` sin cambios (retención segura, checkpoint y salida 4 ya propagados). 4 ficheros (+273/−2; neto 271/700 LOC): `src/fms/experiments/local.py`, `src/fms/simulation/diagnostics.py`, `tests/integration/test_controller_deadlock.py` (6 tests) y `docs/tasks/P13-T06_interbloqueo.md`; 0 dependencias, 0 flags, ninguno en `forbidden_paths`. Oráculo del Decisor: `n4 4 DEADLOCK / n4obs 4 DEADLOCK / n2 0 FEASIBLE / n1down 4 UNKNOWN / ORACLE PASS` (FAIL (3) en la base); 138 tests de regresión de simulación, ficheros congelados idénticos a `6d22687`, suite completa 1669 tests sin fallos. Evidencia del Verificador: 9 casos adversariales con certificado coherente con el último snapshot y sin DEADLOCK falso (OUT_M0/IN_M0 de capacidad 2 idénticos a la base). Límite: el modelo de alternativas no modela restricciones extra (p. ej. admisión `advance`), lo que solo hace el certificado más conservador. INV-011 PASS. Resultado científico: NOT_APPLICABLE.
- **P13-T05** — (verificada PASS en el ciclo 3, commit verificado `9753241`; pendiente de merge): comprobador independiente de la historia física (P-18) en `src/fms/validation/history.py` (`History`, 484 líneas): repetidor de la lista de acciones físicas que no ejecuta el Engine; `verify_execution`, `verify_checkpoint` y `verify_hold` pasan a apoyarse en él (`_verify_live_checkpoint` ya no construye `Engine(`; cambios menores en `scheduling/replan.py`, `simulation/controller.py` y `validation/perturbations.py`). Con el Engine bloqueado el validador sigue aceptando las trazas válidas. 6 ficheros (+1348/−38; neto 1310/1400 LOC), 0 dependencias, 0 flags, ninguno en `forbidden_paths`; 47 tests nuevos en `tests/unit/test_independent_history.py` (38 `test_engine_fault_*`, uno por comprobación de la semántica 1, más casos de capacidad de dock, alcance de brazo, disponibilidad del vehículo y redondeo hacia arriba pedidos en el ciclo 2); oráculo del Decisor ORACLE PASS, diez oráculos de P13 PASS, suite completa 1663 passed. Evidencia del Verificador: 4 950 listas de acciones mutadas comparadas con el Engine congelado con 0 discrepancias; veredictos de 210b701 y de la cabeza idénticos sobre ejecuciones, checkpoints, retenciones y checkpoints manipulados. Límites conocidos: seis debilitamientos parciales de comprobaciones de `history.py` sobreviven a los tests y a los oráculos (P13-T05-NF1); `History` sigue de cerca la secuencia de comprobaciones del Engine (P13-T05-NF3); `restore` no reanuda checkpoints con `new_job` (P13-T05-NF2, preexistente). Resultado científico: NOT_APPLICABLE.
- **P13-T04c3b** — (verificada PASS en el ciclo 1, commit verificado `5a33c44`; pendiente de merge): perturbación sembrada `new_job` (`NEW_JOB`, reemisión de P13-T04c3 con el oráculo corregido; se adopta `3531636`): llegada en `at` de un trabajo nuevo (copia sembrada de un trabajo plantilla) aplicada por el mundo (`Controller` rechaza cualquier START del trabajo antes de `at`), conocida por el despachador solo desde `at`, y exigida por `verify_execution` (rechaza START anterior a la llegada, trabajo nuevo declarado sin terminar y trabajo no declarado; incluye checkpoints). Con `new_job` ausente el volcado y el `config_hash` no cambian. `--plan` con `new_job` y un trabajo nuevo cancelado son error de configuración. Sobre el commit adoptado solo se añaden el test de honestidad con horizonte insuficiente (`test_new_job_unfinished_at_horizon_is_not_completed`: la ejecución queda UNKNOWN, nunca COMPLETED) y la sección de la reemisión en el informe de la tarea; el par de latencia 8 usa horizonte 600 (base 257, con trabajo nuevo 392 > 300, aritmética recalculada por el Verificador). 7 ficheros (+611/−64, neto 547), 0 dependencias, 1 campo de configuración; oráculo del Decisor ORACLE PASS (falla en `main`), 28 tests de la tarea, nueve oráculos de no regresión en PASS, suite completa 1616 passed; mutantes del contrato muertos por el oráculo o por el test. Límites conocidos: `--plan` rechaza `new_job`; un trabajo nuevo no se puede cancelar; reanudar un checkpoint con `new_job` falla cerrado (`scheduling/replan.restore`); la pieza nueva figura en el estado físico y en `observations.jsonl` desde t=0 con `ready = at`. Resultado científico: NOT_APPLICABLE.
- **P13-T04c2b** — (verificada PASS en el ciclo 1, commit verificado `bd251a2`; pendiente de merge): perturbación sembrada `job_cancelled` (`JOB_CANCELLED`, reemisión de P13-T04c2, abortada por defecto de contrato; se adopta `4513234`): lista de `{job_id, at}` (con la lista vacía el volcado y el `config_hash` no cambian); `realize_job_cancellations` sortea con claves disjuntas; el mundo (`Controller`) impide arrancar acciones de un trabajo cancelado desde `at` si aún no tenía ningún START anterior (cancelación efectiva; la pieza queda en su origen y deja de ser obligación de fin); una cancelación tardía no tiene efecto; el despachador la conoce solo desde `at`, sin latencia; `job_id` inexistente o `--plan` con cancelaciones son error de configuración (salida 2); `verify_execution` rechaza un START posterior a una cancelación efectiva y acepta el fin con solo trabajos cancelados sin terminar (incluye checkpoints). 7 ficheros (+405/−11), 0 dependencias; oráculo del Decisor ORACLE PASS (FAIL (10) en `main`), 27 tests de la tarea, ocho oráculos de regresión en PASS, suite completa 1588 passed; barrido diferencial del Verificador 1041 ejecuciones sin violaciones. Límite conocido: NEW_JOB queda para P13-T04c3; el borde de la relajación del validador no está fijado por tests (P13-T04c2b-NF1). Resultado científico: NOT_APPLICABLE.
- **P13-T04c1** — (verificada PASS en el ciclo 1, commit verificado `d49f18e`; pendiente de merge): perturbación sembrada `path_blocked` (`PATH_BLOCKED`, 1/2 de lo que queda de P13-T04c): lista de `{center, radius, start, duration}` (con la lista vacía el volcado y el `config_hash` no cambian); `realize_path_blocks` sortea con claves disjuntas de las demás categorías; el mundo (`Controller`) rechaza arrancar un `MOVE`/`EMPTY_MOVE` cuya trayectoria realizada pasa a distancia <= radio de un bloqueo activo `[start, end)`, sin expropiar y sin que el despachador lo lea (espera y reanuda al fin del bloqueo); un centro fuera de la instancia es error de configuración (salida 2); `verify_execution` declara no executable un START que lo viola (incluye `EMPTY_MOVE` enlazado como `timeline/<id>`). 5 ficheros (+432/−4), 0 dependencias; oráculo del Decisor ORACLE PASS (FAIL (7) en `main`), 33 tests de la tarea, oráculos de T03b/T04a2/T04b/T04b2/T04v/T03a/T02c en PASS, suite completa 1561 passed; fuzz del validador 1349/1349 coincidencias con oráculo independiente. Límites conocidos: con `--plan` el mundo no espera y el validador rechaza la ejecución; el movimiento final a aparcamiento terminal no espera ante un rechazo del mundo (UNKNOWN, preexistente). Resultado científico: NOT_APPLICABLE.
- **P13-T04b2** — (verificada PASS en el ciclo 1, commit verificado `3c6620b`; pendiente de merge): perturbaciones (2/3, rediseño de P13-T04b, abortada por defecto de contrato; se adopta `a49743b` y se fusiona con `main` tras P13-T04v): categoría sembrada `transport` (`TRANSPORT_DELAY`, modelo `Delay`, constante 0 por defecto; con el valor por defecto el volcado y el `config_hash` no cambian). `duration_delay` sortea el retraso de `MOVE` y `EMPTY_MOVE`; el movimiento se realiza como retención estacionaria en la pose de origen durante `d` ticks y luego la ruta nominal desplazada `d`; el despachador decide con la duración nominal y registra la trayectoria realizada. En `--plan` la desviación es `PLAN_DEVIATION` (salida 4) con retención segura o `SAFE_STOP_FAILED` por causa física (colisión/capacidad), nunca `ACTION_LINK`/`ACTION_COVERAGE`/`CONTINUITY`; se completa el caso multivehículo. Validador sin cambios. 6 ficheros (+420/−4), 0 dependencias; oráculos de transporte y multivehículo (40 semillas, 30 SAFE_STOP_FAILED por VEHICLE_COLLISION, 4 con ≥2 movimientos activos) ORACLE PASS, oráculos de T04v/T04a2/T03b/T03a/T02c en PASS, 266 tests de la tarea y suite completa 1528 passed. Resultado científico: NOT_APPLICABLE.
- **P13-T04v** — (verificada PASS en el ciclo 1, commit verificado `cd661af`; pendiente de merge): `check_prefix_geometry` asigna a cada movimiento activo solo los `pending_segments` de su vehículo y rechaza con `ValueError` los segmentos huérfanos (vehículo sin movimiento activo); con cero o un movimiento y sin huérfanos el resultado es idéntico al de `main`. Corrige el defecto P13-T04b-NF1 (dos movimientos activos se rechazaban con ACTION_COVERAGE/ACTION_LINK/CONTINUITY), previo a re-emitir TRANSPORT_DELAY. 4 ficheros (+199/−0; `perturbations.py` +4), 0 dependencias; oráculo del Decisor ORACLE PASS (FAIL (8) en `main`), test de regresión 9 passed (6 failed sin la corrección), oráculos de P13-T04a2/T03b/T03a/T02c ORACLE PASS, suite completa 1505 passed. Resultado científico: NOT_APPLICABLE.
- **P13-T04a2** — (verificada PASS en el ciclo 1, commit verificado `2ef816a`; pendiente de merge): perturbaciones de disponibilidad (1/3, rediseño de P13-T04a, que se adopta desde `db2d7c6`): ventanas `MACHINE_UNAVAILABLE` y `AMR_UNAVAILABLE` sembradas (campos `machine_unavailable` y `amr_unavailable`), no expropiativas (la regla de arranque vive en `Engine.start` solo con perturbaciones) y desconocidas para el despachador hasta que empiezan; el mundo rechaza el arranque en `Controller.execute` y el fin de la ventana se observa vía `resume_world`. Validador y adaptadores intactos; volcado y `config_hash` sin ventanas idénticos al histórico. 6 ficheros (+419/−2), 0 dependencias; oráculo externo ORACLE PASS, oráculos de P13-T03b/T03a/T02c ORACLE PASS, 243 tests de la tarea y suite completa 1496 passed. Límites conocidos: una ventana que acaba tras el horizonte no produce observación de reanudación (UNKNOWN, sin violación); `--plan` no reacciona a las ventanas (P13-T07). Resultado científico: NOT_APPLICABLE.
- **P13-CI3** — (verificada PASS en el ciclo 1, commit verificado `e0430c5`; pendiente de merge): BUGFIX que repara la CI de `main` tras P13-T03b (run 47545832121). `test_interrupt_four_job_actual_and_nominal_then_resume` era no determinista: el subproceso `fms simulate --replan` podía terminar con salida 0 entre la lectura del checkpoint y el envío de SIGINT. Ahora el subproceso se lanza con un envoltorio de test que envuelve `RunOutput.checkpoint` y lo retiene, tras escribir el checkpoint vigilado con `state.completed` no vacío, hasta recibir SIGINT (espera acotada a 120 s); la interrupción sigue siendo un SIGINT real y la salida 0 sigue siendo un fallo. Añade `test_interrupt_barrier_survives_slow_observer`. 2 ficheros (+62/−4: el test y `docs/tasks/P13-CI3_reparacion_ci.md`), `src/` intacto, 0 dependencias; 7/7 `mechanical_checks`, 5 ejecuciones seguidas del test original y suite completa 1470 tests sin fallos. Límite conocido (P13-CI3-NF1): con un retraso de 2 s el test de regresión no distingue por sí solo la base de la corrección en hosts rápidos. Resultado científico: NOT_APPLICABLE.
- **P13-T03b** — (verificada PASS en el ciclo 1, commit verificado `57de84b`; pendiente de merge): REFACTOR sin cambio observable. En el despachador residual con controlador, `dispatch.commit` entrega a `Controller.execute` la intención con duración nominal; `execute` hace el preflight nominal en un motor sin perturbaciones, aplica la duración realizada (`prepare`) en el paso del mundo justo antes del arranque, ensaya la acción realizada, emite la orden y el START con la acción realizada y la devuelve; el despachador solo conoce la duración realizada al completarse la acción. Artefactos idénticos a la base `841a896` en los 5 escenarios del oráculo y en 10 adversariales del Verificador (salvo `code_snapshot`, `plan_hash`, `trace_hash` y `runtime`). 4 ficheros (+118/−3), 0 dependencias; oráculo externo ORACLE PASS, oráculos de P13-T03a y P13-T02c ORACLE PASS, 217 tests de la tarea y suite completa 1469 passed. Límite conocido: la orden registrada y la instantánea del motor llevan la duración realizada desde el arranque (lo exige el validador). Resultado científico: NOT_APPLICABLE.
- **P13-T03a** — (verificada PASS en el ciclo 1, commit verificado `4dfb147`; pendiente de merge): el despachador residual con controlador (`fms simulate --instance I --perturbations C --replan`, sin `--plan`) decide desde la creencia del controlador (última observación entregada más sus propias órdenes), no desde el estado del motor; captura una observación en cada instante de fin de acción y espera a la siguiente entrega cuando no puede decidir. portable_cell, seed 1: latencia 0 makespan 12 (órdenes en t=0,1,3,4,5,7,8,9,11); latencia 8 makespan 76 (órdenes en t=0,9,19,28,37,47,56,65,75); `delays.json` 21→51. Valor esperado de `test_perturbation_contract` 20→26 por el instante de decisión. 5 ficheros (+247/−14), 0 dependencias; oráculo externo ORACLE PASS, oráculo de P13-T02c ORACLE PASS, 257 tests de la tarea y suite completa en verde; `controller=None` idéntico byte a byte a main en 25 instancias. Resultado científico: NOT_APPLICABLE.
- **P13-CI2** — (verificada PASS en el ciclo 1, commit verificado `dd6fc15`; pendiente de merge): añade `.github/workflows/notify.yml`, copia byte a byte de la fuente de la bandeja (sha256 `9196192144008d1d5d485e23e19b5529c2b7dda4413615ceb98eabfa80fe99a2`) para los avisos por GitHub; no se ejecutó el workflow. 1 fichero (+37/−0), sin código ni tests, 0 dependencias; 4/4 `mechanical_checks` y suite completa en verde. Nota: usa `runs-on: ubuntu-latest` (P13-CI2-NF1). Resultado científico: NOT_APPLICABLE.
- **P13-T02c** — (verificada PASS en el ciclo 1, commit verificado `4b6ad7f`; pendiente de merge): `fms simulate --instance I --plan P --perturbations C --out O`
  ejecuta un plan FLEET_SPATIAL con el controlador simulado (continúa la rama de P13-T02b, abortada por defecto de contrato, adoptando `60bed4d`).
  Nominal: traza COMPLETED y bundle que pasa `verify_execution`, salida 0. Desviación: registro `PLAN_DEVIATION` en `safe_stops`, drenado sin
  apropiación y salida 4; retención segura (`verify_hold` valid=true) → SAFE_STOP con `checkpoint.json`; retención insegura (el motor rechaza un
  paso del drenado o `verify_hold` valid=false) → traza SAFE_STOP_FAILED, `replay_report.json` = informe de `verify_hold` (valid=false),
  `rejected_checkpoint.json` sin `checkpoint.json`, diagnóstico del Violation en el motivo; nunca salida 2 ni valid=true falso. Caso de referencia:
  cell, handling fijo 1, seed 1. 5 ficheros (+608/−0), 0 dependencias; oráculo externo 129 PASS / 0 FAIL, 6 tests de integración, suite completa
  1455 passed. Resultado científico: NOT_APPLICABLE.
- **P13-T01** — (verificada PASS en el ciclo 1, commit verificado `0552c86`; pendiente de merge): nuevo módulo
  `src/fms/simulation/fms_state.py` con `FMSState` (pydantic v2 sobre `StrictModel`): estado dinámico explícito con tiempo,
  trabajos, operaciones, acciones en curso, máquinas, brazos, AMR, buffers, docks y transportes; `from_engine_snapshot`
  (sin mutar el snapshot), `to_json` canónico y `from_json` con la misma validación de coherencia en `model_validator`.
  Motor, replay, controlador y CLI intactos. 3 ficheros (+562/−0), 0 dependencias; oráculo externo PASS, 41 tests nuevos,
  suite completa 1449 passed. Resultado científico: NOT_APPLICABLE.
- **P13-T00** — (verificada PASS en el ciclo 1, commit verificado `0ae20b9`; pendiente de merge): incorpora `AGENTS.md`
  v5 y los planes `docs/phases/P14..P20` (siete ficheros, copia byte a byte de `~/fms_prompts/fms/`, comprobada con `cmp`),
  y añade a `ROADMAP.md` las filas P15–P20 (con sus puertas `PXX-GATE`); la frase final pasa a «Al cerrar `P20-GATE` el
  controlador se detiene. P21 …». Solo documentación (9 ficheros, +600/−11); `INVARIANTS.md`, código y planes P11–P13
  intactos; 7/7 `mechanical_checks` con el código esperado y suite completa en verde. Resultado científico: NOT_APPLICABLE.

## P12 — Planificador canónico

- **P12-GATE** — (verificada PASS en el ciclo 1, commit verificado `d9c656d`; pendiente de merge): cierre de P12. Clon limpio
  de `origin/main` (`d7e8aa6`) con venv nuevo desde el lock: 1408 passed, 0 skips; demos por defecto con el método de D-02
  (`spatial-portfolio`): cell makespan 144 (≤ 165) y expanded 277 (≤ 285), deterministas con `PYTHONHASHSEED` 1 y 2,
  concurrencia (7 / 29 pares PROCESS solapados), cota del certificado 42 / 50 (> 0), gap = (Cmax − LB) / Cmax, `fms verify` y
  `fms spatial-replay` válidos; `CI PASS` (run 47457296159), `REPO PASS`, NAS VERIFIED, `STATE PASS`. Oráculo independiente
  del Verificador: 52 comprobaciones PASS. Solo documentación (`STATE.md` e informe `docs/tasks/P12-GATE_verificacion.md`);
  informe de salud `docs/phase_reports/P12_HEALTH.md`. Resultado científico: NOT_APPLICABLE.
- **P12-T11** — (merge `d7e8aa6`, commit verificado `610c18c`): `ARCHITECTURE.md` gana la sección de clasificación
  de planificadores (REFERENCE / BASELINE / PRODUCTION RESEARCH METHOD / ABLATION según AGENTS.md §9 y D-02): una fila por
  perfil (`spatial-reference`, `spatial-decomposed`, `spatial-portfolio`, `spatial-parallel`, `spatial-missions`,
  `processing`, `handling`, `fleet`), por estrategia del portafolio y el despacho voraz; `auto` → perfil por defecto de la
  instancia. Solo documentación (1 fichero, +29/−1); sin cifras nuevas; oráculo de clasificación RESULT PASS y 6/6 pruebas
  adversarias rechazadas.
- **P12-T10** — (merge `b048796`, commit verificado `fc506e6`): `enumerate_joint` (oráculo exhaustivo conjunto
  producción+movimiento) admite 1–2 trabajos de una operación y 1–2 vehículos de capacidad unitaria (antes solo 1
  trabajo); devuelve el óptimo lexicográfico solo tras exploración exhaustiva, INFEASIBLE solo exhaustivo, UNKNOWN
  (no exhaustivo, sin objetivo) al agotar cualquier presupuesto y UNSUPPORTED_FEATURE para >2 trabajos, >1 operación
  por trabajo o >2 vehículos. Con 1 trabajo, resultados idénticos a main (11/11 variantes). Oráculo RESULT PASS
  (24/24): base (20,12), short INFEASIBLE, dur (21,12), calendar (23,12), release (20,12), todos iguales al CP de
  referencia en vivo; suite 1408 passed; 3 ficheros, 190 LOC netas; informe `docs/tasks/P12-T10_oraculo_ampliado.md`.
- **P12-T09** — (merge `6a954d1`, commit verificado `c26c690`): `test_required_demo_pipeline` reescrito como test
  de aceptación de las demos con el método de D-02 (parametrizado cell/expanded; `fms solve` sin `--profile` dos
  veces): método `operational_portfolio_search`, ejecutable y traza COMPLETED, `verify` 0, makespan ≤ umbral de D-02
  (leído del JSON), cota del certificado > 0, pares PROCESS solapados entre trabajos distintos > 0 y `plan_hash`
  idéntico. La línea base serial se conserva íntegra en `test_baseline_decomposed_pipeline`. Oráculo RESULT PASS
  (mata los mutantes de perfil y de umbrales); cell 144 (cota 42, 7 solapes), expanded 277 (cota 50, 29 solapes);
  suite 1401 passed; informe `docs/tasks/P12-T09_test_demos.md`.
- **P12-T08** — (merge `47ec754`, commit verificado `b42c7bb`): perfil por defecto de las demos = método de
  producción de D-02 (P-05): `default_solver_profile` de `instances/demo/cell.yaml` y `expanded.yaml` pasa de
  `spatial-decomposed` a `spatial-portfolio` (estrategia por defecto del CLI `portfolio`); solo cambia esa línea
  de cada YAML. Oráculo RESULT PASS (34 PASS/0 FAIL): cell makespan 144 (≤165, cota 42), expanded 277 (≤285,
  cota 50), ejecutables, `fms verify` 0, `plan_hash` idéntico en dos ejecuciones; test nuevo
  `tests/integration/test_default_profile_d02.py` (falla en main, pasa en la rama); suite 1399 passed;
  README, ARCHITECTURE y docs/parallel-planner.md actualizados; informe `docs/tasks/P12-T08_perfil_por_defecto.md`.
- **P12-CI1** — (merge `e4a51d1`, commit verificado `fa600b1`): CI de GitHub en verde: `fms.simulation.replay`
  importa `plan_digest` dentro de `replay()` (restaura el aislamiento motor/validador roto en P12-T04; mismo
  `plan_hash`), test de publicación alineado con P12-T05 (`unvalidated_plan.json`, sin `plan.json`) y nuevo
  test de aislamiento en proceso; suite en venv nuevo 1393 passed; informe `docs/tasks/P12-CI1_ci_verde.md`.
- **P12-T00** — (merge `eef057b`, commit verificado `441b075`): retirada de la raíz heredada
  `~/fms_project_legacy_2026-12-02` (2 276 066 B, 267 ficheros) tras ORACLE PASS, NOPROC PASS y copias NAS
  VERIFIED de salvage y archive; informe `docs/tasks/P12-T00_retirar_legacy.md`. Cierre de P11 (P11-GATE
  DONE, merge `ce0beef`): ver la entrada de P11 más abajo.
- **P12-T07b** — (merge `3b8b088`, commit verificado `6208094`): ablación de la semilla de producción
  (`production_seed(search=first_solution|to_limit)`, driver `tools/p12_seed/` con `plan_hash_nocode`): 24
  ejecuciones, regla congelada; se mantiene `first_solution` (resultado científico NEGATIVE: cell mediana 154
  con to_limit frente a 144); demos cell 144 / expanded 282 sin cambio; manifiesto
  `results/p12_seed/manifest.json` e informe `docs/tasks/P12-T07_semilla.md`.
- **P12-T06** — (merge `6f1f3b0`, commit verificado `1bca8e8`): topes silenciosos (P-25): la CLI
  rechaza con salida 2 `--bound-seconds` y `--solver-seconds` por encima de `max_time_seconds` y
  `--max-iterations` explícito con perfiles no iterativos; sin el flag cada planificador usa su valor por
  defecto; ayuda actualizada; informe `docs/tasks/P12-T06_topes.md`.
- **P12-T05** — (merge `5925a20`, commit verificado `e6884e3`): etiquetas coherentes (P-15, P-27):
  `winning_stage`, cota del certificado impresa por la CLI, `plan.json` promocionado tras validar y
  `cp_sat_invoked` real; informe `docs/tasks/P12-T05_etiquetas.md`.
- **P12-T03** — merge `18d8845`: presupuestos deterministas (reloj de trabajo) en el camino de
  spatial-portfolio.
- **P12-T01** — merge `49c1ae5`: medición de selección (48 ejecuciones, `results/p12_selection/manifest.json`)
  e informe `docs/tasks/P12-T01_seleccion.md`.
- **P12-T02** — merge `6017fa4`: decisión D-02 (`docs/decisions/D-02-metodo-produccion.md`): método de
  producción `spatial-portfolio`; umbrales congelados cell ≤ 165 / expanded ≤ 285.

## P11 — Saneamiento

- **P11-GATE** — 2026-12-04 — merge `ce0beef`: cierre de P11 (clon limpio del remoto, 1300 passed, demos
  cell 483 / expanded 1163, CI PASS, copias NAS VERIFIED); informe `docs/tasks/P11-GATE_verificacion.md`.
- **P11-S6** — 2026-12-04 — merge `c950f9b`: borrado por lotes de la raíz heredada y renombrado a `~/fms_project`.
- **P11-S5b** — 2026-12-04 — merge `fff3fec`: suplemento del archivo histórico (NAS VERIFIED).
- **P11-S5** — 2026-12-04 — merge `a6f1146`: archivo histórico `~/fms_archive/2026-12-02` (NAS VERIFIED).
- **P11-T16** — 2026-12-04 — merge `f6d99e8`: CI acotada en GitHub Actions y ruff F limpio.
- **P11-T15** — 2026-12-04 — merge `d051a4f`: comprobación de clases de carga duplicadas (P-12).
- **P11-T14** — 2026-12-04 — merge `e0be326`: `fms status` de solo lectura (P-02).
- **P11-T13** — 2026-12-04 — merge `b7fc8d6`: libro de solver solo por opt-in; agotamiento con salida 6 (P-03).
- **P11-T12b4** — 2026-12-04 — merge `36241c9`: grupo G1 de la candidata reverificado e integrado.
- **P11-T12a** — 2026-12-03 — merge `6681d18`: plan de integración por grupos (G1 integrable).
- **P11-FLAKY1** — 2026-12-03 — merge `e4ec928`: test intermitente del guard corregido.
- **P11-T12** — 2026-12-03 — merge `bb98246`: verificación de la candidata `851f0d1` (veredicto FAIL).
- **P11-T11f** — 2026-12-03 — merge `16a87fc`: 17 ramas `legacy/*` publicadas.
- **P11-T11d** — 2026-12-03 — merge `cb387eb`: `orchestration/` y comandos asociados LEGACY-FROZEN.
- **P11-T11c** — 2026-12-03 — merge `14048a9`: documentos del repo canónico.
- **P11-T11b2** — 2026-12-03 — merge `8e089be`: conductores de campaña post-P10 copiados sin modificar
  en `tools/campaigns/legacy/`; P-11 VERIFIED_FIXED en `docs/BACKLOG.md`.
- **P11-T11a2** — 2026-12-03 — merge `3269505`: layout del repo (`.gitignore`, `results/`, `tools/`,
  `prompts` → `docs/legacy/prompts`); NF-T11a2-1 registrado.
- **P11-T11e** — 2026-12-03 — merge `217b945`: entorno único `~/fms_venv` verificado (PASS ciclo 2);
  estado y NF-T11e-1 en `docs/BACKLOG.md`.
- **P11-S2** — 2026-12-03 — merge `3915366`: inventario de `~/fms_project`
  (`docs/inventory/`), decisión `docs/decisions/D-01-version-canonica.md` (versión canónica, ramas,
  semilla de hallazgos) y semilla de 68 hallazgos en `docs/BACKLOG.md`.
- **P11-S1b** — 2026-12-03 — merge `d745846`: salvaguarda verificada (equivale a P11-S1); hallazgos
  NF1–NF4 de su verificación registrados en `docs/BACKLOG.md`.

## Base

- `main` del repo canónico parte de **`c56bc8b`** (2026-12-02, versión desplegada en la raíz heredada;
  historia anterior heredada del repo M). Etiquetas inmutables publicadas en el remoto privado:
  `p10-accepted` (`ff8f5dd`), `post-p10/parallel` (`686128f`), `post-p10/missions` (`65d60f2`),
  `post-p10/alvik` (`7de81a9`), `post-p10/portfolio` (`b5b8944`), `deployed-2026-12-02` (`c56bc8b`),
  `candidate-corregida11` (`851f0d1`).
