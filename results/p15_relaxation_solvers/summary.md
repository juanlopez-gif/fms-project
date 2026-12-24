# P15-T08 — Relajación de asignación: CP-SAT, SCIP y HiGHS

Generado por `tools/p15_relaxation_solvers/report.py` a partir de `runs.jsonl` (determinista).
OPTIMAL es el óptimo de la RELAJACIÓN, no un óptimo del FMS (INV-011). «Certificado» = OPTIMAL e igual
a la cota T07 de la familia (cubierto por `fms verify-bound`); un valor no certificado no es una cota
publicada ni entra en un gap.

Filas: 648. Presupuestos (s): 30, 300, 1800. Semillas: 0, 1, 2.

## Calidad de la cota por instancia y familia

Valor = objective_ticks [best_bound_ticks] (estados) sobre todos los presupuestos y semillas de cada solver.

| Instancia | Familia | Cota T07 | CP_SAT | SCIP | HIGHS | ¿Supera T07? | Certificado |
|---|---|---|---|---|---|---|---|
| `instances/benchmarks/route_templates_d05.json` | machine_load | 12 | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | no | sí |
| `instances/benchmarks/route_templates_d05.json` | vehicle_load | 10 | 10 [10] (OPTIMAL×9) | 10 [10] (OPTIMAL×9) | 10 [10] (OPTIMAL×9) | no | sí |
| `instances/benchmarks/route_templates_d05.json` | dock_load | 6 | 6 [6] (OPTIMAL×9) | 6 [6] (OPTIMAL×9) | 6 [6] (OPTIMAL×9) | no | sí |
| `instances/demo/alvik_bottleneck.yaml` | machine_load | 12 | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | no | sí |
| `instances/demo/alvik_bottleneck.yaml` | vehicle_load | 16 | 16 [16] (OPTIMAL×9) | 16 [16] (OPTIMAL×9) | 16 [16] (OPTIMAL×9) | no | sí |
| `instances/demo/alvik_bottleneck.yaml` | dock_load | 4 | 4 [4] (OPTIMAL×9) | 4 [4] (OPTIMAL×9) | 4 [4] (OPTIMAL×9) | no | sí |
| `instances/demo/cell_d05.yaml` | machine_load | 42 | 42 [42] (OPTIMAL×9) | 42 [42] (OPTIMAL×9) | 42 [42] (OPTIMAL×9) | no | sí |
| `instances/demo/cell_d05.yaml` | vehicle_load | 10 | 10 [10] (OPTIMAL×9) | 10 [10] (OPTIMAL×9) | 10 [10] (OPTIMAL×9) | no | sí |
| `instances/demo/cell_d05.yaml` | dock_load | 12 | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | no | sí |
| `instances/demo/expanded_d05.yaml` | machine_load | 50 | 50 [50] (OPTIMAL×9) | 50 [50] (OPTIMAL×9) | 50 [50] (OPTIMAL×9) | no | sí |
| `instances/demo/expanded_d05.yaml` | vehicle_load | 12 | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | no | sí |
| `instances/demo/expanded_d05.yaml` | dock_load | 12 | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | no | sí |
| `instances/perturbations/portable_cell_d05.json` | machine_load | 4 | 4 [4] (OPTIMAL×9) | 4 [4] (OPTIMAL×9) | 4 [4] (OPTIMAL×9) | no | sí |
| `instances/perturbations/portable_cell_d05.json` | vehicle_load | 4 | 4 [4] (OPTIMAL×9) | 4 [4] (OPTIMAL×9) | 4 [4] (OPTIMAL×9) | no | sí |
| `instances/perturbations/portable_cell_d05.json` | dock_load | 2 | 2 [2] (OPTIMAL×9) | 2 [2] (OPTIMAL×9) | 2 [2] (OPTIMAL×9) | no | sí |
| `instances/stress/two_alviks_high_load.yaml` | machine_load | 160 | 160 [160] (OPTIMAL×9) | 160 [160] (OPTIMAL×9) | 160 [160] (OPTIMAL×9) | no | sí |
| `instances/stress/two_alviks_high_load.yaml` | vehicle_load | 104 | 104 [104] (OPTIMAL×9) | 104 [104] (OPTIMAL×9) | 104 [104] (OPTIMAL×9) | no | sí |
| `instances/stress/two_alviks_high_load.yaml` | dock_load | 32 | 32 [32] (OPTIMAL×9) | 32 [32] (OPTIMAL×9) | 32 [32] (OPTIMAL×9) | no | sí |
| `instances/tiny/p1_alternatives.yaml` | machine_load | — | — [—] (UNSUPPORTED×9) | — [—] (UNSUPPORTED×9) | — [—] (UNSUPPORTED×9) | no | no |
| `instances/tiny/p1_alternatives.yaml` | vehicle_load | — | — [—] (UNSUPPORTED×9) | — [—] (UNSUPPORTED×9) | — [—] (UNSUPPORTED×9) | no | no |
| `instances/tiny/p1_alternatives.yaml` | dock_load | — | — [—] (UNSUPPORTED×9) | — [—] (UNSUPPORTED×9) | — [—] (UNSUPPORTED×9) | no | no |
| `instances/tiny/p2_competing.yaml` | machine_load | 15 | 15 [15] (OPTIMAL×9) | 15 [15] (OPTIMAL×9) | 15 [15] (OPTIMAL×9) | no | sí |
| `instances/tiny/p2_competing.yaml` | vehicle_load | 12 | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | 12 [12] (OPTIMAL×9) | no | sí |
| `instances/tiny/p2_competing.yaml` | dock_load | 6 | 6 [6] (OPTIMAL×9) | 6 [6] (OPTIMAL×9) | 6 [6] (OPTIMAL×9) | no | sí |

