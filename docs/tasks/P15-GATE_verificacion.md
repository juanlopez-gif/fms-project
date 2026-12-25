# P15-GATE — Verificación de la puerta de P15

- Fecha: 2026-12-25 (ejecución de la puerta 14:50–15:25 hora local).
- SHA verificado de `origin/main` (= `main` local): `ed3f91d5a3eb38104bcd306f7cbb24f8d1a9bd8f` (Merge P15-T14).
- Entorno nuevo: clon limpio de `origin` en `mktemp -d` (`/tmp/p15gate.dgl_jhzj`), venv nuevo con
  `/usr/bin/python3.12` desde `requirements.lock` con `--require-hashes` y `pip install -e . --no-deps`.
  Python 3.12.3, OR-Tools 9.15.6755. `FMS_JSPT_ZIP` fijado al JSPT.zip de P14-T04b (ADR D-06).
- Oráculos del Decisor intactos (AC0: `sha256sum -c --strict SHA256SUMS` sin salida, exit 0).
- Logs por etapa: `~/fms_agent_runs/tasks/P15-GATE/gate_logs/`.

## Comando de la puerta y resultado literal

```
cd /tmp && python3 -I "$HOME/fms_agent_runs/tasks/P15-GATE/check_p15_gate.py" "$HOME/fms_agent_runs/tasks/P15-GATE/gate_logs" > "$HOME/fms_agent_runs/tasks/P15-GATE/gate_logs/gate_result.json"
```

Exit 0. Línea JSON final literal:

```json
{"D": "/tmp/p15gate.dgl_jhzj", "head": "ed3f91d5a3eb38104bcd306f7cbb24f8d1a9bd8f", "python": "3.12.3", "ortools": "9.15.6755", "published": "PUBLISHED PASS (216 filas)", "oracle_instances": 22, "battery_bounds": {"instances/stress/two_alviks_high_load.yaml": [182, 1250], "instances/demo/alvik_bottleneck.yaml": [28, 197], "instances/demo/cell_d05.yaml": [48, 150], "instances/demo/expanded_d05.yaml": [70, 281], "instances/tiny/p1_alternatives.yaml": "UNSUPPORTED", "instances/tiny/p2_competing.yaml": [19, 22], "instances/perturbations/portable_cell_d05.json": [8, 12], "instances/benchmarks/route_templates_d05.json": [16, 24]}, "live": {"30": {"exit": 0, "wall": 5.3, "winner": {"bound": "certified_bound", "plan": "spatial_portfolio"}, "objective": 197, "plan_hash": "aa55c38672beadbe6e9fc12d49a33c0943c3d24c70d11b5932f4629a745d62b4"}, "300": {"exit": 0, "wall": 5.1, "winner": {"bound": "certified_bound", "plan": "spatial_portfolio"}, "objective": 197, "plan_hash": "2113a8bbc285b2b2ea69767f69b7adf54b007b0418205ba55fe39c08fdd06105"}, "1800": {"exit": 0, "wall": 5.0, "winner": {"bound": "certified_bound", "plan": "spatial_portfolio"}, "objective": 197, "plan_hash": "3a56d400130a848fb0b496629d097808fa1790685c47f14ec43d837099243c37"}, "30_repeat": {"exit": 0, "wall": 5.0, "winner": {"bound": "certified_bound", "plan": "spatial_portfolio"}, "objective": 197, "plan_hash": "aa55c38672beadbe6e9fc12d49a33c0943c3d24c70d11b5932f4629a745d62b4"}}, "regenerate_exit": 0, "regenerate_all_match": true, "published_regenerated": 17, "not_regenerated": [], "demo_exit": 0, "pytest": "2123 passed in 1900.16s (0:31:40)", "pytest_gate_files": "======================== 74 passed in 61.28s (0:01:01) =========================", "state_or_ledger": [], "fails": []}
```

## Comprobaciones AC0–AC4

