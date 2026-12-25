# P15-T10a — Selección interna por presupuesto en `fms solve`

```
fms solve --instance I --out D --budget-seconds W [--decision plan|bound|both]
```

El usuario da el tiempo de pared que puede esperar (W, segundos, finito y > 0) y la decisión que quiere
(un plan validado, una cota inferior certificada o ambos; por defecto `both`). El motor elige las etapas con
una tabla versionada (`TABLE_VERSION = 'p15-t10a-v1'`, módulo `src/fms/routing/budget_selection.py`),
escribe `D/budget_selection.json` con lo que hizo y lo que ganó, y añade la clave `budget_selection` (ruta
del fichero) al JSON de stdout. Sin `--budget-seconds`, `solve` no cambia (check `preserve`).

## Tabla `p15-t10a-v1`

Tres etapas posibles (nunca el perfil LEGACY serial ni `spatial-reference`):

| Etapa | Clase | Qué es |
|---|---|---|
| `spatial_portfolio` (plan) | PRODUCTION RESEARCH METHOD | `spatial-portfolio`, estrategia `portfolio`, con límite determinista del reloj de trabajo derivado de W |
| `certified_bound` (bound) | CERTIFIED LOWER BOUND (P15-T07) | `certified_bounds.certificate` + `bound_certificate.verify_certificate`; el certificado se escribe en `D/bound_certificate.json` solo si el verificador independiente lo acepta |
| `analytic_relaxation` (bound) | UNCERTIFIED RELAXATION | `analytic_bound` que ya calcula el camino por defecto; se lista con `certified: false` y **nunca gana** ni entra en el gap (INV-011) |

Filas (fracción de W asignada a cada etapa; el resto es reserva de arranque y publicación):

| decision | spatial_portfolio | certified_bound | analytic_relaxation | derived_from | Por qué |
|---|---|---|---|---|---|
| `plan` | 0,90 | — | 0,05 | `results/p15_baseline/runs.jsonl`, `experiments/p15_baseline.yaml`, `docs/decisions/D-07-p15-donde-invertir.md`, `results/p15_reference/summary.md`, `docs/tasks/P15-T06b_lns.md`, este informe | El método canónico es el único con campaña (T03). `spatial-reference` no da plan ejecutable en ningún caso de la línea base (T09c: UNKNOWN/MEMOUT). LNS (T06b) no tiene aún campaña comparativa: no se elige sin datos. |
| `both` | 0,85 | 0,05 | 0,05 | lo anterior + `results/p15_relaxation_solvers/summary.md` | El certificado T07 tarda 0,4–0,5 s y ningún segundo solver (T08, NEGATIVE) lo mejora: una fracción fija pequeña basta. |
| `bound` | — | 0,10 | 0,05 | `results/p15_relaxation_solvers/summary.md`, D-07, este informe | Sin plan pedido. Más tiempo no mejora la cota certificada (T08), así que la selección termina pronto en lugar de gastar W. No se usa HiGHS (P15-T08-V-NF1). |

Ganadores: `winner.plan` es la etapa plan ejecutada cuyo plan se publicó (`plan.json`, `plan_hash` de
`spatial_report.json`); `winner.bound` es la etapa bound ejecutada con `certified: true` de mayor
`lower_bound_ticks` (hoy solo `certified_bound`). Con `both`, `gap` es
`fms.validation.bound_certificate.gap(objective del plan ganador, cota ganadora, bound_name)`, la misma
función que usa `fms verify-bound --makespan`. Ejemplo del caso adversario: en
`instances/perturbations/portable_cell_d05.json` la relajación analítica da 10 y la cota certificada 8; gana
8 (`job_chain`) y el 10 queda listado con `certified: false` (lo comprueba el test nuevo).

## Regla W → límite determinista

Una sola regla, sin constantes por instancia. Con `W_plan` = fracción de W de la etapa plan y
`m` = misiones de transporte de la instancia (Σ trabajos (operaciones + 1), rasgo estructural):

```
pared esperada(n) ≈ (3,0 + 0,08·m) + (0,5 + 0,02·m)·n        (n = segundos nominales del reloj de trabajo)
n = max(1, (W_plan − (3,0 + 0,08·m)) / (0,5 + 0,02·m))  redondeado hacia abajo a 0,001
budget_limit_units = ceil(n · 5500)     (work_budget.UNITS_PER_SECOND; igual al de los metadatos del plan)
max_iterations     = max(1, ceil(W))    (como la línea base)
```

El término fijo recoge lo que no cuenta el reloj de trabajo (arranque, construcción de modelos, primer plan,
validación final y publicación), que crece con el tamaño; la pendiente es la pared por segundo nominal al
principio de la búsqueda, que es el tramo más caro (la relación es cóncava: en la línea base, a 300 y 1800 s,
cada segundo nominal adicional cuesta mucho menos pared que los primeros). Por eso la regla es conservadora
con presupuestos grandes.

Calibración (este host, una ejecución cada vez, `--profile spatial-portfolio --routing-seconds n`,
pared del proceso completo medida desde fuera):

| m | n nominal | pared (s) |
|---|---|---|
| 20 | 4 / 10 / 15 | 6,7 / 10,1 / 13,4 |
| 48 | 4 / 10 / 14 | 11,7 / 21,5 (con `--stage-profile`) / 24,4 |
| 104 | 2 / 6 / 10 | 11,1 / 20,5 / 24,9 |

