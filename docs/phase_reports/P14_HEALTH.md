# Informe de salud de la fase P14 (Campaña científica)

Fecha: 2026-12-19. Fuente: `phase_metrics.json` del controlador, `verify_c2.md` e `impl_c2.md` de P14-GATE y
`docs/tasks/P14-GATE_verificacion.md`. No se ha hecho una auditoría general nueva.

## Métricas

| Indicador | Valor | Fuente |
|---|---|---|
| Fase | P14 (puerta P14-GATE, verificada PASS en el ciclo 2) | verify_c2.md |
| Commit de `main` | `7c00e9a44fdaa389bd8cb12d73e097a4b70953f1` (Merge P14-T08) | phase_metrics.json |
| Tareas DONE / ABORTED | 58 / 2 (rediseños DONE, ver `STATE.md`) | phase_metrics.json |
| Tasa de PASS en el primer ciclo | 0,879 | phase_metrics.json |
| Ciclos medios por tarea | 1,14 | phase_metrics.json |
| Tareas «no listas» (DoR) | 1 | phase_metrics.json |
| Hallazgos abiertos CRITICAL/HIGH | No cuantificados aquí: el recuento completo está en `docs/BACKLOG.md`. Nuevo en la puerta: P14-GATE-NF1 (HIGH, `INVARIANTS.md`/`AGENTS.md` §4 desfasados) y P14-GATE-NF2 (LOW) | docs/BACKLOG.md, verify_c2.md |
| Suite completa | 2006 passed, 0 skips, en clon limpio del remoto con venv nuevo desde el lock (1569,22 s); tests de la campaña 96 passed; `run_suite.sh` sobre el commit verificado: exit 0, 2005 passed y 1 skip (Bilge-Ulusoy sin `FMS_JSPT_ZIP`, que sí pasa en la puerta) | verify_c2.md |
| CI | `CI PASS`: run 50432134097, success sobre `7c00e9a` | verify_c2.md |
| Tamaño del repositorio | `du_bytes=1779323771` (≈1,66 GiB), `REPO PASS` | verify_c2.md (AC3) |
| Dependencias | Instaladas desde `requirements.lock` con hashes; la tarea no añade ninguna. Recuento total no medido en esta puerta | verify_c2.md |
| Código muerto conocido | Sin novedades medidas en la puerta; ver `docs/BACKLOG.md` | docs/BACKLOG.md |
| Reproducibilidad | Clon limpio, venv nuevo (Python 3.12.3, OR-Tools 9.15.6755): `regenerate.py` exit 0, `all_match` true, 17 tablas/figuras idénticas, `TABLES PASS`, `"fails": []`. Límite conocido: regenera tablas, figuras y análisis desde los `raw_runs.csv` publicados; no reejecuta los solvers | verify_c2.md |
| Benchmark canónico | Sin nuevas mediciones de makespan en la puerta; líneas base D-02 de `cell_d05` y `expanded_d05` según `STATE.md` | STATE.md |
| Copias NAS | salvage, archive y archive_supplement VERIFIED | verify_c2.md |

## Resultados científicos de la fase

Publicados tal cual (no forman parte de la puerta; un resultado negativo no es un fallo de salud):

- Estados: static 1120 = 670 FEASIBLE + 450 ERROR (0 OPTIMAL); simulación 2400 = 1600 FEASIBLE + 800
  NO_NOMINAL_PLAN; externo 400 = 111 OPTIMAL + 289 FEASIBLE.
- H1: POSITIVE. H2: NEGATIVE. H3: POSITIVE.
- P14-GATE: SCIENTIFIC RESULT NOT_APPLICABLE.

## Observaciones de proceso

- 2 de 60 tareas se abortaron en la métrica del controlador, con rediseño DONE; la puerta necesitó 2 ciclos.
- Los oráculos del Decisor se fijaron por hash (AC0); el Verificador añadió un oráculo independiente
  (`INDEP PASS`) y 7 pruebas adversariales.
- 19 worktrees temporales antiguos bajo `/tmp` (P14-GATE-NF2), tolerados por `check_repo.py`.
- `INVARIANTS.md` y `AGENTS.md` §4 desfasados (P14-GATE-NF1); requieren tarea propia.
- No hubo pasos irreversibles (`ops.jsonl` no existe).
- Pendiente tras la puerta: merge y publicación por el controlador; siguiente fase P15.
