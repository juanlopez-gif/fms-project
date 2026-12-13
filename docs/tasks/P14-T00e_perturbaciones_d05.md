# P14-T00e — Instancias de perturbación *_d05 (ARM SEPARATION, D-05)

Se crean `instances/perturbations/{blocked_access,narrow_access,portable_cell}_d05.json` a partir de sus
originales (que se conservan intactas, registro pre_rule). Solo cambian `instance_id` (+ `_d05`) y
`position`/`reach` de los brazos; se usa el diseño del prototipo del Decisor: R0 (3, 2) alcance 1,05;
R_source (1, y_source + 0,8) alcance 0,85; R_sink (5, 1,8) alcance 0,85. Regla D-05 estricta:
`dist >= reach_a + reach_b + tolerance` (tolerance = 1e-08), sin épsilon.

## Diseño de los brazos por instancia

#### blocked_access -> blocked_access_d05

| Brazo | Posición antigua | Alcance antiguo | Posición nueva | Alcance nuevo |
|---|---|---|---|---|
| R0 | (3.0, 2.3) | 1.5 | (3.0, 2.0) | 1.05 |
| R_source | (1.0, 1.5) | 1.5 | (1.0, 0.88) | 0.85 |
| R_sink | (5.0, 2.0) | 1.5 | (5.0, 1.8) | 0.85 |

| Pareja | Distancia antigua | Mínimo antiguo | Distancia nueva | Mínimo nuevo | Cumple |
|---|---|---|---|---|---|
| R0-R_source | 2.1541 | 3.00000001 | 2.2922 | 1.90000001 | sí |
| R0-R_sink | 2.0224 | 3.00000001 | 2.0100 | 1.90000001 | sí |
| R_source-R_sink | 4.0311 | 3.00000001 | 4.1044 | 1.70000001 | sí |

#### narrow_access -> narrow_access_d05

| Brazo | Posición antigua | Alcance antiguo | Posición nueva | Alcance nuevo |
|---|---|---|---|---|
| R0 | (3.0, 2.3) | 1.5 | (3.0, 2.0) | 1.05 |
| R_source | (1.0, 1.5) | 1.5 | (1.0, 0.98) | 0.85 |
| R_sink | (5.0, 2.0) | 1.5 | (5.0, 1.8) | 0.85 |

| Pareja | Distancia antigua | Mínimo antiguo | Distancia nueva | Mínimo nuevo | Cumple |
|---|---|---|---|---|---|
| R0-R_source | 2.1541 | 3.00000001 | 2.2451 | 1.90000001 | sí |
| R0-R_sink | 2.0224 | 3.00000001 | 2.0100 | 1.90000001 | sí |
| R_source-R_sink | 4.0311 | 3.00000001 | 4.0832 | 1.70000001 | sí |

#### portable_cell -> portable_cell_d05

| Brazo | Posición antigua | Alcance antiguo | Posición nueva | Alcance nuevo |
|---|---|---|---|---|
| R0 | (3.0, 2.3) | 1.5 | (3.0, 2.0) | 1.05 |
| R_source | (1.0, 2.0) | 1.5 | (1.0, 1.8) | 0.85 |
| R_sink | (5.0, 2.0) | 1.5 | (5.0, 1.8) | 0.85 |

| Pareja | Distancia antigua | Mínimo antiguo | Distancia nueva | Mínimo nuevo | Cumple |
|---|---|---|---|---|---|
| R0-R_source | 2.0224 | 3.00000001 | 2.0100 | 1.90000001 | sí |
| R0-R_sink | 2.0224 | 3.00000001 | 2.0100 | 1.90000001 | sí |
| R_source-R_sink | 4.0000 | 3.00000001 | 4.0000 | 1.70000001 | sí |

Cada brazo alcanza sus puntos (dist <= reach + 1e-9): R0 → M0, IN_M0, OUT_M0, dock_M0; R_source →
layout.source y source_dock; R_sink → layout.sink y sink_dock (comprobado por check_t00e.py).

