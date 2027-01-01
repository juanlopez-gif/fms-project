# STATE

Resumen corto del estado del proyecto. La fuente de verdad del avance de tareas es el controlador
(`~/fms_agent_runs/tasks/*/state.json`); este fichero lo resume para quien lea el repo.

## Fase activa

**P16 — Editor de célula y comparación de layouts** (`docs/phases/P16_EDITOR_COMPARACION.md`): todas sus
tareas están DONE e integradas en `main` (último merge `d9a9638`, Merge P16-T08). La puerta **P16-GATE** está
en verificación (informe `docs/tasks/P16-GATE_verificacion.md`); su paso a DONE lo registra el controlador.
Fase siguiente en curso: **P17 — Políticas de operación** (`docs/phases/P17_POLITICAS_OPERACION.md`); P17-T01a
(ADR D-10, `docs/decisions/D-10-politicas-operacion.md`) integrada en `main` (merge `1386970`); P17-T01b (interfaz única de política, `src/fms/simulation/policy_interface.py`, sin cambiar resultados) verificada PASS, pendiente de merge; P17-T02 (política `blocking_buffer_first` v1 seleccionable con `pick_policy`) verificada PASS, pendiente de merge; P17-T03 (política `earliest_completion` v1 seleccionable con `vehicle_policy`) verificada PASS, pendiente de merge; P17-T04 (coste de decidir `decision_ticks` y disparadores event/periodic en S3, parámetro `replan`) verificada PASS, pendiente de merge; P17-T07a (`fms compare --policy-a/--policy-b`, veredicto de política nunca PROVEN_*) verificada PASS, pendiente de merge; P17-T07b (editor: mismo layout con otra política como lado B, `policy_a`/`policy_b`, selectores y título de informe) verificada PASS, pendiente de merge; P17-T05 (métricas de operación desde la traza, `operation_metrics`, regla v1, en `src/fms/validation/operation_metrics.py`) verificada PASS, pendiente de merge; P17-T06a (protocolo congelado de la campaña, runner y piloto de 32 ejecuciones; resultado científico POSITIVE de diseño, H-T06a) verificada PASS, pendiente de merge; P17-NF1 (BUGFIX, CRITICAL: el comprobador independiente compara el yaw de las poses módulo 2π, `yaw_differs` en `src/fms/validation/perturbations.py`; corrige P17-T06a-NF1) verificada PASS, pendiente de merge; P17-T06b2 (OPERATIONS: cierre verificado de la campaña de políticas, 1344 filas, manifiesto sha256 `ff719d2d…4467`, informe `docs/tasks/P17-T06b_lanzamiento.md`; análisis pendiente en P17-T06c) verificada PASS, pendiente de merge; P17-T06c (SCIENTIFIC: recogida y análisis emparejado de la campaña, `tools/p17_policies/analyze.py`, `results/p17_policies/`; H17-1, H17-2 y H17-3 INCONCLUSIVE, mediana 0 e IC95 [0,0] en los pares executable) verificada PASS, pendiente de merge; P17-T08 (SCIENTIFIC: demo de políticas de recogida, `docs/demos/P17_DEMO.md`; resultado INCONCLUSIVE: H17-1 INCONCLUSIVE, carga alta sin pares comparables, en vivo BEST_KNOWN_EQUAL 232/232) verificada PASS, pendiente de merge. La fase activa
la determina el controlador: es la primera cuya tarea de cierre (`PXX-GATE`) no está DONE. Reglas comunes de
P15–P20 en `AGENTS.md` §13: medir contra lo congelado; las hipótesis no bloquean las puertas.

