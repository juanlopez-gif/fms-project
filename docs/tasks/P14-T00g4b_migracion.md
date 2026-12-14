# P14-T00g4b — Migración D-05 de test_path_blocked.py y test_p13_completeness_oracle.py

## Qué se cambió y por qué

Aplicación exacta de `reference_migration.diff` con `git apply` (commit 003d120): 4 líneas en 2 ficheros.

- `tests/integration/test_path_blocked.py`: `PORTABLE` → `instances/perturbations/portable_cell_d05.json`;
  en `test_plan_execution_through_a_block_is_not_executable`, `cell` → `instances/demo/cell_d05.yaml`.
- `tests/unit/test_p13_completeness_oracle.py`: `PORTABLE_PATH` y la ruta `path` del manifiesto en
  `_manifest` → `instances/perturbations/portable_cell_d05.json` (la etiqueta `portable_cell` no cambia).

`portable_cell.json` y `demo/cell.yaml` son anteriores a la regla de separación de brazos (D-05, INV-013).
Con el modo bloqueante de sonda de P14-T00h (`docs/tasks/P14-T00h_blocking.patch`) la ejecución sobre ellas
deja de ser `executable`. Las variantes `*_d05` (P14-T00e, P14-T00c3) son conformes. Así los dos ficheros
quedan listos para el modo bloqueante de P14-T00j.

## 21 nodeids recuperados con el parche de sonda

En la base eb1581f, `check_patched.sh` daba `PATCHED BATCH FAIL: 21 failing nodeids`. Son estos:

- `tests/integration/test_path_blocked.py::test_baseline_moves`
- `tests/integration/test_path_blocked.py::test_block_combined_with_transport_delay`
- `tests/integration/test_path_blocked.py::test_block_is_nonpreemptive_for_a_begun_movement`
- `tests/integration/test_path_blocked.py::test_block_is_respected_and_resumes_exactly_at_its_end[cfg0-0-1-6]`
- `tests/integration/test_path_blocked.py::test_block_is_respected_and_resumes_exactly_at_its_end[cfg1-1-9-13]`
- `tests/integration/test_path_blocked.py::test_checkpoints_resume_with_blocks_in_the_configuration`
- `tests/integration/test_path_blocked.py::test_innocuous_block_leaves_the_trace_identical[cfg0]`
- `tests/integration/test_path_blocked.py::test_innocuous_block_leaves_the_trace_identical[cfg1]`
- `tests/integration/test_path_blocked.py::test_observation_latency_never_starts_inside_the_block`
- `tests/integration/test_path_blocked.py::test_plan_execution_through_a_block_is_not_executable`
- `tests/integration/test_path_blocked.py::test_validator_accepts_innocuous_and_nonpreemptive_blocks[declared0]`
- `tests/integration/test_path_blocked.py::test_validator_accepts_innocuous_and_nonpreemptive_blocks[declared1]`
- `tests/integration/test_path_blocked.py::test_validator_accepts_innocuous_and_nonpreemptive_blocks[declared2]`
- `tests/integration/test_path_blocked.py::test_validator_rejects_a_start_through_a_declared_block[forged_block0-policy/2]`
- `tests/integration/test_path_blocked.py::test_validator_rejects_a_start_through_a_declared_block[forged_block1-policy/8]`
- `tests/unit/test_p13_completeness_oracle.py::test_M1_unknown_and_timeout_are_not_complete`
- `tests/unit/test_p13_completeness_oracle.py::test_M4_deadlock_with_a_manipulated_certificate_is_not_complete`
- `tests/unit/test_p13_completeness_oracle.py::test_M4_the_checker_is_always_run_again`
- `tests/unit/test_p13_completeness_oracle.py::test_cli_exit_codes`
- `tests/unit/test_p13_completeness_oracle.py::test_feasible_and_certified_deadlock_are_complete`
- `tests/unit/test_p13_completeness_oracle.py::test_feasible_not_executable_or_tampered_is_not_complete`

Salida de `check_patched.sh` sobre 003d120. El parche se aplica solo en una copia temporal y no se commitea:

```
.....................                                                    [100%]
PATCHED BATCH PASS
```

Regresión de la tarea anterior: `P14-T00g4a/check_patched.sh` sobre este árbol da `PATCHED BATCH PASS`.

## Oráculo de diff

Salida de `check_diff.py --git . --root .`:

```
DIFF ORACLE PASS (4 prescribed substitutions in 2 files)
```

## Suite completa sin parche

`run_suite.sh -p no:cacheprovider` sobre 003d120, desde un worktree limpio sin `state/` (ciclo 1;
lo registra el informe del controlador `controller_c1.md`): `1856 passed in 1278.89s`, RC=0. Este
documento es el único cambio posterior y no altera ningún test.

SUITE COMPLETA: 1856 passed, 0 failed

## Asserts y valores esperados

No cambia ningún assert, valor esperado, docstring, presupuesto ni parámetro. `check_diff.py` exige
igualdad exacta salvo las 4 rutas. Los valores exactos se cumplen igual sobre las instancias `*_d05`
(instante de movimiento t == 4, configuraciones 0-1-6 y 1-9-13, veredictos de completitud). Ningún test
se borra, se salta ni se marca xfail.
