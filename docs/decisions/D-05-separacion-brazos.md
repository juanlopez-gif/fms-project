# D-05 — Separación entre brazos (ARM SEPARATION) y plan de integración

- **Estado:** decidido (P14-T00a). Fecha: 2026-12-12.
- **Alcance:** decisión documental. No cambia código, tests, instancias, esquema ni oráculos; no mide
  líneas base. Crea el invariante INV-013 en estado `target (P14)`.
- **Origen:** instrucción del usuario del 11-dic-2026 (plan de P14, tarea P14-T00): los robots no pueden
  tocarse nunca. `INSTRUCTIONS.md` 12-dic 14:55, punto 2.
- **Entradas:** `main` en `9c66c41`; `src/fms/cli.py:184-186`; `src/fms/validation/handling.py:104`;
  `src/fms/validation/history.py:370`; `docs/decisions/D-02-metodo-produccion.md`; AGENTS.md §8 y §13.
- **Invariantes:** crea INV-013; cita INV-006 (colisiones de vehículos, propiedad complementaria; no se
  modifica) e INV-007 (el validador independiente de planes deberá comprobar INV-013).

## Regla

Para **toda** pareja de brazos `a`, `b` de `instance.arms`, sin excepción (incluidos los brazos de muelle
`R_source` y `R_sink` y cualquier brazo con otro nombre):

```text
math.dist(a.position, b.position) >= a.reach + b.reach + spatial_config.tolerance
```

- Comparación en coma flotante **sin épsilon añadido**. Una pareja en el límite exacto sin tolerancia
  incumple: `R1-R2` de `instances/demo/expanded.yaml` tiene d = 8,0 y mínimo 8 + 1e-8, luego incumple.
- Las zonas de trabajo circulares (disco de radio `reach` centrado en la base) quedan disjuntas con un
  margen de al menos `spatial_config.tolerance`.
- No hay excepciones por instancia, por grupo ni por nombre de brazo. La marca "anterior a la regla"
  (sección siguiente) **no exime**: solo informa.
- Código de violación: `ARM_SEPARATION`. Cada violación lleva `arm_a`, `arm_b` (ids de la pareja, en el
  orden de `instance.arms`), `distance` y `minimum` (= `reach_a + reach_b + tolerance`), y un mensaje legible:
  `ARM_SEPARATION: R0-R1 distance 4.0 < minimum 8.00000001`.
- Invariante: **INV-013 ARM SEPARATION** (`INVARIANTS.md`), estado `target (P14)` hasta que el validador
  independiente de planes la haga cumplir (tarea P14-T00j).

## Medición

Medido el 12-dic-2026 sobre `main` `9c66c41` con el oráculo de la tarea (cálculo propio con `math.dist`,
sin código de validación de fms; solo `load_instance` para leer):

```sh
~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P14-T00a/check_adr.py   # desde la raíz del árbol
# measured: 15 compliant, 25 non-compliant instances
```

Resultado: **40 instancias cargables; 15 cumplen y 25 incumplen.** Tolerancia `spatial_config.tolerance`
= 1e-8 en todas. Distancias redondeadas a 4 cifras; el mínimo incluye la tolerancia.