Estado P17-T09e2 (FEATURE, HIGH): verificada PASS en el ciclo 1, commit verificado 4e47163 sobre main b0d95e9 (adopta 9c0e9af de P17-T09e); FEATURE, HIGH. Resultado científico: NOT_APPLICABLE. En S1 (src/fms/experiments/local.py, +6) el trabajo de preparación de acciones cuenta en el reloj de trabajo determinista solo con work_budget; sin él no se carga nada (rama de pared intacta). Nuevo test tests/integration/test_s1_prep_work_accounting.py (+47; 4 passed, incluido test_no_charge_without_work_budget: FEASIBLE, sin 'used', tipo no determinista, misma traza que con S1_WORK_BUDGET) y nota en docs/decisions/D-04 (+10). Oráculos rule/same/control/cap PASS, 660 tests S1 en verde, suite completa run_suite.sh exit 0; INV-011 e INV-012 PASS; 0 dependencias, 0 hallazgos nuevos.

Estado P17-T09d (BUGFIX, HIGH): verificada PASS (ciclo 1, commit verificado f015fb0 sobre main 0566b02; 2 ficheros, src/fms/scheduling/handling_model.py +1 y tests/unit/test_solve_missing_docks.py +20, 0 desvío de alcance, 0 dependencias; suite completa run_suite.sh exit 0). Resultado científico: NOT_APPLICABLE. `build_model(fleet=True)` declara UNSUPPORTED (source y sink) si falta `source_dock_id` o `sink_dock_id`, en lugar de `KeyError(None)` en `fms solve --profile spatial-portfolio` sobre `tiny/p1_alternatives` (causa NOMINAL_SOLVE_KEYERROR_NO_EXPLICIT_DOCKS de P17-T09b); el camino fleet=False conserva su mensaje HANDLING_PROFILE y las instancias con docks no cambian (check_t09d PASS, autotest rechaza el mutante). INV-011 PASS. Hallazgo nuevo: P17-T09d-NF1 (DISCOVERED).

Estado P17-T09c (BUGFIX, HIGH): verificada PASS (ciclo 3, commit verificado e78b30e sobre main 94af2b1; 2 ficheros, src/fms/simulation/controller.py +6/-1 y tests/integration/test_s1_zero_length_move_delay.py +45, 0 desvío de alcance, 0 dependencias; suite completa run_suite.sh exit 0). Resultado científico: NOT_APPLICABLE. En S1, un MOVE/EMPTY_MOVE de duración nominal 0 con retraso realizado > 0 se ejecuta como espera estacionaria en la pose actual durante [start, end] (misma semántica que S0); corrige la causa S1_ZERO_LENGTH_MOVE_DELAY_WITHOUT_TRAJECTORY de P17-T09b (ACTION_COVERAGE/SPATIAL_INTERLOCK). Oráculo: bug 4/4 FEASIBLE verificadas, sweep 20 FEASIBLE verificadas + 8 UNKNOWN honestos por horizonte agotado, control 5/5 idénticas a main; diferencial de 135 unidades: solo cambian las 28 que fallaban con ACTION_COVERAGE. No se regenera la campaña (P17-T06d). Hallazgo nuevo: P17-T09c-V3-NF1 (LOW, preexistente): tests/unit/test_scientific_report.py falla en su fixture de módulo (campaña completed 2 != 3) con la máquina muy cargada (load ~7/4 núcleos); pasa igual en main y en la rama; depende del reloj, por lo que el check mecánico de 27 ficheros puede dar un falso rojo en paralelo con otras cargas.

Estado P17-T09b2 (SCIENTIFIC, HIGH): verificada PASS en el ciclo 1, commit verificado `e927bd7` sobre `main` `e924c05`; pendiente de merge (4 ficheros, +4124 LOC netas, 0 desvío de alcance, 0 dependencias; suite completa 3335 passed). Resultado científico POSITIVO (con matices): 11 firmas REPRODUCED, 6 causas, desenlaces propuestos (no reclasifican nada): 112 FEASIBLE_AFTER_FIX (S1_ZERO_LENGTH_MOVE_DELAY_WITHOUT_TRAJECTORY), 84 UNSUPPORTED (NOMINAL_SOLVE_KEYERROR_NO_EXPLICIT_DOCKS), 49 DETERMINISTIC_WORK_CAP (TIMEOUT de S1/S3), 65 NEEDS_DECISION (UNKNOWN de horizonte/aparcamiento terminal; requieren decisión del operador). Las reproducciones TIMEOUT usan 900 s (la campaña, 1800 s). Las correcciones son tareas posteriores; los estados de la campaña no se han cambiado.

