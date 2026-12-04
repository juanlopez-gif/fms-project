# P12-T09 — Test de aceptación de las demos con el método de D-02

## Ficheros cambiados
- `tests/integration/test_decomposed_pipeline.py`: el test antiguo pasa a `test_baseline_decomposed_pipeline`
  (aserciones de la línea base intactas); nuevo `test_required_demo_pipeline` parametrizado con `cell` y
  `expanded` que ejecuta `fms.cli solve` sin `--profile` dos veces y exige método
  `operational_portfolio_search`, `executable` y replay `COMPLETED`, `verify` = 0, makespan ≤ umbral leído de
  `docs/decisions/D-02-metodo-produccion.json`, cota del certificado > 0 con `gap.makespan_ticks` = makespan,
  pares PROCESS solapados (estricto) entre trabajos distintos > 0 y `plan_hash` idéntico entre ejecuciones.
- `docs/tasks/P12-T09_test_demos.md` (este informe).

## Cifras medidas (camino por defecto, dos ejecuciones por demo)
| Demo | Makespan | Umbral D-02 | Cota certificado | Pares PROCESS solapados | plan_hash (ambas ejecuciones) |
|---|---|---|---|---|---|
| cell | 144 | 165 | 42 | 7 | `0220965249cd74619e0f3082e617b963d074c2b25847156c2edcec3e90349713` |
| expanded | 277 | 285 | 50 | 29 | `3f8bd29f53eb42f9ccbdd6e125c0325674e1bdceee4bc9a483103d4999a620db` |

Estado de las soluciones: `FEASIBLE` (no se afirma optimalidad).

## Tiempo
`test_required_demo_pipeline` (2 casos): 198,7 s. Fichero completo (6 tests): 185,8 s. Suite completa:
1401 passed en 476 s (7 min 56 s).

## Salida del oráculo (`check_demo_test.sh "$PWD" main`)
```
2 passed in 180.50s (0:03:00)
PASS C1 tests/integration/test_decomposed_pipeline.py::test_required_demo_pipeline: 2 passed on branch
2 failed in 4.76s
PASS C2 baseline-default mutant: both cases fail
2 failed in 88.42s (0:01:28)
PASS C3 lowered-D-02-threshold mutant: both cases fail
PASS C4 thresholds read from D-02, no literals
baseline assert lines 12 missing []
PASS C5 baseline assertions preserved
PASS C6 src/ unchanged
RESULT PASS
```
