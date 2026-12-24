# P15-T06a — plan_hash reproducible entre procesos

## Causa
`production_seed_hash` (`src/fms/routing/decomposed.py`) era el sha256 de la semilla completa, que incluye
`metadata.runtime` y `metadata.build_runtime` (tiempo de pared). Ese hash es una cadena dentro de
`plan.metadata`, y `logical_plan` solo elimina hojas numéricas de telemetría, así que entraba en `plan_hash`.
En `spatial-portfolio` llegaba al plan final por `source_plan_hash` (`plan_digest` del incumbente).

## Arreglo
Nueva función `seed_hash(seed)` = `_hash(logical_plan(seed))` (sin tocar `src/fms/validation/**`). El hash
sigue identificando la semilla lógica: cambia si cambian acciones o asignaciones, no si cambian
`runtime`/`build_runtime`. El contenido del plan fuera de `metadata` no cambia.

## Oráculo (`check_det.py`)
- Antes (main 36921f0): `determinism` exit 1, `PLAN_HASH_DIFFERS portable_portfolio` y `portable_decomposed`.
- Después: `determinism` PASS en los 4 casos (PYTHONHASHSEED 0 y 1); `preserve` PASS (contenido igual a la base).

## Tests
`tests/integration/test_plan_hash_determinism.py`: dos subprocesos con PYTHONHASHSEED distintos
(portfolio y decomposed) y test unitario de `seed_hash`.

## Aviso / hallazgo
Los `plan_hash` publicados antes de este cambio (`results/p14_campaign`, `results/p15_baseline`, …) contienen
ese hash no reproducible. No se reescriben; se registra como hallazgo.
