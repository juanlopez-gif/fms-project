# Simulación con perturbaciones (estrategias D-04)

Estados copiados de `fms simulate`; NO_NOMINAL_PLAN/ERROR/TIMEOUT los añade el runner. Medianas solo sobre ejecuciones ejecutables (verificadas con `fms verify-perturbation`).

| instance | plan method | strategy | perturbation | runs | statuses | executable | makespan median | completion delay sum median | replanifications median |
|---|---|---|---|---|---|---|---|---|---|
| instances/perturbations/blocked_access_d05.json | portfolio | S0 | delay_high | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | S0 | delay_low | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | S1 | delay_high | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | S1 | delay_low | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | S2 | delay_high | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | S2 | delay_low | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | S3 | delay_high | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/blocked_access_d05.json | portfolio | S3 | delay_low | 100 | NO_NOMINAL_PLAN=100 | 0 |  |  |  |
| instances/perturbations/narrow_access_d05.json | portfolio | S0 | delay_high | 100 | FEASIBLE=100 | 100 | 30.0 | 17.0 | 0.0 |
| instances/perturbations/narrow_access_d05.json | portfolio | S0 | delay_low | 100 | FEASIBLE=100 | 100 | 18.5 | 5.5 | 0.0 |
| instances/perturbations/narrow_access_d05.json | portfolio | S1 | delay_high | 100 | FEASIBLE=100 | 100 | 28.5 | 15.5 |  |
| instances/perturbations/narrow_access_d05.json | portfolio | S1 | delay_low | 100 | FEASIBLE=100 | 100 | 18.0 | 5.0 |  |
| instances/perturbations/narrow_access_d05.json | portfolio | S2 | delay_high | 100 | FEASIBLE=100 | 100 | 30.0 | 17.0 | 12.0 |
| instances/perturbations/narrow_access_d05.json | portfolio | S2 | delay_low | 100 | FEASIBLE=100 | 100 | 18.5 | 5.5 | 4.0 |
| instances/perturbations/narrow_access_d05.json | portfolio | S3 | delay_high | 100 | FEASIBLE=100 | 100 | 30.0 | 17.0 | 14.5 |
| instances/perturbations/narrow_access_d05.json | portfolio | S3 | delay_low | 100 | FEASIBLE=100 | 100 | 18.5 | 5.5 | 5.0 |
| instances/perturbations/portable_cell_d05.json | portfolio | S0 | delay_high | 100 | FEASIBLE=100 | 100 | 29.0 | 17.0 | 0.0 |
| instances/perturbations/portable_cell_d05.json | portfolio | S0 | delay_low | 100 | FEASIBLE=100 | 100 | 17.5 | 5.5 | 0.0 |
| instances/perturbations/portable_cell_d05.json | portfolio | S1 | delay_high | 100 | FEASIBLE=100 | 100 | 27.5 | 15.5 |  |
| instances/perturbations/portable_cell_d05.json | portfolio | S1 | delay_low | 100 | FEASIBLE=100 | 100 | 17.0 | 5.0 |  |
| instances/perturbations/portable_cell_d05.json | portfolio | S2 | delay_high | 100 | FEASIBLE=100 | 100 | 29.0 | 17.0 | 12.0 |
| instances/perturbations/portable_cell_d05.json | portfolio | S2 | delay_low | 100 | FEASIBLE=100 | 100 | 17.5 | 5.5 | 4.0 |
| instances/perturbations/portable_cell_d05.json | portfolio | S3 | delay_high | 100 | FEASIBLE=100 | 100 | 29.0 | 17.0 | 14.5 |
| instances/perturbations/portable_cell_d05.json | portfolio | S3 | delay_low | 100 | FEASIBLE=100 | 100 | 17.5 | 5.5 | 5.0 |
