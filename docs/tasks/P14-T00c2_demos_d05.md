# P14-T00c3 — demos D-05 (cell_d05, expanded_d05): informe de implementación

Tarea P14-T00c3 (termina el trabajo adoptado de P14-T00c2, commit 1be78c2). Estado: **DONE**.
P14-T00c2 se cerró por defecto de contrato (el censo del test existente); P14-T00c3 lo corrige
con la única edición de test necesaria.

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

## Censo de instancias (40 -> 42)
`tests/unit/test_arm_separation.py::test_arm_separation_pre_rule_registry_matches_measurement` cuenta
todas las instancias cargables de `instances/**`. Única línea cambiada:
`assert (len(instances), len(violating)) == (40, 25)` -> `(42, 25)`.

- Cargables: 40 -> 42 (las 40 de antes más `cell_d05` y `expanded_d05`).
- Incumplidoras de D-05: 25, sin cambio; el registro `pre_rule` no cambia (sigue `len(entries) == 25`).
- No es un cambio de oráculo sino de población: el 40 era el tamaño del conjunto medido, no una propiedad
  del validador. Las dos instancias nuevas cumplen la regla, así que entran en el recuento y en la
  comparación validador / cálculo independiente sin añadir incumplidoras. El resto de aserciones del test
  queda intacto.

Salida de `PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00c3/check_t00c3.py "$PWD"`:
```
CENSUS loadable=42 violating=25
ORACLE PASS
```

## Suite completa
SUITE COMPLETA (run_suite.sh): 1838 passed, 0 failed, exit 0
