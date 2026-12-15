# P14-T00g5b — Migración D-05: test_strategies.py (lote g5) y lote g7 completo

## Qué se cambió y por qué

D-05 (separación de brazos, INV-013) solo puede pasar a modo bloqueante (P14-T00j) cuando ningún test que
exige un plan ejecutable use una instancia que incumple la regla. Estos 6 ficheros usaban instancias
anteriores a la regla:

| Fichero | Ruta antigua | Ruta nueva |
|---|---|---|
| `tests/integration/test_strategies.py` (fixture `portable`) | `instances/perturbations/portable_cell.json` | `instances/perturbations/portable_cell_d05.json` |
| `tests/integration/test_strategies.py` (fixture `two`) | `instances/tiny/parallel_two_jobs.json` | `instances/tiny/parallel_two_jobs_d05.json` |
| `tests/integration/test_simulation_strategy_cli.py` (`INSTANCE`) | `instances/tiny/parallel_two_jobs.json` | `instances/tiny/parallel_two_jobs_d05.json` |
| `tests/integration/test_strategy_s2.py` (`rel`) | `instances/tiny/parallel_two_jobs.json` | `instances/tiny/parallel_two_jobs_d05.json` |
| `tests/integration/test_strategy_s3.py` (`rel`) | `instances/tiny/parallel_two_jobs.json` | `instances/tiny/parallel_two_jobs_d05.json` |
| `tests/unit/test_repair_affected.py` (`--instance`, línea 105) | `instances/tiny/parallel_two_jobs.json` | `instances/tiny/parallel_two_jobs_d05.json` |
| `tests/unit/test_repair_geometric.py` (`INSTANCE`) | `instances/tiny/parallel_two_jobs.json` | `instances/tiny/parallel_two_jobs_d05.json` |

Son 7 líneas de ruta. Ningún assert, parámetro, constante, docstring ni comentario cambia. El docstring de
`test_strategies.py` que nombra parallel_two_jobs se queda igual. Se aplicó con `git apply` exactamente el
diff de referencia del Decisor.

`portable_cell_d05` viene de P14-T00e y `parallel_two_jobs_d05` de P14-T00i1. Tienen los mismos trabajos,
máquinas, muelles, vehículos y semillas que las originales. Solo cambian la posición y el alcance de
R0/R_source/R_sink, que ahora cumplen D-05.

## Por qué EXACT_VALUE y por qué se conserva la intención

El inventario de P14-T00h clasificó estos ficheros como EXACT_VALUE porque fijan valores exactos (makespan,
retrasos, recuentos, estimaciones de reparación geométrica) y entonces no existía `parallel_two_jobs_d05`.
Una migración habría exigido medir valores nuevos. P14-T00i1 creó esa instancia conforme. Con ella, los
mismos asserts siguen pasando sin tocar ningún valor, tanto con el parche de sonda como sin él. Los tests
comprueban lo mismo que antes: estrategias S0–S3, la CLI `fms simulate --strategy`, la reparación S2, la
reoptimización S3 y la reparación geométrica y de afectadas, ahora sobre instancias conformes con D-05.

## Evidencia

Oráculo de parche (`check_patched.sh` de P14-T00g5b sobre el commit de la migración, con el parche de sonda
de P14-T00h en una copia temporal). Recupera los 40 nodeids del inventario que fallaban en la base
(base: "PATCHED BATCH FAIL: 40 failing nodeids"):

```
PATCHED BATCH PASS
```

`check_patched.sh` de P14-T00g5a sobre el mismo árbol: `PATCHED BATCH PASS`.

Oráculo de diff (`check_diff.py --git . --root .`):

```
DIFF ORACLE PASS (7 prescribed substitutions in 6 files)
```

Alcance (AC3): exit 0. Fuera de los 6 tests no cambia nada en src/, instances/, experiments/, results/,
tests/, tools/ ni pyproject.toml.

Suite completa sin parche (`run_suite.sh -p no:cacheprovider`, exit 0; `1859 passed in 1419.90s`):

SUITE COMPLETA: 1859 passed, 0 failed

## Qué queda

Según el plan del contrato quedan 5 ficheros del lote g5 (los que el contrato excluye como no objetivo:
test_transport_delay, test_plan_execution, test_plan_execution_shift, test_science_audit,
test_observation_basis y test_parallel_planner, según los asigne el inventario), los lotes g6 y g8 y, al
final, P14-T00j (D-05 bloqueante).
