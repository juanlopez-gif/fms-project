# P15-T03c — Línea base P15 recogida en `results/p15_baseline/`

## Procedencia

- Campaña (P15-T03b), copiada sin cambios con `cp`: `runs.jsonl` sha256 `ed8761db94531839ba3280a5993a3633e03ad81aac86054209e8765ea6c33e21` (72 filas) y `manifest.json` sha256 `df822c009e5e028b2834119b52d961a923c66aec4d7ff4b52038508881c1f56e`.
- Commit de la campaña `2f1ebb8bed9e5365c4bd5aec188803db020fd08a`; protocolo `experiments/p15_baseline.yaml` sha256 `974ed3e78bf508b4c9d977e5885c6ea6081a2651ddb33ff9eb0970e0320a6d67`; OR-Tools 9.15.6755; Python 3.12.3; 4 procesos.
- Ventana de la campaña: 2026-12-23T21:43:32Z – 22:00:16Z.
- Estados publicados tal cual: 63 FEASIBLE executable y 9 ERROR (`p1_alternatives`, hallazgo P14-T05a-NF2). Ningún valor es óptimo: todo es «mejor encontrado».

## Regeneración con un comando

```sh
python tools/p15_baseline/summarize.py --runs results/p15_baseline/runs.jsonl --out results/p15_baseline
```

Escribe `summary.csv`, `curves.csv` y `summary.md` byte a byte iguales a los versionados.

## Tabla de `summary.csv`

Primer plan válido y curvas: tiempos de PARED, no reproducibles. `budget_used_units` / `budget_limit_units`: reproducibles. `gap_best = (makespan_best − best_bound)/makespan_best` con la cota `cp_sat_free_assignment_timing_relaxation`.