Estado P17-T09a2 (BUGFIX, HIGH): verificada PASS (ciclo 1, commit verificado 8dd8f3b sobre main b3a4b1b; 3 ficheros, +73 LOC netas, 0 desvío de alcance, 0 dependencias; suite completa 3335 passed), pendiente de merge. `solve_residual` ya no propaga el IndexError interno de OR-Tools: reintenta sin presolve y, si fallan los dos intentos, devuelve UNKNOWN con diagnóstico (corrige P17-T06c-NF2). Resultado científico NOT_APPLICABLE. Las filas ERROR de la campaña no se han regenerado.

Estado P17-T09a (BUGFIX, HIGH): verificada PASS (ciclo 1, commit verificado b4f349b sobre main ce2c03e; 2 ficheros, +38, 0 desvío de alcance, 0 dependencias), pendiente de merge. S1 devuelve UNSUPPORTED en instancias sin source/sink dock (corrige P17-T06c-NF1); S1 con docks sin cambios. Resultado científico NOT_APPLICABLE. Las filas ERROR de la campaña no se han regenerado.

Estado P17-T09-NF3 (SCIENTIFIC, HIGH): verificada PASS (ciclo 1, commit verificado 6d90803 sobre main 820019a; 4 ficheros, +379, 0 desvío de alcance, 0 dependencias), pendiente de merge. Resultado científico NEGATIVO respecto a H-NF3 (no se obtiene BATTERY_LIMITATION): NF3-PICK REAL_CHOICE (cell_d05, expanded_d05, route_templates_d05, ambas realizaciones), NF3-VEHICLE NO_REAL_CHOICE (0 órdenes distintos en 14/14 parejas: velocidad única por instancia, earliest_completion ordena igual que nearest_free), NF3 UNEXPLAINED (28/28 deterministas y coherentes, sin CODE_DEFECT; en route_templates_d05 nominal la llamada 10 cambia la traza con makespan 34 en ambas variantes).

Fases cerradas: P11 (P11-GATE DONE, `docs/tasks/P11-GATE_verificacion.md`), P12 (P12-GATE DONE,
`docs/tasks/P12-GATE_verificacion.md`), P13 (P13-GATE DONE, `docs/tasks/P13-GATE_verificacion.md`), P14
(P14-GATE DONE, `docs/tasks/P14-GATE_verificacion.md`) y P15 (P15-GATE DONE,
`docs/tasks/P15-GATE_verificacion.md`).

## Tareas de P16 integradas en main (DONE)

| Tarea | Qué dejó |
|---|---|
| P16-T00a | `TRAVEL_DISTANCE` en `spatial.verify` (una sola TOL por MOVE/EMPTY_MOVE) |
| P16-T00b | Cotas certificadas `job_chain_travel` y `machine_window_travel` (viaje mínimo obligatorio) |
| P16-T01 | ADR D-09 del editor local (`docs/decisions/D-09-editor-local.md`) |
| P16-T02 | `move_machine` y `fms move-machine` (semántica de ADR 0011) |
| P16-T02b | `move_arm`, `fms move-arm` y regla ARM_SEPARATION en `move_machine` |
| P16-T03 | `fms compare` (`src/fms/layout/compare.py`), `comparison.json` determinista |
| P16-T04 | Veredicto A/B `fms.layout.verdict`, `comparison.json` schema '2', INV-014 COMPARISON HONESTY |
| P16-T05 | `fms compare --html`: informe autónomo `comparison.html` (`src/fms/editor/report.py`) |
| P16-T06 | Servidor local `fms editor` (`src/fms/editor/server.py`): solo 127.0.0.1 y token de sesión |
| P16-T07 | Página del editor (`src/fms/editor/page.py`): arrastre validado en Python, Compare, panel A/B |
| P16-T08 | Demo `docs/demos/P16_DEMO.md`: M3 → (16, 13) en `two_alviks_high_load` |

