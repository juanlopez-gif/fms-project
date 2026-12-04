# P12-T08 — Perfil por defecto de las demos = método de D-02 (P-05)

## Cambio
`default_solver_profile` de `instances/demo/cell.yaml` (l. 421) y `instances/demo/expanded.yaml` (l. 783):
`spatial-decomposed` → `spatial-portfolio` (método de producción de D-02, estrategia `portfolio` = valor por
defecto del CLI). Ningún otro byte de los YAML. `src/**` sin cambios.

## Ficheros cambiados
- instances/demo/cell.yaml, instances/demo/expanded.yaml
- tests/integration/test_default_profile_d02.py (nuevo)
- README.md, ARCHITECTURE.md, docs/parallel-planner.md
- docs/tasks/P12-T08_perfil_por_defecto.md

## Salida del oráculo (check_default_profile.sh)
```
PASS C1 D-02 frozen = spatial-portfolio/portfolio
cell spatial-portfolio
PASS C2 cell default_solver_profile == D-02
expanded spatial-portfolio
PASS C2 expanded default_solver_profile == D-02
PASS C3 cell.yaml only changes default_solver_profile
PASS C3 expanded.yaml only changes default_solver_profile
PASS C3 alvik_bottleneck.yaml unchanged
PASS C4 cell run1 solve exit 0
PASS C4 cell run2 solve exit 0
PASS C4 cell fms verify exit 0
PASS C5 cell run1 method=operational_portfolio_search (spatial-portfolio)
PASS C5 cell run1 executable=True
PASS C5 cell run1 makespan=144 <= 165 (D-02)
PASS C5 cell run1 lower_bound=42 > 0, gap consistent
PASS C5 cell run1 report/certificate plan_hash agree
PASS C5 cell run2 method=operational_portfolio_search (spatial-portfolio)
PASS C5 cell run2 executable=True
PASS C5 cell run2 makespan=144 <= 165 (D-02)
PASS C5 cell run2 lower_bound=42 > 0, gap consistent
PASS C5 cell run2 report/certificate plan_hash agree
PASS C6 cell plan_hash identical in two runs (2c2639f8a3e1 / 2c2639f8a3e1)
PASS C4 expanded run1 solve exit 0
PASS C4 expanded run2 solve exit 0
PASS C4 expanded fms verify exit 0
PASS C5 expanded run1 method=operational_portfolio_search (spatial-portfolio)
PASS C5 expanded run1 executable=True
PASS C5 expanded run1 makespan=277 <= 285 (D-02)
PASS C5 expanded run1 lower_bound=50 > 0, gap consistent
PASS C5 expanded run1 report/certificate plan_hash agree
PASS C5 expanded run2 method=operational_portfolio_search (spatial-portfolio)
PASS C5 expanded run2 executable=True
PASS C5 expanded run2 makespan=277 <= 285 (D-02)
PASS C5 expanded run2 lower_bound=50 > 0, gap consistent
PASS C5 expanded run2 report/certificate plan_hash agree
PASS C6 expanded plan_hash identical in two runs (3a38bcbab692 / 3a38bcbab692)
RESULT PASS
```

Cifras (cell 144 / cota 42; expanded 277 / cota 50) medidas por el oráculo en esta tarea; umbrales de D-02: 165 / 285. Los tiempos de pared no se registran en la salida del oráculo.
