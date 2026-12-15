# P14-T00g6c — Migración D-05, lote g6 parte c

## Qué cambia y por qué

D-05 (separación de brazos, INV-013) solo puede pasar a modo bloqueante (P14-T00j) cuando ningún test
que exige `executable` use una instancia que incumple la regla. `tests/integration/test_coherent_labels.py`
y `tests/integration/test_spatial_portfolio.py` resolvían `instances/tiny/parallel_static_blocker.json`,
anterior a la regla. Se cambia en cada fichero una sola línea (la ruta de la instancia) por
`instances/tiny/parallel_static_blocker_d05.json`, creada en P14-T00i3: mismos trabajos, máquinas,
muelles, vehículos y obstáculo; solo cambian la posición y el alcance de los brazos, con el mismo resultado
D-02 (14, 6).

- `tests/integration/test_coherent_labels.py` línea 20.
- `tests/integration/test_spatial_portfolio.py` línea 21.

Ningún assert, parámetro, constante, docstring ni comentario cambia. Ningún test se borra, salta ni marca xfail.
El parche de sonda de P14-T00h no se commitea.

## Evidencia

`check_diff.py --git . --root .`:

```
DIFF ORACLE PASS (2 prescribed substitutions in 2 files)
```

`check_patched.sh` (parche de sonda de P14-T00h en una copia temporal): se recuperan los 25 nodeids del
inventario de P14-T00h para estos dos ficheros:

```
.........................                                                [100%]
PATCHED BATCH PASS
```

`check_patched.sh` de P14-T00g6b (regresión): `PATCHED BATCH PASS` (7 casos).

Suite completa sin parche (`run_suite.sh -p no:cacheprovider`, copia limpia del commit de la tarea):
`1877 passed in 1433.57s`, exit 0.

SUITE COMPLETA: 1877 passed, 0 failed

## Qué queda

- g5: `test_plan_execution`, `test_plan_execution_shift`, `test_science_audit`, `test_transport_delay`,
  `test_parallel_planner` (5 ficheros).
- g6: `test_paired_realizations`.
- g8.
- P14-T00j (D-05 bloqueante).
