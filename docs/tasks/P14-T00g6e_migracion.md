# P14-T00g6e — Migración D-05 de `tests/unit/test_paired_realizations.py` (cuarto nodeid)

## Qué se cambió y por qué

La regla D-05 (separación de brazos, INV-013) solo puede hacerse bloqueante (P14-T00j) cuando ningún test use
una instancia que la incumple. `test_job_sequence_ordinal_multi_operation` cargaba
`instances/benchmarks/route_templates.json`, anterior a la regla (R0 a 2,02 de R_source/R_sink), y con el
parche de sonda de P14-T00h fallaba (instancia INVALID por ARM_SEPARATION).

El cambio aplica exactamente `reference_migration.diff`, que sustituye 1 línea:

- Línea 182: `'instances/benchmarks/route_templates.json'` → `'instances/benchmarks/route_templates_d05.json'`
  (versión conforme creada por P14-T00i4, con los mismos trabajos; solo cambian la posición y el alcance de los brazos).

No cambia ningún assert, parámetro, semilla, docstring (sigue nombrando `route_templates`) ni comentario, y la
línea 76 (migrada en P14-T00g6d) queda intacta. El parche de sonda no se commitea.

## Evidencia

Con el parche de sonda se recupera 1 nodeid:

- `tests/unit/test_paired_realizations.py::test_job_sequence_ordinal_multi_operation`

`sh ~/fms_agent_runs/tasks/P14-T00g6e/check_patched.sh` (exit 0):

```
.                                                                        [100%]
PATCHED BATCH PASS
```

`/usr/bin/python3 -I ~/fms_agent_runs/tasks/P14-T00g6e/check_diff.py --git . --root .` (exit 0):

```
DIFF ORACLE PASS (1 prescribed substitutions in 1 files)
```

Suite completa sin parche: `run_suite.sh -p no:cacheprovider -q` en una copia temporal (sin `state/`) de los
ficheros versionados del árbol migrado, exit 0. Con `-q` no salió línea de resumen; el total sale de contar los
indicadores de progreso: 1880 `.`, ninguna `F`, `E`, `s` ni `x`.

SUITE COMPLETA: 1880 passed, 0 failed

Con esto `tests/unit/test_paired_realizations.py` queda completo con el parche de sonda: sus 4 nodeids
afectados (3 en P14-T00g6d y este) pasan.

## Qué queda

- test_plan_execution, test_plan_execution_shift, test_science_audit y test_transport_delay (lote g5).
- El lote g8.
- P14-T00j (D-05 bloqueante).
