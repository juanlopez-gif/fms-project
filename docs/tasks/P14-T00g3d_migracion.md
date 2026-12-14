# P14-T00g3d — migración de `tests/integration/test_experiments.py` a `p6_joint_d05`

Parte d del lote P14-T00g3 (separación de brazos, D-05). Tipo REFACTOR, riesgo CRITICAL.
Base: `main` 458ffc6.

## Qué se cambió y por qué

Se aplicó exactamente `reference_migration.diff` del contrato (2 líneas):

1. `def tiny()` carga ahora `instances/tiny/p6_joint_d05.json` en vez de `instances/tiny/p6_joint.json`.
   `p6_joint.json` es anterior a la regla D-05; con el modo bloqueante, `checked_local`/`evaluate`
   exigen `executable` y los tests que usan `tiny()` fallarían.
2. `test_coordinated_arm_choice_changes_service_without_resource_change` carga `p6_joint.json`
   explícitamente (`data=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump();data['horizon']=30`).
   Su comportamiento es idéntico al de antes.

Ningún assert ni valor esperado cambia. El `(12,4)` de
`test_local_baseline_real_geometry_matches_tiny_certified_optimum` sobre `p6_joint_d05` ya lo confirmó el
oráculo exhaustivo (enumeración y CP-SAT OPTIMAL) de P14-T00f/T00g2.

## Nodeids recuperados con el modo bloqueante (4 nodeids)

- `tests/integration/test_experiments.py::test_local_baseline_real_geometry_matches_tiny_certified_optimum`
- `tests/integration/test_experiments.py::test_advance_buffer_reservation_changes_real_actions_not_capacity`
- `tests/integration/test_experiments.py::test_parking_fixed_versus_optimized_changes_real_initial_movement`
- `tests/integration/test_experiments.py::test_nearest_feasible_vehicle_not_first_id`

Salida de `sh ~/fms_agent_runs/tasks/P14-T00g3d/check_patched.sh` (parche de sonda de P14-T00h aplicado
solo en una copia temporal; no se commitea):

```
....                                                                     [100%]
PATCHED BATCH PASS
```

(En la base 458ffc6 la misma orden daba `PATCHED BATCH FAIL: 4 failing nodeids`.)

## Oráculo de diff

Salida de `/usr/bin/python3 -I ~/fms_agent_runs/tasks/P14-T00g3d/check_diff.py --git . --root .`:

```
DIFF ORACLE PASS (2 prescribed substitutions)
```

## Suite completa sin parche

`~/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` en una copia limpia del árbol de la rama
(sin `state/`): `1856 passed in 1274.49s (0:21:14)`, exit 0.

SUITE COMPLETA: 1856 passed, 0 failed

## Tests que quedan fuera

- `test_coordinated_arm_choice_changes_service_without_resource_change`: **KEEP_PRE_RULE**. Añade un
  segundo brazo (`A_slow`) que sirve la misma fuente que otro brazo. Dos brazos que sirven el mismo
  punto tienen discos de alcance que contienen ambos ese punto, luego no son disjuntos: es incompatible
  con D-05 para cualquier geometría. Se queda en `p6_joint` (pre-regla) de forma explícita y su
  tratamiento con el modo bloqueante queda para P14-T00j.
- `test_traffic_feedback_rejects_blocked_distance_design`: sin cambios; necesita una versión
  `traffic_blocking_d05` que todavía no existe y queda para una tarea posterior.
