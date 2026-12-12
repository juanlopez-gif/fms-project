# EXPERIMENTS

Política de experimentos del proyecto (`AGENTS.md` §6–§7). Este documento no contiene cifras.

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

- `results/` está vacío por ahora: solo contiene su `README.md` (límite < 50 MB; `AGENTS.md` §10).
- Las cifras post-P10 (≈150 / ≈270; OR-Tools 9.14; scripts sin versionar, hoy en
  `tools/campaigns/legacy/`) **no se citan** hasta remedirlas en P12 con este registro.
- La evidencia histórica (campañas y artefactos anteriores a P11) irá a `~/fms_archive/` en P11-S5,
  con manifiesto y copia verificada en el NAS; no se versiona en este repo.
- Las campañas científicas reproducibles se definen en P14 (`docs/phases/P14_CAMPANA_CIENTIFICA.md`).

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
