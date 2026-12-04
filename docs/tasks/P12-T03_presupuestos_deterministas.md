# P12-T03 — Presupuestos deterministas (P-13) en el camino de spatial-portfolio

Rama `task/P12-T03-presupuestos-deterministas`, base `main` 6017fa4. Tipo FEATURE, riesgo HIGH.

## Diseño

- `src/fms/routing/work_budget.py` es el único punto del camino que lee relojes.
  - `now()` es un **reloj de trabajo**. Cada consulta consume una unidad de trabajo contada y devuelve
    `unidades / UNITS_PER_SECOND` en "segundos nominales". Así la aritmética de plazos existente
    (`now()+fracción`, `deadline-now()`) no cambia de forma, y ningún bucle que consulta su plazo queda sin
    progreso. Las consultas están donde ya había comprobaciones de plazo: expansiones de A\* de rutas y de
    reservas, filas y aristas del grafo, pares de colisión, pasos de vecindario.
  - `charge(n)` añade trabajo explícito. Cada reproducción completa de un candidato (`_Search.evaluate`)
    cuesta `len(actions)+len(trajectories)` unidades.
  - CP-SAT: `cp_limit`/`cp_limits` devuelven `(max_deterministic_time, max_time_in_seconds)`. En
    `decomposed.py`, `parallel_timing.py` y `parallel_events.py` se fija
    `parameters.max_deterministic_time` como límite efectivo (min(tope de la instancia, plazo − ahora)).
    `max_time_in_seconds` (que exige `budgeted_solve`) es solo un tope de seguridad holgado:
    `30 + 20 × límite`. Tras cada llamada, `settle_cp` carga `solver.deterministic_time` al reloj de
    trabajo (1 s determinista = 1 s nominal) y marca `wall_safety_cap_hit=True` si CP-SAT se paró por la
    pared antes de agotar su tiempo determinista.
  - `wall()` y `cpu()` son solo telemetría (`runtime`, `*_seconds`, `elapsed_seconds`) y nunca entran en
    el flujo de control.
  - `session()` / `@metered` reinician el contador (y la caché de grafos, registrada con `on_reset`) al
    entrar en un solve de nivel superior (`portfolio.solve`, `parallel.solve`, `parallel_missions.solve`,
    `decomposed.solve`). Los solves anidados comparten el reloj. Así dos solves en el mismo proceso se cortan
    en el mismo punto.
- `plan.metadata` (portfolio, parallel, missions vía `_Search.finish`; decomposed en su metadata) registra
  `budget_type='deterministic'`, `budget_unit='work_units'`, `budget_units_per_nominal_second`,
  `budget_limit_units`, `budget_used_units` y `wall_safety_cap_hit`.
- La CLI no cambia: `--routing-seconds` expresa ahora segundos nominales del reloj de trabajo.
- PYTHONHASHSEED: con el reloj determinista, las tres ejecuciones con semillas 1/2/3 dan el mismo plan
  (D8). No hizo falta tocar ninguna iteración sobre conjuntos.

## Calibración

`UNITS_PER_SECOND = 5500`. Se midió en esta máquina con `--routing-seconds 60` y una calibración
provisional de 4000 u/s:

- expanded agotó 240 240 unidades en 44,0 s de solve: ≈ 5455 u/s;
- cell (que termina antes por NEIGHBORHOODS_SAMPLED) usó 205 043 unidades en 15,7 s: ≈ 13 000 u/s.

Se toma la instancia que de verdad consume el presupuesto (expanded) y se redondea a 5500 u/s. Así un
"segundo" nominal equivale aproximadamente a un segundo de pared de trabajo de búsqueda en el host de
referencia, y `--routing-seconds 60` conserva el orden de magnitud del presupuesto de pared anterior. No
hay constantes por instancia. El valor se fijó una vez a partir del rendimiento medido; no se ajustó para
mejorar ningún makespan. La relación unidades/pared varía según la instancia (sobre todo por el coste no
contado de construir modelos y por las réplicas): es una calibración de orden de magnitud, no una
equivalencia exacta.

