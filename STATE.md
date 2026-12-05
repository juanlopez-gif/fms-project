# STATE

Resumen corto del estado del proyecto. La fuente de verdad del avance de tareas es el controlador
(`~/fms_agent_runs/tasks/*/state.json`); este fichero lo resume para quien lea el repo.

## Fase activa

**P12 — Planificador canónico** (`docs/phases/P12_SCHEDULER_CANONICO.md`). La fase activa la determina el
controlador: es la primera cuya tarea de cierre (`PXX-GATE`) no está DONE. P11 está cerrada (P11-GATE DONE,
informe `docs/tasks/P11-GATE_verificacion.md`). P12-T00 (retirada de la raíz heredada) está verificada PASS y pendiente de integración (2026-12-04). P12-CI1 (CI en rojo en main desde P12-T04: aislamiento motor/validador y test de publicación) está verificada PASS (`fa600b1`) y pendiente de integración (2026-12-04). P12-T08 (perfil por defecto de las demos = spatial-portfolio de D-02, P-05) está verificada PASS (`b42c7bb`; cell 144, expanded 277; suite 1399 passed) y pendiente de integración (2026-12-04). P12-T09 (test de aceptación de las demos con el método de D-02) está verificada PASS (`c26c690`; cell 144, expanded 277; suite 1401 passed) y pendiente de integración (2026-12-04). P12-T10 (oráculo exhaustivo conjunto `enumerate_joint` ampliado a 2 trabajos / 2 vehículos) está verificada PASS (`fc506e6`; oráculo 24/24 y coincidencia con el CP de referencia; suite 1408 passed) y pendiente de integración (2026-12-04). P12-T11 (clasificación de planificadores en `ARCHITECTURE.md`, solo documentación) está verificada PASS (`610c18c`) y pendiente de integración (2026-12-04).

## Repositorio

- Repo canónico `~/fms_project`, rama `main` (el antiguo `~/fms_canonical` se renombró en P11-S6; la
  raíz heredada quedó en `~/fms_project_legacy_2026-12-02` y fue retirada en P12-T00; ya no existe).
- `main` parte de `c56bc8b` (versión desplegada; decisión `docs/decisions/D-01-version-canonica.md`).
  Último merge integrado al redactar este fichero: `c950f9b` (Merge P11-S6).
- Remoto privado `origin` (`AGENTS.md` §5) con `main`, `candidate/audit-2026-12-02` y 7 etiquetas:
  `p10-accepted` (`ff8f5dd`), `post-p10/parallel` (`686128f`), `post-p10/missions` (`65d60f2`),
  `post-p10/alvik` (`7de81a9`), `post-p10/portfolio` (`b5b8944`), `deployed-2026-12-02` (`c56bc8b`),
  `candidate-corregida11` (`851f0d1`); además 17 ramas `legacy/*` (D-01 §2, publicadas por P11-T11f;
  detalle en `docs/tasks/P11-T11f_legacy_refs.md`).
- CI: workflow `tests` de GitHub Actions (P11-T16).

## Tareas de P11 integradas en main (DONE)

| Tarea | Etapa | Qué dejó |
|---|---|---|
| P11-S1b | S1 SALVAR | Salvaguarda, repo canónico, remoto privado y etiquetas (equivale a P11-S1) |
| P11-S2 | S2 CLASIFICAR | Inventario, decisión D-01 y semilla de hallazgos en `docs/BACKLOG.md` |
| P11-T11e | S3 | Entorno único `~/fms_venv` (Python 3.12.3, pines de `requirements.lock`) |
| P11-T11a2 | S3 | Layout: `.gitignore`, `results/`, `tools/`, `prompts` → `docs/legacy/prompts` |
| P11-T11b2 | S3 | Conductores de campaña post-P10 sin modificar en `tools/campaigns/legacy/` |
| P11-T11c | S3 | Documentos del repo canónico (reglas, fases, auditoría, estado, arquitectura) |
| P11-T11d | S3 | `orchestration/` y `fms status|orchestrate|acceptance` congelados como LEGACY-FROZEN |
| P11-T11f | S3 | 17 ramas `legacy/*` publicadas en origin |
| P11-T12 | S4 CORREGIR | Verificación de la candidata `851f0d1`: veredicto FAIL |
| P11-FLAKY1 | S4 | Test intermitente del guard corregido con 4 tests deterministas |
| P11-T12a | S4 | Plan de integración por grupos de `851f0d1` (G1 integrable; G2/G3 no) |
| P11-T12b4 | S4 | G1 reverificado e integrado; presupuesto medido frente a `main` |
| P11-T13 | S4 | Libro de solver solo por opt-in; agotamiento con salida 6 (P-03) |
| P11-T14 | S4 | `fms status` de solo lectura (P-02) |
| P11-T15 | S4 | Comprobación de clases de carga duplicadas fuera de `fleet_transport` (P-12) |
| P11-T16 | S4 | CI acotada en GitHub Actions y ruff F limpio |
| P11-S5 | S5 ARCHIVAR | Archivo histórico `~/fms_archive/2026-12-02` (NAS VERIFIED) |
| P11-S5b | S5 | Suplemento `~/fms_archive/2026-12-02-supplement` (NAS VERIFIED) |
| P11-S6 | S6 ELIMINAR | Borrado por lotes según `DELETE_PLAN.tsv` y renombrado a `~/fms_project` |