| Instancia | Brazos | ¿Cumple? | Parejas que incumplen (distancia < mínimo) |
|---|---|---|---|
| `instances/benchmarks/route_templates.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/benchmarks/traffic_blocking.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/demo/alvik_bottleneck.yaml` | 4 | sí | — |
| `instances/demo/cell.yaml` | 4 | no | R0-R1 4,0 < 8,00000001; R0-R_source 5,0 < 6,00000001 |
| `instances/demo/expanded.yaml` | 6 | no | R0-R1 4,0 < 8,00000001; R0-R_source 5,0 < 6,00000001; R1-R2 8,0 < 8,00000001; R2-R3 4,0 < 8,00000001; R3-R_sink 5,0 < 6,00000001 |
| `instances/perturbations/blocked_access.json` | 3 | no | R0-R_source 2,154 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/perturbations/narrow_access.json` | 3 | no | R0-R_source 2,154 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/perturbations/portable_cell.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/regression/p3_terminal_parking_instance.json` | 3 | sí | — |
| `instances/regression/p4_incompatible_policy.json` | 3 | sí | — |
| `instances/tiny/layout_design_center.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/layout_design_left.json` | 3 | no | R0-R_source 1,53 < 3,00000001; R0-R_sink 2,518 < 3,00000001 |
| `instances/tiny/layout_design_right.json` | 3 | no | R0-R_source 2,518 < 3,00000001; R0-R_sink 1,53 < 3,00000001 |
| `instances/tiny/layout_heldout_fractional_center.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/layout_heldout_fractional_left.json` | 3 | no | R0-R_source 1,53 < 3,00000001; R0-R_sink 2,518 < 3,00000001 |
| `instances/tiny/layout_heldout_fractional_right.json` | 3 | no | R0-R_source 2,518 < 3,00000001; R0-R_sink 1,53 < 3,00000001 |
| `instances/tiny/layout_heldout_longer_center.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/layout_heldout_longer_left.json` | 3 | no | R0-R_source 1,53 < 3,00000001; R0-R_sink 2,518 < 3,00000001 |
| `instances/tiny/layout_heldout_longer_right.json` | 3 | no | R0-R_source 2,518 < 3,00000001; R0-R_sink 1,53 < 3,00000001 |
| `instances/tiny/mission_bounded_buffer.json` | 4 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/mission_handoff.json` | 4 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/mission_interleaving.json` | 4 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/mission_interleaving_detour.json` | 4 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/mission_wait.json` | 4 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/p0.yaml` | 3 | sí | — |
| `instances/tiny/p1_alternatives.yaml` | 3 | sí | — |
| `instances/tiny/p1_calendar.yaml` | 3 | sí | — |
| `instances/tiny/p1_competing.yaml` | 3 | sí | — |
| `instances/tiny/p1_single.yaml` | 3 | sí | — |
| `instances/tiny/p2_competing.yaml` | 3 | sí | — |
| `instances/tiny/p2_shared.yaml` | 3 | sí | — |
| `instances/tiny/p2_single.yaml` | 3 | sí | — |
| `instances/tiny/p3_single.yaml` | 3 | sí | — |
| `instances/tiny/p5_differential.yaml` | 3 | sí | — |
| `instances/tiny/p5_spatial.yaml` | 3 | sí | — |
| `instances/tiny/p5_terminal.yaml` | 3 | sí | — |
| `instances/tiny/p6_joint.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/parallel_static_blocker.json` | 3 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/parallel_two_jobs.json` | 4 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |
| `instances/tiny/parallel_two_jobs_heldout.json` | 4 | no | R0-R_source 2,022 < 3,00000001; R0-R_sink 2,022 < 3,00000001 |

**Ficheros de `instances/` que no son instancias** (10; `load_instance` los rechaza y no se miden):
`instances/perturbations/delays.json` (calendario de perturbaciones, sin `schema_version`);
`instances/regression/p3_terminal_parking_invalid_plan.json`, `p4_fleet_plan.json`,
`p5_differential_plan.json`, `p5_spatial_plan.json`, `p5_terminal_plan.json` (planes, no instancias);
`instances/tiny/p1_expected.json` y `p2_expected.json` (valores esperados, oráculos de AGENTS.md §8);
`instances/tiny/layout_manifest.json` (manifiesto de layouts); y
`instances/regression/p4_initial_capacity_invalid.json`, instancia **inválida a propósito** (fixture de
regresión que el cargador rechaza con `INITIAL_CAPACITY`): no es cargable y no entra en la regla.

**Corrección del plan de fase.** El plan de P14 afirma (medición del 11-dic) que "las instancias de
`instances/tiny/` cumplen". **Es falso para 18 ficheros de `tiny/`**: `layout_*` (9), `mission_*` (5),
`parallel_*` (3) y `p6_joint`. En todos, el brazo de proceso `R0` (alcance 1,5) está a 1,53–2,52 de los
brazos de muelle `R_source`/`R_sink` (alcance 1,5), por debajo del mínimo 3,0 + tolerancia. La medición del
plan solo consideró las parejas entre brazos de proceso. Cumplen en `tiny/` solo `p0`, `p1_*`, `p2_*`,
`p3_single` y `p5_*` (12 ficheros, todos `.yaml`).

## Decisión

1. La regla de la sección **Regla** queda fijada sin cambios.
2. **Ninguna instancia existente se modifica, se mueve, se renombra ni se borra.** Las 25 que incumplen
   pasan a ser **instancias anteriores a la regla** (registro en la sección siguiente). Siguen cargando con
   `load_instance` y conservan su `content_hash` y su `plan_hash`.
3. **La batería de P14 solo contiene instancias que cumplen** (las 15 de la tabla y las versiones nuevas
   que se creen). Ninguna instancia anterior a la regla entra en la batería ni en una tabla de resultados
   de P14.