| instance_path | budget_seconds | runs | executable_runs | status_counts | first_valid_wall_seconds_median | makespan_best | makespan_median | makespan_worst | best_bound | bound_method | gap_best | budget_used_units_median | budget_limit_units | peak_rss_kib_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | 3 | 3 | FEASIBLE=3 | 0.169 | 24 | 24.000 | 24 | 18 | cp_sat_free_assignment_timing_relaxation | 0.2500 | 6460.000 | 115500 | 124748 |
| instances/benchmarks/route_templates_d05.json | 300 | 3 | 3 | FEASIBLE=3 | 0.158 | 24 | 24.000 | 24 | 18 | cp_sat_free_assignment_timing_relaxation | 0.2500 | 6460.000 | 1155000 | 124576 |
| instances/benchmarks/route_templates_d05.json | 1800 | 3 | 3 | FEASIBLE=3 | 0.170 | 24 | 24.000 | 24 | 18 | cp_sat_free_assignment_timing_relaxation | 0.2500 | 6460.000 | 6930000 | 163448 |
| instances/demo/alvik_bottleneck.yaml | 30 | 3 | 3 | FEASIBLE=3 | 0.208 | 197 | 197.000 | 199 | 36 | cp_sat_free_assignment_timing_relaxation | 0.8173 | 42708.000 | 115500 | 128828 |
| instances/demo/alvik_bottleneck.yaml | 300 | 3 | 3 | FEASIBLE=3 | 0.301 | 197 | 197.000 | 199 | 36 | cp_sat_free_assignment_timing_relaxation | 0.8173 | 42708.000 | 1155000 | 128788 |
| instances/demo/alvik_bottleneck.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 0.359 | 197 | 197.000 | 199 | 36 | cp_sat_free_assignment_timing_relaxation | 0.8173 | 42708.000 | 6930000 | 153984 |
| instances/demo/cell_d05.yaml | 30 | 3 | 3 | FEASIBLE=3 | 1.589 | 153 | 157.000 | 157 | 51 | cp_sat_free_assignment_timing_relaxation | 0.6667 | 114139.000 | 115500 | 167436 |
| instances/demo/cell_d05.yaml | 300 | 3 | 3 | FEASIBLE=3 | 1.525 | 150 | 154.000 | 154 | 51 | cp_sat_free_assignment_timing_relaxation | 0.6600 | 237636.000 | 1155000 | 189000 |
| instances/demo/cell_d05.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 2.065 | 150 | 154.000 | 154 | 51 | cp_sat_free_assignment_timing_relaxation | 0.6600 | 237636.000 | 6930000 | 188820 |
| instances/demo/expanded_d05.yaml | 30 | 3 | 3 | FEASIBLE=3 | 5.305 | 284 | 284.000 | 284 | 74 | cp_sat_free_assignment_timing_relaxation | 0.7394 | 115916.000 | 115500 | 178000 |
| instances/demo/expanded_d05.yaml | 300 | 3 | 3 | FEASIBLE=3 | 5.319 | 281 | 281.000 | 281 | 74 | cp_sat_free_assignment_timing_relaxation | 0.7367 | 952250.000 | 1155000 | 239312 |
| instances/demo/expanded_d05.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 6.286 | 281 | 281.000 | 281 | 74 | cp_sat_free_assignment_timing_relaxation | 0.7367 | 952250.000 | 6930000 | 240244 |
| instances/perturbations/portable_cell_d05.json | 30 | 3 | 3 | FEASIBLE=3 | 0.097 | 12 | 12.000 | 12 | 10 | cp_sat_free_assignment_timing_relaxation | 0.1667 | 693.000 | 115500 | 123652 |
| instances/perturbations/portable_cell_d05.json | 300 | 3 | 3 | FEASIBLE=3 | 0.097 | 12 | 12.000 | 12 | 10 | cp_sat_free_assignment_timing_relaxation | 0.1667 | 693.000 | 1155000 | 123548 |
| instances/perturbations/portable_cell_d05.json | 1800 | 3 | 3 | FEASIBLE=3 | 0.141 | 12 | 12.000 | 12 | 10 | cp_sat_free_assignment_timing_relaxation | 0.1667 | 693.000 | 6930000 | 163448 |
| instances/stress/two_alviks_high_load.yaml | 30 | 3 | 3 | FEASIBLE=3 | 6.542 | 1258 | 1261.000 | 1264 | 186 | cp_sat_free_assignment_timing_relaxation | 0.8521 | 114791.000 | 115500 | 215612 |
| instances/stress/two_alviks_high_load.yaml | 300 | 3 | 3 | FEASIBLE=3 | 9.031 | 1250 | 1257.000 | 1260 | 186 | cp_sat_free_assignment_timing_relaxation | 0.8512 | 1154219.000 | 1155000 | 247548 |
| instances/stress/two_alviks_high_load.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 11.735 | 1250 | 1257.000 | 1260 | 186 | cp_sat_free_assignment_timing_relaxation | 0.8512 | 1558243.000 | 6930000 | 276924 |
| instances/tiny/p1_alternatives.yaml | 30 | 3 | 0 | ERROR=3 | - | - | - | - | - | - | - | - | - | 110564 |
| instances/tiny/p1_alternatives.yaml | 300 | 3 | 0 | ERROR=3 | - | - | - | - | - | - | - | - | - | 110612 |
| instances/tiny/p1_alternatives.yaml | 1800 | 3 | 0 | ERROR=3 | - | - | - | - | - | - | - | - | - | 163448 |
| instances/tiny/p2_competing.yaml | 30 | 3 | 3 | FEASIBLE=3 | 0.277 | 22 | 22.000 | 22 | 21 | cp_sat_free_assignment_timing_relaxation | 0.0455 | 9688.000 | 115500 | 125788 |
| instances/tiny/p2_competing.yaml | 300 | 3 | 3 | FEASIBLE=3 | 0.276 | 22 | 22.000 | 22 | 21 | cp_sat_free_assignment_timing_relaxation | 0.0455 | 9688.000 | 1155000 | 125856 |
| instances/tiny/p2_competing.yaml | 1800 | 3 | 3 | FEASIBLE=3 | 0.292 | 22 | 22.000 | 22 | 21 | cp_sat_free_assignment_timing_relaxation | 0.0455 | 9688.000 | 6930000 | 163448 |

## Observaciones medidas (sin decisión; la decisión es P15-T04)

(i) Fracción del presupuesto determinista consumida (media de `budget_used_units`/`budget_limit_units` por caso): a 30 s, `expanded_d05` 1,004 y `two_alviks_high_load` 0,999 y `cell_d05` 0,988 agotan o casi agotan el límite; `alvik_bottleneck` 0,356, `p2_competing` 0,084, `route_templates_d05` 0,056, `portable_cell_d05` 0,006. A 300 s: `expanded_d05` 0,824, `two_alviks_high_load` 0,999, `cell_d05` 0,204, resto ≤ 0,036. A 1800 s: `two_alviks_high_load` 0,222, `expanded_d05` 0,137, `cell_d05` 0,034, resto ≤ 0,006.

(ii) `stop_reason`: `NEIGHBORHOODS_SAMPLED` en todos los casos salvo `BUDGET_EXHAUSTED` en `expanded_d05` a 30 s y en parte de las ejecuciones de `two_alviks_high_load` a 30 s.

