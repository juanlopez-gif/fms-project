# Informe de salud de la fase P15 (Motor: mejores planes y mejores cotas)

Fecha: 2026-12-25. Fuente: `phase_metrics.json` del controlador, `verify_c1.md` e `impl_c1.md` de P15-GATE y
`docs/tasks/P15-GATE_verificacion.md`. No se ha hecho una auditoría general nueva.

## Métricas

| Indicador | Valor | Fuente |
|---|---|---|
| Fase | P15 (puerta P15-GATE, verificada PASS en el ciclo 1) | verify_c1.md |
| Commit de `main` | `ed3f91d5a3eb38104bcd306f7cbb24f8d1a9bd8f` (Merge P15-T14) | phase_metrics.json |
| Tareas DONE / ABORTED | 24 / 2 (P15-T00 y P15-T03a; rediseños P15-T00b y P15-T03a2 DONE) | phase_metrics.json, verify_c1.md |
| Tasa de PASS en el primer ciclo | 0,833 | phase_metrics.json |
| Ciclos medios por tarea | 1,17 | phase_metrics.json |
| Tareas «no listas» (DoR) | 0 | phase_metrics.json |
| Hallazgos abiertos CRITICAL/HIGH | No cuantificados aquí: el recuento completo está en `docs/BACKLOG.md`. Nuevos en la puerta: P15-GATE-NF1…NF4, todos LOW | docs/BACKLOG.md, verify_c1.md |
| Suite completa | 2123 passed, 0 skips, en clon limpio del remoto con venv nuevo desde el lock (1900,16 s en la ejecución del Implementador; 1720,55 s en la del Verificador); tests nombrados de P15: 74 passed. La suite del controlador sobre el commit verificado no la repitió el Verificador | verify_c1.md, impl_c1.md |
| CI | `CI PASS`: run 51826872264, success sobre `ed3f91d` | verify_c1.md (AC2) |
| Tamaño del repositorio | `du_bytes=2053004160` (≈1,91 GiB), `REPO PASS` | verify_c1.md (AC3) |
| Dependencias | Instaladas desde `requirements.lock` con hashes; la tarea no añade ninguna. Recuento total no medido en esta puerta | verify_c1.md |
| Código muerto conocido | Sin novedades medidas en la puerta; ver `docs/BACKLOG.md` | docs/BACKLOG.md |
| Reproducibilidad | Clon limpio, venv nuevo (Python 3.12.3, OR-Tools 9.15.6755): `regenerate_all_match` true, 17 ficheros, `not_regenerated` []; `plan_hash` de W = 30 repetido idéntico; cotas, makespans, objetivos y `plan_hash` de W = 30/300/1800 idénticos entre dos ejecuciones independientes de la puerta. Límite conocido: P15-T14-NF2/NF3 (el `plan_hash` de `--profile auto` depende del entorno) | verify_c1.md, docs/BACKLOG.md |
| Benchmark canónico | Sin nuevas mediciones de makespan canónico en la puerta; líneas base D-02 de `cell_d05` y `expanded_d05` según `STATE.md`. Batería de cotas: 182/1250, 28/197, 48/150, 70/281, 19/22, 8/12, 16/24 (cota/makespan) y `p1_alternatives` UNSUPPORTED | verify_c1.md |
| Copias NAS | salvage, archive y archive_supplement VERIFIED | verify_c1.md (AC4) |

## Resultados científicos de la fase

Publicados tal cual (no forman parte de la puerta; un resultado negativo no es un fallo de salud):

- H15-1: NEGATIVE. H15-2: NEGATIVE. H15-3: no se decide (`EXPERIMENTS.md`).
- Estados en `results/p15_final`: 63 FEASIBLE + 9 ERROR por lado; ningún plan se publica como óptimo.
- P15-GATE: SCIENTIFIC RESULT NOT_APPLICABLE.

## Observaciones de proceso

- 2 de 26 tareas se abortaron (con rediseño DONE); la puerta pasó en 1 ciclo.
- Los oráculos del Decisor se fijaron por hash (AC0); el Verificador repitió la puerta en un clon propio y añadió
  re-enumeración de los 22 óptimos y 132 certificados falsificados (todos rechazados).
- 2 worktrees temporales anteriores a la tarea bajo `/tmp` (`/tmp/t05base`, `/tmp/t05patch`), toleradas por `check_repo.py` (`extra_tmp=3` incluía el del Verificador, ya retirado).
- Debilidades de oráculo anotadas: P15-GATE-NF1 (`makespan_respects_bound`) y P15-GATE-NF2 (G3 no agota el presupuesto).
- No hubo pasos irreversibles (`ops.jsonl` no existe).
- Pendiente tras la puerta: merge y publicación por el controlador; siguiente fase P16.
