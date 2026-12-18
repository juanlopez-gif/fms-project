# P14-T06: tamaños de efecto (generado por tools/p14_analysis/effects.py)

Método: IC por estadísticos de orden (order_statistic_binomial, 95 % nominal, cobertura exacta publicada) y Wilson 95 % para proporciones. Descriptivo: no cambia los veredictos.

Entradas (sha256):

- `results/p14_campaign/external_a/external_runs.csv`: `2f5e6f258c9312889871773956d38b5c27198828537ce67e7435362ddd496135`
- `results/p14_campaign/external_b/external_runs.csv`: `b81ffc48e0d7cb81d44803ccee4e73ea7a054cade4a973b309877923ff5f2f8b`
- `results/p14_campaign/simulation/sim_runs.csv`: `aaece78af8a6e5e74b911c018f280153c0e761744d0181f372fdaf8a750888e4`
- `results/p14_campaign/static/raw_runs.csv`: `44f0477459fefc8edf5c05ada3c098189330fe66b19221f9f448cc495aea664d`

## H1: portfolio vs decomposed (static)

Instancias: 16, las de `static/raw_runs.csv` con filas executable=true en ambos métodos. Semillas: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9. Presupuesto efectivo: por instancia, igual entre métodos (columnas budget_seconds y budget_iterations).

| instancia | mediana decomposed | mediana portfolio | rel_diff | estados decomposed | estados portfolio | presupuesto (s) | presupuesto (iter) |
|---|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 34 | 24 | -0.294118 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 50 | 8 |
| instances/demo/alvik_bottleneck.yaml | 230 | 197 | -0.143478 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 13 | 8 |
| instances/demo/cell_d05.yaml | 483 | 150 | -0.689441 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 90 | 8 |
| instances/demo/expanded_d05.yaml | 1163 | 281 | -0.758383 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 150 | 8 |
| instances/perturbations/narrow_access_d05.json | 13 | 13 | 0 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 40 | 8 |
| instances/perturbations/portable_cell_d05.json | 12 | 12 | 0 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 40 | 8 |
| instances/tiny/mission_bounded_buffer_d05.json | 76 | 52 | -0.315789 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 21 | 8 |
| instances/tiny/mission_handoff_d05.json | 34 | 31 | -0.0882353 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 11 | 8 |
| instances/tiny/mission_interleaving_d05.json | 82 | 42 | -0.487805 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 21 | 8 |
| instances/tiny/mission_interleaving_detour_d05.json | 84 | 44 | -0.47619 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 21 | 8 |
| instances/tiny/mission_wait_d05.json | 10 | 10 | 0 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 11 | 8 |
| instances/tiny/p2_competing.yaml | 37 | 22 | -0.405405 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 20 | 8 |
| instances/tiny/p2_single.yaml | 11 | 11 | 0 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 10 | 8 |
| instances/tiny/p6_joint_d05.json | 12 | 12 | 0 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 40 | 8 |
| instances/tiny/parallel_static_blocker_d05.json | 14 | 14 | 0 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 70 | 8 |
| instances/tiny/parallel_two_jobs_d05.json | 80 | 38 | -0.525 | {"FEASIBLE": 10} | {"FEASIBLE": 10} | 170 | 8 |

Efecto global (mediana de rel_diff, n=16): -0.218798, IC [-0.487805, 0], cobertura exacta 0.978729.

Victorias de portfolio: 10/16 = 0.625, Wilson 95 % [0.38641, 0.815188].

## H2: estrategias S1-S3 frente a S0 (simulation)

Pares (instancia, perturbación) con alguna fila S0 executable=true: 4, de `simulation/sim_runs.csv`. Semillas de plan y realization_seed emparejadas; δ = completion_delay_sum(S) − completion_delay_sum(S0). Presupuesto: sin solver (simulación sobre el plan nominal).

| instancia | perturbación | estrategia | n_paired | mediana δ | IC bajo | IC alto | cobertura | n_less | n_equal | n_greater |
|---|---|---|---|---|---|---|---|---|---|---|
| instances/perturbations/narrow_access_d05.json | delay_high | S1 | 100 | -2 | -3 | -2 | 0.9648 | 70 | 30 | 0 |
| instances/perturbations/narrow_access_d05.json | delay_high | S2 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |
| instances/perturbations/narrow_access_d05.json | delay_high | S3 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |
| instances/perturbations/narrow_access_d05.json | delay_low | S1 | 100 | 0 | -1 | 0 | 0.9648 | 40 | 60 | 0 |
| instances/perturbations/narrow_access_d05.json | delay_low | S2 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |
| instances/perturbations/narrow_access_d05.json | delay_low | S3 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |
| instances/perturbations/portable_cell_d05.json | delay_high | S1 | 100 | -2 | -3 | -2 | 0.9648 | 70 | 30 | 0 |
| instances/perturbations/portable_cell_d05.json | delay_high | S2 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |
| instances/perturbations/portable_cell_d05.json | delay_high | S3 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |
| instances/perturbations/portable_cell_d05.json | delay_low | S1 | 100 | 0 | -1 | 0 | 0.9648 | 40 | 60 | 0 |
| instances/perturbations/portable_cell_d05.json | delay_low | S2 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |
| instances/perturbations/portable_cell_d05.json | delay_low | S3 | 100 | 0 | 0 | 0 | 0.9648 | 0 | 100 | 0 |

