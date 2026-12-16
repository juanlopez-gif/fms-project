# P14-T00g9 — Migración de `test_traffic_feedback_rejects_blocked_distance_design` a una instancia conforme con D-05

Lote P14-T00g9 del inventario P14-T00h2 (1 fichero, 1 nodeid EXACT_VALUE). Base: `0ae785ac04bd65bbedc16a4706c4583912bd23bb`.

## Cambios

- `instances/benchmarks/traffic_blocking_d05.json`: copia byte a byte del prototipo del Decisor
  (`fixtures/traffic_blocking_d05.json`). Es `traffic_blocking.json` con `instance_id` `joint_tiny_proposal_d05`
  y otra geometría de brazos; horizonte, vehículos (AMR0 y el AMR idle), `park0`, muelles, buffers, trabajo J0,
  `solver_config` y semillas son idénticos. `traffic_blocking.json` y el registro pre_rule no cambian.
- `tests/integration/test_experiments.py::test_traffic_feedback_rejects_blocked_distance_design`: solo dos
  líneas (instancia `traffic_blocking_d05.json` y R0 de `b_left` en `[2.5, 2.]` en lugar de `[2.5, 2.3]`).
  Ningún assert cambia: `a_center` INFEASIBLE / objective `None`, `b_left` FEASIBLE / objective 14, 2 vehículos,
  el idle solo WAIT, `resource_signature` igual.
- `tests/unit/test_arm_separation.py::test_arm_separation_pre_rule_registry_matches_measurement`: censo
  `(63, 25)` → `(64, 25)` (una instancia cargable más, conforme; las 25 que incumplen no cambian).

## Geometría de los brazos

Regla D-05: `dist(a, b) >= reach_a + reach_b + tolerance`, con `spatial_config.tolerance = 1e-8`.
Distancias redondeadas a 4 cifras.

| Brazo | Antigua (`traffic_blocking.json`) | Nueva (`traffic_blocking_d05.json`) |
|---|---|---|
| R0 (center) | [3.0, 2.3], alcance 1,5 | [3.0, 2.0], alcance 1,05 |
| R0 (candidato `b_left`) | [2.5, 2.3], alcance 1,5 | [2.5, 2.0], alcance 1,05 |
| R_source | [1.0, 2.0], alcance 1,5 | [0.3, 1.3], alcance 0,8 |
| R_sink | [5.0, 2.0], alcance 1,5 | [5.7, 1.3], alcance 0,8 |

| Geometría, layout | Pareja | Distancia | Mínimo | Resultado |
|---|---|---|---|---|
| antigua, a_center | R0–R_source | 2.0224 | 3.00000001 | INCUMPLE |
| antigua, a_center | R0–R_sink | 2.0224 | 3.00000001 | INCUMPLE |
| antigua, a_center | R_source–R_sink | 4.0000 | 3.00000001 | cumple |
| antigua, b_left | R0–R_source | 1.5297 | 3.00000001 | INCUMPLE |
| antigua, b_left | R0–R_sink | 2.5179 | 3.00000001 | INCUMPLE |
| antigua, b_left | R_source–R_sink | 4.0000 | 3.00000001 | cumple |
| nueva, a_center | R0–R_source | 2.7893 | 1.85000001 | cumple |
| nueva, a_center | R0–R_sink | 2.7893 | 1.85000001 | cumple |
| nueva, a_center | R_source–R_sink | 5.4000 | 1.60000001 | cumple |
| nueva, b_left | R0–R_source | 2.3087 | 1.85000001 | cumple |
| nueva, b_left | R0–R_sink | 3.2757 | 1.85000001 | cumple |
| nueva, b_left | R_source–R_sink | 5.4000 | 1.60000001 | cumple |

El alcance de R0 a máquina, buffers y muelle de M0, y de R_source/R_sink a sus muelles, lo comprueba
`check_g9.py` en ambos layouts.

## Oráculo independiente (`check_g9.py`)

Orden: `/usr/bin/python3 -I /home/isecapstone/fms_agent_runs/tasks/P14-T00g9/check_g9.py --root . --base 0ae785ac04bd65bbedc16a4706c4583912bd23bb`

```text
ORACLE PASS
```

## `fms validate-instance`

Orden: `PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance instances/benchmarks/traffic_blocking_d05.json` (exit 0)

```text
  "arm_separation": "PASS",
```

## Parche de sonda de D-05 (`check_patched.sh`)

Orden: `sh /home/isecapstone/fms_agent_runs/tasks/P14-T00g9/check_patched.sh` (exit 0). El parche se aplica solo
en una copia temporal; no se commitea.

```text
.                                                                        [100%]
PATCHED BATCH PASS
```

## Sobre objective 14

`objective 14` es el valor FEASIBLE medido de `b_left` con el presupuesto del test
(`EvaluatorConfig(solver_seconds=2., routing_seconds=4.)`), no un óptimo: no se afirma optimalidad. Es el mismo
número que el test ya fijaba con la instancia anterior; no se presenta como comparación entre instancias.

## Suite completa

SUITE COMPLETA (run_suite.sh): 1899 passed, 0 failed, exit 0

Orden: `$HOME/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` desde la raíz del árbol (commit d6d19a1). Última línea de pytest: `1899 passed in 1761.91s (0:29:21)`.