## Lecturas de reloj sustituidas

| Módulo | Antes | Ahora |
|---|---|---|
| portfolio.py | `monotonic()` en plazos de etapas (≈30 puntos) y en `wall_seconds`/`route_seconds` | `now()` / `wall()` |
| portfolio_routes.py | 4 (`_via_points`, `alternate_leg`, `bypass_parking`) | `now()` (variable local `now` renombrada a `tick`) |
| portfolio_pickups.py | 2 | `now()` |
| parallel.py | `_Search.started/deadline/available/elapsed`, `process_time`, repair/try_template/reroute | `now()`; `wall()`/`cpu()` como telemetría |
| parallel_missions.py | 11 (plazos de órdenes, rutas, ranking) | `now()` / `wall()` |
| parallel_routes.py | 4 | `now()` / `wall()` |
| parallel_timing.py | `_deadline`, build_seconds, CP `max_time_in_seconds` | `now()`, `wall()`, `max_deterministic_time` |
| parallel_events.py | build_seconds, CP `max_time_in_seconds` | `wall()`, `max_deterministic_time` |
| decomposed.py | `perf_counter` y `monotonic` (seed CP, travel, solve) | `now()`, `wall()`, `max_deterministic_time` |
| graph.py | 5 | `now()` |
| pathfinding.py | 2 | `now()` |
| reservations.py | 2 | `now()` |
| parallel_collision_cache.py | ninguna (usa `_deadline` de parallel_timing) | — |

## Salida completa de check_determinism.py

Ejecutado sobre una copia del árbol de la rama sin `state/` (con `src/` idéntico al del commit):

    PASS S1 work_budget.py exists
    PASS S2 no direct clock read in portfolio.py
    PASS S2 no direct clock read in portfolio_routes.py
    PASS S2 no direct clock read in portfolio_pickups.py
    PASS S2 no direct clock read in parallel.py
    PASS S2 no direct clock read in parallel_missions.py
    PASS S2 no direct clock read in parallel_routes.py
    PASS S2 no direct clock read in parallel_timing.py
    PASS S3 CP-SAT deterministic limit in parallel_timing.py
    PASS S2 no direct clock read in parallel_events.py
    PASS S3 CP-SAT deterministic limit in parallel_events.py
    PASS S2 no direct clock read in parallel_collision_cache.py
    PASS S2 no direct clock read in decomposed.py
    PASS S3 CP-SAT deterministic limit in decomposed.py
    PASS S2 no direct clock read in graph.py
    PASS S2 no direct clock read in pathfinding.py
    PASS S2 no direct clock read in reservations.py
    PASS D1 cell run1 exit 0 within 900s :: code=0 wall=19s 
    PASS D2 cell run1 FEASIBLE+executable
    PASS D3 cell run1 metadata.budget_type == deterministic :: 'deterministic'
    PASS D4 cell run1 metadata.budget_unit
    PASS D5 cell run1 metadata.wall_safety_cap_hit is False :: False
    PASS D6 cell run1 makespan <= 165 (D-02) :: 144
    PASS D7 cell run1 fms verify valid
    PASS D1 cell run2 exit 0 within 900s :: code=0 wall=21s 
    PASS D2 cell run2 FEASIBLE+executable
    PASS D3 cell run2 metadata.budget_type == deterministic :: 'deterministic'
    PASS D4 cell run2 metadata.budget_unit
    PASS D5 cell run2 metadata.wall_safety_cap_hit is False :: False
    PASS D6 cell run2 makespan <= 165 (D-02) :: 144
    PASS D7 cell run2 fms verify valid
    PASS D1 cell run3 exit 0 within 900s :: code=0 wall=21s 
    PASS D2 cell run3 FEASIBLE+executable
    PASS D3 cell run3 metadata.budget_type == deterministic :: 'deterministic'
    PASS D4 cell run3 metadata.budget_unit
    PASS D5 cell run3 metadata.wall_safety_cap_hit is False :: False
    PASS D6 cell run3 makespan <= 165 (D-02) :: 144
    PASS D7 cell run3 fms verify valid
    PASS D8 cell run1 == run2 (plan without runtime/build_runtime/metadata; stop_reason; bound)
    PASS D8 cell run1 == run3 (plan without runtime/build_runtime/metadata; stop_reason; bound)
    PASS D1 expanded run1 exit 0 within 900s :: code=0 wall=68s 
    PASS D2 expanded run1 FEASIBLE+executable
    PASS D3 expanded run1 metadata.budget_type == deterministic :: 'deterministic'
    PASS D4 expanded run1 metadata.budget_unit
    PASS D5 expanded run1 metadata.wall_safety_cap_hit is False :: False
    PASS D6 expanded run1 makespan <= 285 (D-02) :: 282
    PASS D7 expanded run1 fms verify valid
    PASS D1 expanded run2 exit 0 within 900s :: code=0 wall=71s 
    PASS D2 expanded run2 FEASIBLE+executable
    PASS D3 expanded run2 metadata.budget_type == deterministic :: 'deterministic'
    PASS D4 expanded run2 metadata.budget_unit
    PASS D5 expanded run2 metadata.wall_safety_cap_hit is False :: False
    PASS D6 expanded run2 makespan <= 285 (D-02) :: 282
    PASS D7 expanded run2 fms verify valid
    PASS D1 expanded run3 exit 0 within 900s :: code=0 wall=71s 
    PASS D2 expanded run3 FEASIBLE+executable
    PASS D3 expanded run3 metadata.budget_type == deterministic :: 'deterministic'
    PASS D4 expanded run3 metadata.budget_unit
    PASS D5 expanded run3 metadata.wall_safety_cap_hit is False :: False
    PASS D6 expanded run3 makespan <= 285 (D-02) :: 282
    PASS D7 expanded run3 fms verify valid
    PASS D8 expanded run1 == run2 (plan without runtime/build_runtime/metadata; stop_reason; bound)
    PASS D8 expanded run1 == run3 (plan without runtime/build_runtime/metadata; stop_reason; bound)
    RESULT PASS
    
    real	3m5.658s
    user	4m29.241s
    sys	0m9.329s

