# P13-T07e — Interfaz común `run_strategy` para S0 y S1 y métricas de D-04

Tipo FEATURE, riesgo HIGH. Base: `main` 46b1610. Decisión de referencia: D-04
(`docs/decisions/D-04-estrategias-replanificacion.md`, §Evaluación y sección «Enmienda P13-T07e»).

## Qué se añade

- `src/fms/simulation/strategies.py` (nuevo):
  - `run_strategy(instance, plan, config, strategy, *, max_seconds=10., max_events=100000, code_snapshot=None)`:
    `S0` = `run_plan(..., on_deviation='shift')`; `S1` = `fms.simulation.controller.run(...)` sin el plan;
    `S2`/`S3` → `NotImplementedError`; otro valor → `ValueError`. Devuelve el recibo de la estrategia sin
    tocar ninguna clave, más `strategy` y `strategy_metrics`.
  - `strategy_metrics(strategy, receipt, plan)` (pública): retraso de finalización por trabajo, makespan,
    estabilidad y reconciliaciones, calculados solo desde `receipt['actual_trace']['events']` y el plan
    nominal, emparejando por clave física `('job/<job_id>', tipo, ordinal)`. Definición exacta en la
    enmienda P13-T07e de D-04.
  - `nominal_keys(plan)` y `actual_keys(events)`: el emparejamiento por clave física, reutilizable.
- `tests/integration/test_strategies.py` (nuevo, 14 tests).
- Enmienda P13-T07e al final de D-04 (el texto anterior no cambia).

No se toca `run_plan`, `ShiftExecution`, `controller.run`, el motor, las perturbaciones, la validación ni la CLI.

## Oráculo del Decisor

```
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T07e/check_strategies.py "$PWD"
...
ORACLE PASS        (exit 0)
```

## Resultados de los casos del oráculo

Plan nominal: `spatial-portfolio` (estrategia `portfolio`). Semillas con `realization_key=job_sequence`,
proceso U[0,3] y manipulación U[0,2]; `all3` añade transporte U[0,3]. `two_nominal` no es caso del oráculo:
se añade para mostrar el estado de S1 sin perturbar.

| caso | estrategia | estado | makespan | completion_delay.sum | completion_delay.max | vs_nominal (máq., AMR, sin START, extra) | reconciliations |
|---|---|---|---|---|---|---|---|
| portable_nominal | S0 | FEASIBLE | 12 | 0 | 0 | 0, 0, 0, 0 | 0 |
| portable_nominal | S1 | FEASIBLE | 12 | 0 | 0 | 0, 0, 0, 0 | 9 |
| portable_seed1 | S0 | FEASIBLE | 20 | 8 | 8 | 0, 0, 0, 0 | 0 |
| portable_seed1 | S1 | FEASIBLE | 20 | 8 | 8 | 0, 0, 0, 0 | 9 |
| portable_seed2 | S0 | FEASIBLE | 20 | 8 | 8 | 0, 0, 0, 0 | 0 |
| portable_seed2 | S1 | FEASIBLE | 20 | 8 | 8 | 0, 0, 0, 0 | 9 |
| portable_seed3 | S0 | FEASIBLE | 14 | 2 | 2 | 0, 0, 0, 0 | 0 |
| portable_seed3 | S1 | FEASIBLE | 14 | 2 | 2 | 0, 0, 0, 0 | 9 |
| two_all3_seed4 | S0 | FEASIBLE | 60 | 36 | 22 | 0, 0, 0, 0 | 0 |
| two_all3_seed4 | S1 | UNKNOWN | None | None | None | 0, 3, 2, 0 | 17 |
| two_nominal | S0 | FEASIBLE | 38 | 0 | 0 | 0, 0, 0, 0 | 0 |
| two_nominal | S1 | UNKNOWN | None | None | None | 0, 3, 2, 0 | 17 |

`stability.{replanifications, machine_changes, vehicle_changes, start_changes, abs_start_shift}` es 0 en
todas las filas de S0 y `None` (no aplicable) en todas las de S1. Estas cifras describen la interfaz, no son
una comparación de estrategias (eso es P13-T08).

## Ciclo de precedencias de docks (decisión)

Hallazgo P13-T07d2-NF1 y enmienda P13-T07d4 de D-04: un plan cuyo orden nominal de docks contiene un ciclo
con arista estricta no puede completarse con una política causal que conserve el orden. `run_strategy` no
cambia la semántica de ninguna estrategia: **S0 hereda la parada honesta** de P13-T07d4 (`DEADLOCK`/`UNKNOWN`
con `verify_hold`) y **S1 conserva su comportamiento**. Ambas se miden como lo que son: el estado se conserva
sin reinterpretar, el `safe_stop_report` sigue en el recibo y las métricas de lo no completado son `None`,
nunca 0.

## Observación para el Documentador (no se corrige aquí)

S1 (`controller.run`, sin cambios) termina `UNKNOWN` en `instances/tiny/parallel_two_jobs.json` **incluso
sin perturbación** (`two_nominal`), con 17 reconciliaciones, 2 claves nominales sin arrancar y 3 MOVE con
AMR distinto del nominal; S0 da `FEASIBLE` con makespan 38 en el mismo caso. Lo cubre
`test_two_jobs_s1_honest_status[unperturbed]`. Propuesto como hallazgo nuevo (P13-T07e-NF1).

## Verificación local

- Oráculo: ORACLE PASS (exit 0).
- `pytest tests/integration/test_strategies.py test_plan_execution_shift.py test_plan_execution.py
  test_controller_deadlock.py`: verde.
- Suite completa `run_suite.sh`: ver el informe del Implementador.
