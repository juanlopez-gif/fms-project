# Línea base P15: resumen por caso (instancia × presupuesto)

Generado por `tools/p15_baseline/summarize.py` a partir de `runs.jsonl`. Las tres magnitudes (primer plan válido, mejor plan, cota) van en columnas separadas y no se combinan. «Mejor» significa mejor plan encontrado, no demostrado.

## Primer plan válido — PARED (no reproducible)

| instancia | presupuesto_s | ejecuciones | executable | estados | primer_valido_pared_s (mediana) |
|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 3 | 3 | FEASIBLE=3 | 17.114 |
| instances/benchmarks/route_templates_d05.json | 300 | 3 | 3 | OPTIMAL=3 | 13.347 |
| instances/benchmarks/route_templates_d05.json | 1800 | 3 | 3 | OPTIMAL=3 | 13.719 |
| instances/demo/alvik_bottleneck.yaml | 30 | 3 | 0 | UNKNOWN=3 | - |
| instances/demo/alvik_bottleneck.yaml | 300 | 3 | 0 | MEMOUT=3 | - |
| instances/demo/alvik_bottleneck.yaml | 1800 | 3 | 0 | MEMOUT=3 | - |
| instances/demo/cell_d05.yaml | 30 | 3 | 0 | UNKNOWN=3 | - |
| instances/demo/cell_d05.yaml | 300 | 3 | 0 | UNKNOWN=3 | - |
| instances/demo/cell_d05.yaml | 1800 | 3 | 0 | MEMOUT=3 | - |
| instances/demo/expanded_d05.yaml | 30 | 3 | 0 | UNKNOWN=3 | - |
| instances/demo/expanded_d05.yaml | 300 | 3 | 0 | MEMOUT=3 | - |
| instances/demo/expanded_d05.yaml | 1800 | 3 | 0 | MEMOUT=3 | - |
| instances/perturbations/portable_cell_d05.json | 30 | 3 | 0 | UNKNOWN=3 | - |
| instances/perturbations/portable_cell_d05.json | 300 | 3 | 3 | OPTIMAL=3 | 32.552 |
| instances/perturbations/portable_cell_d05.json | 1800 | 3 | 3 | OPTIMAL=3 | 32.846 |
| instances/stress/two_alviks_high_load.yaml | 30 | 3 | 0 | UNKNOWN=3 | - |
| instances/stress/two_alviks_high_load.yaml | 300 | 3 | 0 | MEMOUT=3 | - |
| instances/stress/two_alviks_high_load.yaml | 1800 | 3 | 0 | MEMOUT=3 | - |
| instances/tiny/p1_alternatives.yaml | 30 | 3 | 0 | MODEL_INVALID=3 | - |
| instances/tiny/p1_alternatives.yaml | 300 | 3 | 0 | MODEL_INVALID=3 | - |
| instances/tiny/p1_alternatives.yaml | 1800 | 3 | 0 | MODEL_INVALID=3 | - |
| instances/tiny/p2_competing.yaml | 30 | 3 | 0 | UNKNOWN=3 | - |
| instances/tiny/p2_competing.yaml | 300 | 3 | 0 | UNKNOWN=3 | - |
| instances/tiny/p2_competing.yaml | 1800 | 3 | 3 | OPTIMAL=3 | 197.223 |

## Mejor plan encontrado (makespan)

| instancia | presupuesto_s | mejor | mediana | peor |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 35 | 35.000 | 35 |
| instances/benchmarks/route_templates_d05.json | 300 | 24 | 24.000 | 24 |
| instances/benchmarks/route_templates_d05.json | 1800 | 24 | 24.000 | 24 |
| instances/demo/alvik_bottleneck.yaml | 30 | - | - | - |
| instances/demo/alvik_bottleneck.yaml | 300 | - | - | - |
| instances/demo/alvik_bottleneck.yaml | 1800 | - | - | - |
| instances/demo/cell_d05.yaml | 30 | - | - | - |
| instances/demo/cell_d05.yaml | 300 | - | - | - |
| instances/demo/cell_d05.yaml | 1800 | - | - | - |
| instances/demo/expanded_d05.yaml | 30 | - | - | - |
| instances/demo/expanded_d05.yaml | 300 | - | - | - |
| instances/demo/expanded_d05.yaml | 1800 | - | - | - |
| instances/perturbations/portable_cell_d05.json | 30 | - | - | - |
| instances/perturbations/portable_cell_d05.json | 300 | 12 | 12.000 | 12 |
| instances/perturbations/portable_cell_d05.json | 1800 | 12 | 12.000 | 12 |
| instances/stress/two_alviks_high_load.yaml | 30 | - | - | - |
| instances/stress/two_alviks_high_load.yaml | 300 | - | - | - |
| instances/stress/two_alviks_high_load.yaml | 1800 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | - |
| instances/tiny/p2_competing.yaml | 30 | - | - | - |
| instances/tiny/p2_competing.yaml | 300 | - | - | - |
| instances/tiny/p2_competing.yaml | 1800 | 22 | 22.000 | 22 |