## Estados por solver y presupuesto

| Solver | Presupuesto (s) | Filas | OPTIMAL | FEASIBLE | UNKNOWN | UNSUPPORTED | otros |
|---|---|---|---|---|---|---|---|
| CP_SAT | 30 | 72 | 63 | 0 | 0 | 9 | 0 |
| CP_SAT | 300 | 72 | 63 | 0 | 0 | 9 | 0 |
| CP_SAT | 1800 | 72 | 63 | 0 | 0 | 9 | 0 |
| SCIP | 30 | 72 | 63 | 0 | 0 | 9 | 0 |
| SCIP | 300 | 72 | 63 | 0 | 0 | 9 | 0 |
| SCIP | 1800 | 72 | 63 | 0 | 0 | 9 | 0 |
| HIGHS | 30 | 72 | 63 | 0 | 0 | 9 | 0 |
| HIGHS | 300 | 72 | 63 | 0 | 0 | 9 | 0 |
| HIGHS | 1800 | 72 | 63 | 0 | 0 | 9 | 0 |

## Tiempo por solver y presupuesto (telemetría de pared, no reproducible)

Mediana y máximo de wall_seconds de las filas resueltas (sin UNSUPPORTED), redondeados a 3 decimales.

| Solver | Presupuesto (s) | Resoluciones | Mediana (s) | Máximo (s) |
|---|---|---|---|---|
| CP_SAT | 30 | 63 | 0.001 | 0.385 |
| CP_SAT | 300 | 63 | 0.001 | 0.376 |
| CP_SAT | 1800 | 63 | 0.002 | 0.023 |
| SCIP | 30 | 63 | 0.005 | 0.038 |
| SCIP | 300 | 63 | 0.006 | 0.037 |
| SCIP | 1800 | 63 | 0.006 | 0.036 |
| HIGHS | 30 | 63 | 0.001 | 0.032 |
| HIGHS | 300 | 63 | 0.002 | 0.032 |
| HIGHS | 1800 | 63 | 0.001 | 0.032 |

## Procedencia

- commit: 4ac31aff53a50b934f73b47edd888949fb5e5b72
- ortools_version: 9.15.6755
- lock_sha256: 52d1a2ba4fd7dd590623a3055dd1b6f0c2e285fdf38f455cdc789efc4d5e4efb
- seed_applied por solver: CP_SAT=[True]; SCIP=[True]; HIGHS=[True]
