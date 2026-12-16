# P14-T00g8 — Migración de los 5 tests de layout a la familia conforme con D-05

Tarea REFACTOR, riesgo CRITICAL. Último lote de migración EXACT_VALUE del inventario de P14-T00h (lote g8).

## Qué se cambió y por qué

D-05 (separación de brazos, INV-013) solo puede hacerse bloqueante (P14-T00j) cuando ningún test use una
instancia que incumple la regla sin declararlo. Los 5 ficheros del lote g8 usaban la familia de layout
original (`layout_*`, `layout_manifest.json`, `experiments/layout.yaml`) y `parallel_two_jobs.json`,
anteriores a la regla. P14-T00i5 creó la familia conforme `layout_*_d05` (mismos objetivos exhaustivos
(13,12,13)/(15,14,15)/(14,13,14) y misma selección `center`) y P14-T00i1 creó `parallel_two_jobs_d05`.

Se aplicó exactamente `reference_migration.diff` (15 líneas, solo rutas):

- `instances/tiny/layout_design_center.json` → `layout_design_center_d05.json` (test_layout_contract.py, test_layout.py, test_parallel_layout_search.py).
- `experiments/layout.yaml` → `experiments/layout_d05.yaml` (test_layout_contract.py ×2, test_layout_cli.py, test_layout.py ×2, test_layout_enumeration.py, test_parallel_layout_search.py).
- `layout_{scenario}_{candidate}.json` → `layout_{scenario}_{candidate}_d05.json` y `layout_manifest.json` → `layout_manifest_d05.json` ×2 (test_layout_enumeration.py).
- `instances/tiny/parallel_two_jobs.json` → `parallel_two_jobs_d05.json` ×2 (test_parallel_layout_search.py).

Ningún assert ni valor esperado cambia; ningún parámetro ni docstring; ningún test borrado, saltado ni
marcado xfail. `experiments/parallel_layout_uniform.yaml` e `instances/demo/cell.yaml` no cambian.
No se toca `src/`, `instances/`, `experiments/` ni `results/`; el parche de sonda no se commitea.

## Evidencia

Oráculo de diff (`check_diff.py --git . --root .`):

```
DIFF ORACLE PASS (reference migration applied exactly to 5 files)
```

Con el parche de sonda de P14-T00h en una copia temporal (`check_patched.sh`), los 79 nodeids de
`nodeids.txt` (todos fallaban en la base 1b6d8c9) pasan ahora — 79 nodeids recuperados:

```
PATCHED BATCH PASS
```

Suite completa sin parche (`run_suite.sh -p no:cacheprovider`, copia temporal del árbol, exit 0):

SUITE COMPLETA: 1899 passed, 0 failed

Alcance (AC3): `git diff --name-only 1b6d8c9 -- src instances experiments results tests tools pyproject.toml`
solo lista los 5 ficheros de `scope.txt`.

## Qué queda

- El test de traffic_blocking (lote g3).
- P14-T00j: activar el modo bloqueante de D-05.
