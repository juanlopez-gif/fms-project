# STATE

Resumen corto del estado del proyecto. La fuente de verdad del avance de tareas es el controlador
(`~/fms_agent_runs/tasks/*/state.json`); este fichero lo resume para quien lea el repo.

## Fase activa
P15-T14 (DOCUMENTATION, MEDIUM; `docs/demos/P15_DEMO.md`, demo regenerable de P15) verificada PASS en el ciclo 2 (commit verificado `340ceed`), pendiente de merge. Resultado científico: NOT_APPLICABLE. Makespan 1258, cota machine_window 182, brecha 0,8553; el `plan_hash` depende del entorno. Hallazgos P15-T14-NF1/NF2/NF3 en `docs/BACKLOG.md`.
P15-T13 (FEATURE, HIGH; `tools/p15_analysis/regenerate.py`, regeneración con un comando de las tablas de `results/p15_*` y comparación byte a byte) verificada PASS en el ciclo 1 (commit verificado `a734def`), pendiente de merge. Resultado científico: NOT_APPLICABLE. Los 17 ficheros publicados se regeneran idénticos. Hallazgo P15-T13-NF1 (cosmético) en `docs/BACKLOG.md`.
P15-T12c (SCIENTIFIC, HIGH; recoge la campaña final de 72 ejecuciones y publica el análisis emparejado) verificada PASS en el ciclo 1 (commit verificado `c4fedf6`), pendiente de merge. Resultado científico: NEGATIVE — H15-1: NEGATIVE (0/21 victorias a W = 300 s, 21 empates); H15-2: NEGATIVE (mediana gap_base − gap_final −0,040609, IC [−0,083333; −0,019481]). Estados publicados tal cual: 63 FEASIBLE + 9 ERROR por lado; ningún plan se llama óptimo. La cota certificada del motor final es más débil que la relajación sin certificado de la línea base (relevante para P16). Resultados en `results/p15_final/`, informe en `docs/tasks/P15-T12c_evaluacion.md`.
P15-T12b (lanzamiento desacoplado de la campaña final de 72 ejecuciones, `experiments/p15_final.yaml`) verificada PASS en el ciclo 1 (commit verificado `4d5386e`), pendiente de merge. Campaña en curso en el clon `/home/iselenovo/fms_project_p15_final` (HEAD `5367faf`), PID 443804 (`~/fms_agent_runs/tasks/P15-T12b/campaign.pid`), inicio 2026-12-25T12:46:44Z; ≈6580 s estimados, peor caso 26 640 s. Resultado científico: NOT_APPLICABLE. Siguiente: P15-T12c recoge resultados y analiza (esperar con `campaign.pid`, no con `pgrep -f`).

P15-T12a (protocolo congelado y piloto de la evaluación final emparejada, `experiments/p15_final.yaml`, modo `budget_selection` del runner) verificada PASS en el ciclo 1 (commit verificado `c76e96a`), pendiente de merge. Resultado científico: POSITIVE (H-T12a de diseño: oráculos y determinismo pasan; piloto 8 ejecuciones, 7 ejecutables). Hallazgos P15-T12a-NF1/NF2 (LOW) en `docs/BACKLOG.md`. Siguientes: P15-T12b (campaña) y P15-T12c (análisis).

P15-T11 (reparto de núcleos del evaluador: 3 brazos × 32 ejecuciones, `results/p15_cores/`, ADR D-08) verificada PASS en el ciclo 2 (commit verificado `71fa4be`), pendiente de merge. Resultado científico: POSITIVE (H-T11): se adopta p4w1 (4 procesos × 1 worker) como evaluador por defecto de P16 y P19 a W = 30 s en esta máquina; p1w4 y p2w2 no son deterministas en `budget_used_units`. Hallazgos P15-T11-V-NF1/NF2 (LOW) y NF3 (oráculo) en `docs/BACKLOG.md`.

P15-T10a (selección interna por presupuesto en `fms solve`: `--budget-seconds W` y `--decision plan|bound|both`, tabla versionada en `src/fms/routing/budget_selection.py`, registro en `budget_selection.json`) verificada PASS en el ciclo 2 (commit verificado `18b8f17`), pendiente de merge. Pared a W=30 s de 0,9 a 24,3 s (límite 36 s), determinista, suite completa 2106 passed, 1 skipped. Resultado científico: NOT_APPLICABLE. La medición a 5 min y 30 min queda para la puerta / P15-T12. Hallazgos P15-T10a-NF1/NF2 (LOW) en `docs/BACKLOG.md`.

**P14 — Campaña científica** (`docs/phases/P14_CAMPANA_CIENTIFICA.md`): todas sus tareas están DONE e
integradas en `main` (último merge `7c00e9a`, Merge P14-T08). La puerta **P14-GATE** está en verificación
(informe `docs/tasks/P14-GATE_verificacion.md`). La fase activa la determina el controlador: es la primera
cuya tarea de cierre (`PXX-GATE`) no está DONE.

