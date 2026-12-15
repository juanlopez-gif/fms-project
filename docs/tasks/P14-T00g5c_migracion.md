# P14-T00g5c — migración D-05 de tests/integration/test_observation_basis.py

## Qué cambia y por qué
D-05 (separación de brazos) solo puede hacerse bloqueante (P14-T00j) cuando ningún test que exige
ejecutable use instancias anteriores a la regla. Este fichero cargaba `instances/perturbations/portable_cell.json`
(constante `INSTANCE`) e `instances/tiny/mission_wait.json` (`test_terminal_parking_waits_for_the_last_unload`).
Se sustituyen por `portable_cell_d05.json` (creada en P14-T00e) y `mission_wait_d05.json` (creada en P14-T00i2):
mismos trabajos, máquinas, muelles y vehículos; solo cambian posición y alcance de los brazos.
Se aplicó exactamente `reference_migration.diff` (2 líneas). Ningún assert, parámetro, docstring ni comentario cambia.

## Evidencia
check_patched.sh (parche de sonda de P14-T00h en copia temporal): los 5 nodeids del inventario pasan.

```
.....                                                                    [100%]
PATCHED BATCH PASS
```

check_diff.py:

```
DIFF ORACLE PASS (2 prescribed substitutions in 1 files)
```

check_patched.sh de P14-T00g6a: `PATCHED BATCH PASS`.

Suite completa sin parche (run_suite.sh -p no:cacheprovider, árbol de la rama, ciclo 2):

```
1874 passed in 1421.65s (0:23:41)
```

SUITE COMPLETA: 1874 passed, 0 failed

En el ciclo 1, una ejecución anterior dio 1 failed: tests/integration/test_decomposed_pipeline.py::test_required_demo_pipeline[cell_d05], con plan_hash distinto entre dos solve. Ese test queda fuera de este fichero y en esta ejecución pasa: parece un no determinismo intermitente previo (posible hallazgo).

## Qué queda
- g5: test_plan_execution, test_plan_execution_shift, test_transport_delay, test_parallel_planner (8 casos
  requieren medir datos nuevos) y test_science_audit (depende de experiments/portability.json).
- g6: 4 ficheros (test_coherent_labels, test_residual_model, test_spatial_portfolio, test_paired_realizations).
- g8 y P14-T00j (modo bloqueante).
