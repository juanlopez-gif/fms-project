# P14-T00g4f — Migración D-05, lote g4 parte f (última)

## Qué se cambió y por qué

D-05 (separación de brazos, INV-013) solo puede hacerse bloqueante (P14-T00j) cuando ningún test que exige
ejecutable use una instancia que incumple la regla. `tests/integration/test_p13_t09c_completeness.py` y
`tests/integration/test_p13_t09d_stall.py` usaban `instances/demo/cell.yaml` e
`instances/perturbations/portable_cell.json`, que son anteriores a la regla. Con el parche de sonda de P14-T00h
fallaban sus 16 nodeids (ERROR en las fixtures y FAILED en `test_portable_cell_does_not_stall`).

Se aplicó exactamente `reference_migration.diff`, que hace 4 sustituciones de ruta:

- `test_p13_t09c_completeness.py`, fixture `cell`: `instances/demo/cell.yaml` → `instances/demo/cell_d05.yaml`.
- `test_p13_t09c_completeness.py`, fixture `portable`: `instances/perturbations/portable_cell.json` → `instances/perturbations/portable_cell_d05.json`.
- `test_p13_t09d_stall.py`, fixture `cell`: `instances/demo/cell.yaml` → `instances/demo/cell_d05.yaml`.
- `test_p13_t09d_stall.py`, `test_portable_cell_does_not_stall`: `instances/perturbations/portable_cell.json` → `instances/perturbations/portable_cell_d05.json`.

No cambia ningún assert, rama, constante, fixture, docstring ni comentario. No se borra, salta ni marca
como xfail ningún test.

## Por qué EXACT_VALUE y por qué se conserva la intención

El inventario de P14-T00h clasificó los dos ficheros como EXACT_VALUE. Esperan DEADLOCK y certificados de
espera de orden sobre cell/portable_cell, y tienen ramas por estado (`if status == 'FEASIBLE': return`,
`if status == 'DEADLOCK'`, `if park in rows`). Que el interbloqueo aparezca depende de la geometría, y
podría no darse en las instancias *_d05.

`check_nonvacuous.sh` comprueba que, sobre cell_d05, las ramas por estado siguen el mismo camino DEADLOCK
que sobre cell: S3 acaba en DEADLOCK con 3 STALL (2 adoptados), los desvíos aparcan en filas y las cuotas 0
y 1 acaban en DEADLOCK. Ninguna rama queda vacía:

```
BRANCHES instances/demo/cell_d05.yaml {"detour_park_in_rows": [true, true], "quota0_status": "DEADLOCK", "quota1_status": "DEADLOCK", "s3_adopted_stalls": 2, "s3_stalls": 3, "s3_status": "DEADLOCK"}
NONVACUOUS PASS
```

## Comprobaciones

Con el parche de sonda, `check_patched.sh` recupera los 16 nodeids del inventario (lote g4):

```
................                                                         [100%]
PATCHED BATCH PASS
```

`check_diff.py --git . --root .`:

```
DIFF ORACLE PASS (4 prescribed substitutions in 2 files)
```

`check_patched.sh` de P14-T00g4e (regresión de la parte anterior del lote): `PATCHED BATCH PASS`.

Suite completa sin parche (`run_suite.sh -p no:cacheprovider`, en un worktree limpio sin `state/`):
`1856 passed in 1457.27s`, exit 0.

SUITE COMPLETA: 1856 passed, 0 failed

## Cierre

Ningún assert cambia. Con esta tarea queda cerrado el lote g4. Quedan los lotes g5–g8 y P14-T00j.
