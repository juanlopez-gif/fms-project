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
