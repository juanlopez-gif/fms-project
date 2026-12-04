# P12-T04 — Hash lógico sin tiempos (P-13)

Tarea FEATURE, riesgo CRITICAL. Contrato `contract.v1.json` (sha256 `f5e99ac8…2bf32ec`).

## 1. Vista lógica del plan

`plan_hash` deja de ser el sha256 del `plan.json` completo y pasa a ser
`plan_digest(plan) == digest(logical_plan(plan))`, definido en `src/fms/validation/spacetime.py`
junto a `digest`, que **no cambia** (sha256 del JSON canónico, `sort_keys`, separadores compactos).

`logical_plan(plan)` es una proyección pura (acepta modelo pydantic o dict, no muta la entrada, nunca
reescribe un valor conservado):

1. quita `runtime` y `build_runtime` de nivel superior;
2. quita `runtime` de cada `optimization_passes[*]`;
3. dentro de `metadata`, recursivamente (dicts y listas, incluidos los planes candidatos anidados en
   `metadata.search_attempts[*].candidate` y `…production_seed`), quita las claves de
   `PLAN_TELEMETRY_KEYS` **solo cuando su valor es numérico o `null`**: un nombre de telemetría nunca
   oculta contenido estructurado.

Todo lo demás (acciones, trayectorias, `vehicle_timeline`, `objective`, `movement_objective`, `status`,
`instance_hash`, `code_snapshot`, `stop_reason`, `budget_*`, `wall_safety_cap_hit`, `bound_kind`,
`*_plan_hash`, límites y asignaciones de presupuesto, etc.) sigue dentro del hash.

`trace_hash` sigue siendo `digest(trace)`; la traza solo variaba a través de `trace.plan_hash`, que ahora
es `plan_digest(plan)`.

## 2. PLAN_TELEMETRY_KEYS

Todas acaban en `_seconds`, `runtime` o `_kib` y todas miden tiempo de pared, CPU o memoria del proceso
(se publican igual en `plan.json`; solo salen del contenido hasheado):

- `runtime`, `build_runtime`: pared total y de construcción del modelo (plan y candidatos/semillas anidados).
- `cp_seconds`, `solver_seconds`: segundos de solver medidos; `cpu_seconds`: CPU del proceso;
  `process_peak_rss_kib`: pico de memoria residente.
- `first_validated_seconds`, `elapsed_seconds`: instantes de pared (primer validado, `incumbent_history`,
  `best_mission_candidate`).
- `wall_seconds`, `wall_runtime_seconds`, `runtime_seconds`, `build_seconds`, `route_seconds`,
  `router_seconds`, `routing_seconds`, `validation_seconds`: duraciones de pared por etapa/intento
  (`search_attempts`, informes de cotas).

No están (y un test lo comprueba): `stop_reason`, `budget_type`, `budget_unit`, `budget_limit_units`,
`budget_used_units`, `wall_safety_cap_hit`, `bound_kind`, `plan_hash`, `source_plan_hash`,
`seed_plan_hash`, ni las claves de configuración/asignación que acaban en `_seconds` pero son entradas
deterministas (`budget_seconds`, `allowance_seconds`, `max_time_seconds`, `original_seconds`) ni
`seconds_per_tick`.

La lista se obtuvo con un diff campo a campo de dos `plan.json` de cell y de expanded (ejecuciones
idénticas): solo difieren `runtime`, `build_runtime`, las claves anteriores en `metadata` y
`source_plan_hash` (que, al calcularse ahora con `plan_digest`, deja de variar).

**Clave renombrada.** `parallel_missions.py` publicaba la duración de pared de las etapas
`nearby_mission_pattern_ranking` y `mission_pattern_ranking` bajo la clave `seconds`, que no cumple la
regla de nombres (`_seconds|runtime|_kib`) y por tanto no puede figurar en `PLAN_TELEMETRY_KEYS`. Se
renombra a `wall_seconds` (mismo valor, sigue publicándose). Ningún consumidor en `src/`, `tests/`,
`tools/` ni `experiments/` leía esa clave.

## 3. Puntos sustituidos (`digest(plan)` → `plan_digest(plan)`)

