# P13-T04a2 — Indisponibilidad sembrada de máquinas y AMR (MACHINE_UNAVAILABLE, AMR_UNAVAILABLE)

Rediseño de P13-T04a (abortada por defecto de contrato). Se adopta su commit `db2d7c6`; esta tarea añade
el test de integración, este informe y la revisión del código adoptado contra la semántica del contrato.

## Semántica declarada
- **Esquema** (`fms.simulation.perturbations`): `PerturbationConfig` gana dos campos opcionales,
  `machine_unavailable` y `amr_unavailable`, listas de reglas estrictas
  `{"resource_id", "start": Delay, "duration": Delay}` (sin claves extra; `duration.minimum >= 1`).
  Si están vacías, el volcado y el `config_hash` son los mismos que antes (un serializador las omite).
- **Realización** (`realize_unavailability(config)`): primero las reglas de máquina y después las de AMR,
  cada una en el orden de la configuración, como
  `{"kind", "resource_id", "start", "end"}`. Los ticks se sortean por la semilla del escenario con
  claves propias `seed:kind:resource:índice:start|duration`, disjuntas de los sorteos existentes
  (process/handling/observation no cambian).
- **Mundo** (`Engine` con `perturbations` no `None`): una ventana `[start, end)` del recurso R rechaza
  (`UNAVAILABLE`) **solo el arranque** (START) en `start <= t < end` de una acción cuyos `resources`
  incluyan `{kind:'machine'|'vehicle', id:R}`. **No expropiativa**: lo que arrancó antes de `start` sigue
  con su intervalo y una pieza puede seguir en la máquina durante la ventana. Con `perturbations=None`
  (replay nominal, preflight de decisión) no se aplica. Como la regla vive en el motor, la reproducción
  del validador (`replay_prefix`/`verify_execution`, sin tocar) la hace cumplir.
- **Validación contra la instancia**: `Controller` rechaza un `resource_id` que no sea una máquina
  (`machine_unavailable`) o un vehículo (`amr_unavailable`); `fms simulate` sale con 2 sin `report.json`.

## Cómo se revela al despachador
El despachador residual (`--replan` sin `--plan`) no lee las ventanas ni la configuración. Si intenta
arrancar dentro de una ventana, `Controller.execute` lo rehúsa en el ensayo con el motor del mundo (sin
emitir orden) y el despachador sigue con otras intenciones o espera. Mientras espera,
`Controller.resume_world` avanza el mundo hasta el fin de la ventana activa (si es anterior al siguiente
instante conocido por el despachador y no supera el horizonte) y captura allí una observación, que llega
con la latencia sorteada habitual. Con latencia 0 el primer arranque del recurso tras `start` es
exactamente en `end`; con latencia 8, más tarde, nunca dentro. Antes de `start` la traza es idéntica a la
de la ejecución sin ventana.

## Límites conocidos
- La reanudación exacta en el fin de la ventana se comprueba con el despachador serial de
  `portable_cell`; en `narrow_access` solo se exige que no haya arranques dentro y prefijo idéntico.
- Una ventana que acaba después del horizonte no produce observación de reanudación.
- `resume_world` captura una observación al fin de toda ventana activa mientras el despachador espera,
  aunque ninguna intención use ese recurso (una observación más en el registro; no cambia decisiones).
- La ejecución de un plan (`--plan`) no reacciona a las ventanas (P13-T07); como la regla vive en el motor
  del mundo, una traza producida nunca arranca dentro de una ventana.

## Defecto del contrato de P13-T04a y corrección
La parte V del oráculo de P13-T04a cambiaba `cp["config"]` de cada checkpoint sin recalcular
`cp["digest"]`. El validador calcula el resumen sobre el checkpoint completo, configuración incluida, y
rechazaba con `CHECKPOINT_INVALID: checkpoint digest differs`: el control benigno era imposible y el
rechazo del falsificado era vacuo. El oráculo de P13-T04a2 recalcula `config_hash` y el resumen de cada
checkpoint (`reforge`) y añade los controles `base`, `identity` y "ningún rechazo por resumen". El test
`test_validator_rejects_a_trace_that_starts_inside_a_declared_window` hace lo mismo y exige que el
rechazo nombre la ventana (`MACHINE_UNAVAILABLE M0`).

## Revisión del código adoptado
Revisado contra la semántica obligatoria y los casos adversos (ventana con acción en curso, latencia 8,
ventanas solapadas, ventana tras el makespan dentro y fuera del horizonte, recurso inexistente o de otro
tipo, regla inválida, checkpoint y reanudación desde cada checkpoint con ventanas): cumple; no se cambió.

## Aceptación (salida de los comandos, árbol de la rama)
- `check_unavailability.py` (P13-T04a2): `ORACLE PASS`
  (`V: checkpoints 8, base/identity/benign/window executable, forged rechazado por PERTURBATION_HISTORY 'MACHINE_UNAVAILABLE M0 in [4,10)'`).
- `tests/integration/test_unavailability.py`: 26 passed.
- Tests obligatorios (unavailability, revealed_durations, observation_basis, perturbations, plan_execution): 243 passed.
- Oráculos de P13-T03b (equivalencia con `841a896`), P13-T03a y P13-T02c: `ORACLE PASS`.
- Suite completa (`run_suite.sh`): ver el informe del Implementador.
