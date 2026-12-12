# Informe de salud de la fase P13 (Ejecución simulada y replanificación)

Fecha: 2026-12-12. Fuente: `phase_metrics.json` del controlador, `verify_c1.md` e `impl_c1.md` de P13-GATE y
`docs/tasks/P13-GATE_verificacion.md`. No se ha hecho una auditoría general nueva.

## Métricas

| Indicador | Valor | Fuente |
|---|---|---|
| Fase | P13 (puerta P13-GATE, verificada PASS en el ciclo 1) | verify_c1.md |
| Commit de `main` | `cca595c4363ba43663a6996c8216aaa1fe396a11` (Merge P13-T08e) | phase_metrics.json |
| Tareas DONE / ABORTED | 35 / 12 (rediseños de las abortadas DONE, ver `STATE.md`) | phase_metrics.json |
| Tasa de PASS en el primer ciclo | 0,857 | phase_metrics.json |
| Ciclos medios por tarea | 1,2 | phase_metrics.json |
| Tareas «no listas» (DoR) | 0 | phase_metrics.json |
| Hallazgos abiertos CRITICAL/HIGH | No cuantificados aquí: el recuento completo está en `docs/BACKLOG.md` (semilla de auditoría P-xx/AI-xx pendiente de triaje, heredada de P11/P12). Hallazgos nuevos de la puerta: P13-GATE-NF1, V-NF1, V-NF2, todos LOW | docs/BACKLOG.md |
| Suite completa | 1818 passed, 0 skips, en clon limpio del remoto con venv nuevo desde el lock (1167,73 s, Verificador) y con `run_suite.sh` sobre el commit verificado (exit 0); tests de la puerta 248 passed | verify_c1.md |
| CI | `CI PASS`: run 48993485212, success sobre `cca595c` | verify_c1.md |
| Tamaño del repositorio | `du_bytes=1767256798` (≈1,65 GiB, límite 2 GiB; incluye `artifacts/` ignorado), `REPO PASS` | check_repo.py (AC3) |
| Dependencias | Instaladas desde `requirements.lock` con `--require-hashes`; la tarea no añade ninguna (0 dependencias nuevas). Recuento no medido en esta puerta | impl_c1.md, verify_c1.md |
| Código muerto conocido | Sin novedades medidas en la puerta; ver `docs/BACKLOG.md` (p. ej. estado DEADLOCK antes inalcanzable P-26, ahora alcanzado por los certificados de P13; `orchestration/` LEGACY-FROZEN) | docs/BACKLOG.md |
| Reproducibilidad | Clon limpio del remoto, venv nuevo (Python 3.12.3, OR-Tools 9.15.6755), `"fails": []`, `state_or_ledger: []`. Misma semilla → mismo `run_digest` (`check_t08b.py`, `check_t08e.py`) y `check_t08e.py repro` PASS | verify_c1.md |
| Benchmark canónico | Línea base de P12 sin cambios (cell 144 / expanded 277; guardrails 165 / 285); la puerta no ejecuta nuevas mediciones de makespan | STATE.md |
| Evaluación S0–S3 | Vista combinada (S0/S2/S3 de `p13_evaluation_b` + S1 de `p13_evaluation_c`): completitud 20/20 en las 12 celdas instancia×estrategia; oráculo independiente `INDEP PASS`. Sin la vista combinada, S1 de `p13_evaluation_b` sería 0/20 | verify_c1.md |
| Copias NAS | salvage, archive y archive_supplement VERIFIED | verify_c1.md |

## Resultados científicos de la fase

- H1 (evaluación emparejada): INCONCLUSIVE (0 de 36 realizaciones comparables; regla congelada < 18). Un
  resultado negativo o inconcluyente no es un fallo de salud, y las hipótesis no forman parte de la puerta.
- Aclaración (P13-GATE-V-NF1): «completo 20/20» incluye certificados. En `cell` y `expanded` los 160 resultados
  completos son DEADLOCK certificado (ningún lote termina, en ninguna estrategia); solo `portable_cell` es
  FEASIBLE (80/80). Es conforme con la definición de resultado completo, pero no significa que los lotes
  terminen en esas dos instancias.
- P13-GATE: SCIENTIFIC RESULT NOT_APPLICABLE.

## Observaciones de proceso

- 12 de 47 tareas lanzadas se abortaron (≈26 %), todas con rediseño DONE; la tasa de PASS en el primer ciclo
  es 0,857.
- El dry-run de AC1 superó su timeout de 900 s y su proceso hijo siguió vivo escribiendo logs (P13-GATE-NF1).
- Quedan worktrees temporales bajo `/tmp` (P13-GATE-V-NF2 = P13-T10d-NF3), tolerados por `check_repo.py`.
- Los oráculos del Decisor se fijaron por hash (AC0); el Verificador añadió un oráculo independiente y
  controles negativos (completitud sin vista combinada, `check_state.py` con casos de juguete).
- No hubo pasos irreversibles en la puerta (`ops.jsonl` no existe).
- Aviso para P14: la regla de separación entre robots sustituirá `cell.yaml` y `expanded.yaml`; las cifras de
  P13 sobre esas instancias corresponden a la versión anterior.
- Pendiente tras la puerta: merge y publicación por el controlador; siguiente fase P14.
