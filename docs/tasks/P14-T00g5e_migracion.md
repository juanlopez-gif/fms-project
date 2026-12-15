# P14-T00g5e — Migración D-05 de `tests/unit/test_parallel_planner.py`

## Qué se cambió y por qué

La regla D-05 (separación de brazos, INV-013) solo puede pasar a modo bloqueante (P14-T00j)
cuando ningún test que exige una instancia ejecutable use instancias anteriores a la regla.
`tests/unit/test_parallel_planner.py` cargaba `instances/demo/cell.yaml` y el fixture
`tests/fixtures/parallel_two_jobs.json` (copia byte a byte de `instances/tiny/parallel_two_jobs.json`).
Las dos son anteriores a la regla, y con el parche de sonda de P14-T00h fallaban 4 nodeids del inventario.

El cambio consiste en aplicar exactamente `reference_migration.diff`, que sustituye 2 líneas:

- Línea 14: `FIXTURE = Path(__file__).parents[1] / 'fixtures' / 'parallel_two_jobs.json'` →
  `FIXTURE = Path(__file__).parents[2] / 'instances/tiny/parallel_two_jobs_d05.json'` (instancia conforme de P14-T00i1).
- Línea 79: `'instances/demo/cell.yaml'` → `'instances/demo/cell_d05.yaml'` (instancia conforme de P14-T00c3).

No cambia ningún assert, parámetro, docstring ni comentario. Se mantienen los valores exactos
(478, 356) y (483, 358). `tests/fixtures/parallel_two_jobs.json` no se toca, y el parche de sonda no se commitea.

## Evidencia

Los 4 nodeids del inventario se recuperan con el parche de sonda:

- `tests/unit/test_parallel_planner.py::test_alternate_is_retained_when_deadline_expires_during_replay`
- `tests/unit/test_parallel_planner.py::test_extended_template_never_publishes_a_longer_horizon`
- `tests/unit/test_parallel_planner.py::test_local_event_repair_never_loses_validated_incumbent`
- `tests/unit/test_parallel_planner.py::test_only_valid_alternates_seed_repair_without_replacing_better_incumbent`

`sh ~/fms_agent_runs/tasks/P14-T00g5e/check_patched.sh` (exit 0):

```
....                                                                     [100%]
PATCHED BATCH PASS
```

`/usr/bin/python3 -I ~/fms_agent_runs/tasks/P14-T00g5e/check_diff.py --git . --root .` (exit 0):

```
DIFF ORACLE PASS (2 prescribed substitutions in 1 files)
```

`sh ~/fms_agent_runs/tasks/P14-T00g6c/check_patched.sh` (exit 0, sin regresión del lote g6c):

```
PATCHED BATCH PASS
```

Suite completa sin parche: `run_suite.sh -p no:cacheprovider`, sobre una copia temporal (`git archive`) del commit de la migración, exit 0:

```
1877 passed in 1429.06s (0:23:49)
```

SUITE COMPLETA: 1877 passed, 0 failed

## Qué queda

Quedan pendientes test_plan_execution, test_plan_execution_shift, test_science_audit y test_transport_delay (lote g5), test_paired_realizations (g6), el lote g8 y P14-T00j (D-05 bloqueante).
