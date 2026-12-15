# P14-T00g6d — Migración D-05 de `tests/unit/test_paired_realizations.py` (3 nodeids)

## Qué se cambió y por qué

La regla D-05 (separación de brazos, INV-013) solo puede pasar a modo bloqueante (P14-T00j)
cuando ningún test use una instancia que la incumple. En `tests/unit/test_paired_realizations.py`, el fixture
`scenario` cargaba `instances/tiny/mission_interleaving.json`, que es anterior a la regla. Con el parche de sonda
de P14-T00h fallaban por eso 3 nodeids (ERROR en el fixture).

El cambio aplica exactamente `reference_migration.diff`, que sustituye 1 línea:

- Línea 76: `'instances/tiny/mission_interleaving.json'` → `'instances/tiny/mission_interleaving_d05.json'`
  (versión conforme de P14-T00i2: tiene los mismos trabajos, máquinas, muelles y vehículos, y solo cambian la
  posición y el alcance de los brazos).

No cambia ningún assert, parámetro, docstring ni comentario. La línea 182 (`instances/benchmarks/route_templates.json`)
se deja intacta a propósito, y el parche de sonda no se commitea.

## Evidencia

Con el parche de sonda se recuperan los 3 nodeids:

- `tests/unit/test_paired_realizations.py::test_checkpoint_resume_with_job_sequence`
- `tests/unit/test_paired_realizations.py::test_job_sequence_pairs_plan_and_greedy`
- `tests/unit/test_paired_realizations.py::test_validator_rejects_wrong_realization_key`

`sh ~/fms_agent_runs/tasks/P14-T00g6d/check_patched.sh` (exit 0):

```
...                                                                      [100%]
PATCHED BATCH PASS
```

`/usr/bin/python3 -I ~/fms_agent_runs/tasks/P14-T00g6d/check_diff.py --git . --root .` (exit 0):

```
DIFF ORACLE PASS (1 prescribed substitutions in 1 files)
```

Suite completa sin parche: `run_suite.sh -p no:cacheprovider` en un worktree temporal del commit de la migración, exit 0:

```
1877 passed in 1425.77s (0:23:45)
```

SUITE COMPLETA: 1877 passed, 0 failed

## Qué queda

- `test_job_sequence_ordinal_multi_operation` (el cuarto nodeid de este fichero): usa `instances/benchmarks/route_templates.json`,
  que incumple D-05, y necesita antes `route_templates_d05`.
- test_plan_execution, test_plan_execution_shift, test_science_audit y test_transport_delay (lote g5).
- El lote g8.
- P14-T00j (D-05 bloqueante).
