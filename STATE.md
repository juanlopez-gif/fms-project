# STATE

Resumen corto del estado del proyecto. La fuente de verdad del avance de tareas es el controlador
(`~/fms_agent_runs/tasks/*/state.json`); este fichero lo resume para quien lea el repo.

## Fase activa

Estado P14-T08 (FEATURE, HIGH): verificada PASS (ciclo 1, commit verificado ddb12e3 sobre main 76ddfd2; oráculo `check_t08.py` PASS, 4 tests, suite completa en verde; 4 ficheros, 0 desvío de alcance; pendiente de merge). `tools/p14_analysis/regenerate.py` regenera y compara con lo publicado todas las tablas y figuras de P14 con un comando. Hallazgo P14-T08-VF1 (DISCOVERED). Siguiente: P14-GATE.

Estado P14-T07 (DOCUMENTATION, HIGH): verificada PASS (ciclo 1, commit verificado aea2365 sobre main 8342107; oráculo `check_t07.py` PASS; 2 ficheros, 0 desvío de alcance; pendiente de merge). Informe P14 en `EXPERIMENTS.md`; informe `docs/tasks/P14-T07_informe.md`. Hallazgos P14-T07-NF1 y NF2 (DISCOVERED). Siguiente: P14-GATE.

Estado P14-T06 (SCIENTIFIC, HIGH): verificada PASS (ciclo 1, commit verificado 5ef5da2 sobre main 2ecd3f6; oráculo PASS, regeneración byte a byte; 5 ficheros, 0 desvío de alcance; resultado POSITIVE: tamaños de efecto con intervalos para H1–H3, veredictos H1 POSITIVE, H2 NEGATIVE, H3 POSITIVE sin cambios; pendiente de merge). Salida en `results/p14_campaign/analysis/`; informe `docs/tasks/P14-T06_analisis.md`. Hallazgo menor P14-T06-NF1 corregido.

Estado P14-T05c (SCIENTIFIC, HIGH): verificada PASS (ciclo 1, commit verificado 5680e49 sobre main 33f5cc1; oráculo PASS, `experiment reproduce` all_match en 4 tramos; 59 ficheros, 0 desvío de alcance; resultado POSITIVE: H1 POSITIVE, H2 NEGATIVE, H3 POSITIVE; pendiente de merge). Resultados en `results/p14_campaign/`; informe `docs/tasks/P14-T05c_resultados.md`. Sin hallazgos nuevos.

**P13 — Ejecución simulada y replanificación** (`docs/phases/P13_REPLANIFICACION.md`): todas sus tareas
están DONE e integradas en `main` (último merge `cca595c`, Merge P13-T08e); la puerta **P13-GATE** está
verificada PASS en el ciclo 1 (commit verificado `0d6ee09`; informe `docs/tasks/P13-GATE_verificacion.md`; salud
en `docs/phase_reports/P13_HEALTH.md`). La fase activa la determina el controlador:
es la primera cuya tarea de cierre (`PXX-GATE`) no está DONE.

Fases cerradas: P11 (P11-GATE DONE, `docs/tasks/P11-GATE_verificacion.md`) y P12 (P12-GATE DONE, merge
`811131a`, `docs/tasks/P12-GATE_verificacion.md`).

Planes de fase P14, P16, P18 y P20 actualizados por P14-T00-DOC (verificada PASS en el ciclo 1, commit `ef2860f`).

P14-T00a (ADR D-05, separación entre brazos): verificada PASS en el ciclo 1 (commit verificado `07349b0`; pendiente de merge). Medición: 25 de 40 instancias incumplen la regla y 15 la cumplen; INV-013 queda en estado target (P14), sin validador aún.

P14-T00c (validador de separación entre brazos, rediseño de P14-T00b): verificada PASS en el ciclo 1 (commit verificado `47c1359`; pendiente de merge). `fms validate-instance` aplica D-05: las 25 instancias anteriores a la regla (registro pre_rule por content_hash) y cualquier otra que incumpla salen con código 2 y error ARM_SEPARATION; las 15 que cumplen salen con arm_separation=PASS. Suite completa: 1830 passed. Las instancias nuevas que sustituyan a las 25 se tratan en tareas posteriores de D-05.

P14-T00c3 (demos cell_d05 y expanded_d05 conformes con D-05 y censo 40 → 42): verificada PASS en el ciclo 1 (commit verificado `1b380b2`; pendiente de merge). Instancias cargables 42, incumplen 25 (sin cambio); las dos nuevas pasan `validate-instance` con arm_separation=PASS. Suite completa: 1838 passed. `cell.yaml` y `expanded.yaml` no se han sustituido todavía.