## Oráculo geométrico

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00e/check_t00e.py "$PWD"`:

```
ORACLE PASS
exit 0
```

## validate-instance

`PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance instances/perturbations/blocked_access_d05.json`:

```
{
  "valid": true,
  "instance_id": "p9_blocked_access_d05",
  "instance_hash": "2affbb227252e63b89ef8ecdebf749a79cdc209f49f7ca638c42d292fe2a22cd",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
exit 0
```

`PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance instances/perturbations/narrow_access_d05.json`:

```
{
  "valid": true,
  "instance_id": "p9_narrow_access_d05",
  "instance_hash": "f8d863d3d09b3b7b5f3db01c486e2db505c525a7ebfdc5b428d7030e826d1207",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
exit 0
```

`PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance instances/perturbations/portable_cell_d05.json`:

```
{
  "valid": true,
  "instance_id": "p9_portable_cell_d05",
  "instance_hash": "fb8fce3535397664e66c29cf99a41c475b0d436eb186f928117a020535352421",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
exit 0
```

## Matriz de portabilidad

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00e/check_t00e_portability.py "$PWD"`:

```
ROW compact_fast instances/perturbations/portable_cell_d05.json seed=3 expectation=executable observed=executable verdict=matched
ROW compact_fast instances/perturbations/portable_cell_d05.json seed=17 expectation=executable observed=executable verdict=matched
ROW compact_fast instances/perturbations/portable_cell_d05.json seed=29 expectation=executable observed=executable verdict=matched
ROW compact_fast instances/perturbations/narrow_access_d05.json seed=3 expectation=executable observed=executable verdict=matched
ROW compact_fast instances/perturbations/narrow_access_d05.json seed=17 expectation=executable observed=executable verdict=matched
ROW compact_fast instances/perturbations/narrow_access_d05.json seed=29 expectation=executable observed=executable verdict=matched
ROW compact_fast instances/perturbations/blocked_access_d05.json seed=3 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW compact_fast instances/perturbations/blocked_access_d05.json seed=17 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW compact_fast instances/perturbations/blocked_access_d05.json seed=29 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW wide_slow instances/perturbations/portable_cell_d05.json seed=3 expectation=executable observed=executable verdict=matched
ROW wide_slow instances/perturbations/portable_cell_d05.json seed=17 expectation=executable observed=executable verdict=matched
ROW wide_slow instances/perturbations/portable_cell_d05.json seed=29 expectation=executable observed=executable verdict=matched
ROW wide_slow instances/perturbations/narrow_access_d05.json seed=3 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW wide_slow instances/perturbations/narrow_access_d05.json seed=17 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW wide_slow instances/perturbations/narrow_access_d05.json seed=29 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW wide_slow instances/perturbations/blocked_access_d05.json seed=3 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW wide_slow instances/perturbations/blocked_access_d05.json seed=17 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
ROW wide_slow instances/perturbations/blocked_access_d05.json seed=29 expectation=initial_geometry_rejection observed=initial_geometry_rejection verdict=matched
PORTABILITY SIMULATED_PORTABILITY_COMPLETED
ORACLE PASS
exit 0
```

## Censo

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00e/check_t00e_census.py "$PWD"`:

```
CENSUS loadable=45 violating=25
ORACLE PASS
exit 0
```

El censo de `tests/unit/test_arm_separation.py::test_arm_separation_pre_rule_registry_matches_measurement`
recorre `instances/**`: las tres instancias nuevas son cargables y cumplen D-05, así que pasa de (42, 25) a
(45, 25). Es un cambio de población, no de regla: el 25, el registro pre_rule y la regla estricta no cambian
(precedente P14-T00c3, 40 -> 42).

## Suite completa

Ejecutada con `$HOME/fms_prompts/fms/tools/run_suite.sh` sobre un árbol con el mismo contenido que el commit
1da679b (instancias, test nuevo y línea del censo; este informe no afecta a los tests): `1851 passed in 1270.17s (0:21:10)`, exit 0.

SUITE COMPLETA (run_suite.sh): 1851 passed, 0 failed, exit 0

Las cifras de las instancias originales no se comparan con las de las nuevas como mejora.
