# tools/p13_evaluation — evaluación emparejada S0–S3 (P13-T08)

Driver versionado de la evaluación de D-04 §Evaluación: compara S0 (right-shift), S1 (despacho voraz
residual), S2 (reparación local) y S3 (reoptimización residual CP-SAT) sobre **las mismas realizaciones**
de retrasos sembrados (`realization_key='job_sequence'`).

## Uso

Desde la raíz de un árbol sin `state/`, con el driver ya commiteado y `src/`, `instances/`,
`tools/p13_evaluation/` y `requirements.lock` limpios:

```sh
~/fms_venv/bin/python tools/p13_evaluation/run_evaluation.py \
    --python ~/fms_venv/bin/python --out results/p13_evaluation \
    --work artifacts/p13_evaluation --jobs 6
```

- `--python`: intérprete con el que se ejecuta cada unidad (subproceso con `PYTHONPATH=<árbol>/src`; el
  driver aborta si `fms` no se importa de ese `src/`).
- `--out`: directorio del manifiesto (`manifest.json`).
- `--work`: caché reanudable (fuera del repositorio o bajo `artifacts/`, que está ignorado). Cada ejecución
  terminada se guarda en `WORK/<commit>/<instancia>__<perfil>__<semilla>__<estrategia>__<repeat>.json` y no
  se repite, tampoco si terminó en `TIMEOUT`, en excepción o por el límite de 1800 s del subproceso. Los
  planes nominales se guardan en `WORK/<commit>/nominal/<instancia>/`.
- `--jobs`: procesos simultáneos (por defecto 6, máximo 6).

Se puede interrumpir y relanzar el mismo comando sobre el mismo commit: continúa con lo pendiente. El
manifiesto se escribe al completar las 240 ejecuciones; relanzar con todo guardado solo lo reescribe
(p. ej. para incluir en `files` el `README.md` de resultados).

## Diseño congelado

| Elemento | Valor |
|---|---|
| Instancias | `cell` (`instances/demo/cell.yaml`), `expanded` (`instances/demo/expanded.yaml`), `portable_cell` (`instances/perturbations/portable_cell.json`) |
| Plan nominal | uno por instancia: `fms solve --profile spatial-portfolio --portfolio-strategy portfolio` (D-02, presupuesto determinista por defecto) |
| Perfiles | `delay_low`: process U[0,2], handling U[0,1], transport U[0,1]; `delay_high`: process U[0,5], handling U[0,2], transport U[0,3] |
| Semillas | 0..8 (`repeat=1`) y la semilla 0 otra vez (`repeat=2`) por (instancia, perfil, estrategia) |
| Estrategias | S0, S1, S2, S3 vía `run_strategy(..., max_seconds=120.0, max_events=100000, code_snapshot=None)` |
| Total | 3 × 2 × 4 × 10 = 240 ejecuciones |

Identidad del plan nominal: `nominal_schedule_digest` = sha256 del plan sin `metadata`, `runtime`,
`build_runtime`, `code_snapshot` y `data_project_snapshot` (no `plan_digest`, que varía entre resoluciones
idénticas). `run_digest` = sha256 canónico de `{status, executable, strategy_metrics, events}`.

H1 (regla congelada): sobre `cell` y `expanded` (36 realizaciones), comparables = realizaciones con S1 y S3
`executable`; menos de 18 → `INCONCLUSIVE`; si `2·s3_better > comparables` → `POSITIVE`; si no → `NEGATIVE`.

Solo stdlib. El oráculo de la tarea (`check_eval.py` del Decisor) recalcula el resumen y H1 y re-ejecuta
cuatro unidades sin el driver.

## Oráculo de completitud (`completeness.py`, P13-T09b)

Veredicto por ejecución de la regla de D-04 (Enmienda P13-T09), siempre volviendo a ejecutar el comprobador
sobre lo guardado:

```sh
PYTHONPATH=<raíz>/src ~/fms_venv/bin/python tools/p13_evaluation/completeness.py <results_dir> [--root <raíz>]
```

- Lee `<results_dir>/manifest.json`: `instances.<nombre>.path` (absoluta o relativa a `--root`, por defecto el
  directorio actual) y `runs[]` con `instance, profile, strategy, seed, repeat, status, receipt` (JSON relativo
  a `<results_dir>` con `status`, `executable` y, según el caso, `bundle`, `checkpoint`, `certificate`).
- Completa si y solo si el recibo es `FEASIBLE` con `executable` verdadero y `verify_execution` del `bundle`
  guardado lo acepta, o `DEADLOCK` y el comprobador independiente acepta el certificado guardado
  (`verify_order_deadlock` si `certificate.kind == 'order_wait'`; si no, `verify_custody_deadlock`, que repite
  `classify_dispatch_wait` sobre el estado repetido por `History`). El `status` del manifiesto no decide.
  `UNKNOWN`, `TIMEOUT`, `INFEASIBLE`, `SAFE_STOP*`, `INVALID`, recibo ausente o ilegible y errores: no completa.
- Salida: una línea por ejecución (instancia, perfil, estrategia, semilla, repetición, `PASS`/`FAIL`, motivo) y
  `COMPLETENESS PASS|FAIL <n>/<m>`. Códigos: 0 si todas son completas (y hay al menos una), 1 si alguna no lo
  es, 2 si el manifiesto no se puede leer.
- Funciones importables: `evaluate(results_dir, root='.')` y `run_verdict(instance, run, receipt)`.
- El manifiesto de P13-T08 (`results/p13_evaluation/`) no tiene recibos: da 1 (ninguna ejecución completa).
