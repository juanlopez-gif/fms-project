# P14-T00h — Inventario medido de los tests que fallarían con el modo bloqueante de D-05

Medido sobre `c685895755d7b7b27a99f762267be829325ef0b7` (main tras P14-T00f; la rama de esta tarea solo añade documentos, así que `src/`, `tests/` e `instances/` son idénticos). Datos: `docs/tasks/P14-T00h_inventario.json` (una entrada por nodeid), `docs/tasks/P14-T00h_suite_patched.log` (salida íntegra de la suite con el parche, sin editar) y `docs/tasks/P14-T00h_blocking.patch`.

## El parche de sonda y por qué esos tres puntos

`docs/tasks/P14-T00h_blocking.patch` (sha256 `e1d1250cc9bd49146465531df4bc0655c345ff5a5c6c9fa844660d7c887b712d`, copiado byte a byte; **no se aplica en la rama**) añade las violaciones de `check_arm_separation(instance)` a los diagnósticos y hace `executable=False` en los tres puntos donde el validador independiente decide `executable`: `src/fms/simulation/spatial_replay.py` (`spatial_replay`), `src/fms/simulation/spacetime_replay.py` (`verify_bundle`) y `src/fms/validation/perturbations.py` (`verify_execution`). Son los tres sitios que el grep de D-05 señala (`valid`/`executable` sin mirar INV-013). Es el modo bloqueante mínimo de P14-T00j.

## Medición

```
git worktree add --detach /tmp/… <commit>; git apply docs/tasks/P14-T00h_blocking.patch
$HOME/fms_prompts/fms/tools/run_suite.sh --tb=no -rfE   # desde la raíz del worktree
```

Resultado: exit 1; **1856** tests ejecutados, **1224 passed**, **632** nodeids distintos fallan (134 FAILED y 498 ERROR de fixture; un ERROR de fixture cuenta como fallo de ese nodeid), repartidos en 52 ficheros de test. Duración ≈ 12 min. La medición coincide con la del Decisor (mismo conjunto de 632).

**Atribución de instancias.** La instancia anterior a la regla de cada nodeid no se supuso: se midió en una copia aparte del worktree parcheado (no se commitea) que registra, por nodeid, el `content_hash` de cada instancia que el parche rechaza y las instancias cargadas, cruzados con `arm_separation_pre_rule.json`. Cuando la instancia se deriva (copia a `tmp` con otro horizonte, p. ej. `mission_interleaving_h300`) se leyó la derivación en el test. Un nodeid sin registro propio (ERROR de fixture compartida con ámbito de módulo, que solo se ejecuta en el primer test) hereda las instancias del fichero.

## Lotes de P14-T00g

Un fichero de test va entero en un lote; ≤ 8 ficheros por lote; el lote con EXACT_VALUE solo contiene EXACT_VALUE (CRITICAL propio). Los ficheros con tests de varias clases se tratan como EXACT_VALUE.

### P14-T00g1 — 6 ficheros, 185 nodeids, clase KEEP_PRE_RULE, MIGRATE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_audit_publication.py` | 3 | perturbations/portable_cell.json, tiny/p6_joint.json | MIGRATE | usa cell/portable_cell/p6_joint, con *_d05 existente, y solo exige estructura (executable, igualdad entre ejecuciones, diagnósticos) sin valores exactos de geometría: puede pasar a la versión *_d05 |
| `tests/integration/test_deterministic_budget.py` | 1 | demo/cell.yaml | MIGRATE | usa cell/portable_cell/p6_joint, con *_d05 existente, y solo exige estructura (executable, igualdad entre ejecuciones, diagnósticos) sin valores exactos de geometría: puede pasar a la versión *_d05 |
| `tests/integration/test_perturbations.py` | 173 | perturbations/portable_cell.json | MIGRATE | usa cell/portable_cell/p6_joint, con *_d05 existente, y solo exige estructura (executable, igualdad entre ejecuciones, diagnósticos) sin valores exactos de geometría: puede pasar a la versión *_d05 |
| `tests/integration/test_revealed_durations.py` | 1 | perturbations/portable_cell.json | MIGRATE | usa cell/portable_cell/p6_joint, con *_d05 existente, y solo exige estructura (executable, igualdad entre ejecuciones, diagnósticos) sin valores exactos de geometría: puede pasar a la versión *_d05 |
| `tests/unit/test_prefix_terminal.py` | 3 | perturbations/portable_cell.json | MIGRATE | usa cell/portable_cell/p6_joint, con *_d05 existente, y solo exige estructura (executable, igualdad entre ejecuciones, diagnósticos) sin valores exactos de geometría: puede pasar a la versión *_d05 |
| `tests/unit/test_spacetime_enumeration.py` | 4 | tiny/p6_joint.json | KEEP_PRE_RULE | oráculo de AGENTS.md §8 (caso abierto, commit 8daad86) sobre p6_joint: debe seguir sobre la instancia anterior a la regla; cambia su expectativa (no executable, causa ARM_SEPARATION), no el oráculo (12,4) |

