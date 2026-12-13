# P14-T00g3a — Migración de tests/unit/test_ordered_mission_bounds.py a p6_joint_d05

## Qué se cambió

Una sola línea, en `tiny()`: `instances/tiny/p6_joint.json` → `instances/tiny/p6_joint_d05.json`
(idéntica a `reference_migration.diff`). No cambia ningún assert, valor esperado, umbral, semilla ni test.

## check_patched.sh (parche de sonda de P14-T00h en copia temporal)

Base b5fb594: `PATCHED BATCH FAIL: 4 failing nodeids` (ERROR de fixture initial_approach).
Con la migración:

```
........                                                                 [100%]
PATCHED BATCH PASS
rc=0
```

Se recuperan los 4 nodeids:
- test_initial_approach_closes_the_gap_against_the_finite_oracle
- test_empty_speed_violation_within_nominal_tolerance_has_no_exact_gap
- test_closed_dock_profile_matches_tiny_exact_witness
- test_closed_dock_witness_checks_the_exact_end_pose_without_rounding

## check_diff.py

```
renamed lines: 1
DIFF ORACLE PASS
rc=0
```

## Suite completa sin parche

`run_suite.sh -q -p no:cacheprovider` en un worktree temporal del commit de la migración: exit 0,
1856 tests en verde (sin F/E/s/x en la salida de progreso; el modo -q no imprime línea resumen).

SUITE COMPLETA: 1856 passed, 0 failed

## Por qué ningún valor exacto cambia

- (13,5) se contrasta en cada ejecución con `enumerate_joint` exhaustivo dentro de
  `test_initial_approach_closes_the_gap_against_the_finite_oracle`; el test pasa sobre p6_joint_d05.
- (12,4) de p6_joint_d05 es el oráculo de P14-T00f (enumeración exhaustiva y CP-SAT).
- p6_joint_d05 solo difiere de p6_joint en posición y alcance de brazos (P14-T00f).

## Fuera de alcance

Los otros 3 ficheros del lote g3 (test_benchmark_runner.py, test_experiments.py,
test_parallel_makespan_bounds.py; 13 nodeids) quedan para una tarea posterior con medición
independiente: construyen geometría propia y no migran por renombrado puro.
