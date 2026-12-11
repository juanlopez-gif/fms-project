# P13-T08 — Evaluación emparejada S0–S3 y resultado de H1

Tipo SCIENTIFIC, riesgo HIGH. Decisión de referencia: D-04 §Evaluación. No se modificó `src/`, `tests/`,
`instances/` ni `requirements.lock`.

## Qué se entrega

- `tools/p13_evaluation/run_evaluation.py` (+ `README.md`): driver versionado, solo stdlib, reanudable.
- `results/p13_evaluation/manifest.json` (+ `README.md`): 240 ejecuciones con procedencia, resumen y H1.
- Sección «P13-T08 — Evaluación emparejada S0–S3 (H1)» en `EXPERIMENTS.md`.

## Comandos

```sh
# commit medido: driver y su README ya commiteados (83d5453f4da61441302ebf7d4b262f603143b8d2)
~/fms_venv/bin/python tools/p13_evaluation/run_evaluation.py \
    --python ~/fms_venv/bin/python --out results/p13_evaluation \
    --work artifacts/p13_evaluation --jobs 6
# tras escribir results/p13_evaluation/README.md, el mismo comando (todo en caché) reescribe el manifiesto
# para incluir ese README en el mapa `files`; ninguna ejecución se repite.
/usr/bin/python3 ~/fms_agent_runs/tasks/P13-T08/check_eval.py
/usr/bin/python3 ~/fms_agent_runs/tasks/P13-T08/check_eval.py --repro ~/fms_venv/bin/python
```

## Diseño congelado

3 instancias (`cell`, `expanded`, `portable_cell`) × 2 perfiles de retraso (`delay_low`, `delay_high`) ×
4 estrategias × (semillas 0..8 con `repeat=1` + semilla 0 con `repeat=2`) = 240 ejecuciones, todas sobre el
mismo plan nominal por instancia y con `realization_key=job_sequence` (misma realización para las cuatro
estrategias). Detalle en `tools/p13_evaluation/README.md` y en el manifiesto (`design`).

## Coste

| | Declarado | Real |
|---|---|---|
| Ejecuciones | 240 | 240 (ninguna repetida, ninguna con error ni timeout de subproceso) |
| Procesos simultáneos | ≤ 6 | 6 |
| Memoria | ≤ 0,5 GB por proceso, ≤ 3 GB total | pico 323 MB por proceso (`/usr/bin/time -v`); 6,4 GB disponibles en el sondeo intermedio |
| Duración | ≈ 35–60 min | 1 h 00 min 07 s de pared (incluidos 89 s de los tres planes nominales); 20 287 s de CPU de usuario + 647 s de sistema |

S3 en `expanded` dominó el coste: 548–872 s de pared por ejecución con 6 procesos (≈ 300 s en serie según las
sondas del Decisor), hasta 104,8 s de tiempo determinista de CP-SAT por ejecución (cota de diseño 200 s).
S1 en las demos agotó siempre sus 120 s de pared.

## Resultados

Planes nominales: `cell` FEASIBLE 144, `expanded` FEASIBLE 277, `portable_cell` FEASIBLE 12.

| Instancia | Perfil | S0 | S1 | S2 | S3 | Semillas emparejadas |
|---|---|---|---|---|---|---|
| cell | delay_low | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 | ninguna |
| cell | delay_high | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 | ninguna |
| expanded | delay_low | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 | ninguna |
| expanded | delay_high | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 | ninguna |
| portable_cell | delay_low | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | 0..8 |
| portable_cell | delay_high | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | 0..8 |

`portable_cell` (makespan / suma de retraso emparejados, media sobre 9 semillas):

| Perfil | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| delay_low | 17,778 / 5,778 | 17,444 / 5,444 | 17,778 / 5,778 | 17,778 / 5,778 |
| delay_high | 25,778 / 13,778 | 24,111 / 12,111 | 25,778 / 13,778 | 25,778 / 13,778 |