Qué haría falta: dejar el test sobre la instancia anterior a la regla y cambiar solo su expectativa (no executable, causa ARM_SEPARATION); el oráculo no cambia; cambiar la instancia a la versión *_d05 correspondiente (cell_d05, portable_cell_d05, p6_joint_d05…) sin tocar ningún assert; si un assert de valor cambia, el fichero pasa a EXACT_VALUE.

### P14-T00g2 — 8 ficheros, 80 nodeids, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/adversarial/test_experiment_contract.py` | 1 | tiny/p6_joint.json | EXACT_VALUE | fija objective 12 y movement 4 sobre p6_joint; un valor exacto de oráculo que no se cambia sin evidencia independiente (AGENTS.md §8) |
| `tests/adversarial/test_parallel_terminal_policy.py` | 21 | tiny/p6_joint.json | EXACT_VALUE | fija tiempos exactos (unload end==4, start==8) sobre p6_joint; valor exacto que cambiaría al migrar |
| `tests/adversarial/test_perturbation_contract.py` | 30 | tiny/p6_joint.json | EXACT_VALUE | fija objective 26 y duraciones sobre p6_joint; valor exacto que cambiaría al migrar |
| `tests/integration/test_physical_audit.py` | 2 | tiny/p6_joint.json | EXACT_VALUE | fija el oráculo exhaustivo (12,4) sobre p6_joint; valor exacto que cambiaría al migrar |
| `tests/integration/test_spacetime_cli.py` | 1 | tiny/p6_joint.json | EXACT_VALUE | fija loaded_movement 4 y empty_movement 0 sobre p6_joint (copiada a tmp); valor exacto que cambiaría al migrar |
| `tests/unit/test_scientific_report.py` | 15 | tiny/p6_joint.json | EXACT_VALUE | fija makespan_ticks 12 y recuentos sobre p6_joint; valor exacto que cambiaría al migrar |
| `tests/unit/test_spacetime_model.py` | 6 | tiny/p6_joint.json | EXACT_VALUE | fija (12,4), (13,5) y (14,6) sobre p6_joint y variantes; oráculos exactos (AGENTS.md §8) |
| `tests/unit/test_spatial_movement_metrics.py` | 4 | tiny/p6_joint.json | EXACT_VALUE | fija loaded_movement 4 y empty_movement 0 sobre p6_joint; valor exacto que cambiaría al migrar |

Qué haría falta: medir el valor nuevo de forma independiente (enumeración o segundo método, AGENTS.md §8) y decidir si se migra o se conserva; tarea CRITICAL propia.

### P14-T00g3 — 4 ficheros, 17 nodeids, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_benchmark_runner.py` | 1 | tiny/p6_joint.json | EXACT_VALUE | campaña sobre derivadas de p6_joint con hashes y presupuestos exactos; valores exactos que cambiarían al migrar |
| `tests/integration/test_experiments.py` | 6 | benchmarks/traffic_blocking.json, tiny/p6_joint.json | EXACT_VALUE | fija (12,4), 14/12, 16/12 sobre p6_joint y traffic_blocking (sin versión *_d05); valores exactos que exigirían medir |
| `tests/unit/test_ordered_mission_bounds.py` | 4 | tiny/p6_joint.json | EXACT_VALUE | fija objective 13, movimiento 5 y cotas 12/13 sobre p6_joint con bloqueo; oráculo/cota exacta (AGENTS.md §8) |
| `tests/unit/test_parallel_makespan_bounds.py` | 6 | tiny/p6_joint.json | EXACT_VALUE | fija (12,4), (14,6), cota 10 y 11 sobre p6_joint y parallel_static_blocker; oráculo/cota exacta |