4. Tratamiento por grupo:

| Grupo | Instancias | Tests que lo citan (`grep -rl` en `tests/`) | Tratamiento |
|---|---|---|---|
| demo | `cell.yaml`, `expanded.yaml` | 16 | Versión nueva que cumple, en fichero nuevo (`instances/demo/cell_d05.yaml`, `expanded_d05.yaml`): mover brazos y/o reducir alcances manteniendo que cada brazo alcanza sus máquinas, buffers y muelles; **mismo lote de trabajos**. La antigua se conserva como anterior a la regla. Las demos por defecto pasan a las nuevas. |
| demo cumple | `alvik_bottleneck.yaml` | — | Sin cambios; entra en la batería. |
| tiny con oráculo exacto | `p6_joint.json` (oráculo `(12,4)` de `tests/unit/test_spacetime_enumeration.py`, caso abierto §8) | 17 | Se conserva intacta como anterior a la regla, **con su oráculo sin tocar**: las pruebas del oráculo siguen sobre ella. Versión nueva `p6_joint_d05.json`; su valor esperado se establece **solo** por enumeración independiente en una tarea CRITICAL propia, nunca copiando ni ajustando el de `p6_joint`. Mientras no exista, la batería no tiene instancia conjunta diminuta. |
| tiny con valor esperado en fichero | `p1_*`, `p2_*` (`p1_expected.json`, `p2_expected.json`) | — | **Cumplen**: sin cambios; los valores esperados no se tocan. |
| tiny `mission_*`, `parallel_*` | 8 ficheros | 5 + 11 | Anteriores a la regla; versiones nuevas `*_d05.json` solo si una tarea de la batería las necesita. Sus cotas o esperados nuevos, si los hay, con tarea CRITICAL propia. |
| `layout_*` | 9 ficheros de `tiny/` + `layout_manifest.json` | 6 (+1 el manifiesto) | Anteriores a la regla; **excluidas de la batería de P14** (son de búsqueda de layout, P16). El manifiesto no se toca. P16 creará layouts que cumplen. |
| perturbations | `blocked_access`, `narrow_access`, `portable_cell` | 18 | Anteriores a la regla; versiones nuevas `*_d05.json` para la batería de perturbaciones de P14 (mover `R_source`/`R_sink` hacia fuera o reducir alcances), mismo lote y mismas perturbaciones (`delays.json` no cambia). |
| benchmarks | `route_templates`, `traffic_blocking` | 2 | Anteriores a la regla; **excluidas de la batería de P14** salvo que una tarea posterior cree versión que cumple. |

5. Restricciones que obligan a todas las tareas siguientes:
   - Un oráculo o valor esperado (AGENTS.md §8: `tests/unit/test_spacetime_enumeration.py`,
     `instances/tiny/p1_expected.json`, `instances/tiny/p2_expected.json`, y cualquier `assert` de valor
     exacto) **no cambia** sin evidencia independiente y tarea CRITICAL propia. Una instancia nueva tiene su
     propio oráculo nuevo; no hereda ni corrige el de la anterior.
   - No se añade ningún campo al esquema de instancia para esta regla (la marca "anterior a la regla" es
     un registro externo, ver abajo). Si una tarea futura lo necesitara, será opcional y no cambiará el
     `plan_hash` de instancias que no lo usan, con test de regresión (AGENTS.md §13.7).
   - `main` queda en verde tras cada tarea: el validador de planes solo hace cumplir la regla cuando ningún
     test que exige `executable` usa una instancia anterior a la regla (secuencia en **Plan de tareas**).
6. **No hay decisión pendiente del usuario.** Ningún oráculo exacto necesita cambiar: las instancias con
   oráculo exacto que incumplen (`p6_joint`) se conservan intactas como anteriores a la regla y las nuevas
   versiones tendrán oráculo propio.

## Instancias anteriores a la regla

- **Qué son:** las 25 instancias marcadas "no" en la tabla de **Medición**, identificadas por ruta y
  `content_hash` (el de `Instance.content_hash()`, el que imprime `fms validate-instance`).
- **Dónde se registran:** un registro de datos versionado, `src/fms/validation/arm_separation_pre_rule.json`
  (lista de `{path, content_hash, measured_on: "2026-12-12", adr: "D-05"}`), creado en P14-T00b. No se
  añade nada dentro de los ficheros de `instances/` (cambiaría su hash). Se identifican por `content_hash`,
  no por ruta: una copia editada de una instancia anterior a la regla ya no está en el registro.