P14-T00h (inventario medido del modo bloqueante de D-05): verificada PASS en el ciclo 1 (commit verificado `ac23f69`; pendiente de merge). Solo documentos (parche de sonda, inventario JSON, informe, log). 632 tests fallan con el parche de sonda de D-05 (1856 ejecutados, 1224 passed) en 52 ficheros de test, repartidos en 8 lotes P14-T00g (g1: MIGRATE + KEEP_PRE_RULE, 6 ficheros, 185 nodeids; g2–g8: solo EXACT_VALUE). Suite completa sin parche 1856 passed. Sin cambios en `src/`, `tests/` ni `instances/`. Resultado científico NOT_APPLICABLE.

P14-T00g1 (migración de 5 ficheros de test a instancias `*_d05`): verificada PASS en el ciclo 1 (commit verificado `9333e6a`; pendiente de merge). 181 nodeids recuperados con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 19 renombrados de ruta y 2 líneas de mapeo, ningún assert cambia. Suite completa sin parche 1856 passed. Queda `test_spacetime_enumeration.py` (KEEP_PRE_RULE) para P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g4f (migración de `test_p13_t09c_completeness.py` y `test_p13_t09d_stall.py` a `cell_d05`/`portable_cell_d05`): verificada PASS en el ciclo 1 (commit verificado `f0b6840`; pendiente de merge). Los 16 nodeids pasan con el parche de sonda de D-05; 4 rutas sustituidas, asserts intactos, mismas líneas ejecutadas que antes de migrar. Suite completa sin parche 1856 passed. Cierra el lote g4; quedan g5–g8 y P14-T00j. Sin hallazgos nuevos. Resultado científico NOT_APPLICABLE.

P14-T00g5c (migración de `test_observation_basis.py` a `portable_cell_d05` y `mission_wait_d05`): verificada PASS en el ciclo 2 (commit verificado `bc68c2f`; pendiente de merge). Los 5 nodeids pasan con el parche de sonda de D-05 y el fichero entero sin él; suite completa 1874 passed. Cambian 2 rutas, ningún assert. Quedan test_plan_execution, test_plan_execution_shift, test_transport_delay, test_parallel_planner, test_science_audit, ficheros de g6, g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g6a (migración de `test_independent_history.py`, `test_job_cancelled.py`, `test_new_job.py` y `test_spatial_missions.py` a `mission_*_d05`): verificada PASS en el ciclo 1 (commit verificado `ad8353a`; pendiente de merge). Los 74 nodeids pasan con el parche de sonda de D-05 y sin él; suite completa 1874 passed. Cambian 4 rutas y una caja de obstáculo (5 líneas), ningún assert. Quedan por migrar los ficheros restantes de g5/g6, g8 y P14-T00j.

P14-T00i3 (instancia `parallel_static_blocker_d05` conforme con D-05, resultado D-02 medido y censo 52 → 53): verificada PASS en el ciclo 1 (commit verificado `add33bc`; pendiente de merge). Plan FEASIBLE ejecutable y determinista (14, 6), con y sin parche de sonda; no es óptimo (cota inferior 10). Suite completa 1877 passed. Habilita la migración del lote g6 (test_coherent_labels.py y test_spatial_portfolio.py). Hallazgos P14-T00i3-NF1 a NF3. Resultado científico POSITIVE.

P14-T00g5e (migración de `test_parallel_planner.py` a `cell_d05` y `parallel_two_jobs_d05`): verificada PASS en el ciclo 1 (commit verificado `07487ce`; pendiente de merge). Los 4 nodeids pasan con el parche de sonda de D-05 y el fichero entero (6 tests) sin él; suite completa 1877 passed. Cambian 2 rutas, ningún assert. Quedan test_plan_execution, test_plan_execution_shift, test_science_audit, test_transport_delay, test_paired_realizations, g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g6d (migración de `test_paired_realizations.py` a `mission_interleaving_d05.json`): verificada PASS en el ciclo 1 (commit verificado `b83f382`; pendiente de merge). Los 3 nodeids pasan con el parche de sonda de D-05 y el fichero entero (5 tests) sin él; suite completa 1877 passed. Cambia 1 ruta, ningún assert. El cuarto nodeid (`test_job_sequence_ordinal_multi_operation`) usa `route_templates.json`, que incumple D-05 y aún no tiene versión `_d05`. Quedan test_plan_execution, test_plan_execution_shift, test_science_audit, test_transport_delay, ese cuarto nodeid, g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g5f (migración de 4 de los 6 tests de `test_plan_execution.py` a `cell_d05.yaml`): verificada PASS en el ciclo 1 (commit verificado `69f4285`; pendiente de merge). Los 4 nodeids pasan con el parche de sonda de D-05 y el fichero entero (6 tests) sin él; suite completa 1880 passed. `DELAYED` pasa a retraso de manipulación 1..1; ningún assert cambia. Los 2 tests del drenaje inseguro quedan en `cell.yaml` como `CELL_PRE_RULE` (KEEP_PRE_RULE, para P14-T00j). Quedan test_plan_execution_shift, test_science_audit, test_transport_delay (g5), g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g5g (migración de `test_portability_requires_each_declared_outcome` de `test_science_audit.py` a `portable_cell_d05`, `narrow_access_d05` y `blocked_access_d05`): verificada PASS en el ciclo 1 (commit verificado `5eed9e9`; pendiente de merge). El nodeid pasa con el parche de sonda de D-05 y el fichero entero (9 tests) sin él; suite completa 1880 passed. Mapea 3 rutas en el test, ningún assert cambia y `experiments/portability.json` no se edita. Quedan test_plan_execution_shift, test_transport_delay (g5), g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00j (D-05 bloqueante en `spatial_replay`, `verify_bundle` y `verify_execution`): verificada PASS en el ciclo 1 (commit verificado `0550edf`; pendiente de merge). Las violaciones de separación entre brazos hacen `executable=false`; los 15 nodeids KEEP_PRE_RULE esperan ARM_SEPARATION; INV-013 `implemented+verified`. Suite completa 1907 passed. 10 ficheros, 0 desvío de alcance. Hallazgos P14-T00j-NF1 (`validate_bundle` no comprueba la separación) y NF2. Resultado científico NOT_APPLICABLE.

