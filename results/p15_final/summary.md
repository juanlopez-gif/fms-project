# Línea base P15: resumen por caso (instancia × presupuesto)

Generado por `tools/p15_baseline/summarize.py` a partir de `runs.jsonl`. Las tres magnitudes (primer plan válido, mejor plan, cota) van en columnas separadas y no se combinan. «Mejor» significa mejor plan encontrado, no demostrado.

## Primer plan válido — PARED (no reproducible)

| instancia | presupuesto_s | ejecuciones | executable | estados | primer_valido_pared_s (mediana) |
|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 3 | 3 | FEASIBLE=3 | 0.137 |
| instances/benchmarks/route_templates_d05.json | 300 | 3 | 3 | FEASIBLE=3 | 0.137 |
| instances/benchmarks/route_templates_d05.json | 1800 | 3 | 3 | FEASIBLE=3 | 0.202 |
| instances/demo/alvik_bottleneck.yaml | 30 | 3 | 3 | FEASIBLE=3 | 0.159 |
| instances/demo/alvik_bottleneck.yaml | 300 | 3 | 3 | FEASIBLE=3 | 0.247 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 0.338 |
| instances/demo/cell_d05.yaml | 30 | 3 | 3 | FEASIBLE=3 | 1.375 |
| instances/demo/cell_d05.yaml | 300 | 3 | 3 | FEASIBLE=3 | 1.330 |
| instances/demo/cell_d05.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 1.951 |
| instances/demo/expanded_d05.yaml | 30 | 3 | 3 | FEASIBLE=3 | 4.404 |
| instances/demo/expanded_d05.yaml | 300 | 3 | 3 | FEASIBLE=3 | 4.392 |
| instances/demo/expanded_d05.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 5.651 |
| instances/perturbations/portable_cell_d05.json | 30 | 3 | 3 | FEASIBLE=3 | 0.090 |
| instances/perturbations/portable_cell_d05.json | 300 | 3 | 3 | FEASIBLE=3 | 0.088 |
| instances/perturbations/portable_cell_d05.json | 1800 | 3 | 3 | FEASIBLE=3 | 0.123 |
| instances/stress/two_alviks_high_load.yaml | 30 | 3 | 3 | FEASIBLE=3 | 5.609 |
| instances/stress/two_alviks_high_load.yaml | 300 | 3 | 3 | FEASIBLE=3 | 6.614 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 8.279 |
| instances/tiny/p1_alternatives.yaml | 30 | 3 | 0 | ERROR=3 | - |
| instances/tiny/p1_alternatives.yaml | 300 | 3 | 0 | ERROR=3 | - |
| instances/tiny/p1_alternatives.yaml | 1800 | 3 | 0 | ERROR=3 | - |
| instances/tiny/p2_competing.yaml | 30 | 3 | 3 | FEASIBLE=3 | 0.231 |
| instances/tiny/p2_competing.yaml | 300 | 3 | 3 | FEASIBLE=3 | 0.223 |
| instances/tiny/p2_competing.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 0.285 |

## Mejor plan encontrado (makespan)