La regla queda por encima de todas estas medidas (el punto (48, 10), medido con la sobrecarga de
`--stage-profile`, queda igual: 21,4 previsto frente a 21,5 medido); a W = 30 la etapa plan de m = 48
recibe n ≈ 13,8, donde la regla prevé 27,0 s y se midió 24,3–24,4 s. La línea base (4 procesos
simultáneos) confirma el orden de magnitud y que la traducción anterior 0,7 W se pasaba de la pared hasta
2,5× a 30 s.

Límites resultantes (deterministas; `budget_selection.select`):

| m | W = 30 plan / both | W = 300 plan | W = 1800 plan |
|---|---|---|---|
| 2 | n = 44,1 / 41,4 | 494,1 | 2994,1 |
| 20 | 24,9 / 23,2 | 294,9 | 1794,9 |
| 48 | 13,8 / 12,8 | 180,2 | 1104,9 |
| 104 | 6,1 / 5,5 | 100,3 | 623,5 |

No hay tope de pared de seguridad: la parada es solo la del reloj determinista, así que el mismo W da el
mismo plan.

## Tolerancia declarada

`WALL_TOLERANCE_FRACTION = 0.2`: el proceso completo debe durar ≤ 1,2 W. La regla apunta a W (reserva del
5–10 % de W fuera de las etapas); la tolerancia solo absorbe el ruido del host (carga, caché de disco). Con
W muy pequeño (≲ 5 s) no se puede respetar: el arranque de Python y la validación final ya cuestan
segundos; la selección se ejecuta igualmente con el mínimo n = 1 y lo registra.

## Rechazos (exit 2)

`--budget-seconds` con `--routing-seconds`, `--max-iterations`, `--bound-seconds`, `--portfolio-strategy` o
un `--profile` distinto de `auto`; `--decision` sin `--budget-seconds`; W ≤ 0, NaN o infinito; una decisión
fuera de `plan|bound|both` (argparse).

Instancias sin modelo espacial (sin `layout.source_dock_id` o `layout.sink_dock_id`): con `--decision plan`
o `both`, exit 2 antes de lanzar ninguna etapa, con el mensaje «--budget-seconds with --decision plan|both
needs a spatial instance (layout.source_dock_id and layout.sink_dock_id); use --decision bound», y sin
`budget_selection.json` (antes del ciclo 2 salía `KeyError: None` del perfil spatial-portfolio; hallazgo
P15-T10a-V-NF1). Con `--decision bound`, la etapa certificada registra el estado de `BoundUnavailable`
(`UNSUPPORTED` sin muelles de entrada y salida), no hay ganador de cota, exit 3 (como `fms bound-certificate`)
y `budget_selection.json` escrito con `winner.bound = null`. Las tres salidas las fija el test nuevo
(`test_instance_without_certificate_reports_honestly`, `test_plan_on_instance_without_spatial_model_is_rejected`).

## Salidas de los checks (rama de la tarea, commit del ciclo 2 f370de9)

```
== static
PASS
== reject
PASS
== budget
cell_both: wall 17.3 s (limit 36.0), table p15-t10a-v1, stages [('spatial_portfolio', True), ('certified_bound', True), ('analytic_relaxation', True)], winner {'bound': 'certified_bound', 'plan': 'spatial_portfolio'}
expanded_plan: wall 24.3 s (limit 36.0), table p15-t10a-v1, stages [('spatial_portfolio', True), ('certified_bound', False), ('analytic_relaxation', True)], winner {'bound': None, 'plan': 'spatial_portfolio'}
stress_plan: wall 20.6 s (limit 36.0), table p15-t10a-v1, stages [('spatial_portfolio', True), ('certified_bound', False), ('analytic_relaxation', True)], winner {'bound': None, 'plan': 'spatial_portfolio'}
portable_bound: wall 0.9 s (limit 36.0), table p15-t10a-v1, stages [('spatial_portfolio', False), ('certified_bound', True), ('analytic_relaxation', True)], winner {'bound': 'certified_bound', 'plan': None}
PASS
== determinism
det0: wall 17.6 s (limit 36.0), ...
det1: wall 17.7 s (limit 36.0), ...
plan_hash 9a0bcaf1d241252efaed880ca65b02649639227065a16e0d09ef42b095233d21 / 9a0bcaf1d241252efaed880ca65b02649639227065a16e0d09ef42b095233d21
PASS
== preserve
portable_default: content equals base
cell_default: content equals base
PASS
```

Las paredes son telemetría de este host (no reproducibles); lo reproducible es `budget_limit_units`. El
`plan_hash` incluye `code_snapshot` (el código de `src/`), así que cambia con cada commit que toca el código
(9a0bcaf1… es el de f370de9; el ciclo 1 midió otros valores); lo que fija el check es que coincida entre
semillas de hash para un mismo commit.

## Lo que queda para la puerta

- Medir 5 min y 30 min (puerta / P15-T12). Predicción, no medida: con la regla, los límites a 300 s
  (m = 48: 180 nominales; m = 104: 100) están por debajo o cerca de lo que la línea base consumió a 300 s en
  140–245 s de pared con 4 procesos simultáneos; a 1800 s varias instancias se detienen antes por
  `NEIGHBORHOODS_SAMPLED`. Si la puerta midiera una pared por encima de 1,2 W, la corrección es recalibrar
  la regla (nueva `TABLE_VERSION`), no la tolerancia.
- Elegir LNS cuando exista una campaña que lo compare con `portfolio` (fila nueva de la tabla).
- Reparto de núcleos: P15-T11.