## H3: externo (external_a + external_b)

Instancias: 40 (instance_id con filas valid=true). Semillas: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9. Presupuesto efectivo: 120 s por ejecución. La cota del gap es best_bound_seconds (gap = (Cmax − LB)/Cmax).

| instancia | mediana diff_vs_published | mediana gap (cota best_bound_seconds) | estados |
|---|---|---|---|
| EX101 | 0.159932 | 0.251183 | {"FEASIBLE": 10} |
| EX102 | 0.0355185 | 0.153978 | {"FEASIBLE": 10} |
| EX103 | 0.0901095 | 0.196989 | {"FEASIBLE": 10} |
| EX104 | 0.221879 | 0.332495 | {"FEASIBLE": 10} |
| EX11 | 0.0851042 | 0.22465 | {"FEASIBLE": 10} |
| EX12 | 0.00146341 | 0 | {"OPTIMAL": 10} |
| EX13 | 0.0494048 | 0 | {"OPTIMAL": 10} |
| EX14 | 0.113495 | 0.264999 | {"FEASIBLE": 10} |
| EX21 | 0.13215 | 0.239813 | {"FEASIBLE": 10} |
| EX22 | 0.00223684 | 0 | {"OPTIMAL": 10} |
| EX23 | 0.0145349 | 0 | {"FEASIBLE": 3, "OPTIMAL": 7} |
| EX24 | 0.191713 | 0.307949 | {"FEASIBLE": 10} |
| EX31 | 0.204646 | 0.267826 | {"FEASIBLE": 10} |
| EX32 | 0.00235294 | 0 | {"FEASIBLE": 1, "OPTIMAL": 9} |
| EX33 | 0.0725581 | 0.055827 | {"FEASIBLE": 5, "OPTIMAL": 5} |
| EX34 | 0.272658 | 0.344341 | {"FEASIBLE": 10} |
| EX41 | 0.189688 | 0.391767 | {"FEASIBLE": 10} |
| EX42 | 0.118103 | 0.2632 | {"FEASIBLE": 10} |
| EX43 | 0.177416 | 0.295555 | {"FEASIBLE": 10} |
| EX44 | 0.296157 | 0.447966 | {"FEASIBLE": 10} |
| EX51 | 0.146264 | 0.312714 | {"FEASIBLE": 10} |
| EX52 | 0.0026087 | 0 | {"FEASIBLE": 3, "OPTIMAL": 7} |
| EX53 | 0.0751351 | 0.177422 | {"FEASIBLE": 10} |
| EX54 | 0.283385 | 0.343435 | {"FEASIBLE": 10} |
| EX61 | 0.0912288 | 0.158573 | {"FEASIBLE": 10} |
| EX62 | 0.00234694 | 4.8895e-05 | {"FEASIBLE": 5, "OPTIMAL": 5} |
| EX63 | 0.00174757 | 0.0280867 | {"FEASIBLE": 7, "OPTIMAL": 3} |
| EX64 | 0.248417 | 0.296021 | {"FEASIBLE": 10} |
| EX71 | 0.29317 | 0.444171 | {"FEASIBLE": 10} |
| EX72 | 0.218861 | 0.224223 | {"FEASIBLE": 10} |
| EX73 | 0.23759 | 0.253285 | {"FEASIBLE": 10} |
| EX74 | 0.345079 | 0.522775 | {"FEASIBLE": 10} |
| EX81 | 0.00136646 | 0 | {"FEASIBLE": 4, "OPTIMAL": 6} |
| EX82 | 0.00145695 | 0 | {"OPTIMAL": 10} |
| EX83 | 0.00143791 | 0 | {"OPTIMAL": 10} |
| EX84 | 0.0816564 | 0.0853445 | {"FEASIBLE": 10} |
| EX91 | 0.0540517 | 0.167511 | {"FEASIBLE": 10} |
| EX92 | 0.00196078 | 0 | {"OPTIMAL": 10} |
| EX93 | 0.00190476 | 0 | {"FEASIBLE": 1, "OPTIMAL": 9} |
| EX94 | 0.168833 | 0.286407 | {"FEASIBLE": 10} |

Efecto global (mediana de las medianas, n=40): 0.0906692, IC [0.0494048, 0.168833], cobertura exacta 0.961523.
