# P14-GATE — Verificación

Fecha: 2026-12-19. SHA de `origin/main` verificado: `7c00e9a44fdaa389bd8cb12d73e097a4b70953f1` (= `main` local,
Merge P14-T08).

Ejecutado por el Implementador (ciclo 2) desde `/tmp`, con los oráculos del Decisor sin modificar (AC0).
Logs: `~/fms_agent_runs/tasks/P14-GATE/gate_logs/`.

## Resultados AC0–AC4

| AC | Comando | Resultado |
|---|---|---|
| AC0 | `sha256sum -c --quiet --strict SHA256SUMS` | exit 0 (oráculos intactos) |
| AC1 | `check_p14_gate.py gate_logs` | exit 0, `"fails": []` (línea abajo) |
| AC2 | `check_ci.py` | `CI PASS sha=7c00e9a44fdaa389bd8cb12d73e097a4b70953f1 run=50432134097 conclusion=success` |
| AC3 | `check_repo.py` | `REPO PASS` (worktrees=20, extra_tmp=19, du_bytes=1779316279) |
| AC4 | `backup status` | salvage, archive y archive_supplement VERIFIED |
| AC5 | `check_state.py <rama> HEAD` | `STATE PASS` |

Línea JSON final literal de `check_p14_gate.py` (AC1):

```
{"D": "/tmp/p14gate.kumv5d1f", "head": "7c00e9a44fdaa389bd8cb12d73e097a4b70953f1", "python": "3.12.3", "ortools": "9.15.6755", "regenerate_exit": 0, "regenerate_all_match": true, "published_tables_figures": 17, "not_regenerated": [], "tables": "TABLES PASS", "pytest": "2006 passed in 1563.66s (0:26:03)", "pytest_gate_files": "============================= 96 passed in 46.90s ==============================", "state_or_ledger": [], "fails": []}
```

Salida de `backup status`:

```
VERIFIED salvage /volume1/homes/juan_fms_project/20261203-182816_salvage at 2026-12-04T06:07:46
VERIFIED archive /volume1/homes/juan_fms_project/20261204-044310_archive at 2026-12-04T06:10:27
VERIFIED archive_supplement /volume1/homes/juan_fms_project/20261204-053635_archive_supplement at 2026-12-04T06:10:56
```

Entorno del clon: clon limpio de `https://github.com/juanlopez-gif/fms-project.git` en `mktemp -d`, venv nuevo con
`/usr/bin/python3.12` (Python 3.12.3), `requirements.lock` con `--require-hashes`, OR-Tools 9.15.6755.
`results/` del clon sin cambios tras la regeneración (`git status --porcelain -- results` vacío).

Comando único de regeneración: `python tools/p14_analysis/regenerate.py <dir nuevo>` → exit 0, `all_match: true`
en los tramos static, simulation, external_a, external_b y en el análisis (0 discrepancias).

## Puntos de la GATE P14

| Punto | Resultado | Evidencia |
|---|---|---|
| P14-GATE-1 Un tercero regenera todas las tablas y figuras con un comando desde un clon limpio | PASS | `check_p14_gate.py`: `regenerate.py` exit 0, `regenerate_all_match` true, 17 tablas/figuras publicadas comparadas fichero a fichero, `not_regenerated` []; suite completa 2006 passed sin skips; 8 ficheros de test de la campaña 96 passed |
| P14-GATE-2 Toda comparación declara instancias, semillas y presupuesto efectivo | PASS | `check_tables.py` → TABLES PASS (comparability.md con instancias, `Semillas:` y presupuesto; declaración en `EXPERIMENTS.md`) |
| P14-GATE-3 Las tablas distinguen OPTIMAL / FEASIBLE / UNKNOWN y publican el gap con su cota | PASS | `check_tables.py` → TABLES PASS (columnas de estado en summary.md, todo gap con `bound_methods` no vacío) |

## Veredictos científicos (tal cual, `EXPERIMENTS.md`; no forman parte de la puerta)

- H1: POSITIVE
- H2: NEGATIVE (no bloquea la puerta)
- H3: POSITIVE

## Veredicto

GATE PASS
