# Comparabilidad del presupuesto efectivo

Semillas: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9

Veredicto por instancia calculado solo con el presupuesto declarado (budget_seconds, budget_iterations): COMPARABLE, NOT_COMPARABLE (UNKNOWN_BUDGET, UNEQUAL_TIME_BUDGET, UNEQUAL_ITERATION_BUDGET) o SINGLE_METHOD. El tiempo de pared es medido e informativo.

| instance | method | profile | budget seconds | budget iterations | runs | wall seconds median | wall seconds max | over budget runs | verdict | reasons |
|---|---|---|---|---|---|---|---|---|---|---|
| instances/perturbations/portable_cell_d05.json | portfolio | spatial-portfolio | 40.0 | 8 | 10 | 1.2160000000000002 | 1.276 | 0 | SINGLE_METHOD |  |
| instances/perturbations/narrow_access_d05.json | portfolio | spatial-portfolio | 40.0 | 8 | 10 | 1.2200000000000002 | 1.245 | 0 | SINGLE_METHOD |  |
| instances/perturbations/blocked_access_d05.json | portfolio | spatial-portfolio | 40.0 | 8 | 10 | 0.99 | 1.01 | 0 | SINGLE_METHOD |  |
