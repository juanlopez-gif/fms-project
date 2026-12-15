# P14-T00i4 — route_templates_d05 (D-05): instancia conforme, resultado D-02 medido y censo 53 → 54

## Objetivo

Crear `instances/benchmarks/route_templates_d05.json`, versión conforme con D-05 (separación
estricta de brazos, INV-013) de `instances/benchmarks/route_templates.json`. Así, el nodeid
`test_paired_realizations.py::test_job_sequence_ordinal_multi_operation` (lote g6) podrá migrarse
en una tarea P14-T00g posterior. Esta tarea no migra ningún test, y `route_templates.json` y su
registro pre_rule no cambian.

La instancia es una copia byte a byte del prototipo fijado por el Decisor
(`fixtures/route_templates_d05.json`). Respecto de la original solo cambian `instance_id`
(`benchmark_route_templates_d05`) y `position`/`reach` de R0, R_source y R_sink. Es la misma
corrección de brazos ya validada en `parallel_static_blocker_d05` (P14-T00i3).

## Geometría de los brazos

Mínimo de cada pareja = suma de alcances + tolerancia (1e-08).

Antigua (`route_templates.json`):

| brazo | posición | alcance |
|---|---|---|
| R0 | [3.0, 2.3] | 1.5 |
| R_source | [1.0, 2.0] | 1.5 |
| R_sink | [5.0, 2.0] | 1.5 |

| pareja | distancia | mínimo | resultado |
|---|---|---|---|
| R0–R_source | 2.022375 | 3.00000001 | INCUMPLE |
| R0–R_sink | 2.022375 | 3.00000001 | INCUMPLE |
| R_source–R_sink | 4.000000 | 3.00000001 | cumple |

Nueva (`route_templates_d05.json`):

| brazo | posición | alcance |
|---|---|---|
| R0 | [3.0, 2.0] | 1.05 |
| R_source | [1.0, 1.8] | 0.85 |
| R_sink | [5.0, 1.8] | 0.85 |

| pareja | distancia | mínimo | resultado |
|---|---|---|---|
| R0–R_source | 2.009975 | 1.90000001 | cumple |
| R0–R_sink | 2.009975 | 1.90000001 | cumple |
| R_source–R_sink | 4.000000 | 1.70000001 | cumple |

## Oráculo de la instancia

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i4/check_t00i4.py "$PWD"`:

```
ORACLE PASS
```

`fms validate-instance --instance instances/benchmarks/route_templates_d05.json` (exit 0):

```
  "arm_separation": "PASS",
```

## Solve D-02 (spatial-portfolio, portfolio)

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i4/check_t00i4_solve.py "$PWD" --pre-rule-must-fail`:

```
SOLVE NORMAL {"executable": true, "movement": 12, "objective": 24, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE {"executable": true, "movement": 12, "objective": 24, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE_PRE_RULE {"error": "FileNotFoundError", "rc": 4, "stderr_tail": []}
ORACLE PASS
```

- SOLVE NORMAL: árbol tal cual. SOLVE PROBE: copia temporal con el parche de sonda
  `docs/tasks/P14-T00h_blocking.patch`, que no se commitea. SOLVE PROBE_PRE_RULE: la original
  `route_templates.json` con el parche no es ejecutable (rc 4).
- (24, 12) es el (objective, movement_objective) de un plan FEASIBLE **medido** en
  `route_templates_d05.json`. No es un óptimo ni se afirma optimalidad.
- Ese valor coincide con el que daba la original. No se presenta como comparación: son instancias
  distintas, y el valor de la _d05 se ha medido en la _d05, no se hereda de la original.

## Test nuevo

`tests/integration/test_route_templates_d05.py` comprueba tres cosas:

- separación sin violaciones en la _d05, con `is_pre_rule` falso para ella y verdadero para la original;
- la _d05 es igual a la original salvo `instance_id` y la geometría fijada;
- el solve D-02 da executable, traza COMPLETED, plan FEASIBLE y (24, 12).

## Censo

Única edición de un test existente: `tests/unit/test_arm_separation.py`, que pasa de `(53, 25)` a
`(54, 25)`.

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00i4/check_t00i4_census.py "$PWD"`:

```
CENSUS loadable=54 violating=25
ORACLE PASS
```

## Suite completa

SUITE COMPLETA (run_suite.sh): 1880 passed, 0 failed, exit 0

`$HOME/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` desde la raíz del worktree de la tarea (sin `state/`): 1880 passed in 1575.54s.