P14-T00g9 (instancia `traffic_blocking_d05` conforme con D-05 y migración del último nodeid EXACT_VALUE, `test_traffic_feedback_rejects_blocked_distance_design`): verificada PASS en el ciclo 1 (commit verificado `6aa06f7`; pendiente de merge). a_center INFEASIBLE y b_left FEASIBLE con objective 14, validado por el validador independiente, con y sin el parche de sonda; censo de separación (64, 25); suite completa 1899 passed. Ningún assert cambia y `src/` queda sin cambios. Solo quedan los 15 nodeids KEEP_PRE_RULE para P14-T00j. Resultado científico POSITIVE.

P14-CI5 (reparación de `main`: el paso de demos de la CI usa `cell_d05` y `expanded_d05`): verificada PASS en el ciclo 1 (commit verificado `4cb256f`; pendiente de merge y de la CI de GitHub tras el merge). Cambia una línea de `.github/workflows/ci.yml`; solve y verify salen con 0 y executable=true en ambas demos; con `cell.yaml` sigue saliendo 4. Hallazgo P14-CI5-NF0. Resultado científico NOT_APPLICABLE.

P14-T00g8 (migración de los 5 tests de layout a `layout_*_d05`, `layout_d05.yaml` y `parallel_two_jobs_d05`): verificada PASS en el ciclo 1 (commit verificado `5a9e8dd`; pendiente de merge). Asserts intactos, 134 nodeids idénticos, parche de sonda PASS, suite completa 1899 passed. Resultado científico NOT_APPLICABLE.
P14-T00h2 (nueva medición del inventario del modo bloqueante de D-05): verificada PASS en el ciclo 2 (commit verificado `0803d2f`; pendiente de merge). Solo documentos. 16 tests fallan con el parche de sonda (frente a 632) en 4 ficheros: 15 KEEP_PRE_RULE y 1 EXACT_VALUE (falta el lote P14-T00g9 antes de P14-T00j). Suite completa sin parche 1899 passed. Resultado científico NOT_APPLICABLE.

P14-T00i5 (familia de layout conforme con D-05: 9 `layout_*_d05`, `layout_manifest_d05.json`, `experiments/layout_d05.yaml`): verificada PASS en el ciclo 1 (commit verificado `10bba63`; pendiente de merge). `optimize-layout` selecciona center con diseño (13, 12, 13) y heldout center (14, 13), igual con y sin el parche de sonda; enumeración exhaustiva OPTIMAL (13,12,13)/(15,14,15)/(14,13,14); censo de separación (63, 25); suite completa 1899 passed. `src/` sin cambios. Habilita la migración del lote g8 y después P14-T00j. Resultado científico POSITIVE.

