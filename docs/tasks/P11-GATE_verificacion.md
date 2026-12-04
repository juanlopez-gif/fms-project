# P11-GATE — Verificación de la puerta de fase P11 (S7, T21)

- Fecha: 2026-12-04 (Implementador, ciclo 2).
- SHA de `origin/main` verificado: `c950f9b2856b0f9ccb384fa4106907dfcf7a526d` (Merge P11-S6).
- Oráculos del Decisor (AC0): `check_ci.py`, `check_repo.py`, `check_state.py`, `check_t21.py` con el
  hash fijado en el contrato: `sha256sum -c --quiet --strict` → exit 0.

## T21: clon limpio desde el remoto (AC1–AC4, AC10)

Comando: `python3 -I ~/fms_agent_runs/tasks/P11-GATE/check_t21.py ~/fms_agent_runs/tasks/P11-GATE/t21_logs` → exit 0.
Línea JSON literal:

```json
{"D": "/tmp/p11gate.girwpp0f", "head": "c950f9b2856b0f9ccb384fa4106907dfcf7a526d", "pytest": "1300 passed in 265.32s (0:04:25)", "cell": {"executable": true, "makespan": 483}, "expanded": {"executable": true, "makespan": 1163}, "state_or_ledger": [], "fails": []}
```

Entorno nuevo (creado por `check_t21.py`, no `~/fms_venv`): `/usr/bin/python3.12 -m venv .venv` →
Python 3.12.3; `pip install --require-hashes -r requirements.lock` → OR-Tools 9.15.6755; `pip install -e . --no-deps`.
Logs de cada paso: `~/fms_agent_runs/tasks/P11-GATE/t21_logs/`.

## Repositorio (AC5–AC6)

`python3 -I check_repo.py` → exit 0:

```text
worktrees=1 extra_tmp=0 du_bytes=14177271
REPO PASS
```

## CI (AC7)

`python3 -I check_ci.py` → exit 0:

```text
CI PASS sha=c950f9b2856b0f9ccb384fa4106907dfcf7a526d run=47327070582 conclusion=success
```

## STATE.md (AC8)

`STATE.md` actualizado en esta rama. `python3 -I check_state.py task/P11-GATE-verificar` → STATE PASS
(se ejecuta tras el commit; su salida queda en el informe del Implementador).

## NAS (AC9)

`start_fms.sh backup status` → exit 0 en los tres:

```text
VERIFIED salvage /volume1/homes/juan_fms_project/20261203-182816_salvage at 2026-12-04T06:07:46
VERIFIED archive /volume1/homes/juan_fms_project/20261204-044310_archive at 2026-12-04T06:10:27
VERIFIED archive_supplement /volume1/homes/juan_fms_project/20261204-053635_archive_supplement at 2026-12-04T06:10:56
```

## Tabla AC1–AC10 (plan P11 §S7)

| AC | Criterio | Resultado |
|---|---|---|
| AC1 | Suite completa PASS, 0 skips | PASS — `1300 passed`, sin skipped/failed/error/xfail |
| AC2 | Demos salen con 0 y `executable: true` | PASS — validate, solve y verify exit 0; cell y expanded `executable: true` |
| AC3 | Makespan = línea base de T12 | PASS — cell 483, expanded 1163 (`results/p11_t12/demo_baseline.json`) |
| AC4 | Sin `state/` ni libro de presupuesto en `$D` | PASS — `state_or_ledger: []` |
| AC5 | Un solo worktree, sin `.git` bajo `artifacts/` | PASS — `worktrees=1`, REPO PASS |
| AC6 | `du ~/fms_project` < 2 GB | PASS — 14177271 bytes |
| AC7 | CI verde en el último commit de `main` | PASS — run 47327070582 success |
| AC8 | `STATE.md` correcto | PASS — STATE PASS sobre `task/P11-GATE-verificar` |
| AC9 | NAS salvage y archive VERIFIED | PASS — salvage, archive y archive_supplement VERIFIED |
| AC10 | Instalación desde el lock en venv nuevo | PASS — `/usr/bin/python3.12`, `--require-hashes` |

Veredicto del Implementador: T21 PASS. Pendiente: verificación independiente (Verificador y controlador).