Qué haría falta: medir el valor nuevo de forma independiente (enumeración o segundo método, AGENTS.md §8) y decidir si se migra o se conserva; tarea CRITICAL propia.

### P14-T00g4 — 8 ficheros, 66 nodeids, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_audit_simulation.py` | 2 | perturbations/portable_cell.json | EXACT_VALUE | fija through_tick 9, first_incompatible_tick 10, 200 y 80 ticks sobre portable_cell; valores exactos que cambiarían al migrar |
| `tests/integration/test_controller_deadlock.py` | 2 | perturbations/portable_cell.json | EXACT_VALUE | tabla de makespans y digests exactos sobre portable_cell y ciclos de interbloqueo que dependen de la geometría; valores exactos que cambiarían al migrar |
| `tests/integration/test_decomposed_pipeline.py` | 2 | demo/cell.yaml, demo/expanded.yaml | EXACT_VALUE | compara el makespan con los umbrales de D-02 sobre cell y expanded; con las *_d05 el umbral cambiaría y exigiría medir |
| `tests/integration/test_p13_t09c_completeness.py` | 9 | demo/cell.yaml, perturbations/portable_cell.json | EXACT_VALUE | espera DEADLOCK y certificados de espera de orden sobre cell/portable_cell: que el interbloqueo aparezca depende de la geometría y puede no ocurrir en *_d05; si dudo, EXACT_VALUE |
| `tests/integration/test_p13_t09d_stall.py` | 7 | demo/cell.yaml, perturbations/portable_cell.json | EXACT_VALUE | espera DEADLOCK y certificados de espera de orden sobre cell/portable_cell: que el interbloqueo aparezca depende de la geometría y puede no ocurrir en *_d05; si dudo, EXACT_VALUE |
| `tests/integration/test_path_blocked.py` | 15 | demo/cell.yaml, perturbations/portable_cell.json | EXACT_VALUE | fija instantes de movimiento exactos (t==4, hold de 2, move>=6) sobre cell/portable_cell; valores exactos que cambiarían al migrar |
| `tests/unit/test_order_deadlock_certificate.py` | 23 | demo/cell.yaml | EXACT_VALUE | espera DEADLOCK y certificados de espera de orden sobre cell/portable_cell: que el interbloqueo aparezca depende de la geometría y puede no ocurrir en *_d05; si dudo, EXACT_VALUE |
| `tests/unit/test_p13_completeness_oracle.py` | 6 | perturbations/portable_cell.json | EXACT_VALUE | espera DEADLOCK y certificados de espera de orden sobre cell/portable_cell: que el interbloqueo aparezca depende de la geometría y puede no ocurrir en *_d05; si dudo, EXACT_VALUE |

Qué haría falta: medir el valor nuevo de forma independiente (enumeración o segundo método, AGENTS.md §8) y decidir si se migra o se conserva; tarea CRITICAL propia.

### P14-T00g5 — 8 ficheros, 65 nodeids, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_observation_basis.py` | 5 | perturbations/portable_cell.json, tiny/mission_wait.json | EXACT_VALUE | usa mission_wait (sin versión *_d05) y portable_cell; el valor nuevo exigiría medir |
| `tests/integration/test_plan_execution.py` | 6 | demo/cell.yaml | EXACT_VALUE | fija timestamps exactos (5, 6) y razones de parada sobre cell; valores exactos que cambiarían al migrar |
| `tests/integration/test_plan_execution_shift.py` | 14 | demo/cell.yaml, tiny/parallel_two_jobs.json | EXACT_VALUE | usa parallel_two_jobs (sin versión *_d05) y cell, con tiempos de desplazamiento exactos; el valor nuevo exigiría medir |
| `tests/integration/test_science_audit.py` | 1 | perturbations/narrow_access.json | EXACT_VALUE | fija el aparcamiento [1,3] y recuentos de tareas sobre narrow_access; dudo entre MIGRATE y EXACT_VALUE, elijo EXACT_VALUE |
| `tests/integration/test_strategies.py` | 10 | perturbations/portable_cell.json, tiny/parallel_two_jobs.json | EXACT_VALUE | fija makespan 10, retrasos y recuentos exactos sobre portable_cell y parallel_two_jobs (sin *_d05); valores exactos que exigirían medir |
| `tests/integration/test_transport_delay.py` | 14 | demo/cell.yaml, perturbations/narrow_access.json, perturbations/portable_cell.json | EXACT_VALUE | fija intervalos exactos (4,6,6,9), (0,3,3,5) sobre cell/narrow_access/portable_cell; valores exactos que cambiarían al migrar |
| `tests/integration/test_unavailability.py` | 11 | perturbations/narrow_access.json, perturbations/portable_cell.json | EXACT_VALUE | fija instantes exactos (>=10, ==15, 20 ventanas) sobre narrow_access/portable_cell; valores exactos que cambiarían al migrar |
| `tests/unit/test_parallel_planner.py` | 4 | demo/cell.yaml, tiny/parallel_two_jobs.json | EXACT_VALUE | fija puntuaciones exactas (478,356) y (483,358) sobre cell y parallel_two_jobs; valores exactos que cambiarían al migrar |