P14-T00g5d (migración de `test_transport_delay.py`, 6 nodeids, a `portable_cell_d05`, `narrow_access_d05` y `cell_d05`): verificada PASS en el ciclo 1 (commit verificado `82248eb`; pendiente de merge). Los 6 nodeids pasan con el parche de sonda de D-05; suite completa 1880 passed. Ningún assert cambia; el test multi-vehículo queda sobre `cell.yaml` (KEEP_PRE_RULE, P14-T00j). Quedan g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g5h (migración de `test_plan_execution_shift.py`, 14 nodeids, a `cell_d05.yaml` y `parallel_two_jobs_d05.json`): verificada PASS en el ciclo 1 (commit verificado `a2fe6e1`; pendiente de merge). Los 14 nodeids pasan con el parche de sonda de D-05 y el fichero entero sin él; suite completa 1880 passed. El modo por defecto usa `DEFAULT_MODE` (manipulación 1..1); ningún assert cambia. Quedan test_transport_delay (g5), g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g6e (migración del cuarto nodeid de `test_paired_realizations.py`, `test_job_sequence_ordinal_multi_operation`, a `route_templates_d05.json`): verificada PASS en el ciclo 1 (commit verificado `5cf560f`; pendiente de merge). El nodeid pasa con el parche de sonda de D-05; suite completa 1880 passed. Cambia 1 ruta, ningún assert; las 19 ternas de sorteo son idénticas entre ambas instancias. Cierra `test_paired_realizations.py`. Quedan test_plan_execution, test_plan_execution_shift, test_science_audit, test_transport_delay (g5), g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00i4 (instancia `route_templates_d05` conforme con D-05, resultado D-02 medido y censo 53 → 54): verificada PASS en el ciclo 1 (commit verificado `f9ecee2`; pendiente de merge). Plan FEASIBLE ejecutable y determinista (24, 12), con y sin parche de sonda; no es óptimo (cota 16). Suite completa 1880 passed. Habilita la migración del cuarto nodeid de `test_paired_realizations.py` (`test_job_sequence_ordinal_multi_operation`). Sin hallazgos nuevos. Resultado científico POSITIVE.

P14-T00g6c (migración de `test_coherent_labels.py` y `test_spatial_portfolio.py` a `parallel_static_blocker_d05`): verificada PASS en el ciclo 1 (commit verificado `23da06b`; pendiente de merge). Los 25 nodeids pasan con el parche de sonda de D-05 y los dos ficheros sin él; suite completa 1877 passed. Cambian 2 rutas, ningún assert. Quedan test_plan_execution, test_plan_execution_shift, test_science_audit, test_transport_delay, test_parallel_planner, test_paired_realizations, g8 y P14-T00j. Resultado científico NOT_APPLICABLE.

P14-T00g6b (migración de `test_residual_model.py` a `parallel_two_jobs_d05`): verificada PASS en el ciclo 1 (commit verificado `8b87632`; pendiente de merge). Los 7 nodeids pasan con el parche de sonda de D-05 y sin él; suite completa 1874 passed. Cambia 1 ruta, ningún assert. Resultado científico NOT_APPLICABLE.

P14-T00i2 (5 instancias `mission_*_d05` conformes con D-05, resultado D-02 medido y censo 47 → 52): verificada PASS en el ciclo 1 (commit verificado `5eda5da`; pendiente de merge). Planes FEASIBLE ejecutables y deterministas (42, 35), (44, 37), (10, 6), (52, 20), (31, 26); no son óptimos. Suite completa 1874 passed. Hallazgos P14-T00i2-NF1 y NF2. Resultado científico POSITIVE.

P14-T00i1 (instancia `parallel_two_jobs_d05` conforme con D-05, resultado D-02 medido y censo 46 → 47): verificada PASS en el ciclo 1 (commit verificado `f4f727c`; pendiente de merge). Plan FEASIBLE ejecutable (38, 36), igual con y sin el parche de sonda; no es un óptimo (cota 28). Suite completa 1859 passed. Habilita la migración de los lotes g5–g8. Hallazgo P14-T00i1-NF1 (cotas distintas según el artefacto). Resultado científico POSITIVE.

P14-T00g5a (migración de `tests/integration/test_unavailability.py` a `portable_cell_d05`/`narrow_access_d05`): verificada PASS en el ciclo 1 (commit verificado `f539deb`; pendiente de merge). Los 11 nodeids pasan con el parche de sonda de D-05; 2 rutas sustituidas, asserts intactos, trazas y métricas idénticas a las originales. Suite completa sin parche 1856 passed. Quedan 7 ficheros de g5, g6–g8 y P14-T00j. Hallazgo P14-T00g5a-NF1 (worktrees residuales). Resultado científico NOT_APPLICABLE.

P14-T00g5b (migración de `test_strategies.py` y los 5 ficheros del lote g7 a `portable_cell_d05`/`parallel_two_jobs_d05`): verificada PASS en el ciclo 2 (commit verificado `1dcdef8`; pendiente de merge). Los 40 nodeids pasan con el parche de sonda de D-05; 7 rutas sustituidas, asserts intactos, planes y trazas idénticos a los originales. Suite completa sin parche 1859 passed. Cierra el lote g7; quedan ficheros de g5 (recuento por fijar, ver P14-T00g5b-NF2), g6, g8 y P14-T00j. Hallazgos P14-T00g5b-NF1..NF3. Resultado científico NOT_APPLICABLE.

