# P14-T00g3b — Migración de tests/unit/test_parallel_makespan_bounds.py a p6_joint_d05

## Cambio
Exactamente las 2 sustituciones prescritas por el contrato:
- `tiny()` (línea 22): `instances/tiny/p6_joint.json` → `instances/tiny/p6_joint_d05.json`.
- `test_fractional_loaded_distance_is_rounded_only_after_the_motion_sum` (línea 181): `raw = tiny().model_dump()` →
  `raw = load_instance(ROOT / "instances/tiny/p6_joint.json").model_dump()`.

Ningún assert, valor esperado, cota, geometría, presupuesto ni parámetro cambia.

## Por qué
Con el parche de sonda de P14-T00h (modo bloqueante de D-05), 6 nodeids de este fichero fallaban en la base
(954dffb): `PATCHED BATCH FAIL: 6 failing nodeids`, porque `tiny()` cargaba `p6_joint.json`, del registro
pre_rule de D-05, y `verify_bundle` deja de dar executable.

## Por qué ningún valor exacto cambia
(12,4) y (14,6) se contrastan en cada ejecución con `enumerate_joint` exhaustivo dentro de
`test_relaxation_accepts_projection_of_two_pass_spatial_oracle`; (12,4) de p6_joint_d05 es además el oráculo de
P14-T00f (enumeración exhaustiva y CP-SAT). p6_joint_d05 solo difiere de p6_joint en posición y alcance de brazos.

## Por qué el test fraccional conserva p6_joint
Mueve dock_M0 a [2.6, 1.0], que en p6_joint_d05 queda a 1.077 de R0 (alcance 1.05): la cota saldría None.
El test no exige executable, no está en el inventario y pasa con el parche sobre p6_joint, así que conserva la
geometría de la base, ahora cargada explícitamente.

## Evidencia
check_diff.py:
```
DIFF ORACLE PASS (exactly the 2 prescribed substitutions)
```
check_patched.sh (con parche de sonda, copia temporal; en la base daba 6 nodeids fallidos):
```
.............                                                            [100%]
PATCHED BATCH PASS
rc=0
```
Suite completa sin parche (run_suite.sh -p no:cacheprovider, worktree limpio del commit de la migración):
```
1856 passed in 1270.26s (0:21:10)
```
SUITE COMPLETA: 1856 passed, 0 failed

## Pendiente
tests/integration/test_benchmark_runner.py y tests/integration/test_experiments.py (resto del lote g3) quedan
para una tarea posterior.
