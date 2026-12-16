# P14-T00g5f — migración de test_plan_execution.py a cell_d05 (D-05, lote g5 parte f)

## Qué cambia y por qué

D-05 (separación de brazos, INV-013) solo puede hacerse bloqueante (P14-T00j) cuando ningún test use sin
declararlo una instancia que incumple la regla. `tests/integration/test_plan_execution.py` usaba
`instances/demo/cell.yaml`, anterior a la regla, en sus 6 tests. `instances/demo/cell_d05.yaml` (P14-T00c3)
es la versión conforme.

Se aplicó exactamente `reference_migration.diff` (25+/11-):

- `CELL` pasa a `instances/demo/cell_d05.yaml`.
- Nueva constante `CELL_PRE_RULE = instances/demo/cell.yaml`, con un comentario de 2 líneas (KEEP_PRE_RULE, P14-T00j).
- `DELAYED` pasa de un retraso de proceso uniforme 1..3 a un retraso de manipulación uniforme 1..1 (se conserva seed 17), con un comentario de 2 líneas.
- La fixture `canonical` se factoriza en `_solve(tmp_path_factory, path)` y se añade la fixture `canonical_pre_rule`.
- `test_unsafe_hold_is_detected_and_published_invalid` y `test_cli_publishes_unsafe_hold_with_exit_4` usan `canonical_pre_rule` y `CELL_PRE_RULE`.

Ningún assert cambia, y tampoco NOMINAL, UNSAFE ni los docstrings.

## Medición del Decisor (resumen de decider_evidence.txt)

- Cambiar solo la ruta a cell_d05 deja 4 de 6 nodeids en rojo con el parche de sonda.
- En cell_d05, DELAYED con proceso 1..3 da SAFE_STOP_FAILED en las semillas 0..39 (J0_O0 PROCESS termina tarde en 15; el drenaje se rechaza por LOCATION_CAPACITY en dock_M0, t=18). Con manipulación 1..1 se cumplen todas las aserciones de `test_deviation_holds_without_retiming`, así que DELAYED pasa a ese retraso.
- El caso de drenaje inseguro (UNSAFE: C_source tardío de J3 mientras el EMPTY_MOVE de otro AMR vuela al mismo muelle) se reproduce en cell.yaml (control positivo HIT) y en 0 de más de 400 configuraciones de instancias _d05. Por eso sus 2 tests siguen sobre cell.yaml, declarado como CELL_PRE_RULE.

## Resultados

check_patched.sh (parche de sonda de P14-T00h en una copia temporal), 4 nodeids recuperados:

```
....                                                                     [100%]
PATCHED BATCH PASS
```

check_diff.py:

```
DIFF ORACLE PASS (reference migration applied exactly to 1 file)
```

run_suite.sh completo sin parche (`-p no:cacheprovider`, exit 0, "1880 passed in 1450.23s"):

SUITE COMPLETA: 1880 passed, 0 failed

## Nodeids KEEP_PRE_RULE (los decide P14-T00j)

- tests/integration/test_plan_execution.py::test_unsafe_hold_is_detected_and_published_invalid
- tests/integration/test_plan_execution.py::test_cli_publishes_unsafe_hold_with_exit_4

## Qué queda

test_plan_execution_shift, test_science_audit y test_transport_delay (lote g5), el lote g8 y P14-T00j.
