# P14-T00g3c — Migración de tests/integration/test_benchmark_runner.py a D-05

## Qué se cambió y por qué

- `tests/integration/test_benchmark_runner.py`, primera línea de
  `test_real_cli_campaign_freezes_layouts_and_exports_recomputable_rows`: la ruta de configuración pasa de
  `experiments/comparison_tiny.yaml` a `experiments/comparison_tiny_d05.yaml`. Nada más cambia en el
  fichero; el segundo test (`test_all_failed_attempts_remain_null_without_retry_or_erasure`) sigue cargando
  `experiments/comparison_tiny.yaml`.
- `experiments/comparison_tiny_d05.yaml` (nuevo): copia byte a byte de la referencia del contrato. Respecto a
  `comparison_tiny.yaml` solo cambia: instancia `p6_joint.json` → `p6_joint_d05.json` en los 3 escenarios;
  `a_left` M0/R0 x 2.5 → 2.9; `c_right` M0/R0 x 3.5 → 3.1; R0 y 2.3 → 2.0 en los 3 candidatos. Mismos
  trabajos, semillas, presupuestos, evaluador y métodos.
- `experiments/comparison_tiny.yaml` no cambia.

Motivo: con el modo bloqueante de D-05 (parche de sonda de P14-T00h) la campaña sobre `p6_joint.json`
genera layouts cuyos brazos incumplen la regla, las filas dejan de ser `executable` y el test falla.

## Geometría de los candidatos y separación (D-05)

Alcances en `p6_joint_d05`: R0 1.05; R_source 0.85 en (1.0, 1.8); R_sink 0.85 en (5.0, 1.8).
Mínimo exigido R0–R_source y R0–R_sink: 0.85 + 1.05 + 1e-8 = 1.9 + 1e-8.

| Candidato | R0 | d(R0,R_source) | d(R0,R_sink) |
|---|---|---|---|
| a_left | (2.9, 2.0) | sqrt(1.9²+0.2²) = 1.9105 | sqrt(2.1²+0.2²) = 2.1095 |
| b_center | (3.0, 2.0) | sqrt(2.0²+0.2²) = 2.0100 | 2.0100 |
| c_right | (3.1, 2.0) | 2.1095 | 1.9105 |

Distancia mínima 1.9105 >= 0.85+1.05+1e-8. R_source–R_sink: 4.0 >= 1.7 + 1e-8.

## Asserts

Ningún assert ni valor esperado cambia. El test solo afirma propiedades estructurales (filas `executable`,
estado `FEASIBLE`, layouts iguales/distintos, hashes recomputables, presupuesto pedido 2.0 s), que vienen del
evaluador y no de la geometría concreta.

## Salida de check_patched.sh (parche de sonda en copia temporal)

```
..                                                                       [100%]
PATCHED BATCH PASS
rc=0
```

Recuperado 1 nodeid: `tests/integration/test_benchmark_runner.py::test_real_cli_campaign_freezes_layouts_and_exports_recomputable_rows`
(en la base fallaba con `PATCHED BATCH FAIL: 1 failing nodeids`). El fichero entero pasa (2 tests).

## Salida de check_diff.py

```
DIFF ORACLE PASS (1 prescribed substitution + reference config)
```

## Suite completa sin parche

`run_suite.sh -p no:cacheprovider` sobre una copia limpia del commit de la tarea (sin `state/`):
`1856 passed in 1273.73s (0:21:13)`, exit 0.

SUITE COMPLETA: 1856 passed, 0 failed

## Pendiente

`tests/integration/test_experiments.py` queda para una tarea posterior: necesita una versión `_d05` de
`traffic_blocking`, que no existe.