Qué haría falta: medir el valor nuevo de forma independiente (enumeración o segundo método, AGENTS.md §8) y decidir si se migra o se conserva; tarea CRITICAL propia.

### P14-T00g6 — 8 ficheros, 110 nodeids, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_coherent_labels.py` | 17 | tiny/parallel_static_blocker.json | EXACT_VALUE | usa parallel_static_blocker (sin versión *_d05) con (14,6), cotas y certificados exactos; el valor nuevo exigiría medir |
| `tests/integration/test_job_cancelled.py` | 13 | tiny/mission_interleaving.json | EXACT_VALUE | usa mission_interleaving (sin versión *_d05) y compara makespans y ventanas; el valor nuevo exigiría medir |
| `tests/integration/test_new_job.py` | 7 | tiny/mission_interleaving.json | EXACT_VALUE | usa mission_interleaving (sin versión *_d05) y compara makespans y ventanas; el valor nuevo exigiría medir |
| `tests/integration/test_residual_model.py` | 7 | tiny/parallel_two_jobs.json | EXACT_VALUE | usa parallel_two_jobs (sin versión *_d05) y compara makespans; el valor nuevo exigiría medir |
| `tests/integration/test_spatial_missions.py` | 8 | tiny/mission_interleaving.json | EXACT_VALUE | fija objective 42, 31 y (10,6) sobre mission_interleaving (sin versión *_d05); valores exactos que exigirían medir |
| `tests/integration/test_spatial_portfolio.py` | 8 | tiny/parallel_static_blocker.json | EXACT_VALUE | usa parallel_static_blocker (sin versión *_d05) con (14,6), cotas y certificados exactos; el valor nuevo exigiría medir |
| `tests/unit/test_independent_history.py` | 46 | tiny/mission_interleaving.json | EXACT_VALUE | usa mission_interleaving (sin versión *_d05) para reproducir historias de ejecución; sin *_d05 el resultado nuevo exigiría medir |
| `tests/unit/test_paired_realizations.py` | 4 | benchmarks/route_templates.json, tiny/mission_interleaving.json | EXACT_VALUE | usa derivadas de mission_interleaving y route_templates (sin *_d05) con hashes de realización; el valor nuevo exigiría medir |

Qué haría falta: medir el valor nuevo de forma independiente (enumeración o segundo método, AGENTS.md §8) y decidir si se migra o se conserva; tarea CRITICAL propia.

### P14-T00g7 — 5 ficheros, 30 nodeids, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_simulation_strategy_cli.py` | 14 | tiny/parallel_two_jobs.json | EXACT_VALUE | usa parallel_two_jobs (sin versión *_d05); sin *_d05 el resultado por estrategia exigiría medir (repair_geometric fija estimaciones 12 y 8) |
| `tests/integration/test_strategy_s2.py` | 7 | tiny/parallel_two_jobs.json | EXACT_VALUE | usa parallel_two_jobs (sin versión *_d05); sin *_d05 el resultado por estrategia exigiría medir (repair_geometric fija estimaciones 12 y 8) |
| `tests/integration/test_strategy_s3.py` | 6 | tiny/parallel_two_jobs.json | EXACT_VALUE | usa parallel_two_jobs (sin versión *_d05); sin *_d05 el resultado por estrategia exigiría medir (repair_geometric fija estimaciones 12 y 8) |
| `tests/unit/test_repair_affected.py` | 2 | tiny/parallel_two_jobs.json | EXACT_VALUE | usa parallel_two_jobs (sin versión *_d05); sin *_d05 el resultado por estrategia exigiría medir (repair_geometric fija estimaciones 12 y 8) |
| `tests/unit/test_repair_geometric.py` | 1 | tiny/parallel_two_jobs.json | EXACT_VALUE | usa parallel_two_jobs (sin versión *_d05); sin *_d05 el resultado por estrategia exigiría medir (repair_geometric fija estimaciones 12 y 8) |

