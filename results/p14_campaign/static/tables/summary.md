# Resumen de la campaña

Estados copiados de `fms solve`; ERROR/TIMEOUT los añade el runner.

| instance | method | runs | OPTIMAL | FEASIBLE | INFEASIBLE | UNKNOWN | MODEL_INVALID | UNSUPPORTED | ERROR | TIMEOUT | executable | makespan median | best bound max | bound methods | gap median |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 34.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/benchmarks/route_templates_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 24.0 | 16.0 | analytic_route_mode_dp | 0.3333333333333333 |
| instances/benchmarks/route_templates_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 34.0 | 16.0 | analytic_route_mode_dp | 0.5294117647058824 |
| instances/benchmarks/route_templates_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 24.0 | 16.0 | analytic_route_mode_dp | 0.3333333333333333 |
| instances/benchmarks/traffic_blocking_d05.json | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/benchmarks/traffic_blocking_d05.json | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/benchmarks/traffic_blocking_d05.json | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/benchmarks/traffic_blocking_d05.json | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/demo/alvik_bottleneck.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 230.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/demo/alvik_bottleneck.yaml | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 199.0 | 30.0 | analytic_route_mode_dp | 0.8492462311557789 |
| instances/demo/alvik_bottleneck.yaml | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 227.0 | 30.0 | analytic_route_mode_dp | 0.8678414096916299 |
| instances/demo/alvik_bottleneck.yaml | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 197.0 | 30.0 | analytic_route_mode_dp | 0.8477157360406091 |
| instances/demo/cell_d05.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 483.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/demo/cell_d05.yaml | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 156.0 | 42.0 | analytic_route_mode_dp | 0.7307692307692307 |
| instances/demo/cell_d05.yaml | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 156.0 | 42.0 | analytic_route_mode_dp | 0.7307692307692307 |
| instances/demo/cell_d05.yaml | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 150.0 | 42.0 | analytic_route_mode_dp | 0.72 |
| instances/demo/expanded_d05.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 1163.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/demo/expanded_d05.yaml | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 282.0 | 50.0 | analytic_route_mode_dp | 0.8226950354609929 |
| instances/demo/expanded_d05.yaml | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 284.0 | 50.0 | analytic_route_mode_dp | 0.823943661971831 |
| instances/demo/expanded_d05.yaml | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 281.0 | 50.0 | analytic_route_mode_dp | 0.8220640569395018 |
| instances/perturbations/blocked_access_d05.json | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/perturbations/blocked_access_d05.json | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/perturbations/blocked_access_d05.json | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/perturbations/narrow_access_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 13.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/perturbations/narrow_access_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 13.0 | 10.0 | analytic_route_mode_dp | 0.23076923076923078 |
| instances/perturbations/narrow_access_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 13.0 | 10.0 | analytic_route_mode_dp | 0.23076923076923078 |
| instances/perturbations/narrow_access_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 13.0 | 10.0 | analytic_route_mode_dp | 0.23076923076923078 |
| instances/perturbations/portable_cell_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/perturbations/portable_cell_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 10.0 | analytic_route_mode_dp | 0.16666666666666666 |
| instances/perturbations/portable_cell_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 10.0 | analytic_route_mode_dp | 0.16666666666666666 |
| instances/perturbations/portable_cell_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 10.0 | analytic_route_mode_dp | 0.16666666666666666 |
| instances/tiny/mission_bounded_buffer_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 76.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/mission_bounded_buffer_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 52.0 | 44.0 | analytic_route_mode_dp | 0.15384615384615385 |
| instances/tiny/mission_bounded_buffer_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 76.0 | 44.0 | analytic_route_mode_dp | 0.42105263157894735 |
| instances/tiny/mission_bounded_buffer_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 52.0 | 44.0 | analytic_route_mode_dp | 0.15384615384615385 |
| instances/tiny/mission_handoff_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 34.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/mission_handoff_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 31.0 | 28.0 | analytic_route_mode_dp | 0.0967741935483871 |
| instances/tiny/mission_handoff_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 34.0 | 28.0 | analytic_route_mode_dp | 0.17647058823529413 |
| instances/tiny/mission_handoff_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 31.0 | 28.0 | analytic_route_mode_dp | 0.0967741935483871 |
| instances/tiny/mission_interleaving_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 82.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/mission_interleaving_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 42.0 | 28.0 | analytic_route_mode_dp | 0.3333333333333333 |
| instances/tiny/mission_interleaving_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 82.0 | 28.0 | analytic_route_mode_dp | 0.6585365853658537 |
| instances/tiny/mission_interleaving_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 42.0 | 28.0 | analytic_route_mode_dp | 0.3333333333333333 |
| instances/tiny/mission_interleaving_detour_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 84.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/mission_interleaving_detour_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 44.0 | 28.0 | analytic_route_mode_dp | 0.36363636363636365 |
| instances/tiny/mission_interleaving_detour_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 84.0 | 28.0 | analytic_route_mode_dp | 0.6666666666666666 |
| instances/tiny/mission_interleaving_detour_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 44.0 | 28.0 | analytic_route_mode_dp | 0.36363636363636365 |
| instances/tiny/mission_wait_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/mission_wait_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10.0 | 10.0 | analytic_route_mode_dp | 0.0 |
| instances/tiny/mission_wait_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10.0 | 10.0 | analytic_route_mode_dp | 0.0 |
| instances/tiny/mission_wait_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 10.0 | 10.0 | analytic_route_mode_dp | 0.0 |
| instances/tiny/p0.yaml | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p0.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p0.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p0.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_alternatives.yaml | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_alternatives.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_alternatives.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_alternatives.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_calendar.yaml | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_calendar.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_calendar.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_calendar.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_competing.yaml | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_competing.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_competing.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_competing.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_single.yaml | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_single.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_single.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p1_single.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p2_competing.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 37.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/p2_competing.yaml | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 22.0 | 15.0 | analytic_route_mode_dp | 0.3181818181818182 |
| instances/tiny/p2_competing.yaml | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 37.0 | 15.0 | analytic_route_mode_dp | 0.5945945945945946 |
| instances/tiny/p2_competing.yaml | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 22.0 | 15.0 | analytic_route_mode_dp | 0.3181818181818182 |
| instances/tiny/p2_shared.yaml | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p2_shared.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p2_shared.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p2_shared.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p2_single.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 11.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/p2_single.yaml | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 11.0 | 11.0 | analytic_route_mode_dp | 0.0 |
| instances/tiny/p2_single.yaml | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 11.0 | 11.0 | analytic_route_mode_dp | 0.0 |
| instances/tiny/p2_single.yaml | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 11.0 | 11.0 | analytic_route_mode_dp | 0.0 |
| instances/tiny/p3_single.yaml | decomposed | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p3_single.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p3_single.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p3_single.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_differential.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 15.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/p5_differential.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_differential.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_differential.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_spatial.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 14.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/p5_spatial.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_spatial.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_spatial.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_terminal.yaml | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 14.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/p5_terminal.yaml | missions | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_terminal.yaml | parallel | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p5_terminal.yaml | portfolio | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |  |  |  |  |
| instances/tiny/p6_joint_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/p6_joint_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 10.0 | analytic_route_mode_dp | 0.16666666666666666 |
| instances/tiny/p6_joint_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 10.0 | analytic_route_mode_dp | 0.16666666666666666 |
| instances/tiny/p6_joint_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 12.0 | 10.0 | analytic_route_mode_dp | 0.16666666666666666 |
| instances/tiny/parallel_static_blocker_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 14.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/parallel_static_blocker_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 14.0 | 10.0 | analytic_route_mode_dp | 0.2857142857142857 |
| instances/tiny/parallel_static_blocker_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 14.0 | 10.0 | analytic_route_mode_dp | 0.2857142857142857 |
| instances/tiny/parallel_static_blocker_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 14.0 | 10.0 | analytic_route_mode_dp | 0.2857142857142857 |
| instances/tiny/parallel_two_jobs_d05.json | decomposed | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 80.0 | 0.0 | trivial_nonnegative | 1.0 |
| instances/tiny/parallel_two_jobs_d05.json | missions | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 38.0 | 28.0 | analytic_route_mode_dp | 0.2631578947368421 |
| instances/tiny/parallel_two_jobs_d05.json | parallel | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 38.0 | 28.0 | analytic_route_mode_dp | 0.2631578947368421 |
| instances/tiny/parallel_two_jobs_d05.json | portfolio | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 38.0 | 28.0 | analytic_route_mode_dp | 0.2631578947368421 |
