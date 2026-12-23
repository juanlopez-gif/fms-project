# Línea base P15: resumen por caso (instancia × presupuesto)

Generado por `tools/p15_baseline/summarize.py` a partir de `runs.jsonl`. Las tres magnitudes (primer plan válido, mejor plan, cota) van en columnas separadas y no se combinan. «Mejor» significa mejor plan encontrado, no demostrado.

## Primer plan válido — PARED (no reproducible)

| instancia | presupuesto_s | ejecuciones | executable | estados | primer_valido_pared_s (mediana) |
|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 3 | 3 | FEASIBLE=3 | 0.169 |
| instances/benchmarks/route_templates_d05.json | 300 | 3 | 3 | FEASIBLE=3 | 0.158 |
| instances/benchmarks/route_templates_d05.json | 1800 | 3 | 3 | FEASIBLE=3 | 0.170 |
| instances/demo/alvik_bottleneck.yaml | 30 | 3 | 3 | FEASIBLE=3 | 0.208 |
| instances/demo/alvik_bottleneck.yaml | 300 | 3 | 3 | FEASIBLE=3 | 0.301 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 0.359 |
| instances/demo/cell_d05.yaml | 30 | 3 | 3 | FEASIBLE=3 | 1.589 |
| instances/demo/cell_d05.yaml | 300 | 3 | 3 | FEASIBLE=3 | 1.525 |
| instances/demo/cell_d05.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 2.065 |
| instances/demo/expanded_d05.yaml | 30 | 3 | 3 | FEASIBLE=3 | 5.305 |
| instances/demo/expanded_d05.yaml | 300 | 3 | 3 | FEASIBLE=3 | 5.319 |
| instances/demo/expanded_d05.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 6.286 |
| instances/perturbations/portable_cell_d05.json | 30 | 3 | 3 | FEASIBLE=3 | 0.097 |
| instances/perturbations/portable_cell_d05.json | 300 | 3 | 3 | FEASIBLE=3 | 0.097 |
| instances/perturbations/portable_cell_d05.json | 1800 | 3 | 3 | FEASIBLE=3 | 0.141 |
| instances/stress/two_alviks_high_load.yaml | 30 | 3 | 3 | FEASIBLE=3 | 6.542 |
| instances/stress/two_alviks_high_load.yaml | 300 | 3 | 3 | FEASIBLE=3 | 9.031 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 11.735 |
| instances/tiny/p1_alternatives.yaml | 30 | 3 | 0 | ERROR=3 | - |
| instances/tiny/p1_alternatives.yaml | 300 | 3 | 0 | ERROR=3 | - |
| instances/tiny/p1_alternatives.yaml | 1800 | 3 | 0 | ERROR=3 | - |
| instances/tiny/p2_competing.yaml | 30 | 3 | 3 | FEASIBLE=3 | 0.277 |
| instances/tiny/p2_competing.yaml | 300 | 3 | 3 | FEASIBLE=3 | 0.276 |
| instances/tiny/p2_competing.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 0.292 |

## Mejor plan encontrado (makespan)

| instancia | presupuesto_s | mejor | mediana | peor |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 24 | 24.000 | 24 |
| instances/benchmarks/route_templates_d05.json | 300 | 24 | 24.000 | 24 |
| instances/benchmarks/route_templates_d05.json | 1800 | 24 | 24.000 | 24 |
| instances/demo/alvik_bottleneck.yaml | 30 | 197 | 197.000 | 199 |
| instances/demo/alvik_bottleneck.yaml | 300 | 197 | 197.000 | 199 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 197 | 197.000 | 199 |
| instances/demo/cell_d05.yaml | 30 | 153 | 157.000 | 157 |
| instances/demo/cell_d05.yaml | 300 | 150 | 154.000 | 154 |
| instances/demo/cell_d05.yaml | 1800 | 150 | 154.000 | 154 |
| instances/demo/expanded_d05.yaml | 30 | 284 | 284.000 | 284 |
| instances/demo/expanded_d05.yaml | 300 | 281 | 281.000 | 281 |
| instances/demo/expanded_d05.yaml | 1800 | 281 | 281.000 | 281 |
| instances/perturbations/portable_cell_d05.json | 30 | 12 | 12.000 | 12 |
| instances/perturbations/portable_cell_d05.json | 300 | 12 | 12.000 | 12 |
| instances/perturbations/portable_cell_d05.json | 1800 | 12 | 12.000 | 12 |
| instances/stress/two_alviks_high_load.yaml | 30 | 1258 | 1261.000 | 1264 |
| instances/stress/two_alviks_high_load.yaml | 300 | 1250 | 1257.000 | 1260 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 1250 | 1257.000 | 1260 |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | - |
| instances/tiny/p2_competing.yaml | 30 | 22 | 22.000 | 22 |
| instances/tiny/p2_competing.yaml | 300 | 22 | 22.000 | 22 |
| instances/tiny/p2_competing.yaml | 1800 | 22 | 22.000 | 22 |

## Cota y brecha (gap_best = (mejor − cota)/mejor, con la cota nombrada)

