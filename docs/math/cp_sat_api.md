# Referencias CP-SAT

Se consultaron las cuatro referencias incluidas en README del blueprint:

- https://developers.google.com/optimization/scheduling/job_shop
- https://developers.google.com/optimization/cp/cp_solver
- https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model
- https://github.com/google/or-tools/blob/stable/ortools/sat/docs/scheduling.md

La referencia web puede corresponder a otra versión: la implementación verifica
la API instalada de OR-Tools 9.14.6206. Intervalos opcionales, NoOverlap,
Cumulative y AddCircuit se usarán en sus fases respectivas. Los cinco estados
del solver se conservarán sin convertir UNKNOWN en INFEASIBLE. Estas referencias
no constituyen evidencia de aceptación ni de novedad científica.