P15-T01 (instancia simulada de carga alta en `instances/stress/`) verificada PASS, pendiente de merge.
P15-T02 (perfilado por etapas opcional `--stage-profile` de `fms solve` espacial en `metrics.json`) verificada PASS, pendiente de merge.
P15-T03a2 (protocolo de la línea base P15: curva y primer plan rotulados como PARED, unidades deterministas `budget_*_units` obligatorias por fila, `--pid-file`; piloto repetido, estimación 11 747 s ≈ 3,3 h con 4 procesos) verificada PASS en el ciclo 1 (commit verificado `246b537`), pendiente de merge. Resultado científico: POSITIVE (de diseño).

P15-CI6 (repara la CI de `main`: borra `import math` sin uso de `tools/p15_baseline/run.py`, F401 de ruff) verificada PASS en el ciclo 1 (commit verificado `2bca78f`), pendiente de merge.
P15-T03b (lanzamiento desacoplado de la línea base P15: 72 ejecuciones, PID 246538 en el clon `/home/iselenovo/fms_project_p15_baseline` sobre `main` `2f1ebb8`) verificada PASS en el ciclo 1 (commit verificado `f938cb5`), pendiente de merge. La campaña sigue en curso; los resultados los recoge P15-T03c. Resultado científico: NOT_APPLICABLE.
P15-T03c (línea base P15 recogida en `results/p15_baseline/` con tablas regenerables con un comando y repetición de control; H-T03c POSITIVE: 8/8 ejecuciones semilla 0 / 30 s reproducen la parte determinista; 63 FEASIBLE, 9 ERROR de `p1_alternatives`) verificada PASS en el ciclo 1 (commit verificado `52343b3`), pendiente de merge. La campaña P15-T03b terminó (PID 246538 ya no existe). 
P15-T04 (ADR D-07, la «D-04» del plan P15: se ejecutan T05, T06, T07 y T08, orden T07 → T05 → T08 → T06) verificada PASS en el ciclo 1 (commit verificado `61a0811`), pendiente de merge. Siguiente: P15-T07.

P15-T07 (cotas inferiores certificadas `machine_load`, `vehicle_load`, `dock_load` con certificado entero y verificador independiente: `fms bound-certificate` / `fms verify-bound`) verificada PASS en el ciclo 1 (commit verificado `4e66a77`), pendiente de merge. Resultado científico: NOT_APPLICABLE. Siguiente: P15-T05.

P15-T05a (tabla de colisiones entre vehículos compartida entre ticks en el modelo de referencia `spatial-reference`; mismo conjunto de pares prohibidos, óptimos iguales a la enumeración exhaustiva, modelo exportado más pequeño en las dos instancias de control) verificada PASS en el ciclo 1 (commit verificado `0102119`), pendiente de merge. Salvedad medida: la búsqueda es más lenta con la nueva codificación (hallazgo P15-T05a-V-NF1; conviene una tarea PERFORMANCE antes de usar el modelo en campañas). Resultado científico: NOT_APPLICABLE.

P15-T05b (replay de `verify_bundle` más rápido con salida idéntica: copias directas en lugar de `deepcopy` en el motor y digests reutilizados) verificada PASS en el ciclo 1 (commit verificado `0d1a8b3`), pendiente de merge. Razón de medianas 0,595 (two_alviks_high_load) y 0,616 (expanded_d05) frente al umbral 0,75, con salida idéntica. Resultado científico: POSITIVE.

P15-T08 (segundo solver para la relajación de asignación de P15-T07: CP-SAT, SCIP y HiGHS; 648 filas en `results/p15_relaxation_solvers/`) verificada PASS en el ciclo 1 (commit verificado `9f3f49e`), pendiente de merge. Resultado científico: NEGATIVE (la forma exacta de asignación no mejora ninguna cota de T07; los tres solvers coinciden con T07 en las 21 combinaciones soportadas; los OPTIMAL son de la relajación). Hallazgo para P15-T10/T06: P15-T08-V-NF1 (HiGHS devuelve OPTIMAL falso con pesos ≳ 5·10⁷; falta una guarda antes de integrar la relajación en `fms solve`).

P15-T06a (`plan_hash` reproducible: `production_seed_hash` sin tiempos de pared; oráculo determinism y preserve PASS) verificada PASS en el ciclo 1 (commit verificado `f309200`), pendiente de merge. Los `plan_hash` publicados antes (p. ej. `results/p14_campaign`, `results/p15_baseline`) no son reproducibles y no se reescriben (P15-T06a-NF1).

