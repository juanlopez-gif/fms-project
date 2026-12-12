# STATE

Resumen corto del estado del proyecto. La fuente de verdad del avance de tareas es el controlador
(`~/fms_agent_runs/tasks/*/state.json`); este fichero lo resume para quien lea el repo.

## Fase activa

**P12 — Planificador canónico** (`docs/phases/P12_SCHEDULER_CANONICO.md`): todas sus tareas están DONE e
integradas en `main`; la puerta **P12-GATE** está en verificación (informe
`docs/tasks/P12-GATE_verificacion.md`). La fase activa la determina el controlador: es la primera cuya tarea
de cierre (`PXX-GATE`) no está DONE. P11 está cerrada (P11-GATE DONE, informe
`docs/tasks/P11-GATE_verificacion.md`). Siguiente fase: **P13 — Ejecución simulada y replanificación**
(`docs/phases/P13_REPLANIFICACION.md`).

## Repositorio

- Repo canónico `~/fms_project`, rama `main` (el antiguo `~/fms_canonical` se renombró en P11-S6; la
  raíz heredada `~/fms_project_legacy_2026-12-02` fue retirada en P12-T00 y ya no existe).
- `main` parte de `c56bc8b` (versión desplegada; decisión `docs/decisions/D-01-version-canonica.md`).
  Último merge integrado al redactar este fichero: `d7e8aa6` (Merge P12-T11).
- Remoto privado `origin` (`AGENTS.md` §5) con `main`, `candidate/audit-2026-12-02`, 7 etiquetas
  (`p10-accepted`, `post-p10/*`, `deployed-2026-12-02`, `candidate-corregida11`) y 17 ramas `legacy/*`
  (detalle en `docs/tasks/P11-T11f_legacy_refs.md`).
- CI: workflow `tests` de GitHub Actions (P11-T16; en verde desde P12-CI1).

## Método de producción (D-02)

PRODUCTION RESEARCH METHOD = `spatial-portfolio` con `portfolio_strategy=portfolio`
(`docs/decisions/D-02-metodo-produccion.md`), perfil por defecto de las demos desde P12-T08. Umbrales de no
regresión congelados (guardrails, no objetivos): cell makespan ≤ 165 y expanded makespan ≤ 285. Medido por
la puerta P12-GATE en un clon limpio con venv nuevo: cell 144 y expanded 277 (deterministas, cota del
certificado 42 / 50).

## Tareas de P11 integradas en main (DONE)

P11-S1b, P11-S2, P11-T11e, P11-T11a2, P11-T11b2, P11-T11c, P11-T11d, P11-T11f, P11-T12, P11-FLAKY1,
P11-T12a, P11-T12b4, P11-T13, P11-T14, P11-T15, P11-T16, P11-S5, P11-S5b, P11-S6 y P11-GATE (puerta de
P11: clon limpio del remoto, 1300 passed, CI PASS; merge `ce0beef`). Detalle en `CHANGELOG.md`.

## Tareas de P12 integradas en main (DONE)

| Tarea | Merge | Qué dejó |
|---|---|---|
| P12-T00 | `eef057b` | Retirada de la raíz heredada `~/fms_project_legacy_2026-12-02` (NAS VERIFIED antes y después) |
| P12-T01 | `49c1ae5` | Medición de selección: 48 ejecuciones, `results/p12_selection/manifest.json` (POSITIVE) |
| P12-T02 | `6017fa4` | Decisión D-02: método `spatial-portfolio`; umbrales cell ≤ 165 / expanded ≤ 285 |
| P12-T03 | `18d8845` | Presupuestos deterministas (reloj de trabajo) en el camino de spatial-portfolio |
| P12-T04 | `2454264` | Hash lógico `plan_digest` sin telemetría de tiempos para toda identidad de plan |
| P12-T05 | `5925a20` | Etiquetas coherentes (P-15/P-27): `winning_stage`, cota del certificado en la CLI, `plan.json` tras validar |
| P12-T06 | `6f1f3b0` | Topes silenciosos (P-25): la CLI rechaza con salida 2 topes por encima del máximo |
| P12-T07b | `3b8b088` | Ablación de la semilla de producción; se mantiene `first_solution` (NEGATIVE) |
| P12-T08 | `47ec754` | Perfil por defecto de las demos = `spatial-portfolio` (P-05) |
| P12-T09 | `6a954d1` | `test_required_demo_pipeline`: test de aceptación de las demos con el método de D-02 |
| P12-T10 | `b048796` | Oráculo exhaustivo conjunto `enumerate_joint` ampliado a 2 trabajos / 2 vehículos |
| P12-T11 | `d7e8aa6` | Clasificación de planificadores en `ARCHITECTURE.md` (solo documentación) |
| P12-CI1 | `e4a51d1` | CI en verde: aislamiento motor/validador restaurado y test de publicación alineado |

