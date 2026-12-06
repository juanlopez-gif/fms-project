# P13-T04c3 — Perturbación NEW_JOB (llegada sembrada de un trabajo nuevo, copia de una plantilla)

## Semántica

- **Configuración**: `PerturbationConfig.new_job` es una lista de `{job_id, template_job_id, at}`
  (`job_id` y `template_job_id` texto estricto, `at` un `Delay`). Claves extra, campos ausentes, `job_id`
  no textual y `job_id` repetido se rechazan. Vacía o ausente, la clave se omite del volcado: el volcado y
  el hash históricos no cambian.
- **Realización**: `realize_new_jobs(config)` devuelve, en orden de configuración,
  `{kind: "NEW_JOB", index, job_id, template_job_id, at}`; el sorteo usa la clave `seed:NEW_JOB:index:at`,
  disjunta de las demás categorías (ningún sorteo existente cambia).
- **Trabajo nuevo**: `extended_instance(instance, config)` (función pura) devuelve la instancia más una
  copia de la **plantilla** por orden, en orden de configuración: id `job_id`, operaciones
  `<job_id>_O<k>` con las mismas alternativas (máquina y duración), mismo `load_class` y
  `release = at` (en segundos: `at · seconds_per_tick`, comprobado exacto). Su pieza está en el origen.
  Sin `new_job` devuelve la misma instancia (mismo objeto).
- **Mundo**: el `Engine` del controlador se construye sobre la instancia extendida (`Controller.world`).
  `Controller.execute` rechaza con `Violation('NEW_JOB')` cualquier acción de un trabajo nuevo con tick
  `< at`, antes de cualquier efecto físico o de adaptador. Un trabajo nuevo es obligación de fin: mientras
  quede una orden por llegar (`Controller.awaiting()`), el despachador, ya aparcado, solo espera y el mundo
  lo despierta en `at` (`resume_world`). Luego despacha el trabajo y vuelve a aparcar.
- **Información**: `Controller.belief()` elimina la pieza de un trabajo nuevo antes de `at`
  (`Controller.arrived()` solo devuelve órdenes con `at <= tick actual`): el despachador no puede
  enumerar, esperar ni terminar en función de ella. Desde `at` la conoce sin latencia de observación
  (orden externa). Los eventos con timestamp `< at` son idénticos a los de la ejecución sin el trabajo.
- **Errores**: `job_id` que ya existe en la instancia o `template_job_id` inexistente es error de
  configuración (`ValueError` al construir el controlador; salida 2, sin `report.json`). Con `--plan`,
  `new_job` no vacío se rechaza explícitamente en `plan_execution.validate_input` (salida 2, sin
  `report.json`): incorporar un trabajo a un plan fijo es replanificación (P13-T07).
- **Validador** (`verify_execution`, `_verify_checkpoint` y `verify_hold`): `new_jobs(instance, config,
  events)` reconstruye la instancia extendida desde la configuración y rechaza (a) un START de un trabajo
  nuevo con timestamp `< at`, (c) acciones de un trabajo que no está ni en la instancia ni declarado y, en
  `verify_execution`, (b) un trabajo nuevo declarado sin su `D_sink`. La reproducción del prefijo
  (`replay_prefix`, sin cambios) se hace sobre la instancia extendida, de modo que la comprobación de fin
  de los checkpoints terminales también exige los trabajos nuevos. Sin `new_job` la instancia extendida es
  la propia instancia y el veredicto no cambia.

## Decisiones

- **Identidad de instancia**: el plan publicado, `report.json` (`instance_hash`), el bundle (`instance`),
  `trajectories.json` y los checkpoints conservan la identidad de la instancia dada. La traza física
  (`actual_trace.json`, `instance_hash`) lleva la de la instancia extendida, que es la que reproduce el
  motor; las métricas se calculan contra esa identidad. El validador recalcula la extendida desde
  `bundle["config"]`. El plan de producción cubre la instancia extendida menos los trabajos con
  cancelación efectiva.
- **Combinación con `job_cancelled`**: solo se pueden cancelar trabajos de la instancia original (la
  comprobación de `job_id` de JOB_CANCELLED sigue siendo contra la instancia dada); un trabajo nuevo no se
  puede cancelar. Si se cancelan todos los trabajos originales y hay trabajos nuevos, sí hay plan.
- `engine.py` y `fms_state.py` no cambian: la pieza nueva sale de la instancia extendida y la condición
  de fin vive en el despachador y el validador.

## Limitaciones

- `--plan` rechaza `new_job` (P13-T07).
- Reanudar con `--checkpoint` un checkpoint con `new_job` falla cerrado: `scheduling/replan.restore`
  (fuera del alcance) reproduce el prefijo sobre la instancia dada y la identidad de la traza no coincide.
- El validador comprueba la coherencia de la traza con los trabajos declarados, no el instante en que el
  despachador lo conoció (lo cubren los tests de prefijo `t < at` y `test_dispatcher_does_not_know_the_job_before_its_arrival`).
- Las observaciones publicadas contienen el estado físico completo del mundo (incluida la pieza nueva en
  el origen antes de `at`); el despachador no la ve porque `belief()` la elimina.
- **Latencia 8 con horizonte 300**: el despachador serie necesita `Σ duraciones + 8 · (acciones − 1)`
  ticks; con un trabajo nuevo son 392 > 300, de modo que ese escenario del oráculo no puede terminar
  COMPLETED. El test del repositorio lo ejecuta sobre una copia con horizonte 600 (ver el informe del
  Implementador, CONTRACT_DEFECT).

## Evidencias