P14-T00g4e (migración de `tests/unit/test_order_deadlock_certificate.py` a `cell_d05`/`portable_cell_d05`): verificada PASS en el ciclo 1 (commit verificado `0e4d097`; pendiente de merge). Los 25 nodeids pasan con el parche de sonda de D-05; 4 rutas sustituidas, asserts intactos, mismo poder de detección frente a 8 mutantes. Suite completa sin parche 1856 passed. Quedan 2 ficheros del lote g4. Hallazgos: P14-T00g4e-NF1 (el parche de sonda no cubre la ruta de custodia; decidir en P14-T00j) y NF2. Resultado científico NOT_APPLICABLE.

P14-T00g4d (migración de `test_required_demo_pipeline` a `cell_d05`/`expanded_d05` con los guardrails 170/310 de P14-T00d): verificada PASS en el ciclo 1 (commit verificado `7a4ac6e`; pendiente de merge). Los 2 nodeids pasan con el parche de sonda de D-05; asserts intactos, umbrales D-02 sin relajar (siguen en `test_default_profile_d02.py`). Suite completa sin parche 1856 passed. Quedan 3 ficheros del lote g4. Sin hallazgos nuevos. Resultado científico NOT_APPLICABLE.

P14-T00g4c (migración de `tests/integration/test_controller_deadlock.py` a `portable_cell_d05` con los 4 plan digests vueltos a fijar): verificada PASS en el ciclo 2 (commit verificado `9958bb2`; pendiente de merge). 2 nodeids recuperados con el parche de sonda de D-05; los digests cambian solo por `instance_hash` (derivación independiente del Verificador), makespans 28/44/51/44 y asserts intactos. Suite completa sin parche 1856 passed. Quedan 4 ficheros del lote g4. Hallazgo P14-T00g4c-NF1 (LOW, higiene). Resultado científico NOT_APPLICABLE.

P14-T00g4b (migración de `tests/integration/test_path_blocked.py` y `tests/unit/test_p13_completeness_oracle.py` a `portable_cell_d05` / `cell_d05`): verificada PASS en el ciclo 2 (commit verificado `0be287e`; pendiente de merge). 21 nodeids recuperados con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 4 líneas cambian, ningún assert cambia. Suite completa sin parche 1856 passed. Quedan 5 ficheros del lote g4. Sin hallazgos nuevos. Resultado científico NOT_APPLICABLE.

P14-T00g4a (migración de `tests/integration/test_audit_simulation.py`: `PORTABLE` a `portable_cell_d05`): verificada PASS en el ciclo 1 (commit verificado `aafe582`; pendiente de merge). 2 nodeids recuperados con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 1 línea cambia, ningún assert cambia. Suite completa sin parche 1856 passed. Quedan 7 ficheros del lote g4. Sin hallazgos nuevos. Resultado científico NOT_APPLICABLE.

P14-T00g3d (migración de `tests/integration/test_experiments.py`: `tiny()` a `p6_joint_d05`; el test de brazo coordinado conserva `p6_joint` explícito): verificada PASS en el ciclo 1 (commit verificado `63a41f0`; pendiente de merge). 4 nodeids recuperados con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 2 líneas cambian, ningún assert cambia. Suite completa sin parche 1856 passed. Queda el test de `traffic_blocking` (necesita `traffic_blocking_d05`). Hallazgos NF1 y NF2 abiertos. Resultado científico NOT_APPLICABLE.

P14-T00g3c (migración de `tests/integration/test_benchmark_runner.py` a `experiments/comparison_tiny_d05.yaml` sobre `p6_joint_d05`): verificada PASS en el ciclo 1 (commit verificado `faee71d`; pendiente de merge). 1 nodeid recuperado con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 1 línea de ruta cambia en el test, ningún assert cambia. Suite completa sin parche 1856 passed. Queda `test_experiments.py` (lote g3). Hallazgo NF1 abierto (proceso). Resultado científico NOT_APPLICABLE.

P14-T00g3b (migración de `tests/unit/test_parallel_makespan_bounds.py` a `p6_joint_d05`): verificada PASS en el ciclo 1 (commit verificado `e17ac7c`; pendiente de merge). 6 nodeids recuperados con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 2 líneas de carga (el test fraccional conserva `p6_joint`), ningún assert ni valor esperado cambia. Suite completa sin parche 1856 passed. Quedan `test_benchmark_runner.py` y `test_experiments.py` (lote g3). Hallazgos NF1 y NF2 abiertos. Resultado científico NOT_APPLICABLE.

