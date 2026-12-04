# P12-T07 / P12-T07b — Semilla de producción: `first_solution` frente a `to_limit`

P12-T07 se abortó por un defecto de su contrato (criterio R con `plan_hash` dependiente del árbol; ver
abajo). P12-T07b reutiliza sin reescribir su trabajo (rama `task/P12-T07-semilla`, commits `2119ac2` y
`dea3683`, incorporados por fast-forward), añade la columna `plan_hash_nocode` al driver y repite la
campaña **completa** sobre el nuevo commit medido. Las filas de la campaña de P12-T07 no se reutilizan:
el manifiesto se regeneró entero.

## Diseño
- `src/fms/routing/decomposed.py` (sin cambios respecto a `2119ac2`): `production_seed(..., search=None)`;
  `None` → `decomposed.SEED_SEARCH` (se lee al llamar); valores admitidos `first_solution` (parámetros
  idénticos a main: `stop_after_first_solution=True`, mismo límite) y `to_limit` (sin parada en la primera
  solución, límite determinista `min(límite actual, SEED_LIMIT_SECONDS)` con `SEED_LIMIT_SECONDS = 5.0` vía
  `work_budget.cp_limit`); otro valor → `ValueError` antes de construir el modelo. La metadata de la semilla
  añade `seed_search` y `seed_limit_seconds` (límite efectivo). Los llamadores no cambian.
- Driver `tools/p12_seed/run_seed_ablation.py`: el brazo se fija en proceso (`python -c` que asigna
  `decomposed.SEED_SEARCH` y llama a `fms.cli.main`). 2 instancias × 2 brazos × semillas 0–4 + repetición de
  la semilla 0 = 24 ejecuciones; presupuesto común determinista D-02 (`spatial-portfolio`, `portfolio`,
  `--routing-seconds 60 --max-iterations 8 --bound-seconds 10`, timeout 1200 s). Cada fila guarda
  `plan_hash` y, desde P12-T07b, `plan_hash_nocode`.
- Commit medido (P12-T07b): `63dad25660bd879564b9a3da201ff1e34bc5d262` (OR-Tools 9.15.6755, Python 3.12.3,
  `~/fms_venv`, workers=1). Manifiesto: `results/p12_seed/manifest.json` (schema `p12-seed-v1`),
  `provenance.commit` = commit medido. Campaña lanzada desde la raíz del checkout de la rama (sin `state/`).

## Regla congelada (literal del contrato)
> Con las filas repeat=0: para cada instancia i ∈ {cell, expanded} y brazo, válido = las 5 filas FEASIBLE,
> executable, verify_valid y makespan entero. to_limit se ADOPTA (SEED_SEARCH='to_limit') si y solo si para
> AMBAS instancias ambos brazos son válidos, mediana(to_limit) ≤ mediana(first_solution) y max(to_limit) ≤
> umbral D-02 (cell 165, expanded 285). Si se adopta: scientific_result POSITIVE si en alguna instancia la
> mediana es estrictamente menor, si no INCONCLUSIVE. Si no se adopta: SEED_SEARCH='first_solution' y
> scientific_result NEGATIVE. La regla no se ajusta tras medir.

## Resultados de la campaña nueva (repeat=0, makespan validado en ticks; 24/24 filas FEASIBLE, ejecutables, `fms verify` válido)

| Instancia | Brazo | Makespans (semillas 0–4) | Mediana | Mín | Máx | Cota inferior | Objetivo de la semilla |
|---|---|---|---|---|---|---|---|
| cell | first_solution | 144, 144, 144, 144, 144 | 144 | 144 | 144 | 51 | 53 (FEASIBLE) |
| cell | to_limit | 154, 151, 148, 158, 158 | 154 | 148 | 158 | 51 | 48 (OPTIMAL) |
| expanded | first_solution | 282, 279, 282, 282, 282 | 282 | 279 | 282 | 74 | 90 / 92 |
| expanded | to_limit | 285, 281, 279, 281, 281 | 281 | 279 | 285 | 74 | 71 (OPTIMAL) |

