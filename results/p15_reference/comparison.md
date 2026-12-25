# Comparación referencia compacta frente a línea base (P15-T09c)

Una fila por caso (instancia × presupuesto de pared en segundos). Plan, cota y coste van en
columnas separadas y no se combinan. Plan: menor makespan es mejor. Cota: mayor es mejor.

Las cotas de la referencia son la cota dual que informa CP-SAT del modelo conjunto, SIN certificado
verificable con verify-bound: la comparación de cotas es numérica y descriptiva, no una cota demostrada.
El primer plan válido es tiempo de PARED (no reproducible). Los estados se publican tal cual.

## Plan (makespan_best)

| instance_path | budget_seconds | baseline_status_counts | reference_status_counts | baseline_makespan_best | reference_makespan_best | plan_verdict |
|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | FEASIBLE=3 | FEASIBLE=3 | 24 | 35 | REFERENCE_WORSE |
| instances/benchmarks/route_templates_d05.json | 300 | FEASIBLE=3 | OPTIMAL=3 | 24 | 24 | EQUAL |
| instances/benchmarks/route_templates_d05.json | 1800 | FEASIBLE=3 | OPTIMAL=3 | 24 | 24 | EQUAL |
| instances/demo/alvik_bottleneck.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 197 | - | REFERENCE_NO_PLAN |
| instances/demo/alvik_bottleneck.yaml | 300 | FEASIBLE=3 | MEMOUT=3 | 197 | - | REFERENCE_NO_PLAN |
| instances/demo/alvik_bottleneck.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 197 | - | REFERENCE_NO_PLAN |
| instances/demo/cell_d05.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 153 | - | REFERENCE_NO_PLAN |
| instances/demo/cell_d05.yaml | 300 | FEASIBLE=3 | UNKNOWN=3 | 150 | - | REFERENCE_NO_PLAN |
| instances/demo/cell_d05.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 150 | - | REFERENCE_NO_PLAN |
| instances/demo/expanded_d05.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 284 | - | REFERENCE_NO_PLAN |
| instances/demo/expanded_d05.yaml | 300 | FEASIBLE=3 | MEMOUT=3 | 281 | - | REFERENCE_NO_PLAN |
| instances/demo/expanded_d05.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 281 | - | REFERENCE_NO_PLAN |
| instances/perturbations/portable_cell_d05.json | 30 | FEASIBLE=3 | UNKNOWN=3 | 12 | - | REFERENCE_NO_PLAN |
| instances/perturbations/portable_cell_d05.json | 300 | FEASIBLE=3 | OPTIMAL=3 | 12 | 12 | EQUAL |
| instances/perturbations/portable_cell_d05.json | 1800 | FEASIBLE=3 | OPTIMAL=3 | 12 | 12 | EQUAL |
| instances/stress/two_alviks_high_load.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 1258 | - | REFERENCE_NO_PLAN |
| instances/stress/two_alviks_high_load.yaml | 300 | FEASIBLE=3 | MEMOUT=3 | 1250 | - | REFERENCE_NO_PLAN |
| instances/stress/two_alviks_high_load.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 1250 | - | REFERENCE_NO_PLAN |
| instances/tiny/p1_alternatives.yaml | 30 | ERROR=3 | MODEL_INVALID=3 | - | - | NO_PLAN_BOTH |
| instances/tiny/p1_alternatives.yaml | 300 | ERROR=3 | MODEL_INVALID=3 | - | - | NO_PLAN_BOTH |
| instances/tiny/p1_alternatives.yaml | 1800 | ERROR=3 | MODEL_INVALID=3 | - | - | NO_PLAN_BOTH |
| instances/tiny/p2_competing.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 22 | - | REFERENCE_NO_PLAN |
| instances/tiny/p2_competing.yaml | 300 | FEASIBLE=3 | UNKNOWN=3 | 22 | - | REFERENCE_NO_PLAN |
| instances/tiny/p2_competing.yaml | 1800 | FEASIBLE=3 | OPTIMAL=3 | 22 | 22 | EQUAL |

## Cota (best_bound)