Por semilla en `portable_cell`, S1 frente a S3: `delay_low` S1 menor en 3, empate en 6; `delay_high` S1 menor
en 6, empate en 3; S3 nunca menor. S0, S2 y S3 coinciden en makespan aunque sus historias difieren
(replanifican: S2 3,9 / 9,6 replanificaciones de media, S3 4,9 / 11,2). Tablas completas (tiempo de solver,
reconciliaciones, replanificaciones, estabilidad, reproducibilidad) en `results/p13_evaluation/README.md` y
`EXPERIMENTS.md`.

Reproducibilidad de la semilla 0 (repeat 1 frente a 2): `run_digest` idéntico en S0, S2 y S3 en las seis
celdas; S1 idéntico en `portable_cell` y `null` (TIMEOUT, no aplicable) en las demos.

## Veredicto de H1

**INCONCLUSIVE.** Realizaciones de las demos: 36; comparables (S1 y S3 executable): 0; S3 mejor 0, S1 mejor 0,
empates 0. La regla congelada exige ≥ 18 comparables para emitir POSITIVE o NEGATIVE.

## Ejecuciones no completadas (no se descartan ni se repiten)

| Estrategia | cell | expanded | portable_cell |
|---|---|---|---|
| S0 | 20 UNKNOWN | 20 UNKNOWN | 0 |
| S1 | 20 TIMEOUT | 20 TIMEOUT | 0 |
| S2 | 20 UNKNOWN | 20 UNKNOWN | 0 |
| S3 | 20 UNKNOWN | 20 UNKNOWN | 0 |

(20 = 9 semillas × 2 perfiles + 2 repeticiones de la semilla 0.) Ninguna terminó en `INFEASIBLE`,
`DEADLOCK`, `INVALID`, excepción ni timeout de subproceso.

## Hallazgos

- **(a) `plan_digest` inestable entre resoluciones idénticas de `spatial-portfolio`.** La vista lógica de
  `fms.validation.spacetime.plan_digest` conserva telemetría anidada en `metadata.search_attempts`
  (`*_seconds`, `source_plan_hash`) y `code_snapshot` cambia con el árbol de trabajo; acciones y trayectorias
  son idénticas (sondas del Decisor). Esta tarea identifica el plan nominal con `nominal_schedule_digest`
  (plan sin `metadata`, `runtime`, `build_runtime`, `code_snapshot`, `data_project_snapshot`), que el oráculo
  `--repro` reprodujo en `cell` y `portable_cell`. No se corrige aquí.
- **(b) Ninguna estrategia completa las demos con retrasos sembrados.** Con el plan canónico de
  `spatial-portfolio`, S0, S2 y S3 se detienen en la parada honesta de S0. Diagnóstico de `cell`,
  `delay_low`, semilla 0 (re-ejecución fuera del manifiesto, idéntico en S0, S2 y S3): «S0 right-shift cannot
  start any of 60 pending actions (first action: J0 MOVE 2) and no future event remains; not certified as a
  deadlock», con 1 de 6 trabajos completado. S3 adoptó 18 reoptimizaciones residuales (todas resueltas por
  CP-SAT) antes de esa parada: la reoptimización con asignación fija (P13-T07g) solo retemporiza y no rompe el
  ciclo de docks del plan canónico (P13-T07d2-NF1). S1 no completa en 120 s de pared (TIMEOUT en las 40
  ejecuciones de demos). Por eso H1 queda INCONCLUSIVE: no hay ninguna realización comparable.
- **(c) Coste de S3 en `expanded`.** ≈ 10–14 min de pared por ejecución con 6 procesos para terminar en
  UNKNOWN; agota prácticamente el cupo de 20 llamadas (19,1–19,4 replanificaciones de media) antes de la parada.
- **(d) En `portable_cell` S3 no mejora a S0/S2** (mismo makespan en las 18 realizaciones) y S1 obtiene
  makespan menor o igual en todas; observación fuera del alcance de H1.

Ninguna afirmación de optimalidad: los makespan son de ejecuciones simuladas FEASIBLE.