| P11-GATE | S7 VERIFICAR | Puerta de P11: clon limpio del remoto, 1300 passed, CI PASS |

## Tareas abortadas y su rediseño

| Abortada | Rediseño | Estado del rediseño |
|---|---|---|
| P11-S1 | P11-S1b | DONE |
| P11-T11a | P11-T11a2 | DONE |
| P11-T11b | P11-T11b2 | DONE |
| P11-T12b, P11-T12b2, P11-T12b3 | P11-T12b4 | DONE |

## Resultados clave

- P11-T12: la candidata `851f0d1` no pasa (FAIL) → D-01 §1.3: `main` parte de `c56bc8b` (hoy en `c950f9b`) y solo se
  integra por grupos; el grupo G1 lo integró P11-T12b4.
- Línea base de demos (`results/p11_t12/demo_baseline.json`, OR-Tools 9.15.6755): `cell` makespan 483,
  `expanded` makespan 1163, ambos FEASIBLE y ejecutables.

## P12 en curso

- **P12-T01** (PERFORMANCE, HIGH; medición de selección): verificada PASS (ciclo 1, commit verificado
  `ca1bd68` en `task/P12-T01-selection`); integrada en `main` (merge `49c1ae5`). Resultado científico:
  POSITIVE. 48 ejecuciones (2 instancias × 4 perfiles × 5 semillas + repeat 2 de la semilla 0), todas
  FEASIBLE, ejecutables y con `fms verify` válido, sin timeouts. Presupuesto de pared común (no
  determinista: P12-T03). Mediana de makespan: cell parallel 148, missions 150, portfolio 144,
  decomposed 483; expanded parallel 277, missions 285, portfolio 270, decomposed 1163. Cota inferior
  51 (cell) / 74 (expanded). Datos: `results/p12_selection/manifest.json`; informe
  `docs/tasks/P12-T01_seleccion.md`. No elige método (D-02 / P12-T02).
- **P12-T02** (DOCUMENTATION, HIGH; decisión D-02): verificada PASS (ciclo 1, commit verificado `b1a9d1f` en
  `task/P12-T02-d02`); integrada en `main` (merge `6017fa4`).
  Registra en `docs/decisions/D-02-metodo-produccion.md` y `.json`: PRODUCTION RESEARCH METHOD =
  `spatial-portfolio` con `portfolio_strategy=portfolio`; umbrales de no regresión congelados
  (guardrails, no objetivos; no se modifican): cell makespan ≤ 165 y expanded makespan ≤ 285 (máximos
  medidos de spatial-portfolio: 144 y 275). Clasificación: spatial-reference REFERENCE, spatial-decomposed
  BASELINE, spatial-parallel y spatial-missions ABLATION. Datos: `results/p12_selection/manifest.json`
  (sha256 `40f4f960…707f`). Sin resultado científico propio (NOT_APPLICABLE).
- **P12-T03** (FEATURE, HIGH; presupuestos deterministas): verificada PASS (ciclo 1, commit verificado
  `9eca65f` en `task/P12-T03-presupuestos-deterministas`); integrada en `main` (merge `18d8845`). En el
  camino de spatial-portfolio las decisiones de presupuesto usan un reloj de trabajo determinista
  (`src/fms/routing/work_budget.py`) en lugar del reloj de pared; `plan.metadata` registra `budget_type`,
  `budget_unit`, límite, uso y `wall_safety_cap_hit`. Oráculo `check_determinism.py` RESULT PASS: cell
  makespan 144 y expanded 282 en las 3 ejecuciones de cada una (umbrales D-02 ≤ 165 / ≤ 285; margen de
  3 en expanded), planes idénticos (D8), `wall_safety_cap_hit` False, `fms verify` válido. Suite 1311
  passed; `check_tests_not_weakened.sh` PASS; ruff `--select F` limpio. Resultado científico:
  NOT_APPLICABLE. Hallazgos nuevos P12-T03-NF1…NF4 en `docs/BACKLOG.md`.

- **P12-T04** (FEATURE, CRITICAL; hash lógico sin tiempos): verificada PASS (ciclo 1, commit verificado
  `cf61a9e` en `task/P12-T04-hash-logico`); **pendiente de integración** en `main`. Nuevas
  `PLAN_TELEMETRY_KEYS`, `logical_plan` y `plan_digest` en `src/fms/validation/spacetime.py` (`digest` no
  cambia); toda identidad de plan (`plan_hash` en validadores, replay, controller, portfolio y campaña) usa
  `plan_digest`, de modo que la telemetría de pared/CPU/memoria no entra en el hash; `trace_hash` sigue con
  `digest(trace)`. Oráculo `check_logical_hash.py`: 41 PASS, 0 FAIL, `RESULT PASS` (cell 144 / expanded 282,
  umbrales D-02 ≤ 165 / ≤ 285); pruebas adversarias del Verificador PASS (planes con campo lógico alterado
  o con el digest antiguo se rechazan). Suite 1339 passed; `check_tests_not_weakened.sh` PASS; ruff `--select
  F` limpio; 16 ficheros, +432/−41, 0 desvío de alcance. INV-007, INV-008 e INV-012 PASS. La clave de
  telemetría `seconds` pasa a `wall_seconds` en dos etapas de `parallel_missions.py`. Resultado científico:
  NOT_APPLICABLE. Hallazgos nuevos P12-T04-NF1…NF3 en `docs/BACKLOG.md`.