| instance_path | budget_seconds | baseline_best_bound | baseline_bound_method | reference_best_bound | reference_bound_method | bound_verdict |
|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 18 | cp_sat_free_assignment_timing_relaxation | 24 | cp_sat_joint | REFERENCE_BETTER |
| instances/benchmarks/route_templates_d05.json | 300 | 18 | cp_sat_free_assignment_timing_relaxation | 24 | cp_sat_joint | REFERENCE_BETTER |
| instances/benchmarks/route_templates_d05.json | 1800 | 18 | cp_sat_free_assignment_timing_relaxation | 24 | cp_sat_joint | REFERENCE_BETTER |
| instances/demo/alvik_bottleneck.yaml | 30 | 36 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/alvik_bottleneck.yaml | 300 | 36 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/alvik_bottleneck.yaml | 1800 | 36 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/cell_d05.yaml | 30 | 51 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/cell_d05.yaml | 300 | 51 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/cell_d05.yaml | 1800 | 51 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/expanded_d05.yaml | 30 | 74 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/expanded_d05.yaml | 300 | 74 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/demo/expanded_d05.yaml | 1800 | 74 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/perturbations/portable_cell_d05.json | 30 | 10 | cp_sat_free_assignment_timing_relaxation | 0 | cp_sat_joint | REFERENCE_WORSE |
| instances/perturbations/portable_cell_d05.json | 300 | 10 | cp_sat_free_assignment_timing_relaxation | 12 | cp_sat_joint | REFERENCE_BETTER |
| instances/perturbations/portable_cell_d05.json | 1800 | 10 | cp_sat_free_assignment_timing_relaxation | 12 | cp_sat_joint | REFERENCE_BETTER |
| instances/stress/two_alviks_high_load.yaml | 30 | 186 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/stress/two_alviks_high_load.yaml | 300 | 186 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/stress/two_alviks_high_load.yaml | 1800 | 186 | cp_sat_free_assignment_timing_relaxation | - | - | REFERENCE_NO_BOUND |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | - | - | NO_BOUND_BOTH |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | - | - | NO_BOUND_BOTH |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | - | - | NO_BOUND_BOTH |
| instances/tiny/p2_competing.yaml | 30 | 21 | cp_sat_free_assignment_timing_relaxation | 0 | cp_sat_joint | REFERENCE_WORSE |
| instances/tiny/p2_competing.yaml | 300 | 21 | cp_sat_free_assignment_timing_relaxation | 19 | cp_sat_joint | REFERENCE_WORSE |
| instances/tiny/p2_competing.yaml | 1800 | 21 | cp_sat_free_assignment_timing_relaxation | 22 | cp_sat_joint | REFERENCE_BETTER |

## Coste (primer plan válido: PARED, no reproducible; memoria máxima en KiB)

| instance_path | budget_seconds | baseline_first_valid_wall_seconds_median | reference_first_valid_wall_seconds_median | baseline_peak_rss_kib_max | reference_peak_rss_kib_max |
|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 0.169 | 17.114 | 124748 | 172384 |
| instances/benchmarks/route_templates_d05.json | 300 | 0.158 | 13.347 | 124576 | 173300 |
| instances/benchmarks/route_templates_d05.json | 1800 | 0.170 | 13.719 | 163448 | 172576 |
| instances/demo/alvik_bottleneck.yaml | 30 | 0.208 | - | 128828 | 2653036 |
| instances/demo/alvik_bottleneck.yaml | 300 | 0.301 | - | 128788 | 5260252 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 0.359 | - | 153984 | 5270324 |
| instances/demo/cell_d05.yaml | 30 | 1.589 | - | 167436 | 2335460 |
| instances/demo/cell_d05.yaml | 300 | 1.525 | - | 189000 | 4426876 |
| instances/demo/cell_d05.yaml | 1800 | 2.065 | - | 188820 | 5247384 |
| instances/demo/expanded_d05.yaml | 30 | 5.305 | - | 178000 | 2465796 |
| instances/demo/expanded_d05.yaml | 300 | 5.319 | - | 239312 | 5249308 |
| instances/demo/expanded_d05.yaml | 1800 | 6.286 | - | 240244 | 5248932 |
| instances/perturbations/portable_cell_d05.json | 30 | 0.097 | - | 123652 | 462444 |
| instances/perturbations/portable_cell_d05.json | 300 | 0.097 | 32.552 | 123548 | 682196 |
| instances/perturbations/portable_cell_d05.json | 1800 | 0.141 | 32.846 | 163448 | 682284 |
| instances/stress/two_alviks_high_load.yaml | 30 | 6.542 | - | 215612 | 2671980 |
| instances/stress/two_alviks_high_load.yaml | 300 | 9.031 | - | 247548 | 5254480 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 11.735 | - | 276924 | 5254048 |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | 110564 | 105748 |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | 110612 | 105724 |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | 163448 | 105636 |
| instances/tiny/p2_competing.yaml | 30 | 0.277 | - | 125788 | 1026332 |
| instances/tiny/p2_competing.yaml | 300 | 0.276 | - | 125856 | 1557400 |
| instances/tiny/p2_competing.yaml | 1800 | 0.292 | 197.223 | 163448 | 1839484 |