P15-T09a (protocolo congelado y piloto de `spatial-reference` sobre la batería de P15-T03: `experiments/p15_reference.yaml`, runner con tope de memoria y estado `MEMOUT`, piloto de 8 filas) verificada PASS en el ciclo 1 (commit verificado `a5d7b95`), pendiente de merge. Peor caso del protocolo 53 280 s ≤ 86 400 s; piloto 8/8 con estado tal cual, RSS máx. 4909 MB. Resultado científico: POSITIVE (H-T09a de diseño; no compara con la línea base). Hallazgos: P15-T09a-V-NF1 (las filas no registran la causa de UNKNOWN), P15-T09a-NF1..NF3.

P15-T09b (lanzamiento desacoplado de la campaña congelada de `spatial-reference`, 72 ejecuciones) verificada PASS en el ciclo 1 (commit verificado `4df533f`), pendiente de merge. Campaña lanzada sobre un clon limpio de `main` `11d6f5a` (`/home/iselenovo/fms_project_p15_reference`), PID 380484, inicio ≈ 2026-12-24T22:52Z, fin estimado ≈ 2026-12-25T06:00Z (peor caso ≈ 13:40Z); oráculo ORACLE PASS. Resultados en P15-T09c. Resultado científico: NOT_APPLICABLE. Hallazgos: P15-T09b-NF1, P15-T09b-NF2.

P15-T09c (campaña de `spatial-reference` recogida en `results/p15_reference/` y comparada con la línea base de P15-T03: `tools/p15_reference/compare.py`) verificada PASS en el ciclo 2 (commit verificado `c39f4c2`), pendiente de merge. Oráculo `ORACLE PASS (72 runs, 24 cases, plan REFERENCE_BETTER=0 REFERENCE_ONLY=0, bound REFERENCE_BETTER=6 REFERENCE_ONLY=0, H-T09c: POSITIVE)`; suite completa exit 0. Resultado científico: POSITIVE (H-T09c), solo por la cota numérica sin certificado en 6 de 24 casos; mejor plan en ninguno. H15-1, H15-2 y H15-3 no se deciden. Sin hallazgos nuevos.

P15-T06b (estrategia `lns` de búsqueda de vecindad grande en `--portfolio-strategy` de `spatial-portfolio`; `src/fms/routing/lns.py`) verificada PASS en el ciclo 1 (commit verificado `8672adc`), pendiente de merge. Oráculo: mejora en el caso A (483 → 226, mejor encontrado, no óptimo), determinismo y política por defecto preservada; suite completa exit 0. Resultado científico: NOT_APPLICABLE. Hallazgo: P15-T06b-V-NF1 (el plan_hash citado en `docs/tasks/P15-T06b_lns.md` no es reproducible desde el commit).

Siguiente fase: **P15 — Motor: mejores planes y mejores cotas** (`docs/phases/P15_MOTOR_Y_COTAS.md`). Reglas
comunes de P15–P20 en `AGENTS.md` §13: medir contra la batería, las semillas y los presupuestos congelados en
P14; las hipótesis no bloquean las puertas.

Fases cerradas: P11 (P11-GATE DONE, `docs/tasks/P11-GATE_verificacion.md`), P12 (P12-GATE DONE, merge
`811131a`, `docs/tasks/P12-GATE_verificacion.md`) y P13 (P13-GATE DONE, commit verificado `0d6ee09`,
`docs/tasks/P13-GATE_verificacion.md`, salud en `docs/phase_reports/P13_HEALTH.md`).

## Tareas de P14 integradas en main (DONE)