- **Qué significa la marca:** solo informa (`pre_rule: true` en la salida). **No exime**: la instancia sigue
  incumpliendo, `validate-instance` la rechaza y, desde P14-T00j, ningún plan sobre ella es `executable`.
- **Para qué se conservan:** regresión histórica (oráculos ya establecidos, tests de perturbación,
  reproducibilidad de cifras antiguas). No se borran ni se sobrescriben. El registro solo crece; quitar una
  entrada exige que el fichero haya desaparecido por una tarea propia (ninguna lo prevé).
- **Instancias nuevas:** nunca entran en el registro; si una instancia nueva incumple, la tarea falla.

## Dónde se comprueba

1. **Función pura** `check_arm_separation(instance) -> list[violation]` en un módulo nuevo
   `src/fms/validation/arm_separation.py`. Solo importa `math`, `itertools` y `fms.domain`; **no importa**
   `fms.scheduling`, `fms.routing` ni `fms.layout` (ni nada que genere planes o layouts). Un test de
   importación lo comprueba (inspección de `sys.modules` o del AST del módulo).
2. **`load_instance` no la rechaza.** Sigue siendo validación de esquema y referencias. Motivo: si la
   rechazara, las 25 instancias anteriores a la regla dejarían de cargar, 57 ficheros distintos de tests (unión de los `grep -rl` de los grupos)
   (cifras de la tabla de **Decisión**) quedarían en rojo y se perdería la regresión histórica, incluido el
   oráculo de `p6_joint`. La consecuencia: cargar no certifica la regla; la certifican los dos puntos
   siguientes.
3. **`fms validate-instance`** (hoy solo esquema, `src/fms/cli.py:184`, `scope: "schema_only; physical
   feasibility not certified"`): ejecuta `check_arm_separation`. Si hay violaciones, imprime en stderr el
   error `ARM_SEPARATION` con cada pareja, distancia y mínimo, y sale con código 2 (el de entrada inválida),
   también para instancias anteriores a la regla (añade `pre_rule: true`). Si cumple, añade
   `"arm_separation": "PASS"` y amplía `scope` (`schema; arm_separation (D-05)`). Los tests actuales de
   `validate-instance` usan `p1_competing.yaml`, `p2_single.yaml` (cumplen) y mutaciones de
   `p6_joint.json` que ya esperan código 2, luego `main` sigue en verde.
4. **Validador independiente de planes** (INV-007): el informe de validación incorpora el resultado de
   `check_arm_separation` sobre la instancia del plan. En P14-T00b entra **solo como informe**
   (`arm_separation` con violaciones y `pre_rule`), sin afectar a `executable`. En P14-T00j pasa a ser
   **bloqueante**: con alguna violación, el plan no es `executable` y la causa es `ARM_SEPARATION`. Solo
   entonces INV-013 pasa a `implemented+verified`.
5. **Test de mutación obligatorio** (P14-T00b): tomar una instancia que cumple (`instances/tiny/p0.yaml`),
   acercar un brazo a otro hasta `distance < minimum` (y otro caso en el límite exacto `distance = reach_a +
   reach_b`, sin tolerancia) y comprobar que `check_arm_separation` y `fms validate-instance` la rechazan
   con `ARM_SEPARATION` y un mensaje que nombra la pareja, la distancia y el mínimo; y que la instancia
   intacta pasa. Otro test: un brazo de muelle (`r_source`) que invade a un brazo de proceso también se
   rechaza.

## Líneas base

- Las demos nuevas (`cell_d05.yaml`, `expanded_d05.yaml`) se miden con el **método canónico D-02**
  (`spatial-portfolio`, presupuesto determinista y semillas de D-02), en una tarea de medición propia, y se
  registran con fecha, commit y motivo ("D-05: separación entre brazos").
- Las cifras antiguas (cell 144 / expanded 277 de P12, y las de P13) quedan como **historia** de las
  instancias anteriores a la regla. **No se comparan ni se mezclan** con las nuevas en ninguna tabla,
  gráfico ni frase de mejora: son instancias distintas.
- Los umbrales congelados de D-02 (guardrails cell ≤ 165, expanded ≤ 285) siguen asociados a las
  instancias antiguas y no se tocan. Las demos nuevas reciben guardrails propios **fijados a partir de su
  medición** (uno por instancia, con justificación escrita y la medición citada). Todo umbral de un test que
  dependa de valores antiguos y deba pasar a las instancias nuevas se actualiza uno a uno, con medición y
  justificación; **nunca se relaja sin medir**.

