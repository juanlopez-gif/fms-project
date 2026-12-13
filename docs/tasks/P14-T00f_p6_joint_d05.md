# P14-T00f — Instancia conjunta diminuta conforme con D-05: `instances/tiny/p6_joint_d05.json`

Tarea SCIENTIFIC, riesgo CRITICAL. Decisión de referencia: `docs/decisions/D-05-separacion-brazos.md`
(fila P14-T00f del plan de tareas). Base medida: `main` bf9ceff, con `src/` idéntico.

## Qué se hizo

- `instances/tiny/p6_joint_d05.json`: copia de `instances/tiny/p6_joint.json` que cambia solo
  `instance_id` (`joint_tiny_proposal_d05`) y `position`/`reach` de sus tres brazos (geometría fijada por
  el contrato). Horizonte, layout, obstáculos, máquinas, vehículos, muelles, trabajos, políticas,
  `solver_config`, semillas y `spatial_config` quedan idénticos.
- `tests/unit/test_spacetime_enumeration_d05.py` (nuevo): fija el valor esperado (12, 4) por enumeración
  exhaustiva (`enumerate_joint`) y por CP-SAT (`spacetime_model.solve`), la infactibilidad exhaustiva con
  horizonte 11, el cumplimiento de D-05 (la nueva no está en el registro pre_rule; `p6_joint.json` sí) y
  la igualdad con `p6_joint.json` salvo id y brazos.
- `tests/unit/test_arm_separation.py`: única línea cambiada, el censo `(45, 25)` → `(46, 25)` (población:
  una instancia cargable más que cumple; el 25 y el registro pre_rule no cambian).
- No cambian `p6_joint.json`, `tests/unit/test_spacetime_enumeration.py` (caso abierto AGENTS.md §8),
  `src/**` ni el registro pre_rule.

## Geometría de los brazos

Regla D-05 estricta: `math.dist(a.position, b.position) >= a.reach + b.reach + tolerance`, con
`spatial_config.tolerance = 1e-08`.

| Brazo | Antigua (p6_joint) posición / alcance | Nueva (p6_joint_d05) posición / alcance |
|---|---|---|
| R0 | (3.0, 2.3) / 1.5 | (3.0, 2.0) / 1.05 |
| R_source | (1.0, 2.0) / 1.5 | (1.0, 1.8) / 0.85 |
| R_sink | (5.0, 2.0) / 1.5 | (5.0, 1.8) / 0.85 |

Distancias por pareja frente al mínimo:

| Pareja | Antigua: distancia / mínimo | Nueva: distancia / mínimo |
|---|---|---|
| R0–R_source | 2.02237 / 3.00000001 (incumple) | 2.00998 / 1.90000001 (cumple) |
| R0–R_sink | 2.02237 / 3.00000001 (incumple) | 2.00998 / 1.90000001 (cumple) |
| R_source–R_sink | 4.0 / 3.00000001 (cumple) | 4.0 / 1.70000001 (cumple) |

Alcances con la geometría nueva: R0 a M0 1.0, a IN_M0 y OUT_M0 0.943, a dock_M0 1.0 (≤ 1.05);
R_source a source/source_dock 0.8 y R_sink a sink/sink_dock 0.8 (≤ 0.85).

## Oráculo de datos y geometría

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00f/check_t00f.py "$PWD"`:

```
ORACLE PASS
exit 0
```

`PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance instances/tiny/p6_joint_d05.json`:

```
{
  "valid": true,
  "instance_id": "joint_tiny_proposal_d05",
  "instance_hash": "a29fd69a1f7122651687483d2aaaff7c03997e5b34018c81c4336fd3714be121",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
exit 0
```

## Valor esperado: enumeración exhaustiva y CP-SAT

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00f/check_t00f_enum.py "$PWD"`:

```
ENUM status=OPTIMAL exhaustive=True objective=12 secondary=4 states=2266
ENUM horizon=11 status=INFEASIBLE exhaustive=True
CPSAT status=OPTIMAL objective=12 movement=4
ORACLE PASS
exit 0
```

Cálculo a mano coherente: 6 ticks de manipulación + 2 de proceso + 2+2 de viaje cargado = 12;
movimiento 4 (los muelles no cambian).

El valor (12, 4) de `p6_joint_d05` se **midió** sobre la instancia nueva (enumeración exhaustiva con 2266
estados, horizonte 11 infactible de forma exhaustiva, y CP-SAT OPTIMAL como segundo método); **no se copió**
de `p6_joint`. Como los brazos son obstáculos para el AMR, el grafo cambia respecto de `p6_joint`, de modo
que el valor tenía que medirse. Que coincida numéricamente con el de `p6_joint` no se presenta como
comparación ni como mejora: son instancias distintas y el oráculo de `p6_joint` (caso abierto §8) no se toca.

## Censo del validador ARM SEPARATION

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00f/check_t00f_census.py "$PWD"`:

```
CENSUS loadable=46 violating=25
ORACLE PASS
exit 0
```

## Pruebas

Prueba dirigida (`run_suite.sh tests/unit/test_spacetime_enumeration_d05.py tests/unit/test_arm_separation.py tests/unit/test_spacetime_enumeration.py`): 67 passed.

SUITE COMPLETA (run_suite.sh): 1856 passed, 0 failed, exit 0 (1274 s).
