# Análisis emparejado de la campaña de políticas de operación (P17-T06c)

## Procedencia

- Commit de la campaña: `a693548fd3269ef253290b774d6233efba386a33` (a693548); árbol de `src`: `43e4bd43750b61dd138909e92c89bf1ae5fd44bb`.
- Protocolo congelado `experiments/p17_policies.yaml` (sha256 `e1ba4469fd6ea0779699daaaee9e7c1479c66b7170697e82c60eb0dff706a672`), con base_commit c530d0a; runner `tools/p17_policies/run.py` (sha256 `8dcd56607cbb78794fef93bacc1fee294a9fdcab28e546fdd816e5bd50b13098`).
- Manifiesto de la campaña: sha256 `ff719d2d92c883bde791bea68eb22cf4096c54cd2454df67bfeedd26e0754467`, 1344 unidades.
- Python 3.12.3, OR-Tools 9.15.6755, tope de pared por ejecución 1800 s, max_events 100000.
- Bootstrap pareado percentil de la mediana de B − A: 10000 remuestras, confianza 0,95, semilla 17, mínimo 10 pares executable.

## Recuentos por configuración

| configuración | runs | executable | complete | FEASIBLE | DEADLOCK | TIMEOUT | ERROR | UNKNOWN | NO_NOMINAL_PLAN | other |
|---|---|---|---|---|---|---|---|---|---|---|
| S1_oldest_nearest | 168 | 45 | 108 | 45 | 63 | 0 | 21 | 39 | 0 | 0 |
| S1_oldest_earliest | 168 | 45 | 108 | 45 | 63 | 0 | 21 | 39 | 0 | 0 |
| S1_blocking_nearest | 168 | 45 | 87 | 45 | 42 | 21 | 21 | 39 | 0 | 0 |
| S1_blocking_earliest | 168 | 45 | 87 | 45 | 42 | 21 | 21 | 39 | 0 | 0 |
| S0 | 168 | 98 | 138 | 98 | 40 | 0 | 0 | 9 | 21 | 0 |
| S2 | 168 | 98 | 138 | 98 | 40 | 0 | 0 | 9 | 21 | 0 |
| S3_event | 168 | 104 | 139 | 104 | 35 | 0 | 5 | 3 | 21 | 0 |
| S3_periodic | 168 | 100 | 138 | 100 | 38 | 7 | 2 | 0 | 21 | 0 |

## Recuentos por instancia

| instancia | runs | executable | complete | FEASIBLE | DEADLOCK | TIMEOUT | ERROR | UNKNOWN | NO_NOMINAL_PLAN | other |
|---|---|---|---|---|---|---|---|---|---|---|
| instances/stress/two_alviks_high_load.yaml | 168 | 77 | 119 | 77 | 42 | 49 | 0 | 0 | 0 | 0 |
| instances/demo/alvik_bottleneck.yaml | 168 | 107 | 107 | 107 | 0 | 0 | 0 | 61 | 0 | 0 |
| instances/demo/cell_d05.yaml | 168 | 4 | 168 | 4 | 164 | 0 | 0 | 0 | 0 | 0 |
| instances/demo/expanded_d05.yaml | 168 | 4 | 161 | 4 | 157 | 0 | 7 | 0 | 0 | 0 |
| instances/tiny/p1_alternatives.yaml | 168 | 0 | 0 | 0 | 0 | 0 | 84 | 0 | 84 | 0 |
| instances/tiny/p2_competing.yaml | 168 | 96 | 96 | 96 | 0 | 0 | 0 | 72 | 0 | 0 |
| instances/perturbations/portable_cell_d05.json | 168 | 168 | 168 | 168 | 0 | 0 | 0 | 0 | 0 | 0 |
| instances/benchmarks/route_templates_d05.json | 168 | 124 | 124 | 124 | 0 | 0 | 0 | 44 | 0 | 0 |

El detalle por (instancia, configuración) está en `counts.csv`.

## Comparaciones emparejadas

### H17-1 — blocking_buffer_first − oldest_request en S1 (ambos vehículos)

- Unidades: 336; pares executable: 90; tasa de pares perdidos: 0.7321.
- Métrica primaria: machine_blocked.

| métrica | n | mediana | IC95 bajo | IC95 alto |
|---|---|---|---|---|
| makespan | 90 | 0 | 0 | 0 |
| dock_wait | 90 | 0 | 0 | 0 |
| machine_blocked | 90 | 0 | 0 | 0 |
| empty_trips | 90 | 0 | 0 | 0 |
| mission_changes | 0 | n/d | n/d | n/d |
| decision_time | 90 | 0 | 0 | 0 |

H17-1: INCONCLUSIVE

### H17-2 — earliest_completion − nearest_free en S1 (ambas recogidas)

- Unidades: 336; pares executable: 90; tasa de pares perdidos: 0.7321.
- Métrica primaria: makespan.

| métrica | n | mediana | IC95 bajo | IC95 alto |
|---|---|---|---|---|
| makespan | 90 | 0 | 0 | 0 |
| dock_wait | 90 | 0 | 0 | 0 |
| machine_blocked | 90 | 0 | 0 | 0 |
| empty_trips | 90 | 0 | 0 | 0 |
| mission_changes | 0 | n/d | n/d | n/d |
| decision_time | 90 | 0 | 0 | 0 |

H17-2: INCONCLUSIVE

### H17-3 — S3_event − S0 con perturbaciones

- Unidades: 160; pares executable: 91; tasa de pares perdidos: 0.4313.
- Métrica primaria: makespan.

| métrica | n | mediana | IC95 bajo | IC95 alto |
|---|---|---|---|---|
| makespan | 91 | 0 | 0 | 0 |
| dock_wait | 91 | 0 | 0 | 0 |
| machine_blocked | 91 | 0 | 0 | 0 |
| empty_trips | 91 | 0 | 0 | 0 |
| mission_changes | 91 | 0 | 0 | 0 |
| decision_time | 91 | 0 | 0 | 15 |

H17-3: INCONCLUSIVE

## ERROR publicados tal cual

| instancia | filas | mensaje |
|---|---|---|
| instances/demo/expanded_d05.yaml | 7 | `IndexError: absl::container_internal::raw_hash_map<>::at` |
| instances/tiny/p1_alternatives.yaml | 84 | `TypeError: can only concatenate str (not "NoneType") to str` |

## Amenazas a la validez

- El piloto se midió en c530d0a y la campaña en a693548, que añade P17-NF1 (el comprobador compara el yaw módulo 2π); el manifiesto registra commit y `src_tree` (P17-NF1).
- Los TIMEOUT de pared (tope de 1800 s) pueden deberse a ventanas de carga ajena de la máquina (4 CPU saturadas por la campaña, más verificación, documentación y suite completa del controlador); las ventanas están en `docs/tasks/P17-T06b_lanzamiento.md`. No se repiten ni se corrigen.
- Los ERROR (84 de `tiny/p1_alternatives` con «TypeError: can only concatenate str (not "NoneType") to str» y 7 de `expanded_d05` con «IndexError: absl::container_internal::raw_hash_map<>::at»), los UNKNOWN y los NO_NOMINAL_PLAN se publican tal cual, sin imputar ni reinterpretar (INV-011).
- La mayoría de los pares de S1 se pierden por DEADLOCK/UNKNOWN: solo los pares con ambos lados executable entran en un tamaño de efecto, y las conclusiones valen para esa submuestra.
- Los veredictos se refieren a lo observado en esta campaña (mejor observado en esta campaña), con el plan de análisis congelado y sin estadísticos añadidos.