## Plan de tareas

Cada tarea deja `main` en verde (suite completa con `run_suite.sh`), toca ≤ 8 ficheros y tiene su check
mecánico. El validador va antes que las instancias que dependen de él (AGENTS.md §13.8).

| Id | Qué | Tipo / riesgo | Ficheros previstos | Check mecánico |
|---|---|---|---|---|
| P14-T00b | Función `check_arm_separation`, registro de anteriores a la regla, `validate-instance` la aplica, informe (no bloqueante) en el validador de planes; tests de mutación e importación | FEATURE / CRITICAL | `src/fms/validation/arm_separation.py`, `src/fms/validation/arm_separation_pre_rule.json`, `src/fms/cli.py`, `src/fms/validation/history.py`, `tests/unit/test_arm_separation.py`, `tests/integration/test_validate_instance_arm_separation.py` | test nuevo falla en base y pasa; `fms validate-instance --instance instances/demo/cell.yaml` sale 2 con `ARM_SEPARATION`; con `p0.yaml` sale 0; suite verde |
| P14-T00c | Demos nuevas `cell_d05.yaml` y `expanded_d05.yaml` (mismo lote; alcance a máquinas, buffers y muelles comprobado) | FEATURE / HIGH | `instances/demo/cell_d05.yaml`, `instances/demo/expanded_d05.yaml`, `tests/integration/test_demo_d05_instances.py` | `validate-instance` sale 0 en ambas; test de mismo lote de trabajos y de alcance; suite verde |
| P14-T00d | Línea base de las demos nuevas con D-02 y guardrails propios | SCIENTIFIC / HIGH | `docs/tasks/P14-T00d_lineas_base.md`, `results/p14_d05_baseline/*` (≤ 3), `tests/integration/test_default_profile_d05.py` | test de guardrail nuevo pasa con la medición registrada; guardrails D-02 antiguos sin cambios (`git diff` vacío en sus tests) |
| P14-T00e | Perturbaciones nuevas `blocked_access_d05`, `narrow_access_d05`, `portable_cell_d05` | FEATURE / HIGH | 3 ficheros en `instances/perturbations/`, `tests/integration/test_perturbations_d05.py` | `validate-instance` sale 0 en las tres; mismas perturbaciones; suite verde |
| P14-T00f | Instancia conjunta diminuta `p6_joint_d05.json` y su oráculo por enumeración independiente | SCIENTIFIC / CRITICAL | `instances/tiny/p6_joint_d05.json`, `tests/unit/test_spacetime_enumeration_d05.py` | oráculo por enumeración exhaustiva con estado `OPTIMAL`; `test_spacetime_enumeration.py` sin cambios (`git diff` vacío) |
| P14-T00g1…g*n* | Migración de tests que exigen `executable` sobre una instancia anterior a la regla a su versión nueva, por lotes de ≤ 8 ficheros (inventario de partida: los grupos de la tabla de **Decisión**) | REFACTOR / HIGH (CRITICAL si toca un valor esperado, que entonces va en tarea propia) | ≤ 8 ficheros de `tests/` por tarea | suite verde; ningún `assert` de valor exacto cambia sin tarea CRITICAL propia |
| P14-T00h | Inventario: ejecutar la suite con el modo bloqueante activado en un worktree temporal y listar los tests que fallarían | DOCUMENTATION / HIGH | `docs/tasks/P14-T00h_inventario.md` | el informe lista 0 tests pendientes (si no, se abren más P14-T00g) |
| P14-T00j | Modo bloqueante en el validador independiente de planes; INV-013 → `implemented+verified` | FEATURE / CRITICAL | `src/fms/validation/arm_separation.py`, `src/fms/validation/history.py`, `tests/unit/test_arm_separation_plan.py`, `INVARIANTS.md` | test de mutación: plan sobre instancia que incumple no es `executable` con causa `ARM_SEPARATION`; suite verde |
| P14-T00k | Batería de P14: comprobación automática de que toda instancia de la batería cumple | FEATURE / CRITICAL | config de la batería, `tests/integration/test_battery_arm_separation.py` | el test recorre la batería y exige 0 violaciones; falla si se añade una instancia del registro |

La batería de P14 se congela después de P14-T00k (plan de fase). P14-T00g y P14-T00h pueden repetirse
hasta que el inventario quede vacío; P14-T00j no empieza antes.
