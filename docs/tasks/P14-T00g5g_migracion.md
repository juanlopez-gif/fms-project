# P14-T00g5g — Migración D-05 de `test_portability_requires_each_declared_outcome`

## Qué se cambió y por qué

- Fichero: `tests/integration/test_science_audit.py`, test `test_portability_requires_each_declared_outcome`.
- Motivo (D-05, ARM SEPARATION, INV-013): el test lee `experiments/portability.json`, que apunta a tres
  instancias de perturbación anteriores a la regla: `portable_cell.json`, `narrow_access.json` y
  `blocked_access.json`. Con el modo bloqueante de sonda de P14-T00h salen INVALID por ARM_SEPARATION.
- Cambio: la línea que validaba la configuración directamente se sustituye por cuatro líneas que leen el
  texto, sustituyen `instances/perturbations/<name>.json` por `instances/perturbations/<name>_d05.json`
  para las tres instancias y validan el texto resultante. Las versiones `*_d05` vienen de P14-T00e y tienen
  una matriz de portabilidad idéntica.
- Sigue el precedente de P14-T00g1: `experiments/portability.json` **no se edita**; tampoco ninguna instancia.
- Ningún assert cambia (el oráculo de diff lo comprueba byte a byte); ningún test se borra, se salta ni se marca xfail.
- El parche de sonda `docs/tasks/P14-T00h_blocking.patch` no se aplica ni se commitea (solo en copia temporal).

## Evidencia

`check_patched.sh` (parche de sonda en copia temporal), 1 nodeid recuperado
(`tests/integration/test_science_audit.py::test_portability_requires_each_declared_outcome`):

```
.                                                                        [100%]
PATCHED BATCH PASS
```

`check_diff.py --git . --root .`:

```
DIFF ORACLE PASS (reference migration applied exactly to 1 file)
```

`run_suite.sh -p no:cacheprovider` completo, sin parche, en worktree temporal del commit migrado:

```
1880 passed in 1446.91s (0:24:06)
```

SUITE COMPLETA: 1880 passed, 0 failed

## Qué queda

`test_plan_execution_shift`, `test_transport_delay` (lote g5), el lote g8 y P14-T00j (modo bloqueante de D-05).
