# P14-T00i3 — parallel_static_blocker_d05 (D-05)

Instancia conforme con D-05 de `instances/tiny/parallel_static_blocker.json`, copiada byte a byte del
prototipo del Decisor (`fixtures/parallel_static_blocker_d05.json`). Solo cambian `instance_id`
(`audit_static_blocker_v1_d05`) y `position`/`reach` de R0, R_source y R_sink; horizonte 16, vehículo
`blocker`, muelles, buffers, trabajos, `solver_config` y semillas son idénticos. La original no se toca y
sigue en el registro `pre_rule`.

## Geometría de brazos (mínimo = suma de alcances + tolerancia 1e-08)

| Instancia | Brazo | Posición | Alcance |
|---|---|---|---|
| original | R0 | [3.0, 2.3] | 1.5 |
| original | R_source | [1.0, 2.0] | 1.5 |
| original | R_sink | [5.0, 2.0] | 1.5 |
| _d05 | R0 | [3.0, 2.0] | 1.05 |
| _d05 | R_source | [1.0, 1.8] | 0.85 |
| _d05 | R_sink | [5.0, 1.8] | 0.85 |

| Instancia | Pareja | Distancia | Mínimo | Resultado |
|---|---|---|---|---|
| original | R0–R_source | 2.0224 | 3.0000 | incumple |
| original | R0–R_sink | 2.0224 | 3.0000 | incumple |
| original | R_source–R_sink | 4.0000 | 3.0000 | cumple |
| _d05 | R0–R_source | 2.0100 | 1.9000 | cumple |
| _d05 | R0–R_sink | 2.0100 | 1.9000 | cumple |
| _d05 | R_source–R_sink | 4.0000 | 1.7000 | cumple |

## Oráculo de instancia

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i3/check_t00i3.py "$PWD"`:

```
ORACLE PASS
```

`fms validate-instance --instance instances/tiny/parallel_static_blocker_d05.json` (exit 0):

```
  "arm_separation": "PASS",
```

## Solve D-02 (spatial-portfolio, portfolio_strategy=portfolio)

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i3/check_t00i3_solve.py "$PWD" --pre-rule-must-fail`:

```
SOLVE NORMAL {"executable": true, "movement": 6, "objective": 14, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE {"executable": true, "movement": 6, "objective": 14, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE_PRE_RULE {"error": "FileNotFoundError", "rc": 4, "stderr_tail": []}
ORACLE PASS
```

(14, 6) es un plan **FEASIBLE medido** en la _d05 (validador independiente: ejecutable, traza COMPLETED),
no un óptimo. Coincide con el valor de la original, pero eso no se presenta como comparación: la original
incumple D-05 y, con el parche de sonda, no es ejecutable (rc 4 en la línea SOLVE PROBE_PRE_RULE).

## Censo de separación

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00i3/check_t00i3_census.py "$PWD"`:

```
CENSUS loadable=53 violating=25
ORACLE PASS
```

`tests/unit/test_arm_separation.py` cambia solo la línea del censo: `(52, 25)` → `(53, 25)`.

## Tests

- Nuevo: `tests/integration/test_parallel_static_blocker_d05.py` (3 tests: separación y registro
  `is_pre_rule`, diferencias exactas con la original, solve D-02 medido `(14, 6)`).

## Suite completa

`$HOME/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` sobre el commit 37a6f1b (rama de la tarea; los commits posteriores solo añaden este informe):

SUITE COMPLETA (run_suite.sh): 1877 passed, 0 failed, exit 0