Resultado de la demo (copiado de `docs/demos/P16_DEMO.md`, no bloquea la puerta): veredicto
BEST_KNOWN_WORSE, UB A 1258, UB B 1259, LB 210/210 (`machine_window_travel`); H16-D INCONCLUSIVE.

## Tareas de P15 integradas en main (DONE)

| Grupo | Tareas | Qué dejó |
|---|---|---|
| Legado | P15-T00b | `spatial-decomposed` marcado LEGACY |
| Instancia de carga alta | P15-T01 | `instances/stress/two_alviks_high_load.yaml` |
| Perfilado | P15-T02 | `fms solve --stage-profile` (perfilado por etapas en `metrics.json`) |
| Línea base | P15-T03a2, T03b, T03c | Protocolo, lanzamiento y resultados en `results/p15_baseline/` |
| Decisión | P15-T04 | ADR D-07: se ejecutan T05, T06, T07 y T08 |
| Representación compacta y replay | P15-T05a, T05b | Tabla de colisiones compartida en `spatial-reference`; replay de `verify_bundle` más rápido con salida idéntica |
| Determinismo y LNS | P15-T06a, T06b | `plan_hash` reproducible; estrategia `lns` en `--portfolio-strategy` |
| Cotas certificadas | P15-T07 | `machine_load`, `vehicle_load`, `dock_load` con certificado entero: `fms bound-certificate` / `fms verify-bound` |
| Segundo solver | P15-T08 | CP-SAT, SCIP y HiGHS sobre la relajación (`results/p15_relaxation_solvers/`) |
| Referencia compacta | P15-T09a, T09b, T09c | Campaña de `spatial-reference` en `results/p15_reference/` |
| Selección por presupuesto | P15-T10a | `fms solve --budget-seconds W --decision plan\|bound\|both`, tabla `p15-t10a-v1`, registro `budget_selection.json` |
| Reparto de núcleos | P15-T11 | `results/p15_cores/`, ADR D-08 (evaluador p4w1) |
| Evaluación final | P15-T12a, T12b, T12c | Protocolo, campaña de 72 ejecuciones y análisis en `results/p15_final/` (`docs/tasks/P15-T12c_evaluacion.md`) |
| Regeneración | P15-T13 | `python tools/p15_analysis/regenerate.py <dir nuevo>`: los 17 ficheros publicados se regeneran idénticos |
| Demo | P15-T14 | `docs/demos/P15_DEMO.md` (demo regenerable de P15, AGENTS.md §13.5) |
| CI | P15-CI6 | Reparación de la CI de `main` (F401 en `tools/p15_baseline/run.py`) |

Hipótesis de P15 (copiadas de `EXPERIMENTS.md`, no bloquean la puerta):
- H15-1: NEGATIVE (W = 300 s: 21 casos, 0 victorias, 0 derrotas, 21 empates).
- H15-2: NEGATIVE (63 pares; mediana gap_base − gap_final −0,040609, IC [−0,083333; −0,019481]; la cota
  certificada del motor final es más débil que la relajación sin certificado de la línea base).
- H15-3: no se decide (`EXPERIMENTS.md`: «H15-3 no se decide aquí»).
- Estados publicados tal cual en `results/p15_final`: 63 FEASIBLE + 9 ERROR (`p1_alternatives`) por lado;
  ningún plan se llama óptimo («mejor encontrado»).

## Tareas de P14 integradas en main (DONE)

| Grupo | Tareas | Qué dejó |
|---|---|---|
| Separación entre brazos (D-05) | P14-T00a…T00h2 | ADR D-05; `fms validate-instance` con ARM_SEPARATION; demos `cell_d05` (mediana 150, guardrail 170) y `expanded_d05` (281, guardrail 310) |
| Migración e instancias D-05 | P14-T00g*, T00i1–i5 | Tests migrados sin cambiar asserts; instancias `*_d05` |
| Modo bloqueante y batería | P14-T00j, T00k | D-05 bloqueante (INV-013); `experiments/p14_battery.yaml` (28 instancias) |
| Runner, reproducción, comparabilidad | P14-T01a, T01b, T02, T03 | `fms experiment run`, `fms experiment reproduce`, presupuesto efectivo declarado |
| Benchmark externo (D-06) | P14-T04a, T04b, T04c | Bilge-Ulusoy, 40 instancias en `instances/external/bilge_ulusoy/` |
| Campaña, análisis, informe | P14-T05a2, T05b, T05c, T06, T07 | `results/p14_campaign/`, sección P14 de `EXPERIMENTS.md` |
| Regeneración y CI | P14-T08, P14-CI4, P14-CI5 | `tools/p14_analysis/regenerate.py`; demos de la CI sobre `*_d05` |

