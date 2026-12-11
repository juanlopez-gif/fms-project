# P13-T07h — S3: bucle de reoptimización CP-SAT residual

Decisión: D-04 §S3 y su Enmienda P13-T07h (`docs/decisions/D-04-estrategias-replanificacion.md`). Modelo
residual: `fms.scheduling.residual.solve_residual` (P13-T07g, sin cambios).

## Qué se implementa

- `src/fms/simulation/reoptimization.py`: `ReoptimizationExecution` (subclase de `LocalRepairExecution`, S2)
  y `run_reoptimization(instance, plan, config=None, *, max_events, max_deterministic_time,
  max_reoptimizations)`. Constantes `MAX_REOPTIMIZATIONS = 20`, `MIN_REOPT_GAP = 1`,
  `MAX_DETERMINISTIC_TIME = 10.0`, `SEED = 0`.
- `src/fms/simulation/strategies.py`: `run_strategy(..., 'S3')` y `strategy_metrics('S3', ...)`;
  `NOT_YET_IMPLEMENTED` vacío.
- Sin ganchos en `local_repair.py` ni `plan_execution.py`: S0 y S2 no cambian.

## Semántica

Ejecución y disparos de S2; en cada tick con disparos, una sola llamada a `solve_residual` sobre el plan
vigente con el prefijo causal (eventos START/END de `trace.events[:n]`, `n` tomado tras el paso del mundo y
antes de los arranques del tick). OPTIMAL/FEASIBLE → se adopta el plan residual (las pendientes toman sus
ticks; precedencias por recurso/pieza e interlock espacial derivados del plan vigente). INFEASIBLE (solo para
el alcance `scope`), UNKNOWN y MODEL_INVALID → no se adopta, `changes = {}`, el plan vigente sigue igual y la
ejecución termina FEASIBLE o en la parada honesta de S0. UNKNOWN nunca se lee como INFEASIBLE. Cupo de 20
llamadas: después, registros `SKIPPED` / `MAX_REOPTIMIZATIONS`. Registros solo en `receipt['replans']`, nunca
en `bundle`/`checkpoint`.

## Evidencia

Oráculo del Decisor (`check_s3.py`), salida resumida:

```
two_nominal0: FEASIBLE records=0 []
two_nominal2: FEASIBLE records=0 []
portable_nominal0: FEASIBLE records=0 []
portable_nominal2: FEASIBLE records=0 []
two_process_seed1: FEASIBLE records=1 [(28, 'OPTIMAL', 10)]
two_process_seed2: FEASIBLE records=3 [(28, 'OPTIMAL', 10), (37, 'OPTIMAL', 5), (38, 'OPTIMAL', 5)]
two_process_seed3: FEASIBLE records=3 [(28, 'OPTIMAL', 10), (29, 'OPTIMAL', 5), (30, 'OPTIMAL', 5)]
two_process_seed4: FEASIBLE records=3 [(37, 'OPTIMAL', 5), (38, 'OPTIMAL', 5), (39, 'OPTIMAL', 5)]
two_all3_seed4: FEASIBLE records=21 [(2, 'OPTIMAL', 20), (3, 'OPTIMAL', 20), (10, 'OPTIMAL', 17), ...]
portable_process_seed1: FEASIBLE records=0 []
portable_process_seed2: FEASIBLE records=2 [(7, 'OPTIMAL', 4), (8, 'OPTIMAL', 4)]
two_win_M1_7_6: FEASIBLE records=1 [(7, 'OPTIMAL', 10)]
two_win_M0_12_6: FEASIBLE records=1 [(12, 'OPTIMAL', 10)]
two_process_to_horizon: UNKNOWN records=61 [(28, 'OPTIMAL', 10), (29, 'OPTIMAL', 5), ...]
two_to_horizon_cap200: UNKNOWN ['INFEASIBLE', 'OPTIMAL']
two_tiny_budget: FEASIBLE [(28, 'UNKNOWN'), (37, 'UNKNOWN'), (38, 'UNKNOWN')]
cell_nominal: FEASIBLE records=0 []
ORACLE PASS
```

Retraso hasta el horizonte (semilla 3): con el cupo por defecto, 20 llamadas y después `SKIPPED`
`MAX_REOPTIMIZATIONS`; con `max_reoptimizations=200` aparecen registros INFEASIBLE no adoptados y la ejecución
termina en una parada honesta (UNKNOWN, `safe_stop_report` válido), nunca INVALID. Con presupuesto minúsculo
(`max_deterministic_time=1e-6`) todos los registros son UNKNOWN no adoptados y la ejecución sigue el plan
vigente hasta FEASIBLE.

Regresión: oráculos de P13-T07g (ORACLE PASS), P13-T07d4 (ORACLE PASS) y P13-T07f3 (único FAIL, el obsoleto
`S3 did not raise`). Tests: `tests/integration/test_strategy_s3.py` (nuevo) y `test_strategies.py`.

## Limitaciones

- El residual solo conoce la instancia: no ve ventanas de indisponibilidad ni bloqueos de la perturbación.
- No reasigna recursos ni reordena misiones de AMR (P13-T07g).
- Un desborde largo consume una llamada por tick hasta `MAX_REOPTIMIZATIONS`; P13-T08 lo mide tal cual.
