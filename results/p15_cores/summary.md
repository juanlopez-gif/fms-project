# P15-T11: reparto de núcleos (W = 30 s, 4 núcleos)

La pared y las tasas por hora NO son reproducibles (máquina compartida, planificación del SO). Los makespans son «mejor encontrado», nunca óptimos demostrados; la diferencia relativa es pareada frente a p4w1 (tolerancia 0.02).

| brazo | processes | solver_workers | rows | executable | wall_seconds | evaluations_per_hour | executable_per_hour | deterministic | median_rel_makespan_vs_ref | peak_rss_kib_max | memory_upper_kib | eligible |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| p1w4 | 1 | 4 | 24 | 21 | 314 | 275.159 | 240.764 | False | 0.0 | 263412 | 263412 | False |
| p2w2 | 2 | 2 | 24 | 21 | 202 | 427.723 | 374.257 | False | 0.0 | 243704 | 487408 | False |
| p4w1 | 4 | 1 | 24 | 21 | 144 | 600.0 | 525.0 | True | 0.0 | 211548 | 846192 | True |

- p1w4: status_counts {"ERROR": 3, "FEASIBLE": 21}; no deterministas ['alvik_bottleneck__s0__b30', 'p2_competing__s0__b30', 'route_templates_d05__s0__b30']; pares 21
- p2w2: status_counts {"ERROR": 3, "FEASIBLE": 21}; no deterministas ['alvik_bottleneck__s0__b30', 'p2_competing__s0__b30', 'route_templates_d05__s0__b30']; pares 21
- p4w1: status_counts {"ERROR": 3, "FEASIBLE": 21}; no deterministas []; pares 21

recommended: p4w1
H-T11: POSITIVE
