# P14-T00h2 — Nueva medición del inventario del modo bloqueante de D-05

Medido sobre `2f6816a42868e17c220ec8ca204b1e808a5f7b96` (main tras P14-T00g8; la rama solo añade documentos, así que `src/`, `tests/` e `instances/` son idénticos). Datos: `docs/tasks/P14-T00h2_inventario.json`, `docs/tasks/P14-T00h2_suite_patched.log` (salida íntegra sin editar) y el parche ya versionado `docs/tasks/P14-T00h_blocking.patch` (sha256 `e1d1250cc9bd49146465531df4bc0655c345ff5a5c6c9fa844660d7c887b712d`; no se copia, no se modifica y no se aplica en la rama).

## Medición

```
git worktree add --detach /tmp/… <commit>; git apply docs/tasks/P14-T00h_blocking.patch
$HOME/fms_prompts/fms/tools/run_suite.sh --tb=no -rfE   # desde la raíz del worktree
```

Resultado: exit 1; **1899** tests ejecutados, **1883 passed**, **16** nodeids distintos fallan (6 FAILED y 10 ERROR de fixture), en 4 ficheros de test. Duración ≈ 24 min. El worktree temporal se retiró al terminar.

**Comparación literal con P14-T00h:** en `c685895` fallaban **632** nodeids (1224 passed, 52 ficheros); ahora fallan **16** (1883 passed, 4 ficheros). Los lotes P14-T00g1…g8 eliminaron 616 fallos. El conjunto coincide con la medición previa del Decisor (mismo log, mismos nodeids).

## Lotes

Queda 1 nodeid de clase EXACT_VALUE, que forma el lote nuevo **P14-T00g9**; los otros 15 son KEEP_PRE_RULE y van al lote P14-T00j.

### P14-T00g9 — 1 fichero, 1 nodeid, clase EXACT_VALUE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_experiments.py` | 1 | benchmarks/traffic_blocking.json | EXACT_VALUE | `test_traffic_feedback_rejects_blocked_distance_design` usa una instancia sin versión `*_d05` y fija `objective==14`; P14-T00g3d lo dejó sin cambios. Hace falta crear `traffic_blocking_d05`, medir sus valores y migrar el test |

### P14-T00j — 4 ficheros, 15 nodeids, clase KEEP_PRE_RULE

| Fichero de test | Nodeids | Instancias anteriores a la regla | Clase | Qué haría falta / motivo |
|---|---|---|---|---|
| `tests/integration/test_experiments.py` | 1 | tiny/p6_joint.json | KEEP_PRE_RULE | `test_coordinated_arm_choice_changes_service_without_resource_change`: oráculo p6_joint (AGENTS.md §8, declarado KEEP_PRE_RULE en P14-T00g3d); cambia solo la expectativa |
| `tests/integration/test_plan_execution.py` | 2 | demo/cell.yaml | KEEP_PRE_RULE | CELL_PRE_RULE: fixture `cell` anterior a la regla; cambia la expectativa (no executable, causa ARM_SEPARATION) |
| `tests/integration/test_transport_delay.py` | 8 | demo/cell.yaml | KEEP_PRE_RULE | un solo test, `test_plan_multi_vehicle_outcome_is_honest`, parametrizado con seed 0..7 (fixture `canonical_pre_rule`); cambia la expectativa |
| `tests/unit/test_spacetime_enumeration.py` | 4 | tiny/p6_joint.json | KEEP_PRE_RULE | oráculo de enumeración (AGENTS.md §8, commit 8daad86) sobre p6_joint; cambia la expectativa, no el oráculo (12,4) |

## Qué falta antes de P14-T00j

Falta la tarea **P14-T00g9** (1 fichero, 1 nodeid EXACT_VALUE: crear `traffic_blocking_d05` y migrar `test_traffic_feedback_rejects_blocked_distance_design`). D-05 no permite empezar P14-T00j antes. Después, P14-T00j debe actualizar la expectativa de los 15 nodeids KEEP_PRE_RULE (de «executable» a «no executable, causa ARM_SEPARATION») sin tocar ningún oráculo de valor.

## Observaciones para P14-T00j

El parche de sonda solo cubre tres puntos (`spatial_replay`, `verify_bundle`, `verify_execution`), por lo que este inventario puede infracontar usos en otras rutas. Hallazgos abiertos de `docs/BACKLOG.md`:

- **P14-T00g4e-NF1:** el parche no cubre la ruta de custodia (`fms.simulation.controller.run` + `verify_custody_deadlock`); los tests de custodia pasan con el parche sobre `portable_cell.json`. Decidir en P14-T00j si esa ruta queda cubierta por el modo bloqueante.
- **P14-T00g2-NF2:** `tests/integration/test_physical_audit.py` usa `instances/perturbations/portable_cell.json` en un subproceso `simulate --replan`; pasa porque esa ruta no está cubierta. Tenerlo en cuenta si el modo bloqueante real alcanza `simulate --replan`.
- **P14-T00g5g-NF1:** `test_portability_requires_each_declared_outcome` solo es sensible al mapeo de `narrow_access`; no usar solo el modo bloqueante como prueba de que un test ya no depende de instancias anteriores a la regla.