- `tests/integration/test_new_job.py`: esquema y realización, volcado histórico, instancia extendida,
  llegada a mitad de ejecución, en t=0, después del fin de la base (la ejecución espera), dos trabajos
  nuevos, latencia 8 (horizonte 600), determinismo, el despachador no lo conoce antes de `at`, rechazo
  del mundo antes del adaptador, `job_id` existente y plantilla inexistente (salida 2), `--plan`
  (salida 2) y validador (control e identidad aceptados; declarado sin ejecutar, no declarado y arranque
  antes de la llegada rechazados, nunca por resumen de checkpoint).
- Oráculo `check_new_job.py` y oráculos de regresión: ver el informe del Implementador.

## Reemisión P13-T04c3b

P13-T04c3 se abortó por un defecto del contrato, no de la implementación. P13-T04c3b adopta el commit
`3531636` sin rehacerlo y solo añade el test de la semántica (8) y esta sección. Ninguna línea de `src/`
cambia respecto a `3531636`.

### (a) Defecto del contrato de P13-T04c3 y corrección

El oráculo de P13-T04c3 exigía que el escenario N0 (plantilla J1, t=5) con latencia de observación 8
terminara COMPLETED con horizon 300. Es imposible con el despachador residual serie que fijan los
oráculos de no regresión (P13-T03b, P13-T03a): con latencia L decide cada acción al recibir la
observación del fin de la anterior, así que el último evento es
`Σ duraciones + L · (acciones − 1)`: **257** la base con latencia 8 y **392** con el trabajo nuevo
(> 300). Corrección del Decisor (oráculo `check_new_job.py` de P13-T04c3b): ese par (base y con trabajo
nuevo, latencia 8) se ejecuta sobre una copia con **horizon 600** y se le exige lo mismo (COMPLETED,
executable, llegada respetada, prefijo `t < at` idéntico a la base con la misma latencia y horizonte),
con controles: la base con latencia 8 tiene los mismos eventos con horizon 300 y 600 y acaba antes de
300. `test_observation_latency_8` ya usaba horizon 600; el resto de tests usa horizon 300.

### (b) Semántica (8): honestidad con horizonte insuficiente

Si un trabajo nuevo no puede terminar dentro del horizonte de la instancia, la ejecución no se declara
COMPLETED, no se publica un `report.json` executable y la CLI no sale con 0. Comportamiento observado
(ya en `3531636`, se conserva): salida 4, traza `UNKNOWN` (último evento 292), sin `report.json`.
Test: `test_new_job_unfinished_at_horizon_is_not_completed` (copia con horizon 300, seed 3, process
constante 1, observation constante 8, N0 plantilla J1 en t=5, CLI `simulate --replan`): salida ≠ 0,
`actual_trace.json` sin status COMPLETED ni END de `D_sink` de N0, ningún `report.json` executable; control
en el mismo test: la misma configuración con horizon 600 sale con 0, COMPLETED y `executable: true`.

### (c) Salidas de AC1–AC16 sobre el commit final

| AC | Comprobación | Resultado |
|---|---|---|
| AC1 | `check_new_job.py` (P13-T04c3b) | ORACLE PASS (base_latency8: último evento 257, makespan 241; N1_latency8: último evento 392, makespan 376; V: base/identity/new/new_identity aceptados; declared_not_run/undeclared/early rechazados) |
| AC2 | `tests/integration/test_new_job.py` | 28 passed |
| AC3 | `check_job_cancelled.py` (P13-T04c2b) | ORACLE PASS |
| AC4 | `check_path_blocked.py` (P13-T04c1) | ORACLE PASS |
| AC5 | `check_revealed_durations.py` (P13-T03b) | ORACLE PASS |
| AC6 | `check_unavailability.py` (P13-T04a2) | ORACLE PASS |
| AC7 | `check_transport_delay.py` (P13-T04b) | ORACLE PASS |
| AC8 | `check_multi_vehicle_plan.py` (P13-T04b2) | ORACLE PASS |
| AC9 | `check_two_active_moves.py` (P13-T04v) | ORACLE PASS |
| AC10 | `check_observation_basis.py` (P13-T03a) | ORACLE PASS |
| AC11 | `check_plan_execution.py` (P13-T02c) | ORACLE PASS |
| AC12 | `git diff --quiet 8ad3e99 HEAD -- src/fms/validation (excluido perturbations.py)` | salida 0 |
| AC13 | este informe (NEW_JOB, plantilla, `--plan`, P13-T04c3b, 600) | salida 0 |
| AC14 | `run_suite.sh` | 1616 passed (salida 0) |
| AC15 | `-k test_new_job_unfinished_at_horizon_is_not_completed` | 1 passed |
| AC16 | `sha256sum -c SHA256SUMS` del oráculo | salida 0 |

### (d) Limitaciones (ya declaradas, sin cambios)

- `--plan` rechaza `new_job` (salida 2, sin `report.json`); incorporarlo a un plan fijo es P13-T07.
- Un trabajo nuevo no se puede cancelar (JOB_CANCELLED solo admite trabajos de la instancia original).
- La traza física (`actual_trace.json`) lleva el hash de la instancia extendida; plan, bundle y
  `report.json` conservan la identidad de la instancia dada.
- El estado físico publicado en `observations.jsonl` contiene la pieza nueva desde t=0 con `ready = at`;
  es la creencia del despachador (`belief()`) la que la oculta hasta `at`.
- Reanudar un checkpoint con `new_job` falla cerrado en `scheduling/replan.restore` (fichero fuera del
  alcance; hallazgo NF1 de P13-T04c3).