P14-T00g3a (migración de `tests/unit/test_ordered_mission_bounds.py` a `p6_joint_d05`): verificada PASS en el ciclo 1 (commit verificado `7b0b7d4`; pendiente de merge). 4 nodeids recuperados con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 1 línea renombrada de ruta, ningún assert ni valor esperado cambia (oráculo independiente: valores idénticos en `p6_joint` y `p6_joint_d05`). Suite completa sin parche 1856 passed. Hallazgo NF1 abierto (proceso). Resultado científico NOT_APPLICABLE.

P14-T00g2 (migración de 8 ficheros de test a instancias `*_d05`): verificada PASS en el ciclo 1 (commit verificado `5efb236`; pendiente de merge). 80 nodeids recuperados con el parche de sonda de D-05 (PATCHED BATCH PASS); solo 17 renombrados de ruta, ningún assert ni valor esperado cambia (oráculo exhaustivo independiente confirma (12,4), (13,5), (14,6) en `p6_joint_d05`). Suite completa sin parche 1856 passed. Hallazgos NF1 y NF2 abiertos. Resultado científico NOT_APPLICABLE.

P14-T00d (línea base D-02 de cell_d05 y expanded_d05): verificada PASS en el ciclo 1 (commit verificado `e63b0a5`; pendiente de merge). Resultado científico POSITIVE: 12/12 ejecuciones FEASIBLE, ejecutables, COMPLETED y verify 0, semilla 0 determinista. cell_d05 makespan mín 150 / mediana 150 / máx 154 (cota 42), guardrail 170; expanded_d05 281 en las 6 (cota 50), guardrail 310. Suite completa: 1840 passed. Las cifras antiguas de cell/expanded no se comparan con estas.
P14-T00e (perturbaciones `*_d05` conformes con D-05): verificada PASS en el ciclo 2 (commit verificado `4ed1ee2`; pendiente de merge). Tres instancias nuevas (`portable_cell_d05`, `narrow_access_d05`, `blocked_access_d05`) pasan `validate-instance` con arm_separation=PASS; censo (cargables, incumplen) 42/25 → 45/25; matriz de portabilidad idéntica. Suite completa: 1851 passed. Las originales no se han sustituido todavía.

P14-T00f (instancia `p6_joint_d05` conforme con D-05): verificada PASS en el ciclo 1 (commit verificado `1e49ba1`; pendiente de merge). Resultado científico POSITIVE: óptimo exacto (makespan 12, movimiento 4) por enumeración exhaustiva y CP-SAT OPTIMAL; horizonte 11 INFEASIBLE. Censo (cargables, incumplen) 45/25 → 46/25. Suite completa: 1856 passed. `p6_joint.json` y su oráculo no cambian.

P14-CI4 (reparación de `main` en rojo): verificada PASS en el ciclo 1 (commit verificado `701a01d`; pendiente de merge). Se borra el `import pytest` sin uso de `tests/unit/test_arm_separation.py` que hacía fallar el lint de la CI (F401, run 49041079930); suite completa exit 0.

Siguiente fase: **P14 — Campaña científica** (`docs/phases/P14_CAMPANA_CIENTIFICA.md`). Aviso: al empezar
P14, la regla de separación entre robots sustituirá `cell.yaml` y `expanded.yaml`; las cifras de P13 sobre
esas instancias corresponden a la versión anterior.

## Repositorio

- Repo canónico `~/fms_project`, rama `main` (el antiguo `~/fms_canonical` se renombró en P11-S6; la raíz
  heredada fue retirada en P12-T00).
- `main` parte de `c56bc8b` (versión desplegada; decisión `docs/decisions/D-01-version-canonica.md`).
- Remoto privado `origin` (`AGENTS.md` §5) con `main`, `candidate/audit-2026-12-02`, 7 etiquetas y 17 ramas
  `legacy/*` (detalle en `docs/tasks/P11-T11f_legacy_refs.md`).
- CI: workflow `tests` de GitHub Actions (en verde sobre `cca595c`).

## Método de producción (D-02)

PRODUCTION RESEARCH METHOD = `spatial-portfolio` con `portfolio_strategy=portfolio`
(`docs/decisions/D-02-metodo-produccion.md`), perfil por defecto de las demos desde P12-T08. Umbrales de no
regresión congelados (guardrails): cell makespan ≤ 165 y expanded makespan ≤ 285. Medido en P12-GATE:
cell 144 y expanded 277 (cota del certificado 42 / 50).

## Tareas de P13 integradas en main (DONE)