## Cota y brecha (gap_best = (mejor − cota)/mejor, con la cota nombrada)

| instancia | presupuesto_s | cota | método de la cota | gap_best |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 24 | cp_sat_joint | 0.3143 |
| instances/benchmarks/route_templates_d05.json | 300 | 24 | cp_sat_joint | 0.0000 |
| instances/benchmarks/route_templates_d05.json | 1800 | 24 | cp_sat_joint | 0.0000 |
| instances/demo/alvik_bottleneck.yaml | 30 | - | - | - |
| instances/demo/alvik_bottleneck.yaml | 300 | - | - | - |
| instances/demo/alvik_bottleneck.yaml | 1800 | - | - | - |
| instances/demo/cell_d05.yaml | 30 | - | - | - |
| instances/demo/cell_d05.yaml | 300 | - | - | - |
| instances/demo/cell_d05.yaml | 1800 | - | - | - |
| instances/demo/expanded_d05.yaml | 30 | - | - | - |
| instances/demo/expanded_d05.yaml | 300 | - | - | - |
| instances/demo/expanded_d05.yaml | 1800 | - | - | - |
| instances/perturbations/portable_cell_d05.json | 30 | 0 | cp_sat_joint | - |
| instances/perturbations/portable_cell_d05.json | 300 | 12 | cp_sat_joint | 0.0000 |
| instances/perturbations/portable_cell_d05.json | 1800 | 12 | cp_sat_joint | 0.0000 |
| instances/stress/two_alviks_high_load.yaml | 30 | - | - | - |
| instances/stress/two_alviks_high_load.yaml | 300 | - | - | - |
| instances/stress/two_alviks_high_load.yaml | 1800 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | - |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | - |
| instances/tiny/p2_competing.yaml | 30 | 0 | cp_sat_joint | - |
| instances/tiny/p2_competing.yaml | 300 | 19 | cp_sat_joint | - |
| instances/tiny/p2_competing.yaml | 1800 | 22 | cp_sat_joint | 0.0000 |

## Consumo determinista (reproducible) y memoria

| instancia | presupuesto_s | budget_used_units (mediana) | budget_limit_units | peak_rss_kib (máx.) |
|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | - | - | 172384 |
| instances/benchmarks/route_templates_d05.json | 300 | - | - | 173300 |
| instances/benchmarks/route_templates_d05.json | 1800 | - | - | 172576 |
| instances/demo/alvik_bottleneck.yaml | 30 | - | - | 2653036 |
| instances/demo/alvik_bottleneck.yaml | 300 | - | - | 5260252 |
| instances/demo/alvik_bottleneck.yaml | 1800 | - | - | 5270324 |
| instances/demo/cell_d05.yaml | 30 | - | - | 2335460 |
| instances/demo/cell_d05.yaml | 300 | - | - | 4426876 |
| instances/demo/cell_d05.yaml | 1800 | - | - | 5247384 |
| instances/demo/expanded_d05.yaml | 30 | - | - | 2465796 |
| instances/demo/expanded_d05.yaml | 300 | - | - | 5249308 |
| instances/demo/expanded_d05.yaml | 1800 | - | - | 5248932 |
| instances/perturbations/portable_cell_d05.json | 30 | - | - | 462444 |
| instances/perturbations/portable_cell_d05.json | 300 | - | - | 682196 |
| instances/perturbations/portable_cell_d05.json | 1800 | - | - | 682284 |
| instances/stress/two_alviks_high_load.yaml | 30 | - | - | 2671980 |
| instances/stress/two_alviks_high_load.yaml | 300 | - | - | 5254480 |
| instances/stress/two_alviks_high_load.yaml | 1800 | - | - | 5254048 |
| instances/tiny/p1_alternatives.yaml | 30 | - | - | 105748 |
| instances/tiny/p1_alternatives.yaml | 300 | - | - | 105724 |
| instances/tiny/p1_alternatives.yaml | 1800 | - | - | 105636 |
| instances/tiny/p2_competing.yaml | 30 | - | - | 1026332 |
| instances/tiny/p2_competing.yaml | 300 | - | - | 1557400 |
| instances/tiny/p2_competing.yaml | 1800 | - | - | 1839484 |

Las curvas de mejora (PARED, no reproducibles) están en `curves.csv`.
