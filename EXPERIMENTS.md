# EXPERIMENTS

Política de experimentos del proyecto (`AGENTS.md` §6–§7). Este documento publica las cifras por fase (P13, P14)
con su procedencia; las secciones de política no llevan cifras.


## Ámbitos del solver

- `development`: sin persistencia (por defecto tras P11-T13).
- `experiment`: ligado a `run_id`, configuración, semilla y commit.
- `governance`: legado (libro persistente de presupuesto de P10).

Los estados del solver se registran sin reinterpretar: `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `UNKNOWN`,
`MODEL_INVALID`, `UNSUPPORTED`. Con cota: `gap = (Cmax − LB) / Cmax`, nombrando la cota usada.

## Registro obligatorio de cada ejecución científica

- commit del código;
- hash de `requirements.lock`;
- versión de OR-Tools;
- hash de la instancia y de la configuración;
- semilla, algoritmo y parámetros;
- presupuesto y su tipo (tiempo de solver, iteraciones, pared…).

Quedan fuera del hash lógico: tiempo de pared, marcas de tiempo y rutas absolutas.

## Estado actual

- `results/` contiene las campañas publicadas (`results/p13_evaluation/`, `results/p14_campaign/`; límite < 50 MB;
  `AGENTS.md` §10). Las cifras de cada campaña están en la sección de su fase de este documento.
- Las cifras post-P10 (≈150 / ≈270; OR-Tools 9.14; scripts sin versionar, hoy en
  `tools/campaigns/legacy/`) **no se citan** hasta remedirlas en P12 con este registro.
- La evidencia histórica (campañas y artefactos anteriores a P11) irá a `~/fms_archive/` en P11-S5,
  con manifiesto y copia verificada en el NAS; no se versiona en este repo.
- La campaña científica P14 está publicada en la sección «P14 — Campaña científica» (`docs/phases/P14_CAMPANA_CIENTIFICA.md`).


## P13-T08 — Evaluación emparejada S0–S3 (H1)

Driver `tools/p13_evaluation/run_evaluation.py`; manifiesto `results/p13_evaluation/manifest.json`
(commit medido `83d5453f4da61441302ebf7d4b262f603143b8d2`, OR-Tools 9.15.6755, Python 3.12.3); informe
`docs/tasks/P13-T08_evaluacion.md`.

**Diseño (congelado antes de medir).** Instancias `cell`, `expanded` (demos) y `portable_cell`; un plan
nominal por instancia (`fms solve --profile spatial-portfolio --portfolio-strategy portfolio`, D-02),
compartido por S0, S1, S2 y S3 y por todas las semillas. Perfiles de retraso `delay_low` (process U[0,2],
handling U[0,1], transport U[0,1]) y `delay_high` (process U[0,5], handling U[0,2], transport U[0,3]),
`realization_key=job_sequence`, semillas 0..8 más una repetición de la semilla 0: 3 × 2 × 4 × 10 = 240
ejecuciones. `run_strategy(..., max_seconds=120.0, max_events=100000, code_snapshot=None)`; S3 con sus
constantes (≤ 20 llamadas × 10 s deterministas, 1 worker, semilla fija); límite de subproceso 1800 s.

**Coste declarado:** 240 ejecuciones, ≤ 6 procesos, ≤ 0,5 GB por proceso, ≈ 35–60 min.
**Coste real:** 240 ejecuciones, 6 procesos, 1 h 00 min de pared, ≈ 5,8 h de CPU, pico ≈ 323 MB por proceso;
S3 en `expanded` dominó (≈ 550–800 s de pared por ejecución con 6 procesos).

#### Estados finales por estrategia (repeat=1, 9 semillas por celda)

| Instancia | Perfil | S0 | S1 | S2 | S3 |
|---|---|---|---|---|---|
| cell | delay_high | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| cell | delay_low | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| expanded | delay_high | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| expanded | delay_low | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| portable_cell | delay_high | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 |
| portable_cell | delay_low | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 |

#### Ejecutables (executable) por estrategia y semillas emparejadas (las 4 executable)

| Instancia | Perfil | S0 | S1 | S2 | S3 | Semillas emparejadas |
|---|---|---|---|---|---|---|
| cell | delay_high | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| cell | delay_low | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| expanded | delay_high | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| expanded | delay_low | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| portable_cell | delay_high | 9/9 | 9/9 | 9/9 | 9/9 | [0, 1, 2, 3, 4, 5, 6, 7, 8] |
| portable_cell | delay_low | 9/9 | 9/9 | 9/9 | 9/9 | [0, 1, 2, 3, 4, 5, 6, 7, 8] |

#### Makespan y retraso de finalización (suma) emparejados: media / mediana sobre las semillas emparejadas

| Instancia | Perfil | Nominal | S0 makespan | S1 makespan | S2 makespan | S3 makespan | S0 retraso | S1 retraso | S2 retraso | S3 retraso |
|---|---|---|---|---|---|---|---|---|---|---|
| cell | delay_high | 144 | — | — | — | — | — | — | — | — |
| cell | delay_low | 144 | — | — | — | — | — | — | — | — |
| expanded | delay_high | 277 | — | — | — | — | — | — | — | — |
| expanded | delay_low | 277 | — | — | — | — | — | — | — | — |
| portable_cell | delay_high | 12 | 25.778 / 25 | 24.111 / 23 | 25.778 / 25 | 25.778 / 25 | 13.778 / 13 | 12.111 / 11 | 13.778 / 13 | 13.778 / 13 |
| portable_cell | delay_low | 12 | 17.778 / 17 | 17.444 / 17 | 17.778 / 17 | 17.778 / 17 | 5.778 / 5 | 5.444 / 5 | 5.778 / 5 | 5.778 / 5 |

#### Tiempo de solver, reconciliaciones, replanificaciones y estabilidad (medias sobre las 9 ejecuciones repeat=1; tiempo de pared informativo)

| Instancia | Perfil | Estrategia | t. determinista solver (media) | pared s (media) | reconciliaciones | replanificaciones | start_changes | abs_start_shift |
|---|---|---|---|---|---|---|---|---|
| cell | delay_high | S0 | 0.0 | 2.4 | 0.0 | 0.0 | 0.0 | 0.0 |
| cell | delay_high | S1 | — | 120.98 | 3.0 | — | — | — |
| cell | delay_high | S2 | 0.0 | 2.88 | 40.44 | 40.44 | 1332.89 | 2544.11 |
| cell | delay_high | S3 | 7.01 | 66.52 | 49.67 | 20.0 | 1392.56 | 2675.67 |
| cell | delay_low | S0 | 0.0 | 2.37 | 0.0 | 0.0 | 0.0 | 0.0 |
| cell | delay_low | S1 | — | 121.01 | 2.67 | — | — | — |
| cell | delay_low | S2 | 0.0 | 3.21 | 17.78 | 17.78 | 478.67 | 1150.78 |
| cell | delay_low | S3 | 3.46 | 48.97 | 24.33 | 19.67 | 1147.22 | 2261.56 |
| expanded | delay_high | S0 | 0.0 | 6.94 | 0.0 | 0.0 | 0.0 | 0.0 |
| expanded | delay_high | S1 | — | 132.23 | 2.0 | — | — | — |
| expanded | delay_high | S2 | 0.0 | 9.32 | 56.22 | 56.22 | 3350.22 | 11057.0 |
| expanded | delay_high | S3 | 99.24 | 751.98 | 66.67 | 19.11 | 3572.33 | 11632.44 |
| expanded | delay_low | S0 | 0.0 | 7.69 | 0.0 | 0.0 | 0.0 | 0.0 |
| expanded | delay_low | S1 | — | 131.89 | 2.0 | — | — | — |
| expanded | delay_low | S2 | 0.0 | 8.03 | 26.44 | 26.44 | 1234.0 | 7199.56 |
| expanded | delay_low | S3 | 92.3 | 680.8 | 33.0 | 19.44 | 3820.11 | 15256.33 |
| portable_cell | delay_high | S0 | 0.0 | 0.71 | 0.0 | 0.0 | 0.0 | 0.0 |
| portable_cell | delay_high | S1 | — | 1.46 | 9.0 | — | — | — |
| portable_cell | delay_high | S2 | 0.0 | 0.75 | 9.56 | 9.56 | 42.11 | 58.67 |
| portable_cell | delay_high | S3 | 0.0 | 1.84 | 12.11 | 11.22 | 48.11 | 61.0 |
| portable_cell | delay_low | S0 | 0.0 | 0.75 | 0.0 | 0.0 | 0.0 | 0.0 |
| portable_cell | delay_low | S1 | — | 1.43 | 9.0 | — | — | — |
| portable_cell | delay_low | S2 | 0.0 | 0.79 | 3.89 | 3.89 | 18.0 | 24.11 |
| portable_cell | delay_low | S3 | 0.0 | 1.58 | 5.44 | 4.89 | 23.33 | 25.78 |

#### Reproducibilidad de la semilla 0 (repeat 1 vs 2; null = no aplicable por TIMEOUT o error)

| Instancia | Perfil | S0 | S1 | S2 | S3 |
|---|---|---|---|---|---|
| cell | delay_high | true | null | true | true |
| cell | delay_low | true | null | true | true |
| expanded | delay_high | true | null | true | true |
| expanded | delay_low | true | null | true | true |
| portable_cell | delay_high | true | true | true | true |
| portable_cell | delay_low | true | true | true | true |

#### H1

Realizaciones 36 (cell, expanded × 2 perfiles × 9 semillas); comparables (S1 y S3 executable) 0; S3 mejor 0, S1 mejor 0, empates 0. **Veredicto: INCONCLUSIVE**.

**H1 (S3 menor makespan que S1 en la mayoría de las realizaciones de las demos): INCONCLUSIVE** —
0 de 36 realizaciones comparables (regla congelada: < 18 comparables → INCONCLUSIVE). En `cell` y `expanded`
ninguna estrategia completó ninguna realización: S1 terminó en `TIMEOUT` (120 s de pared) y S0, S2 y S3 en
`UNKNOWN` (parada honesta de S0 sin evento futuro, no certificada como deadlock; ciclo de docks del plan
canónico, P13-T07d2-NF1). Las ejecuciones incompletas se conservan con su estado; no se descartaron ni se
repitieron. En `portable_cell` las cuatro estrategias completaron las 18 realizaciones; allí S1 obtuvo la
menor media de makespan emparejado (fuera del alcance de H1, que trata de las demos). Reproducibilidad de
la semilla 0: idéntica en S0, S2 y S3 en todas las celdas; S1 reproducible en `portable_cell` y no aplicable
(TIMEOUT) en las demos.

## P13-T08b — Repetición con planes congelados, recibos y completitud (H1)

Driver `tools/p13_evaluation/run_evaluation_b.py`; manifiesto `results/p13_evaluation_b/manifest.json`
(commit medido `9b9ca7495ca59cd31fa12270f80821d66e3840e8`, OR-Tools 9.15.6755, Python 3.12.3, sha256
`bd4252a7…1f45d04`); README `results/p13_evaluation_b/README.md`; informe `docs/tasks/P13-T08b_evaluacion.md`.
Misma batería, semillas y realizaciones que P13-T08 (240 ejecuciones), con planes nominales congelados,
recibo por ejecución y completitud juzgada por el comprobador independiente. Todas las cifras salen de los
manifiestos `results/p13_evaluation/manifest.json` (P13-T08, antes) y `results/p13_evaluation_b/manifest.json`
(P13-T08b, después).

**Qué cambió entre ambos (P13-T09a…d):** certificado `order_wait` en S0/S2 (el parón honesto `UNKNOWN` pasa a
`DEADLOCK` certificado y verificable), presupuesto determinista `S1_WORK_BUDGET` en S1 (en lugar de 120 s de
pared), disparo STALL en S3, y planes nominales congelados en lugar de re-resueltos.

#### Estado final por instancia × estrategia (20 ejecuciones por celda: semillas 0..8 repeat 1 + semilla 0 repeat 2 × 2 perfiles) y completos

| Instancia | Estrategia | P13-T08 (antes) | P13-T08b (después) | Completos P13-T08b |
|---|---|---|---|---|
| cell | S0 | UNKNOWN 20 | DEADLOCK 20 | 20/20 |
| cell | S1 | TIMEOUT 20 | TIMEOUT 20 | 0/20 |
| cell | S2 | UNKNOWN 20 | DEADLOCK 20 | 20/20 |
| cell | S3 | UNKNOWN 20 | DEADLOCK 20 | 20/20 |
| expanded | S0 | UNKNOWN 20 | DEADLOCK 20 | 20/20 |
| expanded | S1 | TIMEOUT 20 | sin estado 20 (corte del driver) | 0/20 |
| expanded | S2 | UNKNOWN 20 | DEADLOCK 20 | 20/20 |
| expanded | S3 | UNKNOWN 20 | DEADLOCK 20 | 20/20 |
| portable_cell | S0 | FEASIBLE 20 | FEASIBLE 20 | 20/20 |
| portable_cell | S1 | FEASIBLE 20 | FEASIBLE 20 | 20/20 |
| portable_cell | S2 | FEASIBLE 20 | FEASIBLE 20 | 20/20 |
| portable_cell | S3 | FEASIBLE 20 | FEASIBLE 20 | 20/20 |

P13-T08 no guardó recibos: no tiene completitud medida (`completeness.py` da 0 completas sobre su manifiesto).

**S1, dos cosas distintas.** En `cell`, S1 = 20 `TIMEOUT` **de la estrategia**: el presupuesto determinista
(19 999 993 de 20 000 000 unidades) se agotó, con recibo y `run_digest`. En `expanded`, S1 = 20 «corte del
driver»: el tope de pared de seguridad del driver (3600 s) las cortó (error `"per-run timeout"`, `status`
null, sin recibo): **no es un TIMEOUT determinista de S1, no es reproducible y no está medido**.

**Con S1 incompleta (0/20) en `cell` y `expanded`, el criterio de completitud de la puerta P13 NO queda
cumplido por esta evaluación.**

#### Reproducibilidad de la semilla 0 (repeat 1 frente a repeat 2, `run_digest`)

| Instancia | Perfil | S0 | S1 | S2 | S3 |
|---|---|---|---|---|---|
| cell | delay_low / delay_high | true | null (TIMEOUT, no aplicable) | true | true |
| expanded | delay_low / delay_high | true | null (corte del driver, no medido) | true | true |
| portable_cell | delay_low / delay_high | true | true | true | true |

P13-T08 (antes): S0, S2 y S3 `true` en las seis celdas; S1 `null` en las demos (TIMEOUT por pared) y `true` en `portable_cell`.

#### `portable_cell`: makespan emparejado (media / mediana sobre 9 semillas, repeat 1; las 4 estrategias completas)

| Perfil | Nominal | S0 | S1 | S2 | S3 |
|---|---|---|---|---|---|
| delay_low | 12 | 17.778 / 17 | 17.444 / 17 | 17.778 / 17 | 17.778 / 17 |
| delay_high | 12 | 25.778 / 25 | 24.111 / 23 | 25.778 / 25 | 25.778 / 25 |

(Idénticos a P13-T08.) En `cell` y `expanded` no hay makespan: ninguna ejecución es ejecutable.

#### H1 antes y después

| | verdict | realizaciones | paired (comparables) | s3_better | s1_better | ties |
|---|---|---|---|---|---|---|
| P13-T08 | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |
| P13-T08b | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |

**H1 (S3 menor makespan que S1 en la mayoría de las realizaciones de las demos): INCONCLUSIVE**, con 0 de 36
realizaciones comparables (regla congelada: < 18 → INCONCLUSIVE). Ni S1 ni ninguna otra estrategia llegó a
una ejecución ejecutable en `cell` y `expanded`; S0, S2 y S3 terminan en `DEADLOCK` certificado.

Coste real de la campaña: 240 ejecuciones, 6 procesos, ≈ 7 h 10 min de pared frente a ≈ 5 h declaradas
(P13-T08b-NF1, ver el informe).

## P13-T08e — Repetición de S1 tras P13-T10d (H1)

Driver `tools/p13_evaluation/run_evaluation_c.py`; manifiesto `results/p13_evaluation_c/manifest.json` (commit
medido `709f6ccf39c8974c3f4e5af22059dcb47950e607`, sha256 `03e4a7cdb90df6f2544256ac513ba76e585c63e0ce33ec81c5b1bd4d7eafdbba`); README `results/p13_evaluation_c/README.md`; informe
`docs/tasks/P13-T08e_evaluacion.md`. Solo S1, misma batería, semillas, planes congelados y realizaciones (60
ejecuciones). S0/S2/S3 se toman tal cual de P13-T08b (el oráculo comprueba que el código actual reproduce su
`run_digest`). Cifras de los manifiestos `results/p13_evaluation_b/manifest.json` y
`results/p13_evaluation_c/manifest.json`.

#### S1 antes (P13-T08b) y después (P13-T08e)

| Instancia | S1 P13-T08b (antes) | S1 P13-T08e (después) | Completos antes → después |
|---|---|---|---|
| cell | TIMEOUT 20 | DEADLOCK 20 (`dock_wait`) | 0/20 → 20/20 |
| expanded | sin estado 20 (corte del driver) | DEADLOCK 20 (`dock_wait`) | 0/20 → 20/20 |
| portable_cell | FEASIBLE 20 | FEASIBLE 20 | 20/20 → 20/20 |

#### Completitud combinada (completeness_combined, 20 ejecuciones por celda)

| Instancia | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| cell | 20/20 | 20/20 | 20/20 | 20/20 |
| expanded | 20/20 | 20/20 | 20/20 | 20/20 |
| portable_cell | 20/20 | 20/20 | 20/20 | 20/20 |

#### H1

| | verdict | realizaciones | paired (comparables) | s3_better | s1_better | ties |
|---|---|---|---|---|---|---|
| P13-T08b | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |
| P13-T08e | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |

**H1: INCONCLUSIVE.** Un DEADLOCK no es ejecutable, así que en `cell` y `expanded` no hay makespan de S1 ni de S3:
0 de 36 realizaciones comparables (regla congelada: < 18 → INCONCLUSIVE). No se reinterpreta la regla.

## P14 — Campaña científica

Informes de tarea: `docs/tasks/P14-T05c_resultados.md` (resultados y veredictos), `docs/tasks/P14-T06_analisis.md`
(tamaños de efecto). Datos: `results/p14_campaign/`. Todas las cifras de esta sección salen de esos ficheros;
nada se ha recalculado al escribirla.

### Procedencia

- Etiqueta `p14-campaign` → commit `c099b380c9f11e723fe2d4e8f79173a91ab7b1d3`, clon limpio (`dirty=false` en los 4
  `manifest.json`).
- OR-Tools 9.15.6755, Python 3.12.3, hash de `requirements.lock`
  `52d1a2ba4fd7dd590623a3055dd1b6f0c2e285fdf38f455cdc789efc4d5e4efb`.
- Ejecución del 2026-12-17 15:01 al 2026-12-18 04:27 (≈13,4 h reales frente a ≈19,4 h declaradas).

### Declaración de las comparaciones

- Semillas: 0..9 (plan y `realization_seed`).
- Presupuesto efectivo: igual entre métodos por instancia (`COMPARABLE` en `comparability.csv`; 8 iteraciones y un
  presupuesto en segundos por instancia, ver `analysis/effects.md`); en el tramo externo, 120 s por ejecución; la
  simulación no usa solver.
- H1: decomposed frente a portfolio sobre 16 instancias (tabla más abajo), 10 semillas.
- H2: 4 pares (instancia, perturbación): (narrow_access_d05, delay_low), (narrow_access_d05, delay_high),
  (portable_cell_d05, delay_low), (portable_cell_d05, delay_high); 100 realizaciones por estrategia y par.
- H3: las 40 instancias externas de Bilge–Ulusoy, 10 semillas cada una: EX101, EX102, EX103, EX104, EX11, EX12, EX13, EX14, EX21, EX22, EX23, EX24, EX31, EX32, EX33, EX34, EX41, EX42, EX43, EX44, EX51, EX52, EX53, EX54, EX61, EX62, EX63, EX64, EX71, EX72, EX73, EX74, EX81, EX82, EX83, EX84, EX91, EX92, EX93, EX94.

### Estados tal cual

- static: 1120 filas = 670 FEASIBLE + 450 ERROR; 0 OPTIMAL y 0 UNKNOWN.
- simulación: 2400 simulaciones = 1600 FEASIBLE + 800 NO_NOMINAL_PLAN.
- externo: 400 filas = 111 OPTIMAL + 289 FEASIBLE.
- Ningún FEASIBLE se llama óptimo; ERROR y NO_NOMINAL_PLAN son «no medido», no resultados.
- Gap = (Cmax − LB) / Cmax, siempre con el nombre de su cota: `analytic_route_mode_dp` y `trivial_nonnegative`
  (static, columna `bound_methods` de `summary.csv`) y `best_bound_seconds` (externo).

### H1 — decomposed frente a portfolio (static)

Mediana de makespan sobre 10 semillas; gap_median del portfolio con su cota (`summary.csv`).

| Instancia | Mediana decomposed | Mediana portfolio | gap_median portfolio | Cota |
|---|---|---|---|---|
| route_templates_d05 | 34.0 | 24.0 | 0.3333 | `analytic_route_mode_dp` |
| alvik_bottleneck | 230.0 | 197.0 | 0.8477 | `analytic_route_mode_dp` |
| cell_d05 | 483.0 | 150.0 | 0.7200 | `analytic_route_mode_dp` |
| expanded_d05 | 1163.0 | 281.0 | 0.8221 | `analytic_route_mode_dp` |
| narrow_access_d05 | 13.0 | 13.0 | 0.2308 | `analytic_route_mode_dp` |
| portable_cell_d05 | 12.0 | 12.0 | 0.1667 | `analytic_route_mode_dp` |
| mission_bounded_buffer_d05 | 76.0 | 52.0 | 0.1538 | `analytic_route_mode_dp` |
| mission_handoff_d05 | 34.0 | 31.0 | 0.0968 | `analytic_route_mode_dp` |
| mission_interleaving_d05 | 82.0 | 42.0 | 0.3333 | `analytic_route_mode_dp` |
| mission_interleaving_detour_d05 | 84.0 | 44.0 | 0.3636 | `analytic_route_mode_dp` |
| mission_wait_d05 | 10.0 | 10.0 | 0 | `analytic_route_mode_dp` |
| p2_competing | 37.0 | 22.0 | 0.3182 | `analytic_route_mode_dp` |
| p2_single | 11.0 | 11.0 | 0 | `analytic_route_mode_dp` |
| p6_joint_d05 | 12.0 | 12.0 | 0.1667 | `analytic_route_mode_dp` |
| parallel_static_blocker_d05 | 14.0 | 14.0 | 0.2857 | `analytic_route_mode_dp` |
| parallel_two_jobs_d05 | 80.0 | 38.0 | 0.2632 | `analytic_route_mode_dp` |

### Tamaños de efecto (descriptivos, con intervalos)

- H1: mediana de la diferencia relativa (portfolio−decomposed)/decomposed = -0.2188, IC 95 % por
  estadísticos de orden [-0.4878, 0.0], cobertura exacta 0.9787.
  Victorias de portfolio: 10/16 = 0.625, Wilson [0.3864, 0.8152].
- H2: δ emparejado (n=100 por par), cobertura exacta 0.9648: S1−S0 −2 [−3, −2] en delay_high y 0 [−1, 0] en
  delay_low; S2−S0 y S3−S0 = 0 [0, 0] en los 4 pares.
- H3: mediana de las 40 medianas de `diff_vs_published` = 0.0907, IC [0.0494, 0.1688],
  cobertura exacta 0.9615.

Estos intervalos son descriptivos y no cambian los veredictos.

### Veredictos preregistrados

VERDICT H1: POSITIVE

VERDICT H2: NEGATIVE

VERDICT H3: POSITIVE

Lectura honesta: en H1 el IC llega hasta 0 y el intervalo de Wilson de las victorias incluye 0,5, así que con 16
instancias no se excluye la ausencia de efecto en la mediana. En H3 el margen frente al umbral 0,10 es estrecho
(0,0907) y el IC cruza el umbral.

### Resultados negativos

- H2 es NEGATIVE: S2 y S3 dan el mismo resultado que S0 en 4/4 pares (100/100 diferencias nulas por par; medianas
  17,0 en delay_high y 5,5 en delay_low). Solo S1 mejora, en delay_high. Es «sin mejora medible en estos 4 pares».
- H1: en 6 de 16 instancias portfolio no mejora a decomposed (mediana igual); el efecto está concentrado en 10.
- H3: 19 de 40 instancias superan 0,10 de `diff_vs_published` y 5 superan 0,25.

### No medido

Doce instancias sin resultado ejecutable (450 filas ERROR en static, ninguna se compara ni se mezcla con las demás):

- salida 2: p0, p1_single, p1_competing, p1_alternatives, p1_calendar;
- salida 4: p2_shared, p3_single, blocked_access_d05, traffic_blocking_d05;
- salida 1: p5_differential, p5_spatial, p5_terminal (decomposed sí es ejecutable, los otros métodos no);
- blocked_access_d05 tampoco tiene plan nominal en simulación (800 NO_NOMINAL_PLAN).

Las cifras de P13 y las anteriores a D-05 (makespan 144/277) no se mezclan con las tablas P14: son historia.

### Amenazas a la validez

- CP-SAT con tiempo límite y varios trabajadores no es determinista; `wall_seconds` incluye el arranque de
  subprocesos y `fms verify`.
- Solo 16 de las 28 instancias de static se miden en H1; no se infiere nada sobre las 12 no medidas.
- H2 se apoya en 4 pares no independientes entre sí (misma instancia); NEGATIVE significa «sin mejora medible».
- H3: margen estrecho (0,0907 frente a 0,10); EX71 y EX74 tienen publicado FEASIBLE, no óptimo (20 filas), y
  `diff_vs_published` no es cota ni gap.
- Solo hay perturbaciones de retardo y no se cubre el despacho voraz ni factores no variados.
- El runner no es reanudable.

### Cómo regenerar

- **Un solo comando:** `python tools/p14_analysis/regenerate.py <dir nuevo>` (desde un clon con el paquete
  instalado). Regenera los 4 tramos y el análisis y los compara byte a byte con `results/p14_campaign`; exit 0 y
  `all_match: true` en la última línea de stdout significan que los 4 tramos y el análisis coinciden con lo publicado.
  Los dos comandos siguientes son el detalle de lo que ejecuta.
- `fms experiment reproduce results/p14_campaign/<tramo> --out <dir nuevo>` con `<tramo>` en static, simulation,
  external_a, external_b (`all_match: true` en los 4).
- `python tools/p14_analysis/effects.py [OUT_DIR]` regenera `analysis/effects.json` y `effects.md` byte a byte.

## P15-T12 — Motor final frente a la línea base (H15-1, H15-2)

### Protocolo y procedencia

- Protocolo congelado `experiments/p15_final.yaml` (sha256 `b2c89c1f05b6da0c007494ca61a194ce75fc1b847eff39234ba35d672d13e22f`),
  runner `tools/p15_baseline/run.py`, commit de la campaña `5367faf68d0f119c01760149087587529f729839`, OR-Tools 9.15.6755,
  Python 3.12.3. Comando del motor: `fms solve --profile auto --budget-seconds W --decision both` (tabla `p15-t10a-v1`).
- 8 instancias × 3 semillas (0, 1, 2) × 3 presupuestos (30, 300, 1800 s) = 72 ejecuciones, 4 procesos × 1 worker,
  2026-12-25 12:46:44–12:58:17 UTC. `results/p15_final/runs.jsonl` (sha256 `6d3caac9…`) y `manifest.json` son copia byte a byte.
- Línea base: `results/p15_baseline/runs.jsonl` (P15-T03, sin cambios). Sin ejecuciones nuevas en esta tarea.
- Estados tal cual: 63 FEASIBLE ejecutables y 9 ERROR (`p1_alternatives`, sin modelo espacial, igual en ambos lados).
  Ningún plan tiene optimalidad demostrada: «mejor encontrado».

### Resultados (tres magnitudes por separado)

Detalle por instancia en `results/p15_final/analysis.md`. Resumen por presupuesto (72 pares completos; 9 sin caso):

| presupuesto_s | pares | victorias | derrotas | empates | sin caso | d mediana | gap_diff mediana (pares) |
|---|---|---|---|---|---|---|---|
| 30 | 24 | 3 | 2 | 16 | 3 | 0,0 | -0,040609 (21) |
| 300 | 24 | 0 | 0 | 21 | 3 | 0,0 | -0,040609 (21) |
| 1800 | 24 | 0 | 0 | 21 | 3 | 0,0 | -0,040609 (21) |

- Primer plan válido (PARED, no reproducible): descriptivo; el motor final tiende a ser algo más rápido, sin conclusión.
- Mejor plan: a W = 30 s tres victorias (`cell_d05`, 152–154 frente a 153–157) y dos derrotas (`two_alviks_high_load`);
  a 300 y 1800 s todos los pares con caso empatan.
- Cota y brecha: la línea base usa `cp_sat_free_assignment_timing_relaxation` (relajación sin certificado); el motor final
  publica la cota certificada (`job_chain`, `machine_window`). La cota certificada es más débil, por lo que la brecha
  del motor final es mayor (gap_base − gap_final < 0).

### Tamaños de efecto (bootstrap pareado: 10000 remuestras, confianza 0,95, semilla 20261225)

- H15-1 (W = 300 s): 21 casos, 0 victorias, 0 derrotas, 21 empates; proporción de victorias 0,0, IC [0,0; 0,0].
  d mediana 0,0, IC [0,0; 0,0].
- H15-2 (tres presupuestos): 63 pares; mediana de gap_base − gap_final = −0,040609, IC [−0,083333; −0,019481].

H15-1: NEGATIVE
H15-2: NEGATIVE

H15-3 no se decide aquí. Los resultados se publican tal como salen (AGENTS.md §13.2) y no bloquean la puerta.

### Resultados negativos

- El motor final no mejora el mejor plan a W = 300 s (todo empate): H15-1 NEGATIVE.
- La brecha publicada empeora porque cambia la cota (certificada y más débil), no porque el plan sea peor: H15-2 NEGATIVE
  compara cotas de distinta naturaleza.

### Qué no se midió

- `p1_alternatives`: ERROR en ambos lados (sin modelo espacial); no hay plan ni comparación.
- Planes con optimalidad demostrada: ninguno.

### Amenazas a la validez

- Pared con 4 procesos en máquina compartida (nproc = 4): el primer plan válido y `wall_seconds` no son reproducibles;
  3 filas de `expanded_d05` a W = 30 s superan 1,2 W (`within_wall_tolerance` falso).
- Reglas de traducción distintas en cada lado: mismo W de usuario, no mismo esfuerzo nominal.
- Cotas de distinta naturaleza (relajación sin certificado frente a cota certificada).
- Una instancia de estrés SIMULADA; solo 8 instancias y 3 semillas no independientes entre presupuestos
  (a 300 y 1800 s el motor final se detiene por `NEIGHBORHOODS_SAMPLED` con el mismo plan).

### Cómo regenerar

```sh
python tools/p15_baseline/summarize.py --runs results/p15_final/runs.jsonl --out results/p15_final
python tools/p15_final/analyze.py --baseline results/p15_baseline/runs.jsonl \
    --final results/p15_final/runs.jsonl --out results/p15_final
