# results/p13_evaluation_b — evaluación emparejada S0–S3 con planes congelados y recibos (P13-T08b)

Repetición de P13-T08 con la misma batería, semillas y realizaciones (3 instancias × 2 perfiles de retraso ×
4 estrategias × [semillas 0..8 con `repeat=1` + semilla 0 con `repeat=2`] = 240 ejecuciones,
`realization_key=job_sequence`), pero con los **planes nominales congelados** de P13-T08 en lugar de
re-resolverlos, el presupuesto determinista de S1 (`S1_WORK_BUDGET` = 20 000 000 unidades de trabajo) y el
recibo completo de cada ejecución. La medición la hizo P13-T08b; esta carpeta la publica P13-T08d sin repetir
ninguna ejecución.

- Commit medido: `9b9ca7495ca59cd31fa12270f80821d66e3840e8` (OR-Tools 9.15.6755, Python 3.12.3).
- `manifest.json` (esquema `p13-evaluation-b-v1`): copia byte a byte del que escribió el driver al terminar la
  campaña, sha256 `bd4252a77b4dc2c093b873132d435faada1a63456d51ce0acfab89bdb1f45d04`. Cada fila lleva el
  estado tal cual, `complete`/`complete_reason`, `run_digest`, `config_sha256`, la ruta `receipt` y su
  `receipt_sha256`.
- Comando exacto usado (el de `tools/p13_evaluation/README.md`; la campaña lo ejecutó con
  `artifacts/p13_evaluation_b/campaign.log`):

  ```sh
  ~/fms_venv/bin/python tools/p13_evaluation/run_evaluation_b.py \
      --python ~/fms_venv/bin/python --out results/p13_evaluation_b \
      --work artifacts/p13_evaluation_b --nominal-dir ~/fms_agent_runs/tasks/P13-T08b/nominal --jobs 6
  ```

- Recibos: 220 ficheros (1,1 GB) en `~/fms_project/artifacts/p13_evaluation_b/9b9ca7495ca59cd31fa12270f80821d66e3840e8/receipts/`
  (ruta absoluta `receipts_dir` del manifiesto; ignorada por Git, no se versiona). El sha256 de cada recibo
  está en su fila (`receipt_sha256`). Las 20 ejecuciones sin recibo son las S1 de `expanded` (ver abajo).

## Completitud instancia × estrategia (completos / 20)

| Instancia | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| cell | 20/20 | 0/20 | 20/20 | 20/20 |
| expanded | 20/20 | 0/20 | 20/20 | 20/20 |
| portable_cell | 20/20 | 20/20 | 20/20 | 20/20 |

Una ejecución es completa solo si el comprobador independiente (`verify_execution` para FEASIBLE,
`verify_order_deadlock`/`verify_custody_deadlock` para DEADLOCK, sin Engine) acepta de nuevo el recibo
guardado. En `cell` y `expanded` S0, S2 y S3 terminan en `DEADLOCK` certificado (no ejecutable, completo);
S1 no completa nada. La completitud que cuenta para la puerta la juzga `check_t08b.py` (oráculo del
Decisor), que ata cada recibo a su fila, instancia, perfil, semilla, estrategia y plan congelado.

## Estados por instancia × estrategia (20 ejecuciones)

| Instancia | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| cell | DEADLOCK 20 | TIMEOUT 20 | DEADLOCK 20 | DEADLOCK 20 |
| expanded | DEADLOCK 20 | sin estado 20 (corte del driver) | DEADLOCK 20 | DEADLOCK 20 |
| portable_cell | FEASIBLE 20 | FEASIBLE 20 | FEASIBLE 20 | FEASIBLE 20 |

## S1: TIMEOUT de la estrategia frente a corte del driver

- **cell, S1:** 20 `TIMEOUT` de la estrategia: el presupuesto determinista (19 999 993 de 20 000 000
  unidades) se agotó; hay recibo y `run_digest`; no completa porque `TIMEOUT` no es un estado completo.
- **expanded, S1:** las 20 filas **NO son un resultado de la estrategia**: son un **corte del driver**. El
  tope de pared de seguridad del driver (3600 s) las cortó (error `"per-run timeout"`, `status` null, sin
  recibo, no reproducible, no medido). No son un `TIMEOUT` determinista de S1.

Con S1 incompleta en `cell` y `expanded`, el criterio de completitud de la puerta P13 no queda cumplido por
esta evaluación.

## H1

Realizaciones de las demos 36; comparables (S1 y S3 ejecutables) 0; S3 mejor 0, S1 mejor 0, empates 0.
**Veredicto: INCONCLUSIVE** (regla congelada: < 18 comparables).

Detalle y comparación con P13-T08 en `EXPERIMENTS.md` (sección «P13-T08b») y en
`docs/tasks/P13-T08b_evaluacion.md`.