| Grupo | Tareas | Qué dejó |
|---|---|---|
| Infraestructura de ejecución y perturbaciones | P13-T00, T01, T02c, T03a, T03b, T04a2, T04b2, T04c1, T04c2b, T04c3b, T04v, T05, T06 | `FMSState`, ejecución por el controlador simulado, observaciones con latencia, perturbaciones sembradas, comprobador independiente de la historia, `DEADLOCK` certificado |
| Estrategias S0–S3 y CLI | P13-T07a, T07b, T07c, T07d4, T07e, T07f1, T07f2, T07f3, T07g, T07h, T07i | D-04, `run_strategy` S0–S3, reparación S2, modelo residual y reoptimización S3, `fms simulate --strategy` |
| Evaluaciones | P13-T08, P13-T08d, P13-T08e | Evaluación emparejada S0–S3 (`results/p13_evaluation`, `results/p13_evaluation_b`, `results/p13_evaluation_c`) |
| Completitud | P13-T09a, T09b2, T09c, T09d | Definición de resultado completo, `verify_order_deadlock`, `completeness.run_verdict`, disparo STALL de S3 |
| S1 dock_wait | P13-T10a, P13-T10d | Enmienda de D-04, certificado `dock_wait` y `verify_dock_deadlock` |
| CI | P13-CI2, P13-CI3 | Workflow de avisos; barrera determinista del test de interrupción |

## Tareas abortadas y su rediseño

| Abortada | Rediseño | Estado del rediseño |
|---|---|---|
| P11-S1 | P11-S1b | DONE |
| P11-T11a / P11-T11b | P11-T11a2 / P11-T11b2 | DONE |
| P11-T12b, T12b2, T12b3 | P11-T12b4 | DONE |
| P12-T07 | P12-T07b | DONE |
| P13-T02 (y T02b) | P13-T02c | DONE |
| P13-T04a | P13-T04a2 | DONE |
| P13-T04b | P13-T04b2 | DONE |
| P13-T04c2 | P13-T04c2b | DONE |
| P13-T04c3 | P13-T04c3b | DONE |
| P13-T07d, T07d2, T07d3 | P13-T07d4 | DONE |
| P13-T08b, P13-T08c | P13-T08d | DONE |
| P13-T09b | P13-T09b2 | DONE |
| P13-T10b, P13-T10c | P13-T10d | DONE |

## Resultados clave

- P13: `results/p13_evaluation` (P13-T08), `results/p13_evaluation_b` (P13-T08b/T08d) y
  `results/p13_evaluation_c` (P13-T08e, S1 tras P13-T10d). Vista combinada (S0/S2/S3 de
  `p13_evaluation_b` + S1 de `p13_evaluation_c`): completitud 20/20 en las 12 celdas instancia×estrategia
  (cell, expanded, portable_cell × S0–S3). Resultado científico: H1 INCONCLUSIVE (0 de 36 realizaciones
  comparables); no bloquea la puerta.
  Qué hay detrás del 20/20: en `cell` y `expanded` los 160 resultados completos son DEADLOCK certificado
  (ningún lote termina, en ninguna estrategia); solo `portable_cell` es FEASIBLE (80/80).
- P12: línea base serial de demos cell 483 / expanded 1163; con el método de D-02 cell 144 / expanded 277.
- P11-T12: la candidata `851f0d1` no pasa → `main` parte de `c56bc8b` (D-01).

Hallazgos abiertos: `docs/BACKLOG.md`. Plan de fases: `ROADMAP.md`. Cambios integrados: `CHANGELOG.md`.

P14-T00k (batería de P14 congelada: `experiments/p14_battery.yaml`, 28 instancias que cumplen D-05, y test que exige 0 violaciones y 0 instancias anteriores a la regla): verificada PASS en el ciclo 1 (commit verificado `3c7540d`; pendiente de merge). ORACLE PASS (28 instancias, 0 violaciones, 0 anteriores a la regla); suite completa 1940 passed; 3 ficheros nuevos, `src/` e `instances/` sin cambios. Cierra P14-T00; la batería queda congelada y la siguiente tarea es P14-T01 (runner). Hallazgos P14-T00k-NF1..NF3. Resultado científico NOT_APPLICABLE.

P14-T01a (runner `fms experiment run CONFIG --out DIR` sobre la batería congelada, métodos de planificación estática): verificada PASS en el ciclo 1 (commit verificado `2eecad0`; pendiente de merge). ORACLE PASS (12 ejecuciones), suite completa 1943 passed, 6 ficheros, 0 desvío de alcance. Limitaciones conocidas: P14-T01a-NF1/VNF1 (exit ≠ 0 de `fms solve` se registra como ERROR), VNF2 (`fms verify` sin timeout), VNF3 (`dirty` con `--out` dentro de ROOT). Pendiente P14-T01b (simulación S2/S3 y perturbaciones) y P14-T02.

P14-T02 (`fms experiment reproduce DIR --out OUT`, regeneración de summary/tablas/figuras desde manifest + raw_runs): verificada PASS en el ciclo 1 (commit verificado `395d822`; pendiente de merge). ORACLE PASS (base_run y fresh_run idénticos byte a byte; rechazos correctos), suite completa 1944 passed, 4 ficheros, 0 desvío de alcance. Limitaciones conocidas: P14-T02-NF1 (filas corruptas con hash coherente dan TypeError, exit 1) y P14-T02-NF2 (`--out` dentro de DIR no se rechaza).

