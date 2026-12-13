# P14-T00g1 — migración a instancias *_d05 (lote g1, 5 ficheros MIGRATE)

## Cambios por fichero
Solo renombrados de ruta (`portable_cell.json` → `portable_cell_d05.json`, `p6_joint.json` → `p6_joint_d05.json`, `cell.yaml` → `cell_d05.yaml`); ningún assert, test ni valor esperado cambia.

- `tests/integration/test_audit_publication.py`: renombrados de ruta.
- `tests/integration/test_deterministic_budget.py`: renombrados de ruta.
- `tests/integration/test_revealed_durations.py`: renombrados de ruta.
- `tests/unit/test_prefix_terminal.py`: renombrados de ruta.
- `tests/integration/test_perturbations.py`: renombrados de ruta y 2 líneas de mapeo `*_d05` en
  `test_data_profiles_regenerate_graphs_routes_times_and_reject_narrow_access` (rutas leídas de
  `experiments/portability.json`, que no se edita): `narrow_access_d05.json` / `blocked_access_d05.json`.

Total: 19 líneas renombradas + 2 líneas de mapeo.

## check_patched.sh (parche de sonda de P14-T00h en copia temporal)
```
PATCHED BATCH PASS
```
Los 181 nodeids que fallaban con el parche (base b0870b6: "PATCHED BATCH FAIL: 181 failing nodeids")
pasan ahora: 181 nodeids recuperados, 0 FAILED, 0 ERROR.

## check_diff.py
```
renamed lines: 19
DIFF ORACLE PASS
```

## Suite completa sin parche (run_suite.sh, exit 0)
SUITE COMPLETA: 1856 passed, 0 failed

## Nota para P14-T00j
`tests/unit/test_spacetime_enumeration.py` (KEEP_PRE_RULE) queda pendiente para esa tarea.
