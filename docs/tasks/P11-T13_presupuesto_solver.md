# P11-T13 — Libro de solver desacoplado (P-03)

## Reproducción
Antes (main 36241c9): `bash fms_agent_runs/tasks/P11-T13/bb_check.sh` →
`BB {"cwd_rc": 0, "exhausted_msg": false, "exhausted_rc": 4, "root_rc": 0, "state_unchanged": false}`, exit 1.
Un solve con cwd/`--root` en un proyecto con `state/` modificaba `state/solver_budget.json`;
con libro agotado la CLI salía con 4 sin mensaje.

Después: `BB {"cwd_rc": 0, "exhausted_msg": true, "exhausted_rc": 6, "root_rc": 0, "state_unchanged": true}`, exit 0.

## Cambios
- `solver_budget.managed_paths`: `FMS_SOLVER_LEDGERS` manda; solo con `FMS_SOLVER_LEDGER_AUTODETECT=1` se autodetecta `<root|cwd>/state`; si no, `[]`.
- `denial_tracker()` cuenta denegaciones de `budgeted_solve` (sin cambiar `SolverOutcome` ni la firma).
- `cli.main` envuelve `_main`: si hubo denegación, stderr `SOLVER_BUDGET_EXHAUSTED` y salida 6 (documentado en el epílogo del parser).
- Test `test_durable_audit.py` adaptado con `FMS_SOLVER_LEDGER_AUTODETECT=1` (sin quitar aserciones).
- Decisión 0006 ampliada.
