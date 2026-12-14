# P14-T00g4a — Migración D-05 de tests/integration/test_audit_simulation.py

## Qué se cambió y por qué

Única línea modificada en `tests/integration/test_audit_simulation.py` (aplicación exacta de
`reference_migration.diff` con `git apply`):

```
-PORTABLE = ROOT / 'instances/perturbations/portable_cell.json'
+PORTABLE = ROOT / 'instances/perturbations/portable_cell_d05.json'
```

`portable_cell.json` es anterior a la regla de separación de brazos (D-05, INV-013). Con el modo
bloqueante de sonda de P14-T00h (`docs/tasks/P14-T00h_blocking.patch`) la ejecución sobre esa instancia
deja de ser `executable` y fallan 2 nodeids del fichero. `portable_cell_d05.json` es la variante conforme
(P14-T00e). Así el fichero queda listo para el modo bloqueante de P14-T00j.

## 2 nodeids recuperados con el parche de sonda

- `tests/integration/test_audit_simulation.py::test_legacy_and_rehashed_counter`
- `tests/integration/test_audit_simulation.py::test_terminal_and_pending_parking_restarts`

Salida de `check_patched.sh` (parche aplicado solo en una copia temporal; no se commitea):

```
..                                                                       [100%]
PATCHED BATCH PASS
```

(En la base ff1b392 la misma orden daba `PATCHED BATCH FAIL: 2 failing nodeids`.)

Regresión de la tarea anterior, `P14-T00g3d/check_patched.sh` sobre este árbol: `PATCHED BATCH PASS`.

## Oráculo de diff

Salida de `check_diff.py --git . --root .`:

```
DIFF ORACLE PASS (1 prescribed substitution)
```

## Suite completa sin parche

`run_suite.sh -p no:cacheprovider` desde la raíz de un worktree limpio sin `state/`:
`1856 passed in 1276.52s (0:21:16)`, exit 0.

SUITE COMPLETA: 1856 passed, 0 failed

## Asserts y valores esperados

Ningún assert, valor esperado, presupuesto ni parámetro cambia (check_diff.py exige igualdad exacta
salvo la ruta de PORTABLE). Los valores exactos (through_tick 9, first_incompatible_tick 10, horizonte
200, recuentos de comandos) se cumplen igual sobre `portable_cell_d05`: los 9 tests del fichero pasan
dentro de la suite completa sin parche. Ningún test se borra, salta ni marca xfail.