P14-T01b (sección `simulation` en `fms experiment run` y regeneración de `sim_summary`/`tables/simulation.md` en `reproduce`): verificada PASS en el ciclo 1 (commit verificado `92d5758`; pendiente de merge). Oráculo `check_t01b.py` ORACLE PASS (16 filas, 14 ejecutables), oráculos T01a/T02 PASS, suite completa 1948 passed; 6 ficheros, 0 desvío de alcance. Resultado científico NOT_APPLICABLE.

P14-T03 (comparabilidad del presupuesto efectivo, P-17: columnas `budget_seconds`/`budget_iterations` en `raw_runs.csv`, `comparability.csv` y `tables/comparability.md`, regenerados por `reproduce`): verificada PASS en el ciclo 1 (commit verificado `ae1c0e7`; pendiente de merge). `check_t03.py` ORACLE PASS, oráculos T01a/T01b PASS, suite completa 1950 passed; 5 ficheros, 0 desvío de alcance. Con la config por defecto los métodos NO son comparables (decomposed 3 iteraciones, portfolio 8): igualar es decisión de la config de campaña (P14-T05). Resultado científico NOT_APPLICABLE.

P14-T04a (ADR D-06, benchmark externo Bilge-Ulusoy con perfil fleet, 40 instancias de referencia): verificada PASS en el ciclo 1 (commit verificado `2284bca`; pendiente de merge). Solo documentos (`docs/decisions/D-06-benchmark-externo.md`, `docs/tasks/P14-T04a_adr.md`); `check_adr.py` ORACLE PASS y hashes reproducidos por el Verificador. Siguiente: P14-T04b (conversor y validación). Resultado científico NOT_APPLICABLE.

P14-T04b (conversor Bilge-Ulusoy, 40 instancias fleet en `instances/external/bilge_ulusoy/`): verificada PASS en el ciclo 1 (commit verificado `085d98e`; pendiente de merge). `check_t04b.py` ORACLE PASS, oráculo independiente del Verificador con 0 discrepancias en las 40 instancias, suite completa 1995 passed y 1 skipped; 46 ficheros, 0 desvío de alcance. Siguiente: P14-T04c (comparación con valores publicados). Resultado científico NOT_APPLICABLE.

P14-T04c (perfil fleet en el runner, batería externa congelada y comparación con el valor publicado, D-06 punto 6): verificada PASS en el ciclo 1 (commit verificado `8d6a511`; pendiente de merge). `check_t04c.py` ORACLE PASS (40/40), oráculos T01a/T03 PASS, suite completa 2001 passed y 1 skipped; 6 ficheros, 0 desvío de alcance. Siguiente: P14-T05. Resultado científico NOT_APPLICABLE.

P14-T05a2 (diseño congelado de la campaña P14: 4 tramos, plan de 69985 s ≈ 19,4 h, semillas 0..9, piloto medido; `blocked_access_d05` declarada NO_NOMINAL_PLAN «no medido»): verificada PASS en el ciclo 1 (commit verificado `e1d2061`; pendiente de merge). `check_t05a2.py` ORACLE PASS (4 segments, 1550 runs + 2400 sim runs, total 69985 s, 1 simulation instances without nominal plan); 13 ficheros, 0 desvío de alcance; la suite completa no terminó en la sesión del Verificador (sin fallos, sin cambios de código). Hallazgos P14-T05a-NF1..NF3. Siguiente: P14-T05b (lanzamiento desacoplado). Resultado científico POSITIVE.

P14-T05b (lanzamiento desacoplado de la campaña P14): verificada PASS en el ciclo 3 (commit verificado `c1147d2`; pendiente de merge). Campaña lanzada el 17-dic-2026 a las 15:01:34, PID 394677, desde el clon limpio `/home/isecapstone/fms_project_p14_campaign` en la etiqueta anotada local `p14-campaign` (`c099b380`); coste declarado 69985 s ≈ 19,4 h, fin estimado ≈ 10:28 del 18-dic. `check_t05b.py` ORACLE PASS (campaign launched: pid 394677, tag p14-campaign at c099b380…). La campaña sigue en ejecución: no hay resultados ni conclusiones. Hallazgos P14-T05b-NF1 y NF2. Siguiente: P14-T05c (esperar al fin del proceso y recoger resultados). Resultado científico NOT_APPLICABLE.

## Regla de seguridad

No ejecutar `fms`, `python -m fms.cli` ni `pytest` en un directorio que contenga
`state/project_state.json`. Probar en un clon o worktree temporal sin `state/`, con
`~/fms_venv/bin/python`.
