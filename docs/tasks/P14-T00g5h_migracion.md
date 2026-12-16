# P14-T00g5h — Migración D-05 de tests/integration/test_plan_execution_shift.py

## Qué se cambió y por qué

D-05 (separación de brazos, INV-013) solo puede hacerse bloqueante (P14-T00j) cuando ningún test use una
instancia que incumple la regla sin declararlo. `tests/integration/test_plan_execution_shift.py` resolvía
`instances/demo/cell.yaml` (fixture `cell`) e `instances/tiny/parallel_two_jobs.json` (fixture `two`),
ambas anteriores a la regla: con el parche de sonda de P14-T00h salen INVALID por ARM_SEPARATION y los
14 nodeids del fichero fallan.

Cambio aplicado (exactamente `reference_migration.diff`, 6 líneas añadidas y 3 cambiadas):

1. Fixture `cell`: `instances/demo/cell.yaml` -> `instances/demo/cell_d05.yaml` (instancia conforme de P14-T00c3).
2. Fixture `two`: `instances/tiny/parallel_two_jobs.json` -> `instances/tiny/parallel_two_jobs_d05.json`
   (instancia conforme de P14-T00i1).
3. Nueva constante `DEFAULT_MODE = dict(seed=17, handling=dict(distribution='uniform', minimum=1, maximum=1))`
   (con 2 líneas de comentario), usada solo en la comprobación del modo por defecto de
   `test_unknown_mode_rejected_and_default_mode_unchanged`: en `cell_d05` el modo por defecto con `PROCESS`
   (seed 17, proceso 1..3) da SAFE_STOP_FAILED en lugar de SAFE_STOP (mismo fenómeno que P14-T00g5f-NF1);
   con un retraso de manipulación 1..1 (precedente DELAYED de P14-T00g5f) da SAFE_STOP.

`PROCESS`, `HANDLING`, `TRANSPORT` y `ALL3` no cambian; ningún assert ni docstring cambia; ningún test se
borra, salta ni marca xfail. La intención del ciclo de muelles se conserva en `cell_d05` (medido por el
Decisor, ev_shape.txt): shift con `PROCESS` -> DEADLOCK con certificado `order_wait` con interlock, y
SAFE_STOP_FAILED con `safe_stop_report` no válido sin él, igual que en `cell.yaml`.

## Evidencia

Oráculo con el parche de sonda (`check_patched.sh`, copia temporal, parche no commiteado); los
14 nodeids de nodeids.txt recuperados:

```
..............                                                           [100%]
PATCHED BATCH PASS
```

Oráculo de diff (`check_diff.py --git . --root .`):

```
DIFF ORACLE PASS (reference migration applied exactly to 1 file)
```

Suite completa sin parche (`run_suite.sh -p no:cacheprovider -q`, copia temporal de los ficheros
versionados, exit 0):

SUITE COMPLETA: 1880 passed, 0 failed

## Qué queda

- `tests/integration/test_transport_delay.py` (lote g5).
- Lote g8.
- P14-T00j (hacer D-05 bloqueante).
