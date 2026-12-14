# P14-T00g5a — Migración D-05 de `tests/integration/test_unavailability.py`

Primer fichero del lote P14-T00g5 del inventario de P14-T00h (`docs/tasks/P14-T00h_inventario.md`).

## Qué se cambió y por qué

D-05 (separación de brazos, INV-013) solo puede hacerse bloqueante (P14-T00j) cuando ningún test que
exige un plan ejecutable use una instancia que incumple la regla. Este fichero resolvía dos instancias
anteriores a la regla:

- `PORTABLE`: `instances/perturbations/portable_cell.json` → `instances/perturbations/portable_cell_d05.json`
- `NARROW`: `instances/perturbations/narrow_access.json` → `instances/perturbations/narrow_access_d05.json`

Las versiones `*_d05` son las de P14-T00e. Son las 2 únicas líneas cambiadas (diff de referencia del
Decisor aplicado con `git apply`). Ningún assert, parámetro, constante, docstring ni comentario cambia;
ningún test se borra, se salta ni se marca xfail.

## Por qué EXACT_VALUE y por qué se conserva la intención

El inventario clasificó el fichero EXACT_VALUE porque fija instantes exactos (`>= 10`, `== 15`, ventanas
concretas) sobre `portable_cell`/`narrow_access`, valores que podrían cambiar al migrar. El Decisor midió
que con las instancias `*_d05` todos los casos pasan con los mismos asserts, y aquí se ha reproducido.

La intención se conserva: el fichero sigue comprobando las ventanas MACHINE_UNAVAILABLE/AMR_UNAVAILABLE
no expropiativas de P13-T04a2 (ninguna salida dentro de la ventana, reanudación al final, prefijo
idéntico, validador `verify_execution`/`replay_prefix` que rechaza una traza que arranca dentro). Los
asserts de no vacuidad del propio fichero siguen pasando sin cambios: uso de M0/AMR0 dentro de las
ventanas probadas (`test_baseline_uses_m0_and_amr0_inside_the_tested_windows`), `start > makespan` en
`test_window_after_makespan_has_no_effect` y procesamiento ya empezado que atraviesa la ventana (`test_window_is_nonpreemptive_for_begun_processing`).

## Evidencia

### Parche de sonda (`check_patched.sh`, modo bloqueante de P14-T00h en copia temporal)

Base (main faa0865): `PATCHED BATCH FAIL: 11 failing nodeids`. Con el cambio se recuperan los 11 nodeids
del inventario:

```
tests/integration/test_unavailability.py::test_baseline_uses_m0_and_amr0_inside_the_tested_windows
tests/integration/test_unavailability.py::test_checkpoints_resume_with_windows_in_the_configuration
tests/integration/test_unavailability.py::test_narrow_access_amr_window_is_respected
tests/integration/test_unavailability.py::test_observation_latency_delays_resumption_but_never_inside_window
tests/integration/test_unavailability.py::test_overlapping_windows_of_the_same_resource
tests/integration/test_unavailability.py::test_validator_rejects_a_trace_that_starts_inside_a_declared_window
tests/integration/test_unavailability.py::test_window_after_makespan_has_no_effect[50]
tests/integration/test_unavailability.py::test_window_after_makespan_has_no_effect[500]
tests/integration/test_unavailability.py::test_window_is_respected_resumes_at_end_and_is_unknown_before[cfg0-machine-M0-4-10]
tests/integration/test_unavailability.py::test_window_is_respected_resumes_at_end_and_is_unknown_before[cfg1-machine-M0-6-10]
tests/integration/test_unavailability.py::test_window_is_respected_resumes_at_end_and_is_unknown_before[cfg2-vehicle-AMR0-2-6]
```

Salida tras el cambio (26 casos del fichero):

```
..........................                                               [100%]
PATCHED BATCH PASS
```

`check_patched.sh` de P14-T00g4f (regresión del lote anterior):

```
................                                                         [100%]
PATCHED BATCH PASS
```

### Oráculo de diff (`check_diff.py`)

```
DIFF ORACLE PASS (2 prescribed substitutions in 1 files)
```

### Suite completa sin parche (`run_suite.sh -p no:cacheprovider`)

```
1856 passed in 1438.13s (0:23:58)
```

SUITE COMPLETA: 1856 passed, 0 failed (exit 0; ejecutada sobre el commit con el test migrado, sin parche).

## Qué queda del lote g5

Quedan 7 ficheros: `tests/integration/test_observation_basis.py`, `tests/integration/test_plan_execution.py`,
`tests/integration/test_plan_execution_shift.py`, `tests/integration/test_science_audit.py`,
`tests/integration/test_strategies.py`, `tests/integration/test_transport_delay.py` y
`tests/unit/test_parallel_planner.py`. Después, los lotes g6–g8 y P14-T00j.
