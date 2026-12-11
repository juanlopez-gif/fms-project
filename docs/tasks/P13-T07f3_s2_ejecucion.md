# P13-T07f3 — S2: ejecución con reparación local por retemporización

**Tipo:** FEATURE · **Riesgo:** HIGH · **Depende de:** P13-T07f2

## Qué se entrega

- `src/fms/simulation/local_repair.py` (nuevo): `LocalRepairExecution` (subclase de `ShiftExecution`) y
  `run_local_repair(instance, plan, config, *, max_events)`, que devuelve el recibo con la forma de
  `run_plan(on_deviation='shift')` salvo `receipt['replans']` = registros S2.
- `src/fms/simulation/strategies.py`: `run_strategy(..., 'S2')` usa `run_local_repair`;
  `strategy_metrics('S2', …)` da las métricas de estabilidad de S2. S3 sigue con `NotImplementedError`.
- `src/fms/simulation/plan_execution.py`: el armado del recibo de `run_plan` se extrae, sin cambiar su
  comportamiento ('hold' y 'shift'), a `execution_receipt(instance, plan, run, *, shift)`, que reutiliza S2
  (sin parchear globales de otro módulo).
- Semántica exacta: sección **Enmienda P13-T07f3** de `docs/decisions/D-04-estrategias-replanificacion.md`
  (D-04 §S2): ejecución S0 sobre un plan vigente; disparos causales (ventanas `MACHINE_UNAVAILABLE` /
  `AMR_UNAVAILABLE` y bloqueos `PATH_BLOCKED` en su tick de inicio; `DEVIATION` por desborde, con
  `estimated_end = t+1`, o por fin anticipado, con `estimated_end = t`); reparación = retemporización de las
  afectadas de `affected_set` sobre el plan vigente (las de la regla 3 no cambian); admisible si todo
  `to[1] <= horizon` y el trabajo acumulado no supera `MAX_REPAIR_WORK = 100000`.
- `REPAIR_NOT_FOUND`: si la retemporización se sale del horizonte (`reason: HORIZON`) o del presupuesto de
  trabajo (`reason: WORK_BUDGET`), se registra con `changes = {}` y el plan vigente no cambia; la ejecución
  sigue como S0 y, si no puede terminar, para de forma honesta (DEADLOCK/UNKNOWN con `verify_hold`), nunca
  INFEASIBLE.
- Los registros S2 van solo a `receipt['replans']`; no entran en `Controller.replans`, ni en
  `bundle['replans']` ni en `checkpoint['replans']` (reconciliaciones que validan `verify_execution` y
  `verify_hold`).
- Ciclo de docks (P13-T07d2-NF1): S2 hereda la parada honesta de S0; en `cell.yaml` da el mismo estado.

## Limitación declarada

S2 solo retemporiza: no reasigna máquina ni AMR, no reordena secuencias ni reencamina rutas. Como S0 ya
desplaza a la derecha en ejecución, la traza física de S2 puede coincidir con la de S0; P13-T08 lo mide tal
cual.

## Evidencia

Oráculo del Decisor `~/fms_agent_runs/tasks/P13-T07f3/check_s2.py` sobre la rama (exit 0):

```text
two_nominal0: FEASIBLE replans=0 makespan=38
two_nominal2: FEASIBLE replans=0 makespan=38
portable_nominal0: FEASIBLE replans=0 makespan=12
portable_nominal2: FEASIBLE replans=0 makespan=12
two_win_M1_6_6: FEASIBLE replans=1 makespan=44
two_win_M1_7_15: FEASIBLE replans=1 makespan=54
two_win_M0_11_6: FEASIBLE replans=1 makespan=43
two_win_M0_12_15: FEASIBLE replans=1 makespan=53
portable_win_M0_3_6: FEASIBLE replans=1 makespan=17
portable_win_M0_4_15: FEASIBLE replans=1 makespan=27
two_win_beyond_horizon: UNKNOWN replans=1 makespan=None
two_process_seed1: FEASIBLE replans=1 makespan=42
two_process_seed2: FEASIBLE replans=3 makespan=44
two_process_seed3: FEASIBLE replans=3 makespan=42
two_process_seed4: FEASIBLE replans=3 makespan=45
two_all3_seed4: FEASIBLE replans=15 makespan=59
portable_process_seed1: FEASIBLE replans=0 makespan=12
portable_process_seed2: FEASIBLE replans=2 makespan=14
portable_process_seed3: FEASIBLE replans=0 makespan=12
cell_nominal: FEASIBLE replans=0 makespan=144
cell_process_seed1: UNKNOWN replans=4 makespan=None
ORACLE PASS
```

Tests: `tests/integration/test_strategy_s2.py` (nuevo: ventana de máquina → FEASIBLE con registro
`REPAIRED` `MACHINE_UNAVAILABLE`; ventana más allá del horizonte → `REPAIR_NOT_FOUND` `HORIZON` y parada
honesta; retrasos de proceso con `DEVIATION`; sin perturbación S2 == S0; determinismo; registros fuera del
bundle; entradas rechazadas) y `tests/integration/test_strategies.py` (la expectativa de 'S2' ya no es
`NotImplementedError`).