`validation/spacetime.py` (`trajectory_export`); `validation/spatial.py` (`_links`, comprobación
`PLAN_HASH`; import local por el ciclo spatial↔spacetime); `validation/perturbations.py` (`terminal_plan`
del checkpoint, identidades y enlaces de `verify_execution`); `simulation/replay.py` (sha256 inline de
`trace.plan_hash`); `simulation/spatial_replay.py` (trayectorias, informe y `validate_bundle`);
`simulation/spacetime_replay.py` (`verify_bundle`, `_linked_instance`); `simulation/controller.py:233`;
`routing/parallel.py`, `routing/portfolio.py` (`source_plan_hash`); `routing/parallel_missions.py`
(`source_plan_hash`, `seed_plan_hash`, `best_mission_candidate.plan_hash`); `routing/parallel_bounds.py:611`
(solo la llamada y su import); `experiments/portfolio_campaign.py` (`plan_hash` de cada incumbente).

Sin cambio (no identifican un plan): `config_hash`, checkpoints/prefijos, hashes de campaña, cachés y
escenarios; `portability.py` solo copia `trace.plan_hash`.

Rutas absolutas: `plan.json`, `trace.json`, `trajectories.json` y `spatial_report.json` no contienen rutas
absolutas (comprobación D6 del oráculo en las cuatro ejecuciones). La salida de `fms solve` por stdout sí
imprime la ruta del plan, pero no es un artefacto hasheado.

## 4. Tests

`tests/unit/test_logical_plan_hash.py` (28 casos): (a) telemetría (incluida anidada y
`optimization_passes[*].runtime`) no cambia `plan_digest`; (b) acción, trayectoria, `objective`, `status`,
`stop_reason`, `budget_type`, `budget_limit_units`, `budget_seconds` u objetivo de un candidato anidado sí;
(c) `logical_plan` es proyección pura; (d) bundle executable tras cambiar solo telemetría y rechazado con un
campo lógico alterado; (e) bundle con el digest completo antiguo rechazado (fail closed). Adaptados sin
relajar aserciones: `test_perturbation_contract.py::_refresh_bundle` y `test_perturbations.py`.

## 5. plan_hash / trace_hash de dos ejecuciones

`fms solve --profile spatial-portfolio --portfolio-strategy portfolio --routing-seconds 60
--max-iterations 8 --bound-seconds 10`, dos ejecuciones concurrentes por demo (PYTHONHASHSEED 1 y 2),
árbol temporal sin `state/` con el código de esta tarea (antes de añadir este informe; `code_snapshot`
forma parte del plan lógico, así que los valores dependen del árbol exacto):

| Demo | Ejecución | makespan | plan_hash | trace_hash |
|---|---|---|---|---|
| cell | 1 (PYTHONHASHSEED=1) | 144 | `511c033fe90d94465005f7253bc2e80c376379ebad89b1b72e111a9b32636490` | `baa45c86c9aec56511d53564db0410efd3e7671522d2b8f1a9d6ec9a13690bda` |
| cell | 2 (PYTHONHASHSEED=2) | 144 | `511c033fe90d94465005f7253bc2e80c376379ebad89b1b72e111a9b32636490` | `baa45c86c9aec56511d53564db0410efd3e7671522d2b8f1a9d6ec9a13690bda` |
| expanded | 1 (PYTHONHASHSEED=1) | 282 | `bcf0535ab42e9ee3082d5d02046a775c1f7140a0300efad213d4f5668ef6f588` | `f2ed9009286c93f1d434583afc69fa11db368f29cf4f37ed305ebc58550ed751` |
| expanded | 2 (PYTHONHASHSEED=2) | 282 | `bcf0535ab42e9ee3082d5d02046a775c1f7140a0300efad213d4f5668ef6f588` | `f2ed9009286c93f1d434583afc69fa11db368f29cf4f37ed305ebc58550ed751` |

En las cuatro: `trace.plan_hash` y `makespan_certificate.plan_hash` coinciden con
`spatial_report.plan_hash` (el resto de enlaces —trajectories, bundle, `plan_digest(plan.json)`,
`digest(trace.json)`— los comprueba D4 del oráculo en sus propias ejecuciones). En `main` 18d8845 los mismos
pares diferían (oráculo: D7 cell `2ab3e32ce6f8` vs `41f9fe10dd72`, D7 expanded `39c922549090` vs
`39ce63477bcb`).

## 6. Salida completa del oráculo

