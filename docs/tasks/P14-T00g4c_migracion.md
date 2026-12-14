# P14-T00g4c — Migración de `tests/integration/test_controller_deadlock.py` a `portable_cell_d05`

Tarea REFACTOR, riesgo CRITICAL (D-05, lote g4 del inventario de P14-T00h, parte c). Base: `9b49360`.

## Qué se cambió y por qué

`tests/integration/test_controller_deadlock.py` cargaba `instances/perturbations/portable_cell.json`,
instancia anterior a la regla de separación de brazos (D-05, INV-013). Con el parche de sonda de P14-T00h
(modo bloqueante) fallaban sus 2 nodeids del inventario. Además `test_no_deadlock_runs_unchanged` fija
4 plan digests y `logical_plan` incluye `instance_hash`, así que cambiar solo la ruta rompe el digest.

Se aplicó exactamente `reference_migration.diff` (7+/6- líneas), 6 sustituciones:

1. `PORTABLE` apunta a `instances/perturbations/portable_cell_d05.json`.
2. El comentario de la tabla `expected` dice que los digests se volvieron a medir sobre
   `portable_cell_d05` en P14-T00g4c (2 líneas).
3. Los 4 digests de la tabla `expected`:
   - `n2`: `caaff51c2242b0ddc12bd2cd46a1d0fed965d8b4d86be5868f4f726e0a8bb63e`
   - `n3`: `dd1b59458ae640871c6c30d848f5953519373df9e59e701da99db557aeae0f00`
   - `delays`: `f61c1429308e3f452109a955542c189aee1b3eecb6f51d82de86274823cd032c`
   - `cancel`: `26a09be80b88d6ce4b5210cb36d438d3255ae10512c8097a0157e3b1fcf7433d`

**Ningún assert ni makespan cambia**: los makespans siguen siendo 28/44/51/44, y los estados, asserts,
configuración y docstrings quedan byte a byte (lo exige `check_diff.py`). No se borra, salta ni marca
xfail ningún test. No se toca `src/`, `instances/`, `experiments/` ni `docs/decisions/`; el parche de sonda
no se commitea.

## Justificación de los 4 digests (evidencia independiente, AGENTS.md §8)

`check_logical.py` ejecuta los 4 casos sobre `portable_cell` y `portable_cell_d05` con entradas construidas
por sí mismo y compara `logical_plan`. Columnas: caso, makespan antigua, makespan nueva, claves del plan
lógico que difieren, prefijo del digest nuevo.

```
$ "$HOME/fms_venv/bin/python" -I "$HOME/fms_agent_runs/tasks/P14-T00g4c/check_logical.py"
n2 28 28 ['instance_hash'] caaff51c2242
n3 44 44 ['instance_hash'] dd1b59458ae6
delays 51 51 ['instance_hash'] f61c1429308e
cancel 44 44 ['instance_hash'] 26a09be80b88
LOGICAL ORACLE PASS (4 cases: same makespan, logical plan differs only in instance_hash, digests match)
rc=0
```

En los 4 casos el makespan es el mismo y el plan lógico solo difiere en `instance_hash`; el digest nuevo
coincide con el prescrito. El cambio de digest se debe únicamente a la identidad de la instancia (INV-012).

## Modo bloqueante de sonda (parche de P14-T00h en copia temporal)

Se recuperan los 2 nodeids:

- `tests/integration/test_controller_deadlock.py::test_blocked_without_cycle_is_not_deadlock`
- `tests/integration/test_controller_deadlock.py::test_no_deadlock_runs_unchanged`

```
$ sh "$HOME/fms_agent_runs/tasks/P14-T00g4c/check_patched.sh"
..                                                                       [100%]
PATCHED BATCH PASS
rc=0
```

En la base (`9b49360`) la misma orden daba `PATCHED BATCH FAIL: 2 failing nodeids`.
El de P14-T00g4b (`sh "$HOME/fms_agent_runs/tasks/P14-T00g4b/check_patched.sh"`) sigue en `PATCHED BATCH PASS`.

## Diff exacto

```
$ /usr/bin/python3 -I "$HOME/fms_agent_runs/tasks/P14-T00g4c/check_diff.py" --git . --root .
DIFF ORACLE PASS (6 prescribed substitutions in 1 files)
rc=0
```

Alcance (AC4): `git diff --name-only 9b49360 HEAD -- src instances experiments tests tools pyproject.toml`
solo lista `tests/integration/test_controller_deadlock.py` (rc=0 de la comprobación).

## Suite completa sin parche

`"$HOME/fms_prompts/fms/tools/run_suite.sh" -p no:cacheprovider` desde la raíz del árbol (sin `state/`),
sobre `b5f9b94`: `1856 passed in 1281.97s (0:21:21)`, exit 0.

SUITE COMPLETA: 1856 passed, 0 failed