- **P12-T05** (FEATURE, CRITICAL; etiquetas coherentes, P-15/P-27): verificada PASS (ciclo 2, commit
  verificado `e6884e3` en `task/P12-T05-etiquetas`; el ciclo 1 tuvo la regresión R1, `--warm-start` con el
  `plan.json` promocionado, corregida y cubierta por `test_promoted_plan_json_is_a_valid_warm_start`);
  **pendiente de integración** en `main`. Campo `winning_stage`; la CLI imprime la cota del certificado
  (cell 51 / expanded 74, gap 0.6458 / 0.7376; makespan 144 / 282); `plan.json` se promociona solo tras
  `verify_bundle`; `cp_sat_invoked` contrastado con el recuento real de resoluciones CP-SAT. Oráculo
  `check_labels.py`: `RESULT PASS`, 117 PASS / 0 FAIL; 17 tests nuevos; pruebas adversarias del Verificador
  24/24 PASS; suite 1356 passed; `check_tests_not_weakened.sh` PASS; ruff `--select F` limpio; 10 ficheros,
  +449/−12, 0 desvío de alcance. INV-007, INV-008, INV-011 e INV-012 PASS. Resultado científico:
  NOT_APPLICABLE. Hallazgos nuevos P12-T05-NF1…NF3 en `docs/BACKLOG.md`. Nota: el texto de INV-007 e INV-011
  en `INVARIANTS.md` sigue citando P-15 como hueco abierto (fichero prohibido para esta tarea).

- **P12-T06** (BUGFIX, HIGH; topes silenciosos, P-25): verificada PASS (ciclo 2, commit verificado `1bca8e8`
  en `task/P12-T06-topes`; el ciclo 1 falló la suite por una carrera propia de
  `tests/orchestration/test_launch_barrier.py`, corregida sin quitar aserciones); **pendiente de
  integración** en `main`. La CLI rechaza (salida 2, antes de crear salidas) `--bound-seconds` y
  `--solver-seconds` > `solver_config.max_time_seconds` y `--max-iterations` explícito con perfiles no
  iterativos; sin el flag no se impone un 3 y cada planificador usa su defecto. Oráculo `check_caps.py`:
  `RESULT PASS` (en main: FAIL 7); guardrails D-02 cell 144 ≤ 165 / expanded 282 ≤ 285; 25 tests nuevos
  (15 fallaban en main); suite 1381 passed; `check_tests_not_weakened.sh` PASS; ruff `--select F` limpio;
  4 ficheros, net LOC 210/220, 0 desvío de alcance. INV-011 e INV-012 PASS. Resultado científico:
  NOT_APPLICABLE. P-25 VERIFIED_FIXED y hallazgos P12-T06-NF1…NF4 en `docs/BACKLOG.md`.

- **P12-T00** (CLEANUP, CRITICAL; retirada de la raíz heredada): verificada PASS (ciclo 1, commit verificado
  `441b075` en `task/P12-T00-retirar-legacy`); **pendiente de integración**. Se borró
  `~/fms_project_legacy_2026-12-02` (2 276 066 B, 267 ficheros) con
  `rm -r --one-file-system -- /home/isecapstone/fms_project_legacy_2026-12-02` tras T00-pre y repetición de
  oráculo (`ORACLE PASS`, files=267 problems=0) y `NOPROC PASS`; salvage y archive `VERIFIED` en el NAS
  (antes y después). AC1–AC8 PASS ejecutados por el Verificador; suite completa 1381 passed; 1 fichero de
  docs (`docs/tasks/P12-T00_retirar_legacy.md`, +80), 0 desvío de alcance. Limitación: la preservación fichero
  a fichero descansa en las ejecuciones previas al borrado del oráculo fijado por hash. Resultado científico:
  NOT_APPLICABLE. Hallazgos nuevos P12-T00-NF1 y NF2 en `docs/BACKLOG.md`.

## Siguiente

- Integrar P12-T00, P12-T04, P12-T05 y P12-T06.

Hallazgos abiertos: `docs/BACKLOG.md`. Plan de fases: `ROADMAP.md`. Cambios integrados: `CHANGELOG.md`.

## Regla de seguridad

No ejecutar `fms`, `python -m fms.cli` ni `pytest` en un directorio que contenga
`state/project_state.json` (como la raíz heredada `~/fms_project` antes de P11-S6). Probar en un clon o
worktree temporal sin `state/`, con `~/fms_venv/bin/python`.