La repetición de la semilla 0 reproduce makespan, `plan_hash` y `plan_hash_nocode` en los cuatro
(instancia, brazo). Los makespans coinciden fila a fila con la campaña de P12-T07 (commit `2119ac2`).
El estado OPTIMAL es de la relajación (metadata de la semilla), nunca del plan (FEASIBLE).

## Decisión y resultado científico
`decision.adopted = first_solution`, **resultado científico NEGATIVE**: en cell la mediana de `to_limit`
(154) supera a la de `first_solution` (144). `SEED_SEARCH = 'first_solution'`, igual que en el commit
medido, así que no hizo falta una segunda campaña. El brazo de control reproduce main (cell 144,
expanded 282, dentro de los umbrales D-02 165/285).

## Interpretación
La relajación de producción ignora el transporte: optimizarla (objetivo 53→48 en cell, 90/92→71 en
expanded) concentra operaciones y produce asignaciones peores para el plan espacial en cell (+10 de
mediana) y apenas cambia expanded (−1 de mediana, pero máximo 285, justo en el umbral). Mejor relajación no
significa mejor plan espacial.

**Hallazgo propuesto (no implementado):** una semilla de producción que tenga en cuenta el transporte
(p. ej. penalizar en la relajación la carga de transporte entre estaciones o las asignaciones que
concentran operaciones en recursos con mucho tráfico de AMR).

## Defecto de P12-T07 y `plan_hash_nocode`
- `plan_hash` = `fms.validation.spacetime.plan_digest(plan)` conserva `code_snapshot`, que es
  `fms.orchestration.snapshot.snapshot(árbol)`: el hash de **todos** los ficheros del árbol, incluidos
  `results/`, `docs/` y ficheros no versionados (p. ej. `.claude/`). El árbol de la campaña no contiene el
  manifiesto ni el informe finales; el árbol final sí. Por eso el `plan_hash` de una fila no puede
  reproducirse en el árbol final (sería un punto fijo de SHA-256): el criterio R de P12-T07 era imposible.
- `plan_hash_nocode` = `digest(V)` con `V = logical_plan(plan)` tras eliminar recursivamente (en dicts
  anidados y dentro de listas) las claves `code_snapshot` y `source_plan_hash` (esta última es el digest de un
  plan que contiene `code_snapshot`). No se elimina ninguna otra clave: acciones, trayectorias, asignaciones
  y metadata de búsqueda siguen en la identidad. Se calcula en el mismo subproceso que `plan_hash`
  (`PYTHONPATH=<árbol>/src`). `plan_digest`, `logical_plan` y `snapshot()` no cambian.
- Comprobaciones del oráculo: **R** compara makespan y `plan_hash_nocode` de una ejecución por defecto de la
  CLI en el árbol final con la fila (brazo adoptado, semilla 0) del manifiesto; **R2** exige que dos
  ejecuciones por defecto en el mismo árbol den el mismo `plan_hash` completo (con `code_snapshot`); **M6**
  exige `plan_hash` y `plan_hash_nocode` iguales en la repetición de la campaña; **M10** que todas las filas
  tengan ambas identidades (distintas entre sí) y **M11** que `plan_hash_nocode` distinga los brazos cuando
  el makespan difiere (10/10 pares).