`~/fms_venv/bin/python ~/fms_agent_runs/tasks/P12-T04/check_logical_hash.py --tree <árbol temporal sin state/> --python ~/fms_venv/bin/python`
sobre el código de esta tarea (mismo código fuente que el commit; árbol sin este informe):

```text
PASS S1 API PLAN_TELEMETRY_KEYS/logical_plan/plan_digest/digest exists
PASS S2 every PLAN_TELEMETRY_KEYS entry is wall/cpu/memory telemetry (regex (_seconds|runtime|_kib)$)
PASS S3 digest() unchanged (sha256 canonical JSON)
PASS D1 cell run1 exit 0 within 900s :: code=0 wall=21s 
PASS D2 cell run1 FEASIBLE+executable
PASS D3 cell run1 makespan <= 165 (D-02 guardrail) :: 144
PASS D4 cell run1 hash links consistent
PASS D5 cell run1 fms verify valid
PASS D6 cell run1 no absolute paths in hashed artefacts
PASS M0 cell plan_digest == digest(logical_plan)
PASS M1 cell logical_plan drops runtime/build_runtime
PASS M2 cell plan_digest differs from full digest (telemetry excluded)
PASS M3 cell logical_plan is a pure projection removing only PLAN_TELEMETRY_KEYS
PASS M4 cell perturbing any of 172 telemetry leaves keeps plan_digest
PASS M5 cell every logical mutation changes plan_digest (13 cases)
PASS D1 cell run2 exit 0 within 900s :: code=0 wall=46s 
PASS D2 cell run2 FEASIBLE+executable
PASS D3 cell run2 makespan <= 165 (D-02 guardrail) :: 144
PASS D4 cell run2 hash links consistent
PASS D5 cell run2 fms verify valid
PASS D6 cell run2 no absolute paths in hashed artefacts
PASS D7 cell run1 == run2: plan_hash, trace_hash, certificate.plan_hash, trace.plan_hash
PASS D1 expanded run1 exit 0 within 900s :: code=0 wall=67s 
PASS D2 expanded run1 FEASIBLE+executable
PASS D3 expanded run1 makespan <= 285 (D-02 guardrail) :: 282
PASS D4 expanded run1 hash links consistent
PASS D5 expanded run1 fms verify valid
PASS D6 expanded run1 no absolute paths in hashed artefacts
PASS M0 expanded plan_digest == digest(logical_plan)
PASS M1 expanded logical_plan drops runtime/build_runtime
PASS M2 expanded plan_digest differs from full digest (telemetry excluded)
PASS M3 expanded logical_plan is a pure projection removing only PLAN_TELEMETRY_KEYS
PASS M4 expanded perturbing any of 188 telemetry leaves keeps plan_digest
PASS M5 expanded every logical mutation changes plan_digest (13 cases)
PASS D1 expanded run2 exit 0 within 900s :: code=0 wall=130s 
PASS D2 expanded run2 FEASIBLE+executable
PASS D3 expanded run2 makespan <= 285 (D-02 guardrail) :: 282
PASS D4 expanded run2 hash links consistent
PASS D5 expanded run2 fms verify valid
PASS D6 expanded run2 no absolute paths in hashed artefacts
PASS D7 expanded run1 == run2: plan_hash, trace_hash, certificate.plan_hash, trace.plan_hash
RESULT PASS
```

Suite completa en árbol temporal sin `state/`: `1339 passed`. `ruff check --select F` (0.14.0): limpio.

## 7. Compatibilidad

Cambio de definición **sin compatibilidad hacia atrás**: los bundles y certificados publicados antes de
P12-T04 (p. ej. los `plan_hash` de `results/p12_selection/manifest.json`) se calcularon con el digest del
`plan.json` completo y **ya no autentican** con la nueva definición: `validate_bundle`, `verify_execution`
y el validador geométrico los rechazan (fail closed; test
`test_bundle_hashed_with_old_full_digest_is_rejected`). No se reescriben resultados históricos ni se
acepta el digest antiguo como alternativa. Para reautenticar un bundle antiguo hay que regenerarlo con el
código actual. Los scripts de auditoría históricos `tools/audit/p11_t12*/gate_check.py` (fuera de alcance)
recalculan `plan_hash` con `digest` en su mutación M7; sus bundles mutados se siguen rechazando, ahora ya
en la comprobación de identidad del plan.
