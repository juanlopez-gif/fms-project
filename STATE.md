# STATE

Resumen corto del estado del proyecto. La fuente de verdad del avance de tareas es el controlador
(`~/fms_agent_runs/tasks/*/state.json`); este fichero lo resume para quien lea el repo.

## Fase activa

**P15 — Motor: mejores planes y mejores cotas** (`docs/phases/P15_MOTOR_Y_COTAS.md`): todas sus tareas están
DONE e integradas en `main` (último merge `ed3f91d`, Merge P15-T14). La puerta **P15-GATE** está verificada
con PASS en el ciclo 1 (informe `docs/tasks/P15-GATE_verificacion.md`); su paso a DONE lo registra el controlador. La fase activa la determina el controlador: es
la primera cuya tarea de cierre (`PXX-GATE`) no está DONE.

Fase en curso: **P16** (`docs/phases/P16_EDITOR_COMPARACION.md`). Reglas comunes de P15–P20 en `AGENTS.md`
§13: medir contra lo congelado; las hipótesis no bloquean las puertas.
P16-T01 (ADR D-09 del editor local, `docs/decisions/D-09-editor-local.md`) verificada PASS en el ciclo 1; pendiente de merge.
P16-T02 (`move_machine` y `fms move-machine`, semántica de ADR 0011) verificada PASS en el ciclo 1; pendiente de merge.
P16-T02b (`move_arm`, `fms move-arm` y regla ARM_SEPARATION en `move_machine`) verificada PASS en el ciclo 1 (commit verificado 42ac2c2); pendiente de merge.
P16-T03 (`fms compare`, `src/fms/layout/compare.py`, `comparison.json` determinista) verificada PASS en el ciclo 1 (commit verificado da21971); pendiente de merge.
P16-T00a (BUGFIX CRITICAL: `TRAVEL_DISTANCE` en `spatial.verify`, una sola TOL por MOVE/EMPTY_MOVE) verificada PASS en el ciclo 2 (commit verificado 82a7648); pendiente de merge.
P16-T00b (FEATURE CRITICAL: cotas certificadas `job_chain_travel` y `machine_window_travel` con viaje mínimo obligatorio) verificada PASS en el ciclo 1 (commit verificado 317333b); pendiente de merge.
P16-T04 (FEATURE CRITICAL: veredicto A/B `fms.layout.verdict`, `comparison.json` schema '2', INV-014 COMPARISON HONESTY) verificada PASS en el ciclo 1 (commit verificado 7f26c4f); pendiente de merge.
P16-T05 (FEATURE MEDIUM: `fms compare --html`, informe autónomo `comparison.html`, `src/fms/editor/report.py`) verificada PASS en el ciclo 1 (commit verificado e9dc287); pendiente de merge.
P16-T06 (FEATURE HIGH: `fms editor`, servidor local `src/fms/editor/server.py`) verificada PASS en el ciclo 1 (commit verificado 5017b19); pendiente de merge.
P16-T07 (FEATURE MEDIUM: página del editor `src/fms/editor/page.py`, arrastre validado en Python, Compare, panel A/B y ruta `/api/jobs/<id>/report`) verificada PASS en el ciclo 1 (commit verificado 8aa87b6); pendiente de merge.
P16-T08 (SCIENTIFIC HIGH: demo `docs/demos/P16_DEMO.md`, mover M3 a (16,13) en `two_alviks_high_load` y comparar A/B) verificada PASS en el ciclo 1 (commit verificado 03a2a99); resultado científico INCONCLUSIVE (H16-D: veredicto BEST_KNOWN_WORSE, UB A 1258, UB B 1259, LB 210/210 `machine_window_travel`); pendiente de merge.

Fases cerradas: P11 (P11-GATE DONE, `docs/tasks/P11-GATE_verificacion.md`), P12 (P12-GATE DONE,
`docs/tasks/P12-GATE_verificacion.md`), P13 (P13-GATE DONE, `docs/tasks/P13-GATE_verificacion.md`) y P14
(P14-GATE DONE, `docs/tasks/P14-GATE_verificacion.md`).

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

## Resultados clave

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