```

## P17-T06 — Campaña emparejada de políticas de operación (H17-1..3)

Campaña de 1344 ejecuciones (8 instancias × 21 realizaciones × 8 configuraciones) en el commit `a693548`
(`src_tree` 43e4bd43…), con el protocolo congelado `experiments/p17_policies.yaml` (base_commit c530d0a), OR-Tools
9.15.6755, Python 3.12.3 y tope de pared de 1800 s. Datos y tablas: `results/p17_policies/` (manifiesto sha256
`ff719d2d…4467`); informe: `docs/tasks/P17-T06c_analisis.md`. Bootstrap pareado percentil de la mediana de B − A
(10000 remuestras, 0,95, semilla 17), mínimo 10 pares con ambos lados executable.

| Hipótesis | Comparación (B − A) | Pares executable / unidades | Métrica primaria | Mediana [IC95] |
|---|---|---|---|---|
| H17-1 | S1: blocking_buffer_first − oldest_request | 90 / 336 | machine_blocked | 0 [0, 0] |
| H17-2 | S1: earliest_completion − nearest_free | 90 / 336 | makespan | 0 [0, 0] |
| H17-3 | S3_event − S0 (con perturbaciones) | 91 / 160 | makespan | 0 [0, 0] |

H17-1: INCONCLUSIVE
H17-2: INCONCLUSIVE
H17-3: INCONCLUSIVE

Los tres veredictos salen INCONCLUSIVE porque el intervalo de la mediana es [0, 0]: en los pares con ambos lados
executable las políticas dan el mismo resultado. La tasa de pares perdidos es 0,7321 en H17-1 y H17-2 (la mayoría
de los pares de S1 se pierden por DEADLOCK/UNKNOWN) y 0,4313 en H17-3. Los estados no ejecutables (DEADLOCK 363,
ERROR 91, TIMEOUT 49, UNKNOWN 177, NO_NOMINAL_PLAN 84) se publican tal cual. Amenazas: piloto en c530d0a y campaña
en a693548 (P17-NF1); los TIMEOUT de pared pueden deberse a ventanas de carga ajena; solo cuentan los pares
executable. Las hipótesis se publican con el resultado que salió (AGENTS.md §13.2).

### Cómo regenerar

```sh
python tools/p17_policies/analyze.py --manifest results/p17_policies/manifest.json --out results/p17_policies
```