| Grupo | Tareas | Qué dejó |
|---|---|---|
| Planes de fase | P14-T00-DOC | Planes P14, P16, P18 y P20 actualizados |
| Separación entre brazos (D-05) | P14-T00a, T00c, T00c3, T00d, T00e, T00f, T00h, T00h2 | ADR D-05; `fms validate-instance` con ARM_SEPARATION; demos `cell_d05` y `expanded_d05` (línea base D-02: cell_d05 mediana 150, guardrail 170; expanded_d05 281, guardrail 310); perturbaciones `*_d05`; `p6_joint_d05`; inventario medido del modo bloqueante |
| Migración de tests a instancias `*_d05` | P14-T00g1, g2, g3a–g3d, g4a–g4f, g5a–g5h, g6a–g6e, g8, g9 | Tests migrados lote a lote, ningún assert cambiado; pre-regla solo como KEEP_PRE_RULE |
| Instancias conformes con D-05 | P14-T00i1, i2, i3, i4, i5 | `parallel_two_jobs_d05`, `mission_*_d05`, `parallel_static_blocker_d05`, `route_templates_d05`, familia `layout_*_d05` |
| Modo bloqueante | P14-T00j | D-05 bloqueante en `spatial_replay`, `verify_bundle` y `verify_execution`; INV-013 `implemented+verified` |
| Batería congelada | P14-T00k | `experiments/p14_battery.yaml`: 28 instancias, 0 violaciones de D-05, 0 anteriores a la regla |
| Runner | P14-T01a, P14-T01b | `fms experiment run CONFIG --out DIR` (estático y simulación S0–S3 con perturbaciones) |
| Reproducción | P14-T02 | `fms experiment reproduce DIR --out OUT` (byte a byte desde manifest + raw_runs) |
| Comparabilidad | P14-T03 | Presupuesto efectivo declarado (`comparability.csv`, `tables/comparability.md`) |
| Benchmark externo (D-06) | P14-T04a, T04b, T04c | ADR D-06; conversor Bilge-Ulusoy, 40 instancias fleet en `instances/external/bilge_ulusoy/`; comparación con el valor publicado |
| Campaña | P14-T05a2, P14-T05b, P14-T05c | Diseño congelado (4 tramos, semillas 0..9); lanzamiento en la etiqueta `p14-campaign` (`c099b380`); resultados en `results/p14_campaign/` (static, simulation, external_a, external_b) |
| Análisis | P14-T06 | Tamaños de efecto con intervalos en `results/p14_campaign/analysis/` |
| Informe | P14-T07 | Sección P14 de `EXPERIMENTS.md` |
| Regeneración | P14-T08 | `tools/p14_analysis/regenerate.py`: regenera y compara con lo publicado todas las tablas y figuras con un comando |
| CI | P14-CI4, P14-CI5 | Reparación de `main`; demos de la CI sobre `cell_d05` y `expanded_d05` |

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

## Resultados clave

- P14 (`results/p14_campaign`, etiqueta `p14-campaign`; cifras copiadas de `EXPERIMENTS.md`, sin recalcular):
  - Estados tal cual: static 1120 filas = 670 FEASIBLE + 450 ERROR (0 OPTIMAL); simulación 2400 = 1600 FEASIBLE
    + 800 NO_NOMINAL_PLAN; externo 400 = 111 OPTIMAL + 289 FEASIBLE. Gap = (Cmax − LB) / Cmax con su cota con
    nombre (`analytic_route_mode_dp`, `trivial_nonnegative`, `best_bound_seconds`).
  - VERDICT H1: POSITIVE (portfolio frente a decomposed, 16 instancias, 10 semillas; mediana de la diferencia
    relativa −0,2188, IC [−0,4878, 0,0]; victorias 10/16).
  - VERDICT H2: NEGATIVE (S2 y S3 iguales a S0 en 4/4 pares; solo S1 mejora en delay_high).
  - VERDICT H3: POSITIVE (Bilge-Ulusoy, mediana de `diff_vs_published` 0,0907 frente al umbral 0,10; IC
    [0,0494, 0,1688]).
  - No medido: 12 instancias de static (450 filas ERROR); `blocked_access_d05` sin plan nominal en simulación.
  - Regenerar: `python tools/p14_analysis/regenerate.py <dir nuevo>` (exit 0 y `all_match: true`).
- P13: `results/p13_evaluation`, `_b`, `_c`; H1 de P13 INCONCLUSIVE (0 de 36 realizaciones comparables).
- P12: método de D-02 cell 144 / expanded 277 sobre las instancias anteriores a D-05 (historia; no se mezcla con
  las tablas P14).
- P11-T12: la candidata `851f0d1` no pasa → `main` parte de `c56bc8b` (D-01).

Hallazgos abiertos: `docs/BACKLOG.md`. Plan de fases: `ROADMAP.md`. Cambios integrados: `CHANGELOG.md`.

## Repositorio

- Repo canónico `~/fms_project`, rama `main` (el antiguo `~/fms_canonical` se renombró en P11-S6; la raíz
  heredada fue retirada en P12-T00).
- `main` parte de `c56bc8b` (versión desplegada; decisión `docs/decisions/D-01-version-canonica.md`).
- Remoto privado `origin` (`AGENTS.md` §5). CI: workflow `tests` de GitHub Actions.

## Método de producción (D-02)

PRODUCTION RESEARCH METHOD = `spatial-portfolio` con `portfolio_strategy=portfolio`
(`docs/decisions/D-02-metodo-produccion.md`), perfil por defecto de las demos desde P12-T08. Umbrales de D-02
(cell ≤ 165, expanded ≤ 285) en `test_default_profile_d02.py`; guardrails de las demos D-05 fijados en
P14-T00d: cell_d05 ≤ 170 y expanded_d05 ≤ 310.

## Regla de seguridad

No ejecutar `fms`, `python -m fms.cli` ni `pytest` en un directorio que contenga
`state/project_state.json`. Probar en un clon o worktree temporal sin `state/`, con
`~/fms_venv/bin/python`.