Qué haría falta: medir el valor nuevo de forma independiente (enumeración o segundo método, AGENTS.md §8) y decidir si se migra o se conserva; tarea CRITICAL propia.

### P14-T00g8 — 5 ficheros, 79 nodeids, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/adversarial/test_layout_contract.py` | 71 | tiny/layout_design_center.json | EXACT_VALUE | usa layout_design_* (sin versión *_d05) con objective 12, EXPECTED por candidato y selección congelada; el valor nuevo exigiría medir |
| `tests/integration/test_layout_cli.py` | 1 | tiny/layout_design_center.json | EXACT_VALUE | usa layout_design_* (sin versión *_d05) con objective 12, EXPECTED por candidato y selección congelada; el valor nuevo exigiría medir |
| `tests/unit/test_layout.py` | 3 | tiny/layout_design_center.json | EXACT_VALUE | usa layout_design_* (sin versión *_d05) con objective 12, EXPECTED por candidato y selección congelada; el valor nuevo exigiría medir |
| `tests/unit/test_layout_enumeration.py` | 1 | tiny/layout_design_center.json | EXACT_VALUE | usa layout_design_* (sin versión *_d05) con objective 12, EXPECTED por candidato y selección congelada; el valor nuevo exigiría medir |
| `tests/unit/test_parallel_layout_search.py` | 3 | tiny/layout_design_center.json, tiny/parallel_two_jobs.json | EXACT_VALUE | usa layout_design_* (sin versión *_d05) con objective 12, EXPECTED por candidato y selección congelada; el valor nuevo exigiría medir |

Qué haría falta: medir el valor nuevo de forma independiente (enumeración o segundo método, AGENTS.md §8) y decidir si se migra o se conserva; tarea CRITICAL propia.

## Ficheros de test que citan instancias anteriores a la regla pero NO fallan

Citan el nombre de alguna instancia del registro y no aparecen en el inventario (validan que se rechaza, solo la cargan, o no dependen de `executable`). Para que conste:

- `tests/integration/test_cli_artifact_shapes.py`: portable_cell
- `tests/integration/test_default_profile_d02.py`: cell
- `tests/integration/test_two_active_moves.py`: cell
- `tests/integration/test_validate_instance_arm_separation.py`: cell
- `tests/unit/test_arm_separation.py`: cell, cell.yaml
- `tests/unit/test_geometry.py`: p6_joint
- `tests/unit/test_reservation_decomposition.py`: cell, p6_joint
- `tests/unit/test_s1_dock_wait.py`: cell
- `tests/unit/test_seed_search.py`: p6_joint
- `tests/unit/test_spacetime_enumeration_d05.py`: p6_joint, p6_joint.json
- `tests/unit/test_vehicle_schema_p12.py`: cell

## Observaciones para P14-T00g y P14-T00j

- De los 632 nodeids, solo 6 ficheros (185 nodeids, la mayoría de `test_perturbations.py` con 173) son migrables sin medir; el grueso, 46 ficheros, es EXACT_VALUE por valores exactos o por usar instancias sin versión `*_d05` (mission_*, parallel_*, layout_*, benchmarks). P14-T00g son 8 tareas, 7 de ellas CRITICAL.
- Hay 498 ERROR de fixture: una fixture de ámbito módulo o sesión que obtiene un plan `executable` hace caer todos los tests del fichero. Basta migrar o ajustar la fixture para recuperar muchos nodeids a la vez; por eso el lote agrupa por fichero.
- La atribución por fichero es la unión de las instancias que el parche rechaza o que el fichero carga; si T00g mueve un test a otra instancia, debe repetir la medición de ese fichero.
- Instancias sin versión `*_d05`: crear sus versiones o decidir `KEEP_PRE_RULE` es decisión de T00g/Decisor; esta tarea no mide valores nuevos.
- Si crees que falta un punto que decide `executable` además de los tres parcheados, el inventario no lo cubre: no se midió si existe otro camino. P14-T00j debe repetir esta medición (`check_t00h.py --run`) sobre el estado final antes de activar el modo bloqueante.
