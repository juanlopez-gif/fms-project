# Informe de salud de la fase P12 (Planificador canónico)

Fecha: 2026-12-04. Fuente: `phase_metrics.json` del controlador, `verify_c1.md` e `impl_c1.md` de P12-GATE y
`docs/tasks/P12-GATE_verificacion.md`. No se ha hecho una auditoría general nueva.

## Métricas

| Indicador | Valor | Fuente |
|---|---|---|
| Fase | P12 Planificador canónico (puerta P12-GATE, verificada PASS en el ciclo 1) | verify_c1.md |
| Commit de `main` | `d7e8aa6b37c96d4d6eec20c378a84224d88ca389` (Merge P12-T11) | phase_metrics.json |
| Tareas DONE / ABORTED | 13 / 1 (abortada: P12-T07, defecto de contrato; rediseñada como P12-T07b, DONE) | phase_metrics.json, contrato |
| Tasa de PASS en el primer ciclo | 0,769 | phase_metrics.json |
| Ciclos medios por tarea | 1,23 | phase_metrics.json |
| Tareas «no listas» (DoR) | 4 | phase_metrics.json |
| Hallazgos abiertos CRITICAL/HIGH | 20 en estado DISCOVERED en `docs/BACKLOG.md`: CRÍTICO P-01, P-04; ALTO P-06, P-07, P-09, P-10; HIGH P11-T12-NF1; y 13 hallazgos de auditoría de severidad «Alta» (AI-01, 02, 03, 05, 06, 11, 12, 13, 17, 18, 19, 22, 23). P-05 está VERIFIED_FIXED. Son semilla de auditoría pendiente de triaje y no los introduce P12; la puerta no los exige. Hallazgos nuevos de la puerta: P12-GATE-NF1 (LOW), NF2 (LOW), NF3 (MEDIUM); ninguno CRITICAL/HIGH. | docs/BACKLOG.md |
| Suite completa | 1408 passed, 0 skips, en clon limpio del remoto con venv nuevo desde el lock (Verificador 511,65 s) y 1408 passed con `~/fms_venv` sobre el commit verificado (506,67 s) | verify_c1.md |
| CI | `CI PASS`: workflow `tests`, run 47457296159, success sobre `d7e8aa6` | verify_c1.md |
| Tamaño del repositorio | 15 630 167 B (`du -sb ~/fms_project`, límite 2 GiB); 1 worktree; 656 ficheros versionados | check_repo.py (verificador), `git ls-files` |
| Dependencias | 28 pines en `requirements.lock` (instalación con `--require-hashes`) | requirements.lock |
| Código muerto conocido | Estado DEADLOCK inalcanzable (P-26, DISCOVERED); `orchestration/` y `fms status\|orchestrate\|acceptance` congelados como LEGACY-FROZEN (P11-T11d); conductores de campaña archivados en `tools/campaigns/legacy/` | docs/BACKLOG.md |
| Reproducibilidad | Clon limpio del remoto, venv nuevo con `/usr/bin/python3.12` y lock con hashes, suite completa, demos y verificación; `"fails": []`, `state_or_ledger: []` (sin `state/` ni libro). Demos deterministas con `PYTHONHASHSEED` 1 y 2; el Verificador repitió con 11 y 12 y comparó `actions`/`trajectories` directamente. Los `plan_hash` dependen del árbol (P12-GATE-NF3 / P12-T07b-NF1), no del commit solo | verify_c1.md |
| Línea base canónica (demos) | Método de D-02 (`spatial-portfolio`): `cell` makespan 144 (≤ 165) y `expanded` 277 (≤ 285); FEASIBLE, `executable: true`; solapes PROCESS 7 / 29; cota del certificado 42 / 50; gap 0,7083 / 0,8195 = (Cmax − LB) / Cmax; OR-Tools 9.15.6755. Reproducido por el Implementador, el Verificador (`gate_demos.log` idéntico) y un oráculo independiente (52 comprobaciones PASS) | verify_c1.md |
| Copias NAS | salvage, archive y archive_supplement VERIFIED | verify_c1.md |

## Resultados científicos de la fase

- P12-T07b: NEGATIVE (la ablación de la semilla de producción mantiene `first_solution`). Un resultado negativo
  no es un fallo de salud.
- P12-GATE: SCIENTIFIC RESULT NOT_APPLICABLE (verificación de solo lectura del software).
- Las demos son FEASIBLE, no óptimas; la cota del certificado por defecto (42 / 50) es menor que la de D-02
  (51 / 74, con `--bound-seconds 10`); la puerta exige cota > 0 y una sola definición de gap (P12-T09-NF3).

## Observaciones de proceso

- 1 de 14 tareas lanzadas se abortó (7 %): P12-T07 por defecto de contrato, rediseñada y DONE como P12-T07b.
- 4 tareas «no listas» (DoR) según el controlador.
- La CI de GitHub estuvo en rojo en `main` desde P12-T04 hasta P12-T07b (P12-CI1-NF1) y se restauró en P12-CI1.
- Los oráculos del Decisor se fijaron por hash (AC0) y no se modificaron; el Verificador probó casos adversarios
  (plan mutado rechazado por `fms verify`, salida dentro del árbol → FAIL, `STATE.md` obsoleto → FAIL).
- Entorno: `~/fms_venv` conserva una instalación no editable y antigua de `fms` (P12-GATE-NF1, P12-T09-NF1,
  P12-T03-NF4); la puerta lo evita con venv nuevo desde el lock.
- No hubo pasos irreversibles en la puerta (`ops.jsonl` no existe).
- Pendiente tras la puerta: merge y publicación por el controlador; siguiente fase P13.