| AC | Comando | Resultado |
|---|---|---|
| AC0 | `sha256sum -c --quiet --strict SHA256SUMS` | exit 0 |
| AC1 | `check_gate_result.py gate_result.json <main> 1798228089` | `GATE RESULT PASS head=ed3f91d5a3eb38104bcd306f7cbb24f8d1a9bd8f pytest=2123 passed in 1900.16s (0:31:40)` |
| AC2 | `check_ci.py` | `CI PASS sha=ed3f91d5a3eb38104bcd306f7cbb24f8d1a9bd8f run=51826872264 conclusion=success` |
| AC3 | `check_repo.py` | `worktrees=4 extra_tmp=3 du_bytes=2052995201` → `REPO PASS` |
| AC4 | `start_fms.sh backup status` | ver abajo, los tres VERIFIED |
| AC5 | `check_state.py <rama> HEAD` | `STATE PASS` |

Salida de backup status:

```
VERIFIED salvage /volume1/homes/juan_fms_project/20261203-182816_salvage at 2026-12-04T06:07:46
VERIFIED archive /volume1/homes/juan_fms_project/20261204-044310_archive at 2026-12-04T06:10:27
VERIFIED archive_supplement /volume1/homes/juan_fms_project/20261204-053635_archive_supplement at 2026-12-04T06:10:56
```

Etapa G1: `check_published.py` → `rows=216 final=72`, `PUBLISHED PASS (216 filas)`.

## Los 7 puntos de la GATE P15

| Punto | Resultado | Evidencia |
|---|---|---|
| 1. Todo plan publicado validado de forma independiente; ninguna demo empeora D-02 | PASS | G1 `PUBLISHED PASS (216 filas)` (todo plan de `results/p15_{baseline,final,reference}` executable y verify 0; cell_d05 ≤ 170, expanded_d05 ≤ 310); `tests/integration/test_default_profile_d02.py` PASSED |
| 2. Toda cota publicada ≤ óptimo en los oráculos y certificado verificable con un comando | PASS | G2: `oracle_instances` 22, cada cota del certificado ≤ óptimo exhaustivo (`optima.txt`) y `fms verify-bound` la acepta; batería: certificado verificado con el mejor makespan publicado e igual a la cota publicada (`battery_bounds`, `p1_alternatives` UNSUPPORTED sin cota publicada); `tests/unit/test_certified_bounds.py` PASSED |
| 3. Tres magnitudes por separado para cada caso y presupuesto | PASS | G1: secciones separadas en `summary.md` para los 24 casos; `tests/integration/test_p15_final.py`, `test_p15_final_analysis.py` PASSED |
| 4. Interfaz por presupuesto en 30 s, 5 min y 30 min, con registro | PASS | G3: `fms solve --profile auto --budget-seconds W --decision both` exit 0 con pared 5,3 / 5,1 / 5,0 s (≤ 1,2 W), `budget_selection.json` con etapas y ganador, plan y certificado verificados; `tests/integration/test_budget_selection.py` PASSED |
| 5. Determinismo (mismo límite determinista → mismo plan_hash) | PASS | G4: W = 30 y repetición con `plan_hash` `aa55c386…` idéntico y mismo objetivo; `test_plan_hash_determinism.py`, `test_deterministic_budget.py`, `test_portfolio_lns.py` PASSED |
| 6. Un tercero regenera tablas y figuras de `results/p15_*` con un comando | PASS | G5: `python tools/p15_analysis/regenerate.py <dir nuevo>` → `{"all_match": true, "mismatches": [], "script_failures": []}`, 17 ficheros idénticos, `not_regenerated` []; G8 `results/` sin cambios; `tests/unit/test_p15_regenerate.py` PASSED |
| 7. `docs/demos/P15_DEMO.md` (AGENTS.md §13.5) | PASS | G6: bloque de `docs/demos/P15_DEMO.md` exit 0 (29,2 s; verify `valid: true` en `two_alviks_high_load`) |

Suite completa en el venv nuevo (G7): `2123 passed in 1900.16s`, sin skips; 10 ficheros de test de P15:
`74 passed` (incluye `tests/unit/test_shared_spacetime_tables.py`). G0 CI sin filtros; G8 sin `state/` ni
ledger (`state_or_ledger` []).

## Comando único de regeneración

```
python tools/p15_analysis/regenerate.py <dir nuevo>
```

## Hipótesis (no bloquean la puerta; tal cual de EXPERIMENTS.md)

- H15-1: NEGATIVE.
- H15-2: NEGATIVE.
- H15-3: no se decide («H15-3 no se decide aquí»).

## Veredicto

AC0–AC4 pasan, STATE PASS en la rama.

GATE PASS
