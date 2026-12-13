# P14-T00c2 — demos D-05 (cell_d05, expanded_d05): informe de implementación (CONTRACT_DEFECT)

Tarea P14-T00c2. Estado: **CONTRACT_DEFECT** (AC7 / mechanical_checks[6] no se puede cumplir tal como está escrito).

## Diseño
Se parte del prototipo del Decisor (fixtures/). Solo cambian en los brazos position, reach y compatible_machines.

| Instancia | Brazo | Antes | Después |
|---|---|---|---|
| cell_d05 | R0 | (5,8) r4 [M0,M1] | (5,8.5) r2.55 [M0,M1] |
| cell_d05 | R1 | (9,8) r4 [M1,M2] | (11,8.5) r1.5 [M2] |
| cell_d05 | R_source / R_sink | r2 | r1 (misma posición) |
| expanded_d05 | R0 | (5,8) r4 [M0,M1] | (5,8.5) r2.55 [M0,M1] |
| expanded_d05 | R1 | (9,8) r4 [M1,M2] | (11,8.5) r1.5 [M2] |
| expanded_d05 | R2 | (17,8) r4 [M3,M4] | (15,8.5) r1.5 [M3] |
| expanded_d05 | R3 | (21,8) r4 [M4,M5] | (21,8.5) r2.55 [M4,M5] |
| expanded_d05 | R_source / R_sink | r2 | r1 |

Motivo: dos brazos que alcanzan un mismo punto incumplen D-05, así que M1 (cell) y M1/M4 (expanded) pasan a un solo brazo.

## Oráculo
```
instances/demo/cell_d05.yaml: OK
instances/demo/expanded_d05.yaml: OK
ORACLE PASS
```

## validate-instance
Ambas: exit 0, "arm_separation": "PASS".

## Solve canónico (spatial-portfolio) — comprobación de usabilidad, NO línea base
- cell_d05: FEASIBLE, objective 150, best_bound 42, executable true.
- expanded_d05: FEASIBLE, objective 281, best_bound 50, executable true.

## Test nuevo
tests/integration/test_demo_d05_instances.py: 8 passed.

## Suite completa — FALLO por test existente
Resultado real de `run_suite.sh`: 1 failed, 1837 passed, exit 1.
Falla `tests/unit/test_arm_separation.py::test_arm_separation_pre_rule_registry_matches_measurement`:
`assert (len(instances), len(violating)) == (40, 25)` → `(42, 25)`. Ese test cuenta todas las instancias
cargables de `instances/**` y fija 40; añadir las 2 instancias nuevas exigidas lo lleva a 42.
El contrato prohíbe modificar tests existentes y exige instancias nuevas, por lo que AC7 es inalcanzable.
Corrección propuesta: permitir en el contrato modificar ese test (40 → 42, 25 violadoras sin cambio) o
excluir las demos d05 del recuento.
