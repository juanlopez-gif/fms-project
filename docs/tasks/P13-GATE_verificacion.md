# P13-GATE — Verificación de la puerta de P13

- Fecha: 2026-12-12
- SHA de `origin/main` verificado: `cca595c4363ba43663a6996c8216aaa1fe396a11` (Merge P13-T08e; igual a `main` local)
- Rama: `task/P13-GATE-verificar`
- Ejecutado por: Implementador (ciclo 1). Logs: `~/fms_agent_runs/tasks/P13-GATE/gate_logs/`

## Resultado

GATE PASS — AC0–AC4 pasan (detalle abajo).

## AC1 — check_p13_gate.py (clon limpio del remoto, venv nuevo)

Comando: `cd /tmp && python3 -I "$HOME/fms_agent_runs/tasks/P13-GATE/check_p13_gate.py" "$HOME/fms_agent_runs/tasks/P13-GATE/gate_logs"` → exit 0.

Línea JSON final literal:

```json
{"D": "/tmp/p13gate.rx9br6pd", "head": "cca595c4363ba43663a6996c8216aaa1fe396a11", "python": "3.12.3", "ortools": "9.15.6755", "pytest": "1818 passed in 1162.90s (0:19:22)", "pytest_gate_nodes": "============================= 248 passed in 43.37s =============================", "t08b_main": "ORACLE PASS [main]", "t08e_main": "ORACLE PASS [main]", "t08e_repro": "ORACLE PASS [repro]", "combined": {"cell": {"S0": "20/20", "S1": "20/20", "S2": "20/20", "S3": "20/20"}, "expanded": {"S0": "20/20", "S1": "20/20", "S2": "20/20", "S3": "20/20"}, "portable_cell": {"S0": "20/20", "S1": "20/20", "S2": "20/20", "S3": "20/20"}}, "h1": "INCONCLUSIVE", "state_or_ledger": [], "fails": []}
```

Oráculos:

- t08b_main: ORACLE PASS [main]
- t08e_main: ORACLE PASS [main]
- t08e_repro: ORACLE PASS [repro]

Venv nuevo (`/usr/bin/python3.12`, `requirements.lock` con `--require-hashes`): Python 3.12.3, OR-Tools 9.15.6755.

## Otros criterios

- AC0: `sha256sum -c --quiet --strict SHA256SUMS` → exit 0 (oráculos intactos; t08b/ y t08e/ los comprueba también AC1).
- AC2: CI PASS sha=cca595c4363ba43663a6996c8216aaa1fe396a11 run=48993485212 conclusion=success
- AC3: `worktrees=8 extra_tmp=7 du_bytes=1767251676` — REPO PASS (los worktrees extra están todos bajo /tmp).
- AC4: backup status:

```
VERIFIED salvage /volume1/homes/juan_fms_project/20261203-182816_salvage at 2026-12-04T06:07:46
VERIFIED archive /volume1/homes/juan_fms_project/20261204-044310_archive at 2026-12-04T06:10:27
VERIFIED archive_supplement /volume1/homes/juan_fms_project/20261204-053635_archive_supplement at 2026-12-04T06:10:56
```

- AC5: `check_state.py "$PWD" HEAD` → STATE PASS (STATE.md de este commit, < 12000 bytes).

## Los 5 puntos de la GATE P13

| Punto | Resultado | Evidencia |
|---|---|---|
| GATE-1 S0–S3 sobre las mismas realizaciones de perturbación y resultados completos (complete == total; UNKNOWN/TIMEOUT no cuentan) | PASS | `check_t08b.py main` (240 filas atadas a recibos, mismas realizaciones, `completeness.run_verdict`), `check_t08e.py main` (60 filas de S1, vista combinada); G3: `completeness_combined` 20/20 en las 12 celdas cell/expanded/portable_cell × S0–S3 |
| GATE-2 pasado inalterado; estado en curso preservado (pieza a bordo incluida) | PASS | `test_residual_model.py::test_delayed_cut_keeps_prefix_and_passes_validators` PASSED; `tests/unit/test_independent_history.py` PASSED; suite completa 1818 passed, 0 skips |
| GATE-3 sin solapes de recursos ni colisiones; replay válido con el comprobador independiente | PASS | `verify_execution` (FEASIBLE) y `verify_order_deadlock` / `verify_dock_deadlock` / `verify_custody_deadlock` (DEADLOCK) mediante `run_verdict` en los oráculos t08b/t08e; `tests/unit/test_independent_history.py` y `tests/integration/test_perturbations.py` PASSED |
| GATE-4 INFEASIBLE explícito si no hay solución | PASS | `test_strategy_s3.py::test_overrun_to_horizon_infeasible_and_max_reoptimizations`, `test_residual_model.py::test_no_solution_gives_no_plan` y `test_exhausted_budget_is_unknown_never_infeasible` PASSED |
| GATE-5 resultados reproducibles (misma semilla → mismos planes y métricas) | PASS | `check_t08b.py main` y `check_t08e.py main` (mismo `run_digest` en la repetición de la semilla 0); `check_t08e.py repro` (re-ejecución sin el driver: mismo estado y `run_digest`) |

## Resultado científico

H1 INCONCLUSIVE (0 de 36 realizaciones comparables), tal cual en `results/p13_evaluation_c/manifest.json`.
Las hipótesis no forman parte de la puerta (AGENTS.md §13.2) y este resultado no la bloquea.
