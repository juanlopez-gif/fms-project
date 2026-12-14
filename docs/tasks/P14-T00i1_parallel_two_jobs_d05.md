# P14-T00i1 — parallel_two_jobs_d05: instancia conforme con D-05, resultado D-02 medido y censo 46 → 47

Tipo SCIENTIFIC, riesgo CRITICAL. Base: `main` 2d44278 (src/ sin cambios).

## Qué se hizo

- `instances/tiny/parallel_two_jobs_d05.json`: copia exacta del prototipo del contrato. Es
  `parallel_two_jobs.json` con `instance_id` = `audit_parallel_v1_d05` y la posición y el alcance de
  R0, R_source y R_sink cambiados (la misma geometría de `p6_joint_d05`, P14-T00f). R1, trabajos,
  máquinas, muelles, vehículos, horizonte, solver_config y semillas no cambian.
- `tests/integration/test_parallel_two_jobs_d05.py` (test nuevo): separación D-05 y registro pre_rule
  (`is_pre_rule` falso para la nueva y verdadero para la original), igualdad con la original salvo id y
  brazos, y solve D-02 (`spatial-portfolio`, `portfolio`) con rc 0, executable, traza COMPLETED, FEASIBLE
  y (objective, movement_objective) = (38, 36).
- `tests/unit/test_arm_separation.py`: solo la línea del censo, `(46, 25)` → `(47, 25)`.
- `parallel_two_jobs.json`, `tests/fixtures/parallel_two_jobs.json`, el registro pre_rule y src/ no cambian.
  No se ha migrado ningún test de los lotes g5–g8.

## Geometría de los brazos (tolerancia 1e-08)

Antigua (`parallel_two_jobs.json`, registro pre_rule): R0 (3.0, 2.3) alcance 1.5; R_source (1.0, 2.0) 1.5;
R_sink (5.0, 2.0) 1.5; R1 (3.0, 6.3) 1.5.

| Pareja | Distancia | Mínimo (alcances + tol.) | D-05 |
|---|---|---|---|
| R0-R_source | 2.02237 | 3.00000001 | INCUMPLE |
| R0-R_sink | 2.02237 | 3.00000001 | INCUMPLE |
| R0-R1 | 4.00000 | 3.00000001 | cumple |
| R_source-R_sink | 4.00000 | 3.00000001 | cumple |
| R_source-R1 | 4.74236 | 3.00000001 | cumple |
| R_sink-R1 | 4.74236 | 3.00000001 | cumple |

Nueva (`parallel_two_jobs_d05.json`): R0 (3.0, 2.0) alcance 1.05; R_source (1.0, 1.8) 0.85;
R_sink (5.0, 1.8) 0.85; R1 (3.0, 6.3) 1.5 (sin cambio).

| Pareja | Distancia | Mínimo (alcances + tol.) | D-05 |
|---|---|---|---|
| R0-R_source | 2.00998 | 1.90000001 | cumple |
| R0-R_sink | 2.00998 | 1.90000001 | cumple |
| R0-R1 | 4.30000 | 2.55000001 | cumple |
| R_source-R_sink | 4.00000 | 1.70000001 | cumple |
| R_source-R1 | 4.92443 | 2.35000001 | cumple |
| R_sink-R1 | 4.92443 | 2.35000001 | cumple |

Que cada brazo alcanza sus puntos (máquina, buffers, muelles, origen/destino) lo comprueba `check_t00i1.py`.

## Oráculo de datos y geometría

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i1/check_t00i1.py "$PWD"`:

```
ORACLE PASS
```

## validate-instance

`PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance instances/tiny/parallel_two_jobs_d05.json` (rc 0):

```
{
  "valid": true,
  "instance_id": "audit_parallel_v1_d05",
  "instance_hash": "83375cb5cf21558acf17602b4898329604157c480ebd7548b76432ba458d8c18",
  "arm_separation": "PASS",
  "scope": "schema; arm_separation (D-05); physical feasibility not certified"
}
```

## Solve D-02 (con y sin el parche de sonda)

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i1/check_t00i1_solve.py "$PWD" --pre-rule-must-fail`:

```
SOLVE NORMAL {"executable": true, "movement": 36, "objective": 38, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE {"executable": true, "movement": 36, "objective": 38, "rc": 0, "status": "FEASIBLE", "trace": "COMPLETED"}
SOLVE PROBE_PRE_RULE {"error": "FileNotFoundError", "rc": 4, "stderr_tail": []}
ORACLE PASS
```

La línea PROBE_PRE_RULE es el control positivo: con el parche de sonda (`docs/tasks/P14-T00h_blocking.patch`,
aplicado solo en una copia temporal) la original `parallel_two_jobs.json` sale con rc 4 (no ejecutable).

(38, 36) es un plan **FEASIBLE con cota trivial**, medido sobre la instancia nueva, no heredado de
`parallel_two_jobs.json`. No se afirma optimalidad y no se compara con el valor de la original como mejora
o empeoramiento: son instancias distintas (los brazos son obstáculos del AMR).

## Censo del validador ARM SEPARATION

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00i1/check_t00i1_census.py "$PWD"`:

```
CENSUS loadable=47 violating=25
ORACLE PASS
```

La población sube de 46 a 47 por la instancia conforme nueva; las incumplidoras siguen siendo 25 y el
registro pre_rule no cambia (la regla D-05 estricta no se relaja).

## Suite completa

`$HOME/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` desde la raíz del árbol (commit 8552b0b; el
informe no lo cambia): `1859 passed in 1419.38s (0:23:39)` (base 1856 + los 3 tests nuevos).

SUITE COMPLETA (run_suite.sh): 1859 passed, 0 failed, exit 0