(iii) Cambio del mejor plan al ampliar el presupuesto (makespan_best, 30 s → 300 s → 1800 s): `cell_d05` 153 → 150 → 150; `expanded_d05` 284 → 281 → 281; `two_alviks_high_load` 1258 → 1250 → 1250; el resto no cambia (`route_templates_d05` 24, `alvik_bottleneck` 197, `portable_cell_d05` 12, `p2_competing` 22).

(iv) La campaña duró ≈17 min frente a 3,3 h estimadas. Los datos muestran que la búsqueda termina por `NEIGHBORHOODS_SAMPLED` mucho antes de usar el presupuesto de pared: la pared máxima por ejecución es 252,7 s incluso con presupuesto de 1800 s, y la suma de paredes (≈60 min) entre 4 procesos da ≈15 min.

## H-T03c (repetición de control, semilla 0, 30 s, 8 ejecuciones)

Comando: `run.py --protocol experiments/p15_baseline.yaml --out <fuera del repositorio>/repeat_s0_b30 --budgets 30 --seeds 0`, con commit del árbol `1f0c20f8953e8f3f20dce848dffc13354ee58826`, copiada a `results/p15_baseline/repeat_s0_b30/`. Ventana 22:48:36Z – 22:49:35Z.

Nota de proceso: un primer lanzamiento mío se solapó por error con un segundo sobre el mismo directorio (dos procesos escribiendo a la vez); esa repetición contaminada (con `p2_competing` no executable) se descartó y no se publica. Se repitió una sola vez, limpia, con un único proceso. Es el único relanzamiento.

Resultado: **POSITIVE**. En las 8 ejecuciones coinciden con la campaña `status`, `executable`, `makespan`, `budget_used_units`, `budget_limit_units` y la secuencia de makespans de la curva (0 diferencias; `p1_alternatives` coincide en ERROR).

| run_id | status | executable | makespan | budget_used_units | budget_limit_units | curva |
|---|---|---|---|---|---|---|
| alvik_bottleneck__s0__b30 | FEASIBLE | True | 197 | 42708 | 115500 | igual |
| cell_d05__s0__b30 | FEASIBLE | True | 153 | 114121 | 115500 | igual |
| expanded_d05__s0__b30 | FEASIBLE | True | 284 | 115916 | 115500 | igual |
| p1_alternatives__s0__b30 | ERROR | False | None | None | None | igual |
| p2_competing__s0__b30 | FEASIBLE | True | 22 | 9688 | 115500 | igual |
| portable_cell_d05__s0__b30 | FEASIBLE | True | 12 | 693 | 115500 | igual |
| route_templates_d05__s0__b30 | FEASIBLE | True | 24 | 6460 | 115500 | igual |
| two_alviks_high_load__s0__b30 | FEASIBLE | True | 1258 | 114790 | 115500 | igual |

Información aparte (no entra en la hipótesis): `best_bound` y pared, repetición / campaña.

| run_id | best_bound | wall_seconds |
|---|---|---|
| alvik_bottleneck__s0__b30 | 36 / 36 | 5.28 / 6.077 |
| cell_d05__s0__b30 | 51 / 51 | 30.773 / 35.33 |
| expanded_d05__s0__b30 | 74 / 74 | 57.178 / 72.514 |
| p1_alternatives__s0__b30 | None / None | 1.355 / 1.911 |
| p2_competing__s0__b30 | 21 / 21 | 2.309 / 3.265 |
| portable_cell_d05__s0__b30 | 10 / 10 | 2.81 / 2.46 |
| route_templates_d05__s0__b30 | 18 / 18 | 3.521 / 3.166 |
| two_alviks_high_load__s0__b30 | 186 / 186 | 57.228 / 65.673 |

Las hipótesis H15-1..3 del plan no se evalúan aquí.

## Amenazas a la validez

- 4 CPU reales: la pared con 4 procesos simultáneos depende de la carga (primer plan válido y curvas no reproducibles).
- El ERROR de `p1_alternatives` es el hallazgo P14-T05a-NF2; esa instancia no aporta datos.
- Ningún valor es óptimo: son «mejor encontrado» y la cota es `cp_sat_free_assignment_timing_relaxation` (relajación), por lo que las brechas son altas en parte por la cota.
- La instancia de estrés (`two_alviks_high_load`) es SIMULADA.
- La repetición cubre solo semilla 0 y 30 s.

## Oráculo

ORACLE PASS (72 runs, 24 cases, H-T03c: POSITIVE)
