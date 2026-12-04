# Informe de salud de la fase P11 (Saneamiento)

Fecha: 2026-12-04. Fuente: `phase_metrics.json` del controlador, `verify_c2.md` y `impl_c2.md` de P11-GATE, y
`docs/tasks/P11-GATE_verificacion.md`. No se ha hecho una auditoría general nueva.

## Métricas

| Indicador | Valor | Fuente |
|---|---|---|
| Fase | P11 Saneamiento (puerta P11-GATE, verificada PASS en el ciclo 2) | verify_c2.md |
| Commit de `main` | `c950f9b2856b0f9ccb384fa4106907dfcf7a526d` (Merge P11-S6) | phase_metrics.json |
| Tareas DONE / ABORTED | 19 / 6 (abortadas: P11-S1, P11-T11a, P11-T11b, P11-T12b, P11-T12b2, P11-T12b3; todas rediseñadas y DONE: S1b, T11a2, T11b2, T12b4) | phase_metrics.json, contrato |
| Tasa de PASS en el primer ciclo | 0,789 | phase_metrics.json |
| Ciclos medios por tarea | 1,26 | phase_metrics.json |
| Tareas «no listas» (DoR) | 1 | phase_metrics.json |
| Hallazgos abiertos CRITICAL/HIGH | 8 en estado DISCOVERED en `docs/BACKLOG.md`: CRÍTICO P-01, P-04; ALTO P-05, P-06, P-07, P-09, P-10; HIGH P11-T12-NF1. Además, 13 hallazgos de auditoría de severidad «Alta» (AI-xx) en DISCOVERED. Ninguno bloquea la puerta: P-01…P-10 son semilla pendiente de triaje (D-01 §3) y P11-T12-NF1 se refiere a la candidata `851f0d1`, cuyo grupo G1 integró P11-T12b4. | docs/BACKLOG.md |
| Cerrados en la fase | 8 pasan a CLOSED (P11-S1b-NF1, P11-T11c-NF2, P11-T12-NF2, P11-FLAKY1-NF0, P-02, P-03, P-11, P-12); P-08 WONTFIX | docs/BACKLOG.md |
| Suite completa | 1300 passed, 0 skips, en clon limpio del remoto con venv nuevo desde el lock (Implementador 265,32 s; Verificador 265,04 s; controlador 265,60 s) y 1300 passed con `~/fms_venv` sobre el commit verificado | verify_c2.md, check_full.log |
| CI | `CI PASS`: workflow `tests`, run 47327070582, success sobre `c950f9b` | verify_c2.md |
| Tamaño del repositorio | 14 183 933 B (`du -sb ~/fms_project`, límite 2 GiB); 1 worktree; 625 ficheros versionados | check_repo.py (verificador) |
| Dependencias | 28 pines en `requirements.lock` (instalación con `--require-hashes`) | requirements.lock |
| Código muerto conocido | Estado DEADLOCK inalcanzable (P-26, DISCOVERED); `orchestration/` y `fms status\|orchestrate\|acceptance` congelados como LEGACY-FROZEN (P11-T11d); 256 conductores de campaña archivados en `tools/campaigns/legacy/` sin modificar | docs/BACKLOG.md |
| Reproducibilidad | Un tercero reproduce el proyecto desde el remoto: clon limpio, venv nuevo con `/usr/bin/python3.12` y lock con hashes, suite completa, demos y verificación; sin `state/` ni libro creados (`state_or_ledger: []`) | verify_c2.md |
| Línea base canónica (demos) | `cell` makespan 483 y `expanded` makespan 1163, `executable: true`, FEASIBLE, OR-Tools 9.15.6755, iguales a `results/p11_t12/demo_baseline.json`; confirmadas por dos entornos y por lectura independiente de `plan.json` | verify_c2.md |
| Copias NAS | salvage, archive y archive_supplement VERIFIED | verify_c2.md |

## Resultados científicos de la fase

- P11-T12: NEGATIVE para la candidata `851f0d1` (GATE NOT_EQUIVALENT, caso M10) → D-01 §1.3. Un resultado negativo
  no es un fallo de salud.
- P11-T12a: POSITIVE (G1 integrable; G2 y G3 no integrables).
- Observación conocida, no nueva: los `plan.json` de las demos imprimen `best_bound: 0.0` y `gap: 1.0`
  (P-15/P-20, INV-011 `partial`). Las demos son FEASIBLE, no óptimas.

## Observaciones de proceso

- 6 de 25 tareas lanzadas se abortaron (24 %). Causas registradas: presupuestos de contrato incompatibles con lo
  medido (P11-T11b: 306 líneas `add_argument` de scripts archivados; P11-T12b3: presupuesto 0/0 frente a `main`
  que no admitía el merge G1) y rediseños posteriores.
- Defectos de contrato detectados por verificación: P11-S6-NF2 (precondición `find -newer` sobre el propio
  directorio) y P11-S6-NF4 (el controlador lanzó con `REPO: ~/fms_canonical`, ruta inexistente tras el
  renombrado de S6).
- El ciclo 1 de P11-GATE quedó BLOCKED por el Implementador antes de que terminara `check_t21.py`
  (exit 0 después); el ciclo 2 lo completó y fue verificado PASS.
- Los oráculos del Decisor se fijaron por hash (AC0) y no se modificaron.
- Entorno: P11-T11e-NF1 y P11-T12a-NF2 siguen abiertos (los tests de subproceso usan el `fms` instalado, no el
  `src/` del worktree); la puerta lo evitó con venv nuevo desde el lock.
- `CHANGELOG.md` sigue desfasado (solo hasta P11-T11b2): el contrato lo prohíbe (forbidden_paths) y no se actualizó en esta puerta; queda como hallazgo P11-GATE-NF1 para una tarea posterior.
- Pendiente tras la puerta: P12-T00 retira `~/fms_project_legacy_2026-12-02`.
