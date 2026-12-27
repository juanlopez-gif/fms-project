# Informe de salud de la fase P16 (Editor local y comparación)

Fecha: 2026-12-27. Fuente: `phase_metrics.json` del controlador, `verify_c2.md` e `impl_c2.md` de P16-GATE y
`docs/tasks/P16-GATE_verificacion.md`. No se ha hecho una auditoría general nueva.

## Métricas

| Indicador | Valor | Fuente |
|---|---|---|
| Fase | P16 (puerta P16-GATE, verificada PASS en el ciclo 2) | verify_c2.md |
| Commit de `main` | `d9a9638f9c178b366b8d5831edc0b33f6252b6ee` (Merge P16-T08) | phase_metrics.json |
| Tareas DONE / ABORTED | 11 / 1 (P16-T00 abortada; rediseño P16-T00a + P16-T00b DONE) | phase_metrics.json, contrato |
| Tasa de PASS en el primer ciclo | 0,909 | phase_metrics.json |
| Ciclos medios por tarea | 1,09 | phase_metrics.json |
| Tareas «no listas» (DoR) | 1 | phase_metrics.json |
| Hallazgos abiertos CRITICAL/HIGH | No cuantificados aquí: el recuento completo está en `docs/BACKLOG.md`. Nuevo en la puerta: P16-GATE-NF1 (LOW) | docs/BACKLOG.md, verify_c2.md |
| Suite completa | 3219 passed, 0 skips, en clon limpio con venv nuevo desde el lock (2041,21 s Implementador; 2042,82 s Verificador); 15 ficheros de test de P16: 1096 passed. La suite del controlador sobre el commit verificado no la repitió el Verificador (el commit solo difiere de `main` en dos `.md`) | verify_c2.md |
| CI | `CI PASS`: run 52057755177, success sobre `d9a9638`; `ci_local.sh` OK sobre el commit verificado | verify_c2.md (AC2, CI-COMMANDS) |
| Tamaño del repositorio | `du_bytes=2185174145` (≈2,03 GiB), `REPO PASS` | verify_c2.md (AC3) |
| Dependencias | Instaladas desde `requirements.lock` con hashes; la tarea no añade ninguna (0). Recuento total no medido en esta puerta | verify_c2.md |
| Código muerto conocido | Sin novedades medidas en la puerta; ver `docs/BACKLOG.md` | docs/BACKLOG.md |
| Reproducibilidad | `repro_equal` true (`fms compare` desde otro cwd reproduce `comparison.json`, 8,6 s); tres ejecuciones independientes (Decisor, Implementador, Verificador, tres clones) coinciden en todos los campos; sin `state/` ni libros tras la puerta | verify_c2.md |
| Benchmark canónico | Sin nuevas mediciones de makespan canónico en la puerta; líneas base según `STATE.md`. Demo P16: veredicto BEST_KNOWN_WORSE, UB A 1258, UB B 1259, LB 210/210 | verify_c2.md, docs/demos/P16_DEMO.md |
| Copias NAS | salvage, archive y archive_supplement VERIFIED | verify_c2.md (AC4) |

## Resultados científicos de la fase

Publicados tal cual (no forman parte de la puerta; un resultado negativo no es un fallo de salud):

- H16-D: INCONCLUSIVE (P16-T08), acotado a la posición, el presupuesto y el preset de la demo; no se afirma óptimo ni mejora demostrada.
- P16-GATE: SCIENTIFIC RESULT NOT_APPLICABLE.

## Observaciones de proceso

- 1 de 12 tareas se abortó (con rediseño DONE); la puerta necesitó 2 ciclos.
- Los oráculos del Decisor se fijaron por hash (AC0) y se autoprobaron con 11 mutantes rechazados; el Verificador repitió la puerta en un clon propio y añadió un oráculo independiente del veredicto (6659 casos, 0 discrepancias) y sondeos de acceso/rutas del editor.
- Worktrees temporales ajenos bajo `/tmp` (`t05base`, `t05patch`, `val-dry-rqesh3ia/wt`), tolerados por `check_repo.py`.
- No hubo pasos irreversibles (`ops.jsonl` no existe).
- Pendiente tras la puerta: merge y publicación por el controlador; siguiente fase P17.