## Antes / después (spatial-portfolio/portfolio, --routing-seconds 60 --max-iterations 8 --bound-seconds 10)

| Instancia | Antes (manifest P12-T01, semilla 0, reloj de pared) | Después (presupuesto determinista) |
|---|---|---|
| cell | makespan 144, movement 343, 19,3 s de pared | makespan 144, movement 343, 18,7 s de pared (solve 16,6 s; 220 505 / 330 000 u; NEIGHBORHOODS_SAMPLED) |
| expanded | makespan 267, movement 774, 73,6 s de pared (267–275 entre semillas) | makespan 282, movement 774, 63,6 s de pared (solve 50,3 s; 328 559 / 330 000 u; NEIGHBORHOODS_SAMPLED) |

En el oráculo, ejecutado en paralelo: cell 19–21 s y expanded 68–71 s por ejecución, con
`wall_safety_cap_hit=False` en todas.

Expanded empeora de 267 a 282 y queda dentro del umbral de D-02 (≤ 285), pero con poco margen: 3 ticks.
El plan es ahora el mismo en todas las ejecuciones; antes variaba entre 267 y 275 según la carga.

## Limitaciones

- No hay determinismo con `workers > 1` en CP-SAT (non-goal).
- La cota (`parallel_bounds.relaxation_bound`, `--bound-seconds`) sigue con presupuesto de pared. Está fuera
  de scope y queda para P12-T06.
- `spacetime_model.py` (spatial-reference, fuera de scope) pasa a `build_graph` un plazo de pared. Con el
  reloj de trabajo, ese plazo no corta la construcción del grafo; las comprobaciones propias de
  `build_model` siguen activas.
- La calibración depende del host. En otra máquina, el mismo presupuesto nominal produce el mismo plan con
  otro tiempo de pared.