## Salida del oráculo de P12-T07b
`check_seed.py --tree . --python ~/fms_venv/bin/python` en el checkout de la rama (HEAD = commit medido,
manifiesto nuevo sin commitear aún, sin `state/`); exit 0:
```
PASS T0 tree has no state/
PASS U1 SEED_SEARCH is one of the two arms :: 'first_solution'
PASS U2 SEED_LIMIT_SECONDS == 5.0 :: 5.0
PASS U3 arm metadata records seed_search
PASS U4 to_limit records seed_limit_seconds <= 5.0 :: [5.0, 5.0]
PASS U5 both arms feasible on cell
PASS U6 to_limit objective <= first_solution objective (relaxation) :: first=53 to_limit=48
PASS U7 each arm deterministic (same objective and assignment twice)
PASS U8 purpose still declares a relaxation seed
PASS U9 invalid search value raises ValueError :: ValueError
PASS M1 schema p12-seed-v1 :: 'p12-seed-v1'
PASS M2 design 2 instances x 2 arms x 5 seeds + repeat of seed 0 (24 runs) :: 24 runs
PASS M3 common budget recorded :: {"bound_seconds": 10, "budget_type": "deterministic", "max_iterations": 8, "portfolio_strategy": "portfolio", "profile": "spatial-portfolio", "routing_seconds": 60, "timeout_s": 1200}
PASS M4 provenance complete :: ['commit', 'driver', 'driver_sha256', 'instance_hashes', 'ortools_version', 'python_version', 'requirements_lock_sha256', 'variants']
PASS M5 measured commit is an ancestor of HEAD with identical src/, instances/, tools/p12_seed/ :: 63dad25660bd879564b9a3da201ff1e34bc5d262
PASS M6 repeat of seed 0 reproduces plan_hash, plan_hash_nocode and makespan in every (instance, arm) :: {('cell', 'first_solution'): True, ('cell', 'to_limit'): True, ('expanded', 'first_solution'): True, ('expanded', 'to_limit'): True}
PASS M7 every run FEASIBLE, executable, fms verify valid, lower bound > 0
PASS M8 manifest decision equals the frozen rule recomputed from the rows :: manifest=first_solution/NEGATIVE recomputed=first_solution/NEGATIVE summary={"cell": {"first_solution": {"median": 144, "max": 144, "min": 144, "valid": true}, "to_limit": {"median": 154, "max": 158, "min": 148, "valid": true}}, "expanded": {"first_solution": {"median": 282, "max": 282, "min": 279, "valid": true}, "to_limit": {"median": 281, "max": 285, "min": 279, "valid": true}}}
PASS M9 decomposed.SEED_SEARCH equals the adopted arm :: first_solution vs first_solution
PASS M10 every run records plan_hash and plan_hash_nocode (64 hex, different from each other)
PASS M11 plan_hash_nocode separates the arms where their makespans differ (identity is not degenerate) :: 10/10 (instance, seed) pairs with distinct identities
PASS D[cell] default demo within D-02 guardrail, FEASIBLE (not OPTIMAL), executable, LB>0, seed_search recorded :: exit=0 status=FEASIBLE makespan=144 guard=165 lb=51 executable=True
PASS R[cell] default CLI run reproduces manifest row (adopted arm, seed 0): makespan and plan_hash_nocode :: cli=144/c9d147092c54 manifest=144/c9d147092c54
PASS R2[cell] two default CLI runs on this tree give the same full plan_hash (code_snapshot included) :: c826b3f0bd8c vs c826b3f0bd8c
PASS D[expanded] default demo within D-02 guardrail, FEASIBLE (not OPTIMAL), executable, LB>0, seed_search recorded :: exit=0 status=FEASIBLE makespan=282 guard=285 lb=74 executable=True
PASS R[expanded] default CLI run reproduces manifest row (adopted arm, seed 0): makespan and plan_hash_nocode :: cli=282/e2cd35b61e79 manifest=282/e2cd35b61e79
PASS R2[expanded] two default CLI runs on this tree give the same full plan_hash (code_snapshot included) :: 8029f3a3b040 vs 8029f3a3b040
RESULT PASS
```

## Limitaciones
- Una sola máquina y una versión de OR-Tools; 5 semillas por brazo; dos instancias de demo.
- La regla usa solo makespan; `wall_seconds` es informativo.
- `plan_hash` (completo) sigue sin ser comparable entre árboles distintos (commits, checkout frente a
  `git archive`): solo se compara entre ejecuciones del mismo árbol.
