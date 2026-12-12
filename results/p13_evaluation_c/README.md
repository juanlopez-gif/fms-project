# results/p13_evaluation_c — repetición de S1 tras P13-T10d (P13-T08e)

Repite **solo S1** con la batería congelada de P13-T08 (3 instancias × 2 perfiles × [semillas 0..8 con `repeat=1` +
semilla 0 con `repeat=2`] = 60 ejecuciones, `realization_key=job_sequence`, planes nominales congelados, `S1_WORK_BUDGET`
= 20 000 000 unidades) con el código posterior a P13-T10d (atajo GOAL_HELD y parada certificada `dock_wait`). No se
repitió S0, S2 ni S3. No se tocó `results/p13_evaluation/` ni `results/p13_evaluation_b/`.

- Commit medido: `709f6ccf39c8974c3f4e5af22059dcb47950e607` (OR-Tools 9.15.6755, Python 3.12.3). Driver `tools/p13_evaluation/run_evaluation_c.py`.
- `manifest.json` (esquema `p13-evaluation-c-v1`): el que escribió el driver, sin editar, sha256 `03e4a7cdb90df6f2544256ac513ba76e585c63e0ce33ec81c5b1bd4d7eafdbba`.
- Comando exacto (cwd = raíz de un árbol sin `state/`):

  ```sh
  ~/fms_venv/bin/python tools/p13_evaluation/run_evaluation_c.py --python ~/fms_venv/bin/python --out results/p13_evaluation_c --work artifacts/p13_evaluation_c --nominal-dir $HOME/fms_agent_runs/tasks/P13-T08e/nominal --jobs 6
  ```

- Recibos: 60 ficheros en `~/fms_project/artifacts/p13_evaluation_c/709f6ccf39c8974c3f4e5af22059dcb47950e607/receipts/` (ruta absoluta `receipts_dir` del
  manifiesto; ignorada por Git). El sha256 de cada recibo está en su fila (`receipt_sha256`).
- Una fila con `error` (corte del driver) se publica como «no medido»: nunca es completa ni ejecutable. En esta
  campaña hubo 0 filas con error: las 60 están medidas.

## S1: estados y completitud

| Instancia | Perfil | Estado S1 (10 ejecuciones) | Certificado | Unidades usadas (de 20 000 000) | Completas |
|---|---|---|---|---|---|
| cell | delay_low | DEADLOCK 10 | `dock_wait` (aceptado por `verify_dock_deadlock`) | 2 001 | 10/10 |
| cell | delay_high | DEADLOCK 10 | `dock_wait` | 2 001 | 10/10 |
| expanded | delay_low | DEADLOCK 10 | `dock_wait` | 13 031 | 10/10 |
| expanded | delay_high | DEADLOCK 10 | `dock_wait` | 13 031 | 10/10 |
| portable_cell | delay_low | FEASIBLE 10 | — (`verify_execution` acepta el paquete) | 110 | 10/10 |
| portable_cell | delay_high | FEASIBLE 10 | — (`verify_execution` acepta el paquete) | 110 | 10/10 |

Completitud S1: 20/20 en cell, expanded y portable_cell (la juzga `completeness.run_verdict` sobre el recibo guardado).

## Vista combinada para la puerta (completeness_combined)

S0/S2/S3 se toman tal cual de `results/p13_evaluation_b/manifest.json` (sha256
`bd4252a77b4dc2c093b873132d435faada1a63456d51ce0acfab89bdb1f45d04`) y S1 de esta campaña:

| Instancia | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| cell | 20/20 | 20/20 | 20/20 | 20/20 |
| expanded | 20/20 | 20/20 | 20/20 | 20/20 |
| portable_cell | 20/20 | 20/20 | 20/20 | 20/20 |

**Por qué la combinación es válida:** el oráculo (parte `repro`) re-ejecuta sin el driver 4 unidades S0/S2/S3 en el
código actual y obtiene el mismo `run_digest` que P13-T08b; además las 20 filas S1 de `portable_cell` tienen el
mismo estado y `run_digest` que P13-T08b.

## H1

| | verdict | realizaciones | paired (comparables) | s3_better | s1_better | ties |
|---|---|---|---|---|---|---|
| P13-T08b | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |
| P13-T08e | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |

H1 es **INCONCLUSIVE**: ninguna ejecución de `cell` ni `expanded` es ejecutable (S1 termina en DEADLOCK certificado,
como S0, S2 y S3), así que hay 0 de 36 realizaciones comparables (regla congelada: < 18 → INCONCLUSIVE).

Informe: `docs/tasks/P13-T08e_evaluacion.md`; sección «P13-T08e» de `EXPERIMENTS.md`.