## Tareas abortadas y su rediseño

| Abortada | Rediseño | Estado del rediseño |
|---|---|---|
| P11-S1 | P11-S1b | DONE |
| P11-T11a / P11-T11b | P11-T11a2 / P11-T11b2 | DONE |
| P11-T12b, T12b2, T12b3 | P11-T12b4 | DONE |
| P12-T07 | P12-T07b | DONE |
| P13-T02 (y T02b) | P13-T02c | DONE |
| P13-T04a / T04b / T04c2 / T04c3 | P13-T04a2 / T04b2 / T04c2b / T04c3b | DONE |
| P13-T07d, T07d2, T07d3 | P13-T07d4 | DONE |
| P13-T08b, P13-T08c | P13-T08d | DONE |
| P13-T09b | P13-T09b2 | DONE |
| P13-T10b, P13-T10c | P13-T10d | DONE |
| P14-T00b | P14-T00c | DONE |
| P14-T00c2 | P14-T00c3 | DONE |
| P14-T05a | P14-T05a2 | DONE |
| P15-T00 | P15-T00b | DONE |
| P15-T03a | P15-T03a2 | DONE |
| P16-T00 | P16-T00a / P16-T00b | DONE |

## Resultados clave

- P16: `fms compare` (y `fms editor`, que lanza la misma comparación) escribe `comparison.json` con veredicto
  (INV-014); "mejora demostrada" solo con `PROVEN_BETTER`. Demo: `docs/demos/P16_DEMO.md` (H16-D INCONCLUSIVE).
- P15: `results/p15_baseline`, `results/p15_final`, `results/p15_reference`, `results/p15_relaxation_solvers`,
  `results/p15_cores`; tres magnitudes por separado (primer plan válido, mejor plan, cota y brecha). Regenerar:
  `python tools/p15_analysis/regenerate.py <dir nuevo>`. Demo: `docs/demos/P15_DEMO.md`.
- P14 (`results/p14_campaign`, etiqueta `p14-campaign`; cifras de `EXPERIMENTS.md`): H1 POSITIVE, H2
  NEGATIVE, H3 POSITIVE. Regenerar: `python tools/p14_analysis/regenerate.py <dir nuevo>`.
- P13: H1 de P13 INCONCLUSIVE. P12: método de D-02 sobre las instancias anteriores a D-05 (historia).

Hallazgos abiertos: `docs/BACKLOG.md`. Plan de fases: `ROADMAP.md`. Cambios integrados: `CHANGELOG.md`.

## Repositorio

- Repo canónico `~/fms_project`, rama `main` (parte de `c56bc8b`, decisión
  `docs/decisions/D-01-version-canonica.md`).
- Remoto privado `origin` (`AGENTS.md` §5). CI: workflow `tests` de GitHub Actions.

## Método de producción (D-02)

PRODUCTION RESEARCH METHOD = `spatial-portfolio` con `portfolio_strategy=portfolio`
(`docs/decisions/D-02-metodo-produccion.md`). Umbrales de D-02 (cell ≤ 165, expanded ≤ 285) en
`test_default_profile_d02.py`; guardrails de las demos D-05: cell_d05 ≤ 170 y expanded_d05 ≤ 310.

## Regla de seguridad

No ejecutar `fms`, `python -m fms.cli` ni `pytest` en un directorio que contenga
`state/project_state.json`. Probar en un clon o worktree temporal sin `state/`, con
`~/fms_venv/bin/python`.
