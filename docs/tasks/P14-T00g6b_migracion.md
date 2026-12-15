# P14-T00g6b — Migración D-05: lote g6, parte b (test_residual_model.py)

## Qué se cambió y por qué

D-05 (separación de brazos, INV-013) solo puede pasar a modo bloqueante (P14-T00j) cuando ningún test que
exige un plan ejecutable use una instancia que incumple la regla. `tests/integration/test_residual_model.py`
resolvía en su fixture de módulo `two` la instancia `instances/tiny/parallel_two_jobs.json`, que es anterior a
la regla. Con el parche de sonda de P14-T00h fallaban sus 7 nodeids del inventario, todos por ERROR de esa
fixture.

| Fichero | Ruta antigua | Ruta nueva |
|---|---|---|
| `tests/integration/test_residual_model.py` (fixture `two`) | `instances/tiny/parallel_two_jobs.json` | `instances/tiny/parallel_two_jobs_d05.json` |

`parallel_two_jobs_d05` es de P14-T00i1. Tiene los mismos trabajos, máquinas, muelles y vehículos que la
original. Solo cambian la posición y el alcance de los brazos, que ahora cumplen D-05.

Es 1 línea. Se aplicó con `git apply` exactamente el diff de referencia del Decisor. Ningún assert, parámetro,
constante, docstring ni comentario cambia, y no se borra, salta ni marca como xfail ningún test.

## Evidencia

Oráculo de sonda (`check_patched.sh` de esta tarea). Copia temporal, parche `docs/tasks/P14-T00h_blocking.patch`
aplicado solo en la copia (no se commitea), y los 7 nodeids del inventario (`nodeids.txt`):

```
.......                                                                  [100%]
PATCHED BATCH PASS
```

Se recuperan los 7 nodeids que antes fallaban (base: `PATCHED BATCH FAIL: 7 failing nodeids`):

- `test_delayed_cut_keeps_prefix_and_passes_validators`
- `test_deterministic_and_inputs_untouched`
- `test_exhausted_budget_is_unknown_never_infeasible`
- `test_no_solution_gives_no_plan`
- `test_out_of_scope_event_raises`
- `test_unknown_action_raises`
- `test_unperturbed_cut_does_not_worsen_makespan`

Oráculo de diff (`check_diff.py --git . --root .`):

```
DIFF ORACLE PASS (1 prescribed substitutions in 1 files)
```

Regresión del lote anterior (`P14-T00g6a/check_patched.sh`): `PATCHED BATCH PASS`.

Suite completa sin parche (`run_suite.sh -p no:cacheprovider`, copia temporal del árbol sin `state/`):

```
1874 passed in 1440.20s (0:24:00)
```

SUITE COMPLETA: 1874 passed, 0 failed

## Qué queda

- 5 ficheros de g5: `test_plan_execution`, `test_plan_execution_shift` (cambian de comportamiento con
  `cell_d05`: SAFE_STOP frente a SAFE_STOP_FAILED), `test_science_audit`, `test_transport_delay`,
  `test_parallel_planner`.
- 3 ficheros de g6: `test_coherent_labels`, `test_spatial_portfolio`, `test_paired_realizations`.
- El lote g8.
- P14-T00j: hacer D-05 bloqueante.
