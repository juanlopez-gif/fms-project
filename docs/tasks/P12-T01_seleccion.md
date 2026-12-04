# P12-T01 — Medición de selección de perfiles concurrentes

Tarea PERFORMANCE (solo medición): no se cambia `src/`, `tests/`, `instances/` ni el lock. No se elige
método ni se fijan umbrales (D-02 / P12-T02).

## Diseño

- Instancias: `cell` (`instances/demo/cell.yaml`) y `expanded` (`instances/demo/expanded.yaml`), con
  `solver_config.random_seed` y `seeds.solver` iguales a la semilla en una copia temporal (workers = 1).
- Perfiles concurrentes: `spatial-parallel`, `spatial-missions`, `spatial-portfolio`; línea base: `spatial-decomposed`.
- Semillas 0–4 con repeat = 1, y semilla 0 con repeat = 2 por (instancia, perfil): 48 ejecuciones.
- Commit medido, OR-Tools 9.15.6755 y Python 3.12 registrados en `results/p12_selection/manifest.json`.

## Presupuesto y su tipo

Presupuesto de **pared (wall-clock)**, igual para todos: `--routing-seconds 60 --max-iterations 8`, más
`--bound-seconds 10` en los concurrentes (la línea base no admite esa opción); timeout 900 s por ejecución.
Es no determinista: la reproducibilidad bit a bit se aborda en P12-T03. Ninguna ejecución agotó el timeout
ni salió con código distinto de 0; todas fueron `FEASIBLE` y `executable` con `fms verify` válido.

## Resultados (repeat = 1)

| instancia | perfil | n_executable | min | mediana | máx |
|---|---|---|---|---|---|
| cell | spatial-parallel | 5/5 | 148 | 148 | 148 |
| cell | spatial-missions | 5/5 | 150 | 150 | 150 |
| cell | spatial-portfolio | 5/5 | 144 | 144 | 144 |
| cell | spatial-decomposed | 5/5 | 483 | 483 | 483 |
| expanded | spatial-parallel | 5/5 | 277 | 277 | 279 |
| expanded | spatial-missions | 5/5 | 285 | 285 | 285 |
| expanded | spatial-portfolio | 5/5 | 267 | 270 | 275 |
| expanded | spatial-decomposed | 5/5 | 1163 | 1163 | 1163 |

### Cotas, gap, solapamiento y movimiento

Cota inferior (`makespan_certificate.json`) con el método nombrado; gap = (Cmax − LB)/max(1, Cmax).
`job_overlap_pairs`: pares de trabajos con intervalos [min inicio, max fin] solapados. La línea base no
tiene cota.

| instancia | perfil | LB (ticks) | método de la cota | gap (min–máx) | job_overlap_pairs | movement |
|---|---|---|---|---|---|---|
| cell | spatial-parallel | [51] | cp_sat_free_assignment_timing_relaxation | 0.655–0.655 | 9–9 | 352–352 |
| cell | spatial-missions | [51] | cp_sat_free_assignment_timing_relaxation | 0.660–0.660 | 9–9 | 356–356 |
| cell | spatial-portfolio | [51] | cp_sat_free_assignment_timing_relaxation | 0.646–0.646 | 9–10 | 343–343 |
| cell | spatial-decomposed | — | None | — | 0–0 | 358–358 |
| expanded | spatial-parallel | [74] | cp_sat_free_assignment_timing_relaxation | 0.733–0.735 | 32–36 | 795–796 |
| expanded | spatial-missions | [74] | cp_sat_free_assignment_timing_relaxation | 0.740–0.740 | 30–32 | 797–797 |
| expanded | spatial-portfolio | [74] | cp_sat_free_assignment_timing_relaxation | 0.723–0.731 | 36–39 | 774–780 |
| expanded | spatial-decomposed | — | None | — | 0–0 | 798–798 |

## Variación entre repeat 1 y 2 (semilla 0)

| instancia | perfil | makespan r1 / r2 | movement r1 / r2 | overlap r1 / r2 |
|---|---|---|---|---|
| cell | spatial-parallel | 148 / 148 | 352 / 352 | 9 / 9 |
| cell | spatial-missions | 150 / 150 | 356 / 356 | 9 / 9 |
| cell | spatial-portfolio | 144 / 144 | 343 / 343 | 9 / 9 |
| cell | spatial-decomposed | 483 / 483 | 358 / 358 | 0 / 0 |
| expanded | spatial-parallel | 277 / 277 | 795 / 795 | 36 / 36 |
| expanded | spatial-missions | 285 / 285 | 797 / 797 | 32 / 32 |
| expanded | spatial-portfolio | 267 / 270 | 774 / 777 | 39 / 37 |
| expanded | spatial-decomposed | 1163 / 1163 | 798 / 798 | 0 / 0 |

Con `spatial-parallel`, `spatial-missions` y `spatial-decomposed` las dos repeticiones coinciden en
makespan y movement en ambas instancias, y `spatial-portfolio` coincide en `cell`. `spatial-portfolio` en
`expanded` difiere (267/270, movement 774/777, overlap 39/37): consistente con un presupuesto de pared.
Las semillas distintas también produjeron resultados distintos en `expanded` (parallel 277–279,
portfolio 267–275); en `cell` no hubo variación con la semilla, lo cual no permite deducir determinismo.

## Limitaciones

- Presupuesto de pared: los resultados dependen de la carga de la máquina; `wall_seconds` es informativo.
- Cinco semillas por celda y una sola máquina; n pequeño para inferencia estadística.
- Los gaps son contra la cota de relajación `cp_sat_free_assignment_timing_relaxation` (no es optimalidad);
  todos los estados son `FEASIBLE` y ninguno es `OPTIMAL`.
- Mínimo, mediana y máximo se calculan solo sobre repeat = 1 ejecutables.
- Las cifras previas (≈150 / ≈270, OR-Tools 9.14) no se citan.
