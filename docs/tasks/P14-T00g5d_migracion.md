# P14-T00g5d — migración de test_transport_delay.py a instancias _d05 (D-05, lote g5 parte d)

## Qué cambia y por qué

D-05 (separación de brazos, INV-013) solo puede hacerse bloqueante (P14-T00j) cuando ningún test use sin
declararlo una instancia que incumple la regla. `tests/integration/test_transport_delay.py` usaba tres
instancias anteriores a la regla: `instances/perturbations/portable_cell.json` (PORTABLE),
`instances/perturbations/narrow_access.json` (NARROW) e `instances/demo/cell.yaml` (CELL). Sus versiones
conformes son `portable_cell_d05.json` y `narrow_access_d05.json` (P14-T00e) y `cell_d05.yaml` (P14-T00c3).

Se aplicó exactamente `reference_migration.diff` (`git apply`; 22+/9- según `git diff --stat`):

- `PORTABLE` pasa a `instances/perturbations/portable_cell_d05.json`.
- `NARROW` pasa a `instances/perturbations/narrow_access_d05.json`.
- `CELL` pasa a `instances/demo/cell_d05.yaml`.
- Tras `CELL`, 3 líneas de comentario y la constante `CELL_PRE_RULE = instances/demo/cell.yaml` (KEEP_PRE_RULE, P14-T00j).
- La fixture `canonical` se divide en la función `_solve(tmp_path_factory, path)` y las fixtures de módulo
  `canonical` (CELL) y `canonical_pre_rule` (CELL_PRE_RULE).
- `test_plan_multi_vehicle_outcome_is_honest` recibe y desempaqueta `canonical_pre_rule`.

Ningún assert cambia, y tampoco docstrings, parámetros, semillas ni la CLI de
`test_plan_execution_with_transport_delay` (sigue usando `str(CELL)`, ahora cell_d05).

## Por qué test_plan_multi_vehicle_outcome_is_honest queda en cell.yaml

Ese test (8 nodeids, semillas 0..7) exige en la semilla 4 dos movimientos retenidos con VEHICLE_COLLISION
(el caso del defecto de P13-T04b). La sonda de semillas del Decisor (`probe_seeds.py`) muestra que el caso
aparece en cell.yaml con la semilla 4, pero en ninguna instancia conforme: cell_d05 (semillas 0..39),
expanded_d05, parallel_two_jobs_d05 y portable_cell_d05 (semillas 0..15) dan siempre SAFE_STOP válido con 0
vehículos pendientes. Para no perder la cobertura, el test sigue sobre cell.yaml declarado como
`CELL_PRE_RULE` (KEEP_PRE_RULE; lo decide P14-T00j), con el mismo precedente que P14-T00g5f.

## Resultados

check_patched.sh (parche de sonda de P14-T00h en una copia temporal), 6 nodeids recuperados:

```
......                                                                   [100%]
PATCHED BATCH PASS
```

check_diff.py:

```
DIFF ORACLE PASS (reference migration applied exactly to 1 file)
```

run_suite.sh completo sin parche (`-p no:cacheprovider`, copia sin `state/`, exit 0, "1880 passed in 1479.72s"):

SUITE COMPLETA: 1880 passed, 0 failed

## Nodeids KEEP_PRE_RULE (los decide P14-T00j)

- tests/integration/test_transport_delay.py::test_plan_multi_vehicle_outcome_is_honest[0..7] (8 nodeids)

## Qué queda

El lote g8 (layout_design_*), el test de traffic_blocking del lote g3 y P14-T00j.
