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

## Repetición con planes congelados y recibos (`run_evaluation_b.py`, P13-T08b)

Repite la evaluación de P13-T08 con el **mismo diseño congelado** (importa `DESIGN`, unidades, `config_for`,
`schedule_digest`, `summarize` y `hypothesis_h1` de `run_evaluation.py`, sin modificarlo) sobre los planes
nominales congelados de P13-T08, guarda el recibo completo de cada ejecución y juzga su completitud.

```sh
~/fms_venv/bin/python tools/p13_evaluation/run_evaluation_b.py \
    --python ~/fms_venv/bin/python --out results/p13_evaluation_b \
    --work artifacts/p13_evaluation_b --nominal-dir ~/fms_agent_runs/tasks/P13-T08b/nominal --jobs 6
```

- `--nominal-dir`: directorio con `cell.json`, `expanded.json` y `portable_cell.json`. **No se resuelve ningún
  plan**: el driver aborta si el sha256 de un plan no es el congelado (`FROZEN_PLAN_SHA256`) o si su
  `schedule_digest` difiere del `nominal_schedule_digest` de `results/p13_evaluation/manifest.json`.
- Mismos rechazos que `run_evaluation.py` (`state/`, árbol sucio, `fms` importado fuera de `<árbol>/src`, WORK
  dentro del repo fuera de `artifacts/`). `--jobs` ≤ 6.
- Tope de pared de seguridad por ejecución: 3600 s (si actúa, fila con `error`, `receipt: null`, no completa; no
  se repite). S1 corre con su presupuesto determinista `S1_WORK_BUDGET`.
- Recibos: `~/fms_project/artifacts/p13_evaluation_b/<commit>/receipts/<instancia>__<perfil>__<semilla>__<estrategia>__<repeat>.json`
  (JSON completo de `run_strategy`, ignorado por Git); el manifiesto guarda su ruta relativa `receipts/...`,
  su `receipt_sha256` y `receipts_dir` absoluto. Filas reanudables en `WORK/<commit>/rows/`.
- `run_digest` con la misma fórmula del WORKER de P13-T08 sobre el recibo guardado; `complete` y
  `complete_reason` de `completeness.run_verdict` sobre el recibo guardado (falso si hay error).
- Manifiesto `p13-evaluation-b-v1`: P13-T08 más `receipts_dir`, `nominal_plan_sha256`, `nominal_plan_digest`,
  `design.s1_work_budget`, `design.nominal_source`, `completeness` por instancia × estrategia.
- La completitud que cuenta para la puerta la juzga el oráculo del Decisor (`check_t08b.py`), que además ata cada
  recibo a su fila (instancia, perfil, semilla, estrategia) y al plan congelado.

## Repetición de S1 y vista combinada (`run_evaluation_c.py`, P13-T08e)

Ejecuta **solo las 60 unidades S1** del diseño congelado (3 instancias × 2 perfiles × semillas 0..8 rep 1 + semilla 0
rep 2) tras P13-T10d. Importa `run_evaluation.py` y `run_evaluation_b.py` sin modificarlos y reutiliza su WORKER,
`run_unit`, `frozen_nominal`, `completeness_summary` y `dump_manifest`. Mismos rechazos (`state/`, árbol sucio, `src/`
ajeno). Aborta si `results/p13_evaluation_b/manifest.json` no tiene el sha256 congelado.

```sh
~/fms_venv/bin/python tools/p13_evaluation/run_evaluation_c.py --python ~/fms_venv/bin/python --out results/p13_evaluation_c --work artifacts/p13_evaluation_c --nominal-dir $HOME/fms_agent_runs/tasks/P13-T08e/nominal --jobs 6
```

- Recibos: `~/fms_project/artifacts/p13_evaluation_c/<commit>/receipts` (ignorados por Git); filas reanudables en
  `WORK/<commit>/rows`.
- Manifiesto `p13-evaluation-c-v1`: las 60 filas S1, `completeness` (S1) y, sobre la unión S0/S2/S3 de P13-T08b +
  S1 nueva, `summary`, `completeness_combined` y `h1` (regla congelada de P13-T08).
