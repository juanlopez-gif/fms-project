# P14-CI4 — Reparación de main (ruff F401)

## Diagnóstico
CI de GitHub del merge de P14-T00c (4473364, run 49041079930): la suite pasa, pero el paso
`Ruff (pyflakes rules)` falla con `F401 pytest imported but unused` en
`tests/unit/test_arm_separation.py:9:8`. El fichero no usa `pytest.` en ningún sitio.

## Corrección
Se borra la línea `import pytest` (única modificación del fichero). Sin `noqa`, sin cambios de CI ni de src.

## Salida de AC1–AC3
- AC1: `ruff==0.14.0 check --select F --no-cache --extend-exclude tools/campaigns/legacy src tests tools`
  → `All checks passed!` (exit 0). En la base: F401, exit 1.
- AC2: `git diff --numstat` del fichero → `0	1` (una línea borrada, `import pytest`).
- AC3: `pytest tests/unit/test_arm_separation.py` → `9 passed`.
- AC6: `run_suite.sh -q -p no:cacheprovider` → exit 0.
