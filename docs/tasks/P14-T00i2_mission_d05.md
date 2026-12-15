# P14-T00i2 — ARM SEPARATION (D-05): instancias `mission_*_d05`

Tarea SCIENTIFIC, riesgo CRITICAL. Base: `main` e28ec3b. Invariantes afectados: INV-013 (población del
validador de separación de brazos) e INV-007 (valores medidos con el validador independiente; `executable`).

## Qué se añade

Cinco instancias nuevas en `instances/tiny/`, copiadas byte a byte de los prototipos del Decisor
(`fixtures/<name>_d05.json`): `mission_interleaving_d05`, `mission_interleaving_detour_d05`,
`mission_wait_d05`, `mission_bounded_buffer_d05` y `mission_handoff_d05`. Cada una es su original con
`instance_id` + `"_d05"` y la posición/alcance de R0, R_source y R_sink cambiados a la geometría de
`parallel_two_jobs_d05` (P14-T00i1). R1, trabajos, máquinas, muelles, vehículos, horizonte, semillas y
configuración del solver no cambian. Las cinco originales, `tests/fixtures/`, `src/` y el registro
`pre_rule` no se tocan.

Además: `tests/integration/test_mission_d05.py` (nuevo, 15 casos parametrizados por las 5 instancias) y en
`tests/unit/test_arm_separation.py` la única línea del censo `(47, 25)` → `(52, 25)`.

## Geometría de los brazos (idéntica en las 5 instancias)

Mínimo D-05 por pareja = alcance(a) + alcance(b) + tolerancia (1e-08).

| Brazo | Antigua (posición, alcance) | Nueva (posición, alcance) |
|---|---|---|
| R0 | [3.0, 2.3], 1.5 | [3.0, 2.0], 1.05 |
| R_source | [1.0, 2.0], 1.5 | [1.0, 1.8], 0.85 |
| R_sink | [5.0, 2.0], 1.5 | [5.0, 1.8], 0.85 |
| R1 | [3.0, 6.3], 1.5 | sin cambio |

| Pareja | Antigua: distancia / mínimo | Nueva: distancia / mínimo |
|---|---|---|
| R0–R_source | 2.0224 / 3.0000 (incumple) | 2.0100 / 1.9000 |
| R0–R_sink | 2.0224 / 3.0000 (incumple) | 2.0100 / 1.9000 |
| R0–R1 | 4.0000 / 3.0000 | 4.3000 / 2.5500 |
| R_source–R_sink | 4.0000 / 3.0000 | 4.0000 / 1.7000 |
| R_source–R1 | 4.7424 / 3.0000 | 4.9244 / 2.3500 |
| R_sink–R1 | 4.7424 / 3.0000 | 4.9244 / 2.3500 |

Que cada brazo alcanza sus puntos (fuente, sumidero, muelles y máquinas que atiende) lo comprueba
`check_t00i2.py` (JSON + math, sin `fms`).

## Oráculo de datos y geometría

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i2/check_t00i2.py "$PWD"`:

```text
ORACLE PASS
```

## validate-instance (las 5)

`PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance <f>`:

```text
== instances/tiny/mission_interleaving_d05.json
{
  "valid": true,
  "instance_id": "mission_interleaving_d05",
  "instance_hash": "4fcf02766df482fc56b09b78092473566cbba96c36ada0963885593a7d40f3c9",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
== instances/tiny/mission_interleaving_detour_d05.json
{
  "valid": true,
  "instance_id": "mission_interleaving_detour_d05",
  "instance_hash": "4779421b92d1e787791727a9d6f97388bdf3c15abd779aba2fd28a8ad5066dc9",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
== instances/tiny/mission_wait_d05.json
{
  "valid": true,
  "instance_id": "mission_wait_d05",
  "instance_hash": "dc42e6d3155a5ca2b9adce9ff51b57dd3b8e8b4d69a4a94c22dbb7448d7d44e9",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
== instances/tiny/mission_bounded_buffer_d05.json
{
  "valid": true,
  "instance_id": "mission_bounded_buffer_d05",
  "instance_hash": "164b2be73730481c88fc65935b1bda6308c9a74cda98045759baf611925bf0fe",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
== instances/tiny/mission_handoff_d05.json
{
  "valid": true,
  "instance_id": "mission_handoff_d05",
  "instance_hash": "df9daf94ef2813b46260dfc8ca06f871c6f58848f4a986231fea2f3300e4a72c",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
```

## Solve D-02 (spatial-portfolio, portfolio), con y sin el parche de sonda de D-05

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i2/check_t00i2_solve.py "$PWD" --pre-rule-must-fail`:

```text
SOLVE NORMAL mission_interleaving {"executable": true, "movement": 35, "objective": 42, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE NORMAL mission_interleaving_detour {"executable": true, "movement": 37, "objective": 44, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE NORMAL mission_wait {"executable": true, "movement": 6, "objective": 10, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE NORMAL mission_bounded_buffer {"executable": true, "movement": 20, "objective": 52, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE NORMAL mission_handoff {"executable": true, "movement": 26, "objective": 31, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE mission_interleaving {"executable": true, "movement": 35, "objective": 42, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE mission_interleaving_detour {"executable": true, "movement": 37, "objective": 44, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE mission_wait {"executable": true, "movement": 6, "objective": 10, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE mission_bounded_buffer {"executable": true, "movement": 20, "objective": 52, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE mission_handoff {"executable": true, "movement": 26, "objective": 31, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE_PRE_RULE mission_interleaving {"error": "FileNotFoundError", "rc": 4, "stderr_tail": []}
ORACLE PASS
```

`NORMAL` es el árbol tal cual; `PROBE` es una copia temporal con `docs/tasks/P14-T00h_blocking.patch`
aplicado. La línea `PROBE_PRE_RULE` es el control positivo: con el parche, la original
`mission_interleaving` no es ejecutable (rc 4).

Los cinco valores (objective, movement_objective) — mission_interleaving (42, 35);
mission_interleaving_detour (44, 37); mission_wait (10, 6); mission_bounded_buffer (52, 20);
mission_handoff (31, 26) — son planes **FEASIBLE** medidos sobre las instancias nuevas, ejecutables según
el validador espacio-temporal independiente (traza COMPLETED). **No son óptimos** ni se heredan de las
originales, y no se comparan con ellas como mejora ni empeoramiento: las instancias son distintas
(otra geometría de brazos).

## Censo del validador de separación

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00i2/check_t00i2_census.py "$PWD"`:

```text
CENSUS loadable=52 violating=25
ORACLE PASS
```

52 instancias cargables, 25 incumplidoras (las mismas del registro `pre_rule`; la regla D-05 estricta no
se relaja y el 25 no cambia).

## Qué habilita

Las migraciones (tareas P14-T00g posteriores, no esta) del lote g6 sobre `mission_interleaving`
(`test_independent_history`, `test_job_cancelled`, `test_new_job`, `test_spatial_missions`,
`test_paired_realizations`) y del fichero `test_observation_basis.py` del lote g5 (`mission_wait`).
Ningún test se migra aquí.

## Suite

Ejecutada con `$HOME/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` desde la raíz de un clon
limpio del commit bc5fedb (mismos src/, tests/ e instancias que la cabeza; el commit posterior solo añade
este informe). Salida final: `1874 passed in 1424.69s (0:23:44)`, exit 0.

SUITE COMPLETA (run_suite.sh): 1874 passed, 0 failed, exit 0