| instancia | presupuesto_s | cota | método de la cota | gap_best |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 18 | cp_sat_free_assignment_timing_relaxation | 0.2500 |
| instances/benchmarks/route_templates_d05.json | 300 | 18 | cp_sat_free_assignment_timing_relaxation | 0.2500 |
| instances/benchmarks/route_templates_d05.json | 1800 | 18 | cp_sat_free_assignment_timing_relaxation | 0.2500 |
| instances/demo/alvik_bottleneck.yaml | 30 | 36 | cp_sat_free_assignment_timing_relaxation | 0.8173 |
| instances/demo/alvik_bottleneck.yaml | 300 | 36 | cp_sat_free_assignment_timing_relaxation | 0.8173 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 36 | cp_sat_free_assignment_timing_relaxation | 0.8173 |
| instances/demo/cell_d05.yaml | 30 | 51 | cp_sat_free_assignment_timing_relaxation | 0.6667 |
| instances/demo/cell_d05.yaml | 300 | 51 | cp_sat_free_assignment_timing_relaxation | 0.6600 |
| instances/demo/cell_d05.yaml | 1800 | 51 | cp_sat_free_assignment_timing_relaxation | 0.6600 |
| instances/demo/expanded_d05.yaml | 30 | 74 | cp_sat_free_assignment_timing_relaxation | 0.7394 |
| instances/demo/expanded_d05.yaml | 300 | 74 | cp_sat_free_assignment_timing_relaxation | 0.7367 |
| instances/demo/expanded_d05.yaml | 1800 | 74 | cp_sat_free_assignment_timing_relaxation | 0.7367 |
| instances/perturbations/portable_cell_d05.json | 30 | 10 | cp_sat_free_assignment_timing_relaxation | 0.1667 |
| instances/perturbations/portable_cell_d05.json | 300 | 10 | cp_sat_free_assignment_timing_relaxation | 0.1667 |
| instances/perturbations/portable_cell_d05.json | 1800 | 10 | cp_sat_free_assignment_timing_relaxation | 0.1667 |
| instances/stress/two_alviks_high_load.yaml | 30 | 186 | cp_sat_free_assignment_timing_relaxation | 0.8521 |
| instances/stress/two_alviks_high_load.yaml | 300 | 186 | cp_sat_free_assignment_timing_relaxation | 0.8512 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 186 | cp_sat_free_assignment_timing_relaxation | 0.8512 |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | - |
| instances/tiny/p2_competing.yaml | 30 | 21 | cp_sat_free_assignment_timing_relaxation | 0.0455 |
| instances/tiny/p2_competing.yaml | 300 | 21 | cp_sat_free_assignment_timing_relaxation | 0.0455 |
| instances/tiny/p2_competing.yaml | 1800 | 21 | cp_sat_free_assignment_timing_relaxation | 0.0455 |

## Consumo determinista (reproducible) y memoria

| instancia | presupuesto_s | budget_used_units (mediana) | budget_limit_units | peak_rss_kib (máx.) |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 6460.000 | 115500 | 124748 |
| instances/benchmarks/route_templates_d05.json | 300 | 6460.000 | 1155000 | 124576 |
| instances/benchmarks/route_templates_d05.json | 1800 | 6460.000 | 6930000 | 163448 |
| instances/demo/alvik_bottleneck.yaml | 30 | 42708.000 | 115500 | 128828 |
| instances/demo/alvik_bottleneck.yaml | 300 | 42708.000 | 1155000 | 128788 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 42708.000 | 6930000 | 153984 |
| instances/demo/cell_d05.yaml | 30 | 114139.000 | 115500 | 167436 |
| instances/demo/cell_d05.yaml | 300 | 237636.000 | 1155000 | 189000 |
| instances/demo/cell_d05.yaml | 1800 | 237636.000 | 6930000 | 188820 |
| instances/demo/expanded_d05.yaml | 30 | 115916.000 | 115500 | 178000 |
| instances/demo/expanded_d05.yaml | 300 | 952250.000 | 1155000 | 239312 |
| instances/demo/expanded_d05.yaml | 1800 | 952250.000 | 6930000 | 240244 |
| instances/perturbations/portable_cell_d05.json | 30 | 693.000 | 115500 | 123652 |
| instances/perturbations/portable_cell_d05.json | 300 | 693.000 | 1155000 | 123548 |
| instances/perturbations/portable_cell_d05.json | 1800 | 693.000 | 6930000 | 163448 |
| instances/stress/two_alviks_high_load.yaml | 30 | 114791.000 | 115500 | 215612 |
| instances/stress/two_alviks_high_load.yaml | 300 | 1154219.000 | 1155000 | 247548 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 1558243.000 | 6930000 | 276924 |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | 110564 |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | 110612 |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | 163448 |
| instances/tiny/p2_competing.yaml | 30 | 9688.000 | 115500 | 125788 |
| instances/tiny/p2_competing.yaml | 300 | 9688.000 | 1155000 | 125856 |
| instances/tiny/p2_competing.yaml | 1800 | 9688.000 | 6930000 | 163448 |

Las curvas de mejora (PARED, no reproducibles) están en `curves.csv`.