| instancia | presupuesto_s | mejor | mediana | peor |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 24 | 24.000 | 24 |
| instances/benchmarks/route_templates_d05.json | 300 | 24 | 24.000 | 24 |
| instances/benchmarks/route_templates_d05.json | 1800 | 24 | 24.000 | 24 |
| instances/demo/alvik_bottleneck.yaml | 30 | 197 | 197.000 | 199 |
| instances/demo/alvik_bottleneck.yaml | 300 | 197 | 197.000 | 199 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 197 | 197.000 | 199 |
| instances/demo/cell_d05.yaml | 30 | 152 | 154.000 | 154 |
| instances/demo/cell_d05.yaml | 300 | 150 | 154.000 | 154 |
| instances/demo/cell_d05.yaml | 1800 | 150 | 154.000 | 154 |
| instances/demo/expanded_d05.yaml | 30 | 284 | 284.000 | 284 |
| instances/demo/expanded_d05.yaml | 300 | 281 | 281.000 | 281 |
| instances/demo/expanded_d05.yaml | 1800 | 281 | 281.000 | 281 |
| instances/perturbations/portable_cell_d05.json | 30 | 12 | 12.000 | 12 |
| instances/perturbations/portable_cell_d05.json | 300 | 12 | 12.000 | 12 |
| instances/perturbations/portable_cell_d05.json | 1800 | 12 | 12.000 | 12 |
| instances/stress/two_alviks_high_load.yaml | 30 | 1258 | 1263.000 | 1281 |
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
| instances/benchmarks/route_templates_d05.json | 30 | 16 | machine_window | 0.3333 |
| instances/benchmarks/route_templates_d05.json | 300 | 16 | machine_window | 0.3333 |
| instances/benchmarks/route_templates_d05.json | 1800 | 16 | machine_window | 0.3333 |
| instances/demo/alvik_bottleneck.yaml | 30 | 28 | job_chain | 0.8579 |
| instances/demo/alvik_bottleneck.yaml | 300 | 28 | job_chain | 0.8579 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 28 | job_chain | 0.8579 |
| instances/demo/cell_d05.yaml | 30 | 48 | machine_window | 0.6842 |
| instances/demo/cell_d05.yaml | 300 | 48 | machine_window | 0.6800 |
| instances/demo/cell_d05.yaml | 1800 | 48 | machine_window | 0.6800 |
| instances/demo/expanded_d05.yaml | 30 | 70 | machine_window | 0.7535 |
| instances/demo/expanded_d05.yaml | 300 | 70 | machine_window | 0.7509 |
| instances/demo/expanded_d05.yaml | 1800 | 70 | machine_window | 0.7509 |
| instances/perturbations/portable_cell_d05.json | 30 | 8 | job_chain | 0.3333 |
| instances/perturbations/portable_cell_d05.json | 300 | 8 | job_chain | 0.3333 |
| instances/perturbations/portable_cell_d05.json | 1800 | 8 | job_chain | 0.3333 |
| instances/stress/two_alviks_high_load.yaml | 30 | 182 | machine_window | 0.8553 |
| instances/stress/two_alviks_high_load.yaml | 300 | 182 | machine_window | 0.8544 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 182 | machine_window | 0.8544 |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | - |
| instances/tiny/p2_competing.yaml | 30 | 19 | machine_window | 0.1364 |
| instances/tiny/p2_competing.yaml | 300 | 19 | machine_window | 0.1364 |
| instances/tiny/p2_competing.yaml | 1800 | 19 | machine_window | 0.1364 |

## Consumo determinista (reproducible) y memoria

| instancia | presupuesto_s | budget_used_units (mediana) | budget_limit_units | peak_rss_kib (máx.) |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 6460.000 | 202582 | 121288 |
| instances/benchmarks/route_templates_d05.json | 300 | 6460.000 | 2306332 | 121372 |
| instances/benchmarks/route_templates_d05.json | 1800 | 6460.000 | 13993832 | 163932 |
| instances/demo/alvik_bottleneck.yaml | 30 | 42708.000 | 182166 | 125380 |
| instances/demo/alvik_bottleneck.yaml | 300 | 42708.000 | 2094664 | 125252 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 42708.000 | 12719663 | 152872 |
| instances/demo/cell_d05.yaml | 30 | 124635.000 | 127721 | 162224 |
| instances/demo/cell_d05.yaml | 300 | 237636.000 | 1530221 | 184116 |
| instances/demo/cell_d05.yaml | 1800 | 237636.000 | 9321884 | 183872 |
| instances/demo/expanded_d05.yaml | 30 | 70298.000 | 70290 | 163976 |
| instances/demo/expanded_d05.yaml | 300 | 900936.000 | 934846 | 234432 |
| instances/demo/expanded_d05.yaml | 1800 | 952250.000 | 5737930 | 236452 |
| instances/perturbations/portable_cell_d05.json | 30 | 693.000 | 227535 | 119980 |
| instances/perturbations/portable_cell_d05.json | 300 | 693.000 | 2565035 | 120144 |
| instances/perturbations/portable_cell_d05.json | 1800 | 693.000 | 15551146 | 163932 |
| instances/stress/two_alviks_high_load.yaml | 30 | 30862.000 | 30229 | 213316 |
| instances/stress/two_alviks_high_load.yaml | 300 | 519526.000 | 519470 | 216908 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 1558243.000 | 3237493 | 274228 |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | 103536 |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | 103684 |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | 163932 |
| instances/tiny/p2_competing.yaml | 30 | 9688.000 | 195338 | 122692 |
| instances/tiny/p2_competing.yaml | 300 | 9688.000 | 2231224 | 122564 |
| instances/tiny/p2_competing.yaml | 1800 | 9688.000 | 13541710 | 163932 |

Las curvas de mejora (PARED, no reproducibles) están en `curves.csv`.
