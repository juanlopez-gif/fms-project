# P15-T06b — Búsqueda de vecindad grande (LNS) en spatial-portfolio

Estrategia nueva `lns` de `fms solve --profile spatial-portfolio --portfolio-strategy lns`. Opcional: la
política por defecto (`portfolio`) y las demás no cambian (oráculo `preserve`).

## Diseño

Código: `src/fms/routing/lns.py` (bucle LNS) y una rama `policy == 'lns'` en `portfolio.solve`.

1. **Plan de partida.** El warm start si se da (etapa `explicit_warm_start`); si no, la misma siembra que
   la política `portfolio` (`legacy_parallel`, y `legacy_missions` si no hubo incumbente). Tras la siembra,
   el bucle LNS sustituye al bucle de iteraciones de `portfolio`; se termina con `search.finish`.
2. **Vecindades** (calculadas sobre el incumbente actual; cada una es un conjunto de trabajos que se libera):
   - `dock_queue`: por cada muelle, ventanas de hasta 4 usos consecutivos (ordenados por inicio) → trabajos
     en cola en ese muelle.
   - `machine_queue`: lo mismo con las máquinas.
   - `time_window`: ventanas de 1/4 del makespan del incumbente, solapadas a la mitad → trabajos con alguna
     acción en la ventana.
   - `vehicle`: trabajos servidos por cada vehículo.
   Dentro de una clase se eliminan los conjuntos de trabajos repetidos. Un plan de un solo trabajo tiene
   como única zona el plan entero.
3. **Selección.** Las zonas de cada clase se barajan con un `random.Random` sembrado con
   `instance.solver_config.random_seed` (a partir de listas ordenadas: sin reloj de pared, sin `hash()`
   de Python, sin orden de sets) y se intercalan por turno entre las cuatro clases (dock_queue,
   machine_queue, time_window, vehicle, dock_queue, …).
4. **Re-resolución.** `portfolio._repair(search, incumbente, 'lns_<clase>', límite, cache,
   {'neighborhood', 'zone', 'lns_step'}, jobs=zona)`: el modelo de temporización con orden de misiones
   (`parallel_events.repair_mission_pattern`) libera los trabajos de la zona, congela los tiempos del
   resto y usa como techo el objetivo del incumbente. El candidato pasa por `search.evaluate`
   (`verify_bundle` y mejora lexicográfica estricta); no hay otra vía de retención. Las plantillas
   duplicadas se registran como `DUPLICATE_TEMPLATE` y se sigue.
5. **Regla de parada.** Se para cuando `search.available() <= 0` (presupuesto determinista agotado) o
   cuando una pasada completa por las vecindades del incumbente actual no retiene nada
   (`NEIGHBORHOODS_EXHAUSTED`). Tras cada mejora retenida se recalculan las vecindades desde el nuevo
   incumbente. El motivo queda en la etapa `large_neighborhood_receipt` (`stop`).
6. **Reparto del presupuesto** (reloj de trabajo determinista, `work_budget.now()`): el primer paso
   recibe `max(1 s, 1/8 del presupuesto restante)` nominales; si un paso termina en `BUDGET_EXHAUSTED`
   (el modelo no cupo en su límite) los pasos siguientes reciben el doble. Cada paso se limita a lo que
   queda.

Telemetría: cada intento LNS va a `search_attempts` con `stage` `lns_<clase>`, `neighborhood`, `zone`,
`free_jobs`; cada incumbente aceptado entra en `incumbent_history` con su etapa `lns_<clase>`.

## Oráculo `check_lns.py` (rama `task/P15-T06b-lns`)

```
== improve
A: warm 483 -> lns 226
B: warm 12 -> lns 12
C: first 12 -> final 12
PASS
== determinism
A plan_hash 6781ac365d468b5be3c7c5268274195c7268c90881fe3a6a06ddce9bb94aa4c7 / 6781ac365d468b5be3c7c5268274195c7268c90881fe3a6a06ddce9bb94aa4c7
PASS
== preserve
portable_default: content equals base
cell_default: content equals base
PASS
```

## Caso A (cifra medida)

`instances/demo/cell_d05.yaml`, plan de partida de `spatial-decomposed` (`--routing-seconds 10`):
objetivo **483**. `--portfolio-strategy lns --warm-start … --routing-seconds 20`: **mejor encontrado 226**
(movimiento 358), en dos mejoras: `lns_time_window` (zona `[360,480)`, J1 y J5) → 326 y
`lns_machine_queue` (zona `M2@2`) → 226. Seis intentos LNS en tres clases; parada por presupuesto. Es un
plan FEASIBLE validado, no un óptimo (los `OPTIMAL` de los intentos se refieren solo al subproblema local
con el resto congelado).

Casos B y C (`portable_cell_d05`, un solo trabajo): el plan de 12 no mejora ni empeora.
