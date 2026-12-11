# results/p13_evaluation — evaluación emparejada S0–S3 (P13-T08)

`manifest.json` (esquema `p13-evaluation-v1`) contiene las 240 ejecuciones del diseño congelado de P13-T08,
su procedencia (commit medido `83d5453f4da61441302ebf7d4b262f603143b8d2`, sha256 del driver y de
`requirements.lock`, OR-Tools 9.15.6755, Python 3.12.3, sha256 de cada instancia, `config_sha256` de cada
ejecución), el resumen por instancia y perfil y el conteo de H1. Los estados se registran tal cual
(`UNKNOWN` y `TIMEOUT` no se leen como `INFEASIBLE`). No se versionan trazas ni recibos completos: cada
ejecución queda identificada por su `run_digest` (sha256 canónico de estado, executable, métricas y eventos).

Planes nominales (`fms solve --profile spatial-portfolio --portfolio-strategy portfolio`):

| Instancia | Estado | Makespan | nominal_schedule_digest |
|---|---|---|---|
| cell | FEASIBLE | 144 | `77d733a1fc8b…` |
| expanded | FEASIBLE | 277 | `fbe29e0f1b6a…` |
| portable_cell | FEASIBLE | 12 | `acc80c682d0a…` |

### Estados finales por estrategia (repeat=1, 9 semillas por celda)

| Instancia | Perfil | S0 | S1 | S2 | S3 |
|---|---|---|---|---|---|
| cell | delay_high | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| cell | delay_low | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| expanded | delay_high | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| expanded | delay_low | UNKNOWN 9 | TIMEOUT 9 | UNKNOWN 9 | UNKNOWN 9 |
| portable_cell | delay_high | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 |
| portable_cell | delay_low | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 | FEASIBLE 9 |

### Ejecutables (executable) por estrategia y semillas emparejadas (las 4 executable)

| Instancia | Perfil | S0 | S1 | S2 | S3 | Semillas emparejadas |
|---|---|---|---|---|---|---|
| cell | delay_high | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| cell | delay_low | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| expanded | delay_high | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| expanded | delay_low | 0/9 | 0/9 | 0/9 | 0/9 | ninguna |
| portable_cell | delay_high | 9/9 | 9/9 | 9/9 | 9/9 | [0, 1, 2, 3, 4, 5, 6, 7, 8] |
| portable_cell | delay_low | 9/9 | 9/9 | 9/9 | 9/9 | [0, 1, 2, 3, 4, 5, 6, 7, 8] |

### Makespan y retraso de finalización (suma) emparejados: media / mediana sobre las semillas emparejadas

| Instancia | Perfil | Nominal | S0 makespan | S1 makespan | S2 makespan | S3 makespan | S0 retraso | S1 retraso | S2 retraso | S3 retraso |
|---|---|---|---|---|---|---|---|---|---|---|
| cell | delay_high | 144 | — | — | — | — | — | — | — | — |
| cell | delay_low | 144 | — | — | — | — | — | — | — | — |
| expanded | delay_high | 277 | — | — | — | — | — | — | — | — |
| expanded | delay_low | 277 | — | — | — | — | — | — | — | — |
| portable_cell | delay_high | 12 | 25.778 / 25 | 24.111 / 23 | 25.778 / 25 | 25.778 / 25 | 13.778 / 13 | 12.111 / 11 | 13.778 / 13 | 13.778 / 13 |
| portable_cell | delay_low | 12 | 17.778 / 17 | 17.444 / 17 | 17.778 / 17 | 17.778 / 17 | 5.778 / 5 | 5.444 / 5 | 5.778 / 5 | 5.778 / 5 |

### Tiempo de solver, reconciliaciones, replanificaciones y estabilidad (medias sobre las 9 ejecuciones repeat=1; tiempo de pared informativo)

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

### Reproducibilidad de la semilla 0 (repeat 1 vs 2; null = no aplicable por TIMEOUT o error)

| Instancia | Perfil | S0 | S1 | S2 | S3 |
|---|---|---|---|---|---|
| cell | delay_high | true | null | true | true |
| cell | delay_low | true | null | true | true |
| expanded | delay_high | true | null | true | true |
| expanded | delay_low | true | null | true | true |
| portable_cell | delay_high | true | true | true | true |
| portable_cell | delay_low | true | true | true | true |

### H1

Realizaciones 36 (cell, expanded × 2 perfiles × 9 semillas); comparables (S1 y S3 executable) 0; S3 mejor 0, S1 mejor 0, empates 0. **Veredicto: INCONCLUSIVE**.

`delay_low`: process U[0,2], handling U[0,1], transport U[0,1]; `delay_high`: process U[0,5], handling U[0,2],
transport U[0,3]; `realization_key=job_sequence`; semillas 0..8. Retraso = fin real del `D_sink` de cada
trabajo menos su fin nominal. `—` = no hay semillas emparejadas (no se calcula sobre ejecuciones incompletas).

## Cómo reproducir

Desde la raíz de un clon en el commit medido (sin `state/`):

```sh
~/fms_venv/bin/python tools/p13_evaluation/run_evaluation.py \
    --python ~/fms_venv/bin/python --out results/p13_evaluation \
    --work artifacts/p13_evaluation --jobs 6
```

Coste real de la campaña original: 240 ejecuciones, 6 procesos, 1 h 00 min de pared, ≈ 5,8 h de CPU,
pico de memoria por proceso ≈ 323 MB. Ver `docs/tasks/P13-T08_evaluacion.md`.
