# P14-T00k — Batería de P14 congelada (D-05)

Fichero: `experiments/p14_battery.yaml` (`battery_id: p14_battery`, `adr: D-05`, `frozen_on: '2026-12-16'`).
Test: `tests/integration/test_battery_arm_separation.py`.

## Instancias (28)

| # | Ruta | Categoría | content_hash | Brazos | Trabajos | Vehículos |
|---|---|---|---|---|---|---|
| 1 | `instances/demo/alvik_bottleneck.yaml` | demo | `84d0e23bf19a…` | 4 | 4 | 1 |
| 2 | `instances/demo/cell_d05.yaml` | demo | `e41abd03bbb8…` | 4 | 6 | 4 |
| 3 | `instances/demo/expanded_d05.yaml` | demo | `69eae203d509…` | 6 | 12 | 8 |
| 4 | `instances/tiny/p6_joint_d05.json` | tiny_exact | `a29fd69a1f71…` | 3 | 1 | 1 |
| 5 | `instances/tiny/p1_single.yaml` | tiny_exact | `060d1d6b7cfd…` | 3 | 1 | 1 |
| 6 | `instances/tiny/p1_competing.yaml` | tiny_exact | `cca5ff0c40d6…` | 3 | 2 | 1 |
| 7 | `instances/tiny/p1_alternatives.yaml` | tiny_exact | `fc7346e42050…` | 3 | 2 | 1 |
| 8 | `instances/tiny/p1_calendar.yaml` | tiny_exact | `188aa592be16…` | 3 | 1 | 1 |
| 9 | `instances/tiny/p2_single.yaml` | tiny_exact | `64b2d9ead657…` | 3 | 1 | 1 |
| 10 | `instances/tiny/p0.yaml` | tiny | `23fb050ffcde…` | 3 | 1 | 1 |
| 11 | `instances/tiny/p2_competing.yaml` | tiny | `a8778dbcb70f…` | 3 | 3 | 1 |
| 12 | `instances/tiny/p2_shared.yaml` | tiny | `4bedf6dc192c…` | 3 | 2 | 1 |
| 13 | `instances/tiny/p3_single.yaml` | tiny | `5e138127f798…` | 3 | 1 | 1 |
| 14 | `instances/tiny/p5_differential.yaml` | tiny | `5ff26cc46b81…` | 3 | 1 | 2 |
| 15 | `instances/tiny/p5_spatial.yaml` | tiny | `d8959e17064c…` | 3 | 1 | 2 |
| 16 | `instances/tiny/p5_terminal.yaml` | tiny | `888304179f00…` | 3 | 1 | 2 |
| 17 | `instances/tiny/mission_bounded_buffer_d05.json` | tiny | `164b2be73730…` | 4 | 2 | 1 |
| 18 | `instances/tiny/mission_handoff_d05.json` | tiny | `df9daf94ef28…` | 4 | 1 | 2 |
| 19 | `instances/tiny/mission_interleaving_d05.json` | tiny | `4fcf02766df4…` | 4 | 2 | 1 |
| 20 | `instances/tiny/mission_interleaving_detour_d05.json` | tiny | `4779421b92d1…` | 4 | 2 | 2 |
| 21 | `instances/tiny/mission_wait_d05.json` | tiny | `dc42e6d3155a…` | 4 | 1 | 2 |
| 22 | `instances/tiny/parallel_static_blocker_d05.json` | tiny | `a8c5886fe7f5…` | 3 | 1 | 2 |
| 23 | `instances/tiny/parallel_two_jobs_d05.json` | tiny | `83375cb5cf21…` | 4 | 2 | 2 |
| 24 | `instances/perturbations/portable_cell_d05.json` | perturbation | `fb8fce353539…` | 3 | 1 | 1 |
| 25 | `instances/perturbations/narrow_access_d05.json` | perturbation | `f8d863d3d09b…` | 3 | 1 | 1 |
| 26 | `instances/perturbations/blocked_access_d05.json` | perturbation | `2affbb227252…` | 3 | 1 | 1 |
| 27 | `instances/benchmarks/route_templates_d05.json` | benchmark | `23ae531ece6e…` | 3 | 2 | 1 |
| 28 | `instances/benchmarks/traffic_blocking_d05.json` | benchmark | `9b30f7943b58…` | 3 | 1 | 2 |

Todas cargan con `load_instance`, su `content_hash` coincide con el registrado, ninguna está en el registro
`pre_rule` y `check_arm_separation` devuelve `[]` para cada una.

## Exclusiones

| Patrón | Motivo |
|---|---|
| `instances/tiny/layout_*` | Instancias de búsqueda de layout: son de P16 (D-05, Decisión 4), no de la campaña de P14. |
| `instances/regression/*` | Fixtures de regresión de los tests, no instancias de campaña. |
| `src/fms/validation/arm_separation_pre_rule.json` | Instancias anteriores a la regla (registro `pre_rule` de D-05, identificadas por `content_hash`); incumplen INV-013. |

## Oráculo

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00k/check_t00k.py` desde la raíz del árbol:

```
ORACLE PASS (28 instances, 0 violations, 0 pre-rule)
```

## Congelación

La batería queda congelada. Cambiarla (añadir, quitar o sustituir una instancia, o cambiar un `content_hash`)
exige una tarea propia. Las instancias externas de la literatura (P14-T04) se añadirán con su propia tarea y
deberán pasar este mismo test.

## Suite completa

`~/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider -q` sobre el commit con la batería y el test (este
informe solo añade documentación). run_suite.sh ya pasa `-q` por su cuenta, así que el `-q` añadido deja la
salida sin línea de resumen: 1940 puntos, ningún F/E/s/x.

SUITE COMPLETA (run_suite.sh): 1940 passed, 0 failed, exit 0
