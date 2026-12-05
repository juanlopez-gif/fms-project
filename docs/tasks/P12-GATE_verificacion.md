# P12-GATE — Verificación de la puerta de P12

- Fecha: 2026-12-04
- Rol: Implementador (ciclo 1). Tarea OPERATIONS, riesgo CRITICAL. Oráculos del Decisor sin modificar.
- SHA de origin/main verificado: `d7e8aa6b37c96d4d6eec20c378a84224d88ca389` (= `main` local, "Merge P12-T11").
- Entorno nuevo: clon de `https://github.com/juanlopez-gif/fms-project.git` en `mktemp -d`, venv con
  `/usr/bin/python3.12` (Python 3.12.3), `pip install --require-hashes -r requirements.lock` y `pip install -e . --no-deps`;
  OR-Tools 9.15.6755. Logs: `~/fms_agent_runs/tasks/P12-GATE/gate_logs/`.

## AC0 — oráculos intactos

`sha256sum -c --quiet --strict` de check_gate.py, gate_demos.py, check_ci.py, check_repo.py y check_state.py: exit 0.

## AC1–AC4 — check_gate.py

`cd /tmp && python3 -I ~/fms_agent_runs/tasks/P12-GATE/check_gate.py ~/fms_agent_runs/tasks/P12-GATE/gate_logs` → exit 0.
Línea JSON final literal:

```json
{"D": "/tmp/p12gate.wygjnkiy", "head": "d7e8aa6b37c96d4d6eec20c378a84224d88ca389", "ortools": "9.15.6755", "pytest": "1408 passed in 558.36s (0:09:18)", "demos": ["INFO cell makespan=144 plan_hash=749f6ce08e709d463b18049556821e90243fa98e9bfc48b87d3fae36cbc745f8", "INFO expanded makespan=277 plan_hash=819c2e36edb8e4d49e3b84f527773ce1b3829b6f7505eb10f63b900e80565384", "DEMOS PASS"], "state_or_ledger": [], "fails": []}
```

Líneas INFO de gate_demos.py:

```text
INFO cell makespan=144 plan_hash=749f6ce08e709d463b18049556821e90243fa98e9bfc48b87d3fae36cbc745f8
INFO expanded makespan=277 plan_hash=819c2e36edb8e4d49e3b84f527773ce1b3829b6f7505eb10f63b900e80565384
DEMOS PASS
```

- Suite completa en el venv nuevo: 1408 passed, 0 skipped/xfail/deselected.
- `test_required_demo_pipeline[cell]` y `[expanded]`: PASSED (2 passed).
- gate_demos.py: 0 líneas FAIL; dos ejecuciones por demo (PYTHONHASHSEED 1 y 2), salidas fuera del árbol.

## AC5 — CI

```text
CI PASS sha=d7e8aa6b37c96d4d6eec20c378a84224d88ca389 run=47457296159 conclusion=success
```

## AC6 — repositorio

```text
worktrees=1 extra_tmp=0 du_bytes=15622679
REPO PASS
```

(du ≈ 15,6 MB < 2 GiB; medido con `main` en el árbol principal y sin worktrees extra.)

## AC7 — backup status (NAS)

```text
VERIFIED salvage /volume1/homes/juan_fms_project/20261203-182816_salvage at 2026-12-04T06:07:46
VERIFIED archive /volume1/homes/juan_fms_project/20261204-044310_archive at 2026-12-04T06:10:27
VERIFIED archive_supplement /volume1/homes/juan_fms_project/20261204-053635_archive_supplement at 2026-12-04T06:10:56
```

## AC8 — STATE.md

`check_state.py task/P12-GATE-verificar` → STATE PASS (STATE.md actualizado en esta rama; en `main` daba STATE FAIL).

## GATE P12 (plan `docs/phases/P12_SCHEDULER_CANONICO.md`)

| Punto | Resultado | Evidencia |
|---|---|---|
| P12-GATE-1 demos por defecto ≤ umbrales D-02 y deterministas | PASS | spatial-portfolio (`operational_portfolio_search`); cell 144 ≤ 165, expanded 277 ≤ 285; plan_hash, trace_hash y makespan iguales en las dos ejecuciones |
| P12-GATE-2 concurrencia real y cota > 0; gap con una sola cota | PASS | pares PROCESS solapados 7 (cell) / 29 (expanded); cota del certificado 42 / 50 (`analytic_route_mode_dp`); CLI = certificado; gap = (Cmax−LB)/Cmax = 0.7083 / 0.8195 |
| P12-GATE-3 replay válido y salidas coherentes | PASS | trace COMPLETED, `fms verify` válido, `fms spatial-replay` executable con el mismo plan_hash; plan.json/report/certificado/trace/metrics coherentes; sin state/ ni libro |
| P12-GATE-4 tests de regresión de calidad en CI | PASS | `test_required_demo_pipeline` en la suite sin filtros de ci.yml, PASSED; CI PASS run 47457296159 |
