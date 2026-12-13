# P14-T00g2 — Migración del lote g2 a instancias *_d05 (D-05)

Tarea REFACTOR, riesgo CRITICAL. Base: `main` 5cfb232. Contrato: `P14-T00g2/contract.v1.json`.

## Qué se cambió

Solo rutas de instancia; ningún assert, valor esperado, umbral, semilla ni parámetro. 17 líneas
renombradas, 0 borradas, 0 insertadas (idéntico a la migración de referencia del Decisor).

| Fichero | Renombrados |
|---|---|
| `tests/adversarial/test_experiment_contract.py` | 5 × `instances/tiny/p6_joint.json` → `p6_joint_d05.json` |
| `tests/adversarial/test_parallel_terminal_policy.py` | 1 × `p6_joint.json` → `p6_joint_d05.json` |
| `tests/adversarial/test_perturbation_contract.py` | 1 × `p6_joint.json` → `p6_joint_d05.json` |
| `tests/integration/test_physical_audit.py` | 4 × `p6_joint.json` → `p6_joint_d05.json` |
| `tests/integration/test_spacetime_cli.py` | 1 × `p6_joint.json` → `p6_joint_d05.json` |
| `tests/unit/test_scientific_report.py` | 1 × `p6_joint.json` → `p6_joint_d05.json`; `perturbations/blocked_access.json` → `blocked_access_d05.json`; `perturbations/portable_cell.json` → `portable_cell_d05.json` |
| `tests/unit/test_spacetime_model.py` | 1 × `p6_joint.json` → `p6_joint_d05.json` |
| `tests/unit/test_spatial_movement_metrics.py` | 1 × `p6_joint.json` → `p6_joint_d05.json` |

No se tocan `tests/unit/test_spacetime_enumeration.py` (KEEP_PRE_RULE, queda para P14-T00j),
`instances/`, `src/` ni el parche de sonda (no se commitea).

## check_patched.sh (parche de sonda de P14-T00h en copia temporal)

Base 5cfb232: `PATCHED BATCH FAIL: 80 failing nodeids`. Tras la migración, los 80 nodeids del lote se
recuperan:

```
...................................................................      [100%]
PATCHED BATCH PASS
```
exit 0.

## check_diff.py (oráculo de diff contra 5cfb232)

```
renamed lines: 17
DIFF ORACLE PASS
```
exit 0.

## Suite completa sin parche (run_suite.sh -q -p no:cacheprovider, worktree limpio sin state/)

SUITE COMPLETA: 1856 passed, 0 failed

(1856 tests, ninguno saltado ni fallido; exit 0.)

## Por qué ningún valor exacto cambia

`p6_joint_d05.json` solo difiere de `p6_joint.json` en la posición y el alcance de los tres brazos
(mismo grid, trabajos, vehículos y horizonte). El óptimo (12,4) de `p6_joint_d05` es el oráculo
independiente de P14-T00f (enumeración exhaustiva y CP-SAT). Los valores (13,5) y (14,6) de
`tests/unit/test_spacetime_model.py` se contrastan en cada ejecución con la enumeración exhaustiva
`enumerate_joint` dentro del propio test (`compare()`), así que no se afirman a ciegas sobre la nueva
instancia. `check_diff.py` garantiza que ningún assert ni valor cambió byte a byte.
