# P15-CI6 — Reparación de main (ruff F401)

## Diagnóstico
CI del merge de P15-T03a2 (d9fad12, run 51435991067): falla el paso "Ruff (pyflakes rules)" con
F401 `math` imported but unused en `tools/p15_baseline/run.py:32`. Los checks del contrato de
P15-T03a2 no ejecutaban ruff.

## Corrección
Borrada la línea `import math` de `tools/p15_baseline/run.py` (1 línea borrada, 0 añadidas).

## Salida tras la corrección
mechanical_checks[0] (ruff 0.14.0, `--select F`, mismas rutas y exclusión de la CI):

    All checks passed!

mechanical_checks[4] (`run_suite.sh tests/integration/test_p15_baseline.py -q -p no:cacheprovider`):

    ......                                                                   [100%]
