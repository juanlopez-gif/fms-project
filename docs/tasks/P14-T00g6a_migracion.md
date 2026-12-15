# P14-T00g6a — Migración D-05: lote g6, parte a (4 ficheros de mission_*)

## Qué se cambió y por qué

D-05 (separación de brazos, INV-013) solo puede pasar a modo bloqueante (P14-T00j) cuando ningún test que
exige un plan ejecutable use una instancia que incumple la regla. Estos 4 ficheros usaban instancias
`mission_*` anteriores a la regla. Con el parche de sonda de P14-T00h fallaban sus 74 nodeids del inventario.

| Fichero | Ruta antigua | Ruta nueva |
|---|---|---|
| `tests/unit/test_independent_history.py` (`instance()`) | `instances/tiny/mission_interleaving.json` | `instances/tiny/mission_interleaving_d05.json` |
| `tests/integration/test_job_cancelled.py` (`INST`) | `instances/tiny/mission_interleaving.json` | `instances/tiny/mission_interleaving_d05.json` |
| `tests/integration/test_new_job.py` (`SOURCE`) | `instances/tiny/mission_interleaving.json` | `instances/tiny/mission_interleaving_d05.json` |
| `tests/integration/test_spatial_missions.py` (`planner_cases`) | `f'mission_{name}.json'` | `f'mission_{name}_d05.json'` |

Las `mission_*_d05` son de P14-T00i2. Tienen los mismos trabajos, máquinas, muelles, vehículos y semillas que
las originales. Solo cambian la posición y el alcance de los brazos, que ahora cumplen D-05.

Además se cambia 1 dato de prueba: la caja de obstáculo B0 de `test_engine_fault_arm_workspace_obstacle`.
Pasa de `[0.0, 3.0]-[0.2, 3.2]` a `[0.0, 1.8]-[0.2, 2.0]`. El comentario `# within reach of R_source only` se
queda igual.

En total son 5 líneas. Se aplicó con `git apply` exactamente el diff de referencia del Decisor. Ningún
assert, parámetro, constante, docstring ni comentario cambia. Los docstrings que citan mission_interleaving y
sus tiempos se quedan igual.

## Por qué se mueve la caja B0

El test comprueba que, si el motor ignora un obstáculo dentro del espacio de trabajo de un brazo, el
validador independiente lo detecta como `ARM_OBSTACLE`. Para eso la caja debe quedar al alcance de R_source
y solo de él.

- En `mission_interleaving_d05`, R_source está en `[1.0, 1.8]` con alcance 0.85. La caja antigua queda a
  1.44 de R_source, fuera de su alcance. Con el parche de sonda el test daba `COMPLETED` en vez de
  `INVALID_PLAN`.
- La caja nueva queda a 0.80 de R_source, dentro de su alcance (antes era 1.28 de 1.5). Queda a 2.8 de R0
  (alcance 1.05), a 4.8 de R_sink (0.85) y a 5.13 de R1 (1.5). Así el test sigue comprobando `ARM_OBSTACLE`
  solo para R_source.

## Evidencia

Oráculo de sonda (`check_patched.sh` de esta tarea). Copia temporal, parche `docs/tasks/P14-T00h_blocking.patch`
aplicado solo en la copia (no se commitea), y los 74 nodeids del inventario (`nodeids.txt`, 74 líneas):

```
..                                                                       [100%]
PATCHED BATCH PASS
```

Se recuperan los 74 nodeids que antes fallaban (base: `PATCHED BATCH FAIL: 74 failing nodeids`).

Oráculo de diff (`check_diff.py --git . --root .`):

```
DIFF ORACLE PASS (5 prescribed substitutions in 4 files)
```

Regresión del lote anterior (`P14-T00g5b/check_patched.sh`): `PATCHED BATCH PASS`.

Suite completa sin parche (`run_suite.sh -p no:cacheprovider -q`, copia temporal del árbol sin `state/`):
exit 0, 1874 casos con `.`, ningún `F` ni `E`.

SUITE COMPLETA: 1874 passed, 0 failed

## Qué queda

- g5: test_observation_basis, test_plan_execution, test_plan_execution_shift, test_science_audit,
  test_transport_delay y test_parallel_planner (6 ficheros).
- g6: test_coherent_labels, test_residual_model, test_spatial_portfolio y test_paired_realizations
  (4 ficheros).
- g8.
- P14-T00j (D-05 bloqueante).
