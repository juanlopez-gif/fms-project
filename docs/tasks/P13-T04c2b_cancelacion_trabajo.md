# P13-T04c2b — Perturbación JOB_CANCELLED (cancelación de un trabajo aún no iniciado)

Reemisión de P13-T04c2 con el oráculo corregido. Parte del commit adoptado `45132349`.

## Semántica

- **Configuración**: `PerturbationConfig.job_cancelled` es una lista de `{job_id, at}` (`job_id` texto
  estricto, `at` un `Delay`). Claves extra, `job_id` ausente o no textual y `job_id` repetido se rechazan.
  Vacía o ausente, la clave se omite del volcado: el volcado y el hash históricos no cambian.
- **Realización**: `realize_job_cancellations(config)` devuelve, en orden de configuración,
  `{kind: "JOB_CANCELLED", index, job_id, at}`; el sorteo usa la clave `seed:JOB_CANCELLED:index:at`,
  disjunta de las demás categorías (ningún sorteo existente cambia).
- **Mundo**: una cancelación en `at` es **efectiva** si el trabajo no tiene ningún START con
  timestamp `< at` (`effective_cancellations`). Entonces el mundo rechaza con `Violation('JOB_CANCELLED')`
  el arranque de cualquier acción del trabajo en ticks `>= at`, antes de cualquier efecto físico o de
  adaptador; la pieza se queda en su origen y deja de ser obligación de fin. Una cancelación en el mismo
  tick del primer arranque es efectiva. Si el trabajo ya había arrancado la cancelación es **tardía** y no
  tiene ningún efecto (traza idéntica). Una cancelación posterior al fin de la ejecución tampoco.
- **Información**: el despachador consulta `Controller.cancelled()`, que solo devuelve órdenes con
  `at <= tick actual` (sin latencia de observación: es una orden externa). Si espera, el mundo lo despierta
  en `at` de una cancelación efectiva. Desde `at` deja de generar intenciones para ese trabajo y termina
  COMPLETED cuando los trabajos no cancelados están terminados. El plan de producción publicado cubre los
  trabajos no cancelados y conserva el hash de la instancia original.
- **Errores**: un `job_id` inexistente es error de configuración (salida 2, sin `report.json`). Con
  `--plan`, `job_cancelled` no vacío se rechaza explícitamente en `plan_execution.validate_input`
  (salida 2, sin `report.json`).
- **Validador** (`verify_execution` y la comprobación de fin de `_verify_checkpoint`): calcula las
  cancelaciones efectivas desde la traza y `bundle["config"]`; un START de un trabajo con cancelación
  efectiva en `t >= at` hace el bundle no executable; un trabajo sin terminar solo se acepta si tiene
  cancelación efectiva declarada (con `at` no posterior al fin) y ninguna acción suya arrancó. Una
  cancelación tardía no cambia el veredicto. Sin `job_cancelled` el veredicto no cambia.

## Decisiones

- **Todos los trabajos cancelados**: la ejecución termina de inmediato con estado `UNKNOWN` (salida 4) y
  el diagnóstico explícito `JOB_CANCELLED: every job was cancelled before starting; there is no production
  plan to assemble`. No hay cuelgue ni TIMEOUT y ningún trabajo arranca (test
  `test_every_job_cancelled_is_an_explicit_unknown_without_job_starts`).
- Con cancelaciones efectivas, `makespan` es el último fin de `D_sink` de los trabajos producidos.
- `engine.py` y `fms_state.py` no cambian: la condición de fin vive en el despachador y en el validador.

## Limitaciones

- Sin custodia: no cancela trabajos ya iniciados ni retira piezas en custodia (sin expropiación).
- El validador comprueba la coherencia de la traza con las cancelaciones declaradas, no el instante en que
  el despachador las conoció (eso lo cubren los tests de prefijo `t < at`).
- `--plan` rechaza `job_cancelled`: cancelar sobre un plan fijo es replanificación (P13-T07).
- NEW_JOB queda pendiente en P13-T04c3.
- `verify_execution` espera la configuración normalizada del bundle (todas las claves); un bundle
  reconstruido debe derivar su configuración de `bundle["config"]`.

## Evidencias

- `tests/integration/test_job_cancelled.py`: efectiva antes del primer arranque (J1 en t=3), en el mismo
  tick del primer arranque (J1 en t=6, J0 en t=0), tardía (J1 en t=7, J0 en t=1) y posterior al fin con
  traza idéntica, todos cancelados, latencia 8 sobre horizonte 300, determinismo, rechazo del mundo antes
  del adaptador, `job_id` desconocido y `--plan` (salida 2) y validador (bundles reconstruidos con
  resúmenes de checkpoint recalculados, cancelaciones tardías y bundle sin la cancelación declarada).
- Oráculo `check_job_cancelled.py` y oráculos de regresión AC3–AC10: ver el informe del Implementador.