## Tareas abortadas y su rediseño

| Abortada | Rediseño | Estado del rediseño |
|---|---|---|
| P11-S1 | P11-S1b | DONE |
| P11-T11a | P11-T11a2 | DONE |
| P11-T11b | P11-T11b2 | DONE |
| P11-T12b, P11-T12b2, P11-T12b3 | P11-T12b4 | DONE |
| P12-T07 (defecto de contrato) | P12-T07b | DONE (resultado científico NEGATIVE) |

## Resultados clave

- P11-T12: la candidata `851f0d1` no pasa (FAIL) → D-01 §1.3: `main` parte de `c56bc8b` y solo se integra
  por grupos; el grupo G1 lo integró P11-T12b4.
- Línea base serial de demos (`results/p11_t12/demo_baseline.json`, `spatial-decomposed`): cell 483,
  expanded 1163. Con el método de D-02: cell 144, expanded 277 (P12-T08/T09 y P12-GATE).
- P12-T01: cota inferior 51 (cell) / 74 (expanded) con `--bound-seconds 10`; la demo por defecto certifica
  42 / 50. La puerta exige cota > 0 y una sola definición de gap, (Cmax − LB) / Cmax.

## Siguiente

- P13-T08e verificada PASS (SCIENTIFIC, HIGH; ciclo 1, commit verificado `3a2df20`; S1 tras P13-T10d en 60 ejecuciones, `results/p13_evaluation_c/`; oráculos selftest/main/repro ORACLE PASS, suite completa exit 0; pendiente de merge). Resultado científico: H1 INCONCLUSIVE (0 de 36 realizaciones comparables; S1 y S3 terminan en DEADLOCK certificado en `cell` y `expanded`); completitud combinada 20/20 en las 12 celdas. Sin hallazgos nuevos; detalle en `CHANGELOG.md`.
- P13-T10d verificada PASS (FEATURE, CRITICAL; ciclo 1, commit verificado `6422333`; S1 con atajo `GOAL_HELD`, parada clasificada por su tick, certificado `dock_wait` y `verify_dock_deadlock`; oráculos `check_t10b.py`/`check_t10c.py` ORACLE PASS, suite completa 1818 passed; resuelve P13-T10a-NF1/NF2; pendiente de merge; detalle en `CHANGELOG.md`).
- P13-T10a verificada PASS (DOCUMENTATION, HIGH; ciclo 1, commit verificado `39591fa`; enmienda de D-04 sobre el atasco de S1 y la parada certificada `dock_wait`; 7/7 comprobaciones mecánicas, AC8 reproducido por el Verificador; 2 ficheros, +166/450 LOC; pendiente de merge). Hallazgos: P13-T10a-NF1 (MEDIUM), NF2 y NF3 (LOW). Siguiente: P13-T10b (implementación del comprobador `dock_wait`, 8 ficheros) y P13-T08e (campaña).
- P13-T08d verificada PASS (SCIENTIFIC, HIGH; publicación de la evaluación P13-T08b ya medida, manifiesto `bd4252a7…1f45d04`; oráculo `check_t08b.py main` ORACLE PASS, suite completa verde; commit `25d6e5a`, ciclo 2; pendiente de merge). Resultado científico: H1 INCONCLUSIVE (0 de 36 realizaciones comparables); S1 0/20 completas en `cell` y `expanded` (P13-T08b-NF1, coste de S1 infravalorado). Siguiente: decisión del usuario sobre S1 y P13-GATE.
- P13-T09d verificada PASS (FEATURE, HIGH; disparo STALL de S3 con desvío a aparcamiento y parada final certificada; oráculo `check_t09d.py` ORACLE PASS, suite completa 1804 passed exit 0; commit `5ed3cd6`, ciclo 1; pendiente de merge). Hallazgos V-NF1..NF3 pendientes de ratificación del Decisor. Siguiente: P13-T08b.
- P13-T09c verificada PASS (FEATURE, HIGH; certificado `order_wait` en S0/S2 aceptado por `verify_order_deadlock` y presupuesto determinista `work_budget` en S1; oráculo ORACLE PASS, suite completa exit 0; commit `abbb663`, ciclo 1; pendiente de merge). Con `work_budget` S1 en `cell` previsiblemente sigue en TIMEOUT (P13-T09a-NF1; lo decide P13-T08b o el usuario). Siguiente: P13-T09d y P13-T08b.
- P13-T09b2 verificada PASS (FEATURE, CRITICAL; comprobador independiente `verify_order_deadlock`, adaptador de custodia y oráculo de completitud `completeness.py`; 8 comprobaciones mecánicas PASS, suite completa 1788 passed (exit 0), control de mutaciones cumplido; commit `d8847f8`, ciclo 3; pendiente de merge). Hallazgos abiertos V-NF1…V-NF8; V-NF1 (plan sustituto aceptado: falta ancla externa del plan nominal) y V-NF5 (`run_verdict` no ata el recibo a su fila del manifiesto) deben cerrarse antes de que P13-T08b o la puerta usen el oráculo. Siguiente: P13-T09c, P13-T09d y P13-T08b.
- P13-T09a verificada PASS (DOCUMENTATION, HIGH; enmienda de D-04 sobre completitud de S0–S3 en las demos e informe `docs/tasks/P13-T09a_decision_completitud.md`; 7/7 comprobaciones mecánicas, suite completa exit 0, sin cambios de código; commit `ee22ee7`; pendiente de merge). Decide la definición de resultado completo, el presupuesto determinista de S1, el papel de S2 y S3 ante el ciclo de docks, el comprobador independiente y el oráculo. Pregunta abierta para el usuario: S1 en `cell` previsiblemente seguirá TIMEOUT solo con presupuesto determinista (P13-T09a-NF1). Siguiente: P13-T09b…d y P13-T08b.
- P13-T08 verificada PASS (SCIENTIFIC, HIGH; evaluación emparejada S0–S3, 240 ejecuciones; oráculo y `--repro` ORACLE PASS, suite completa exit 0; commit `69d7282`; pendiente de merge). Resultado científico: H1 INCONCLUSIVE (36 realizaciones de demos, 0 comparables, regla congelada < 18): en `cell` y `expanded` S0/S2/S3 terminan UNKNOWN y S1 TIMEOUT; `portable_cell` FEASIBLE en 80/80 (S1 con makespan ≤ S3 en las 18 realizaciones). Hallazgos: P13-T08-NF1…NF4 (ver docs/BACKLOG.md). Siguiente: P13-GATE (o tarea propia para P13-T08-NF2).
- P13-T07i verificada PASS (FEATURE, HIGH; CLI `fms simulate --strategy S0|S1|S2|S3` sobre `run_strategy`, rechazos explícitos con exit 2; oráculo ORACLE PASS, suite completa 1757 passed (exit 0); commit `58da2d1`; pendiente de merge). Sin hallazgos nuevos. Siguiente: P13-T08.
- P13-T07h verificada PASS (FEATURE, HIGH; S3 con bucle de reoptimización CP-SAT residual, `run_strategy('S3')` y `reoptimization.py`; oráculo ORACLE PASS, suite completa 1743 passed (exit 0); commit `3f181ad`; pendiente de merge). Hallazgos: P13-T07h-NF1 y NF2. Siguiente: P13-T08.
- P13-T07g verificada PASS (FEATURE, HIGH; modelo residual CP-SAT con prefijo fijado `solve_residual` en `residual.py`; oráculo ORACLE PASS (12 cortes OPTIMAL), 7 tests nuevos passed, suite completa exit 0; commit `f73885c`; pendiente de merge). Hallazgos: P13-T07g-NF1 y NF2. Siguiente: P13-T07h (bucle S3), P13-T08.
- P13-T07f3 verificada PASS (FEATURE, HIGH; ejecución de S2 con reparación local por retemporización y `REPAIR_NOT_FOUND`, `run_strategy('S2')`; oráculo ORACLE PASS, suite completa exit 0; commit `bcaefb6`; pendiente de merge). Hallazgo: P13-T07f3-NF1. Siguiente: P13-T07g…h (S3), P13-T08 y P13-GATE.
- P13-T07f2 verificada PASS (FEATURE, HIGH; disparo PATH_BLOCKED y regla 3 geométrica del conjunto afectado de S2 en `repair.py`; oráculo ORACLE PASS (1051 disparos), suite completa exit 0; commit `0273894`; pendiente de merge). Siguiente: P13-T07f3 (ejecución de S2), P13-T07g…h (S3), P13-T08 y P13-GATE.
- P13-T07f1 verificada PASS (FEATURE, HIGH; conjunto afectado de S2, reglas 1 y 2 de D-04, como función pura en `repair.py`; oráculo ORACLE PASS (325 disparos), suite completa exit 0; commit `189fc95`; pendiente de merge). Siguiente: P13-T07f2…h (reparación S2/S3), P13-T08 y P13-GATE.
- P13-T07e verificada PASS (FEATURE, HIGH; interfaz común `run_strategy` para S0 y S1 con métricas de retraso y estabilidad por clave física de D-04; S2/S3 `NotImplementedError`; oráculo ORACLE PASS, suite completa exit 0; commit `906aa19`; pendiente de merge). Hallazgo: P13-T07e-NF1. Siguiente: P13-T07f…h (S2/S3), P13-T08 y P13-GATE.
- P13-T07d4 verificada PASS (FEATURE, HIGH; S0 `run_plan(on_deviation='shift')` con interbloqueo de orden nominal; parada honesta en el ciclo de docks de `cell.yaml`; oráculo ORACLE PASS, suite completa 1688 passed; commit `07770ac`; pendiente de merge). Hallazgos: P13-T07d2-NF1/NF2, P13-T07d3-NF1, P13-T07d4-V-NF1 en BACKLOG. Siguiente: P13-T07e…h (S2/S3, deben decidir el tratamiento del ciclo), P13-T08 y P13-GATE.
- P13-T07c verificada PASS (FEATURE, CRITICAL; test `test_job_sequence_ordinal_multi_operation` que mata las mutaciones M2 y M4 del ordinal de `job_sequence`; resuelve P13-T07a-NF1; solo tests e informe, `src/` intacto; commit `f30b499`; pendiente de merge). Siguiente: P13-T07d… según la tabla de D-04, antes de P13-T08 y P13-GATE.
- P13-T07b verificada PASS (DOCUMENTATION, HIGH; decisión D-04 con la semántica de S0–S3 y la descomposición en P13-T07c…P13-T07i; solo documentación; commit `e9a2857`; pendiente de merge). Siguiente: P13-T07c (resolver P13-T07a-NF1) y el resto de la tabla de D-04 antes de P13-T08 y P13-GATE.
- P13-T07a verificada PASS (FEATURE, CRITICAL; `realization_key=job_sequence` opcional en `PerturbationConfig`: el sorteo de retrasos de duración se indexa por (trabajo|vehículo, tipo, ordinal) y no por el id de acción, en simulación y en el comprobador independiente; por defecto nada cambia; commit `e16a3bc`; pendiente de merge). Quedan P13-T07/T08 y P13-GATE según el plan de fase; conviene resolver P13-T07a-NF1 antes de apoyar P13-T08 en esta clave.
- P13-T06 verificada PASS (FEATURE, HIGH; estado `DEADLOCK` con certificado de grafo de esperas alcanzable en `simulate --replan` con controlador; los bloqueos sin ciclo siguen en `UNKNOWN`; commit `9a4340f`; pendiente de merge). Queda P13-GATE según el plan de fase.
- P13-T05 verificada PASS (FEATURE, CRITICAL; comprobador independiente de la historia física `History` en `src/fms/validation/history.py`, usado por `verify_execution`/`verify_checkpoint`/`verify_hold` sin construir el Engine; commit `9753241`; pendiente de merge). Reserva: P13-T05-NF1 (seis debilitamientos de comprobaciones sin test que los mate). Queda P13-GATE según el plan de fase.
- P13-T04c3b verificada PASS (FEATURE, CRITICAL; perturbación sembrada `new_job` (NEW_JOB) aplicada por el mundo y exigida por `verify_execution`; reemisión de P13-T04c3 con el oráculo corregido; commit `5a33c44`; pendiente de merge). Queda P13-GATE según el plan de fase.
- P13-T04c2b verificada PASS (FEATURE, CRITICAL; perturbación sembrada `job_cancelled` (JOB_CANCELLED) aplicada por el mundo y exigida por `verify_execution`; reemisión de P13-T04c2; commit `bd251a2`; pendiente de merge). Quedan P13-T04c3 (NEW_JOB) y P13-GATE según el plan de fase.
- P13-T04c1 verificada PASS (FEATURE, CRITICAL; perturbación sembrada `path_blocked` (PATH_BLOCKED) aplicada por el mundo y exigida por `verify_execution`; commit `d49f18e`; pendiente de merge). Quedan P13-T04c2 (NEW_JOB, JOB_CANCELLED) y P13-GATE según el plan de fase.
- P13-T04b2 verificada PASS (FEATURE, HIGH; perturbación sembrada `transport` (TRANSPORT_DELAY) aplicada por el mundo a MOVE/EMPTY_MOVE y revelada al llegar, con caso multivehículo de `--plan`; validador sin cambios; commit `3c6620b`; pendiente de merge). Quedan P13-T04c y P13-GATE según el plan de fase.
- P13-T04v verificada PASS (BUGFIX, CRITICAL; `check_prefix_geometry` asigna a cada movimiento activo solo los segmentos pendientes de su vehículo y rechaza los huérfanos; commit `cd661af`; pendiente de merge). Siguiente: P13-T04b/c y P13-GATE según el plan de fase.
- P13-T04a2 verificada PASS (FEATURE, HIGH; ventanas de indisponibilidad de máquina y AMR sembradas, no expropiativas y desconocidas para el despachador hasta que empiezan; commit `2ef816a`; pendiente de merge). Quedan P13-T04b/c y P13-GATE según el plan de fase.
- Cerrar P12-GATE (verificación, documentación, integración y publicación por el controlador).
- P13-CI3 verificada PASS (BUGFIX, MEDIUM; reparación de `main` en rojo: barrera determinista de test para la interrupción SIGINT tras el checkpoint en `test_interrupt_four_job_actual_and_nominal_then_resume`, más el test de regresión `test_interrupt_barrier_survives_slow_observer`; commit `e0430c5`; solo tests y documentación, `src/` intacto; pendiente de merge y de CI verde). Después: P13-GATE.
- P13-T03b verificada PASS (duraciones reveladas al completar: el despachador residual decide con duraciones nominales y el paso del mundo realiza la duración; commit `57de84b`; pendiente de merge). Después: P13-T04 (perturbaciones de disponibilidad) y P13-GATE según el plan de fase.
- P13-T03a verificada PASS (despachador residual con controlador decide desde observaciones entregadas con latencia; commit `4dfb147`; pendiente de merge). Siguiente: P13-T03b (duraciones reveladas al completar).
- P13-CI2 verificada PASS (workflow de avisos `.github/workflows/notify.yml`, copia byte a byte; commit `dd6fc15`; pendiente de merge). Después: P13-GATE.
- P13-T02c verificada PASS (ejecución de un plan espacial por el controlador simulado; retención insegura publicada como SAFE_STOP_FAILED, salida 4; commit `4b6ad7f`; pendiente de merge). P13-T02b abortada por defecto de contrato (adoptada). Siguiente: P13-T03.
- P13-T01 verificada PASS (`FMSState` validado y serializable desde snapshots del motor, `src/fms/simulation/fms_state.py`; pendiente de merge). Siguiente: P13-T02.
- P13-T00 verificada PASS (AGENTS.md v5, planes P14–P20 y filas P15–P20 de ROADMAP; pendiente de merge). Después: resto de P13
  (`docs/phases/P13_REPLANIFICACION.md`); el plan de fases llega ahora hasta P20 (`ROADMAP.md`).

Hallazgos abiertos: `docs/BACKLOG.md`. Plan de fases: `ROADMAP.md`. Cambios integrados: `CHANGELOG.md`.

## Regla de seguridad

No ejecutar `fms`, `python -m fms.cli` ni `pytest` en un directorio que contenga
`state/project_state.json` (como la raíz heredada `~/fms_project` antes de P11-S6). Probar en un clon o
worktree temporal sin `state/`, con `~/fms_venv/bin/python`.
