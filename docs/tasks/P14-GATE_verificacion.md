# P14-GATE — Verificación (incompleta, ciclo 1)

Fecha: 2026-12-18. SHA de origin/main verificado: `7c00e9a44fdaa389bd8cb12d73e097a4b70953f1` (= main local).

Estado: **la puerta NO se declara**. AC1 (`check_p14_gate.py`, clon limpio + venv nuevo + suite completa) estaba
aún en ejecución cuando terminó la sesión del Implementador; no hay línea JSON final todavía.

| AC | Resultado en este ciclo |
|---|---|
| AC0 hashes de oráculos | exit 0 |
| AC1 check_p14_gate.py | EN CURSO (log en `/tmp/p14gate_impl_ac1.out`; parciales: regenerate.py exit 0, all_match true en los 4 tramos y el análisis; check_tables.py → TABLES PASS; Python 3.12.3, OR-Tools 9.15.6755) |
| AC2 check_ci.py | CI PASS sha=7c00e9a… run=50432134097 conclusion=success |
| AC3 check_repo.py | REPO PASS (worktrees=20, du 1779277603 bytes) |
| AC4 backup status | salvage, archive y archive_supplement VERIFIED |

Comando único de regeneración: `python tools/p14_analysis/regenerate.py <dir nuevo>`.

Veredictos científicos (tal cual, `EXPERIMENTS.md`; no forman parte de la puerta): H1 POSITIVE, H2 NEGATIVE,
H3 POSITIVE.
