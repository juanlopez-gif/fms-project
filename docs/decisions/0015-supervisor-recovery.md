# Recuperación del supervisor y contabilidad local

`Supervisor.status()` y `Supervisor.acceptance()` calculan el veredicto para el snapshot de la consulta. Validan las fases, el manifiesto de ingeniería, la auditoría final, los presupuestos y las operaciones pendientes. `checked_at` usa segundos UNIX UTC. `last_accepted` conserva fecha, snapshot y veredicto de la aceptación anterior. Para checkpoints históricos con estado completado y registros finales coincidentes, `date_source=journal_global_acceptance` identifica la transición de aceptación en el journal. Si solo se conserva el checkpoint o un segmento posterior, `date_source=final_audit_registration` identifica la fecha de registro de C.

## Recuperar el estado de una copia

Detén los escritores para hacer la copia. Conserva `state/` y los artefactos referidos por recibos y manifiestos con sus rutas relativas. Las comprobaciones de evidencia necesitan el árbol de proyecto evaluado. Mantén los archivos y permisos originales en almacenamiento privado.

`state/events.jsonl` admite los checkpoints completos v1 y las transiciones v2. Cada entrada v2 identifica la secuencia y el SHA-256 del estado resultante. Los deltas llevan la base, su hash y los cambios. Hay un checkpoint completo en la primera entrada, cada 32 eventos y al recuperar una discontinuidad entre el JSON vivo y el journal. Una cola interrumpida queda delimitada antes del siguiente append. El JSON vivo sigue disponible en `state/project_state.json`. El escritor sincroniza el journal antes del reemplazo atómico del JSON. `checkpoint_witness.json` registra aparte la secuencia, el hash del estado, el hash del evento y su predecesor. Una cifra adelantada en el JSON vivo requiere esa corroboración. Si el último evento se trunca, el testigo permite retener un cargo auténtico cuando enlaza con la base conservada. Una transición dañada se descarta sin modificar el último estado verificado.

`Supervisor(copia).initialize()` restaura el último estado verificable desde el JSON o el journal, aplica las transiciones pendientes y repara el JSON si hace falta. `resume()` concilia después el trabajo interrumpido. Comprueba las secuencias, hashes, cargos y estados de las tareas antes de reactivar escritores. Conserva los segmentos anteriores como histórico. Para una restauración parcial del journal hace falta un checkpoint completo y todas las transiciones siguientes. Un hueco en la cadena de hashes requiere recuperar el segmento íntegro.

## Migrar y restaurar reservas CP-SAT

Cada supervisor administra `state/solver_budget.json`. Los ledgers v1 con menos de 256 reservas conservan el formato JSON. Al sincronizar un ledger propio mayor se migra a v2 bajo su bloqueo. Los ledgers externos de fase que usan el mismo canal permanecen en su formato de origen. En un entorno con escritores v1 y v2, detén todos los escritores antes de migrar y actualízalos antes de reanudar.

En una copia sin escritores, el siguiente flujo migra explícitamente y exporta todos los campos v1, incluidos los identificadores, estados, cargos, reservas abiertas, denegaciones e historiales.

```sh
python -m fms.orchestration.solver_budget summary copia/state/solver_budget.json
python -m fms.orchestration.solver_budget migrate copia/state/solver_budget.json
python -m fms.orchestration.solver_budget export copia/state/solver_budget.json copia/solver_export_v1.json
```

El puntero v2 contiene el nombre de la base SQLite, el nombre del JSON original archivado y su SHA-256. Cada alta o liquidación actualiza la reserva y su saldo en una transacción SQLite. El migrador verifica la exportación completa antes de publicar el puntero. La exportación usa un destino nuevo. Utiliza la exportación para consumidores externos del JSON v1. Para una restauración v2 copia en conjunto el puntero, la base y el archivo legado con los nombres originales, con los escritores detenidos. Para restaurar un consumidor v1 desde el estado actualizado, coloca la exportación como `state/solver_budget.json` en otra copia aislada. El archivo legado contiene el estado de la migración y solo cubre las operaciones hasta ese instante.

Una interrupción durante la reserva puede dejar cargos conservadores. Los locks ordenan operaciones sobre ledgers anidados. La liquidación verifica todos los registros y permite completar con la misma medición una liquidación parcial. Recuperar una reserva abierta exige un recibo fiable de su medición. Un cargo abierto sobrevive a la restauración.

## Invocaciones y recibos

El runtime P10 requiere tarea y decisión registradas antes de crear la fixture, y el supervisor valida preparación local y presupuesto antes de cargar la invocación. Una clave repetida con el mismo resultado recupera el recibo. Ante incertidumbre, inspecciona el proceso y sus efectos y usa `Supervisor(copia).reconcile_invocation(clave, motivo)` para registrar la disposición. Un dueño vivo bloquea el abandono. Una invocación abandonada conserva su cargo y su clave queda consumida.

Los procesos de agentes reciben únicamente variables permitidas por su backend y el canal de presupuesto autorizado. Codex recibe las ubicaciones de la sesión local; los checks autorizados del supervisor reciben además `PYTHONPATH` y `VIRTUAL_ENV` cuando corresponda. La salida original, las solicitudes y los errores permanecen en el directorio privado de ejecución. Para compartir un recibo entrega `shareable_receipt.json` y su SHA-256 registrado en `invocations[clave].shareable_sha256`. El recibo lleva estado, cantidades de checks y digest del resultado o fallo. Se puede comparar ese digest con `result_sha256` o `failure_sha256` sin divulgar el contenido. Para cotejar el significado de un check se requiere acceso a sus originales.

Antes de activar un backend real, el supervisor revalida las evidencias aceptadas y las dependencias implícitas de fase y explícitas de tarea. Un ejecutor requiere una tarea decidida que admita ejecución o corrección. Un revisor requiere un informe de ejecución vigente con recibos íntegros. La revisión interna de la fixture P10 enlaza la etapa solicitada con el resultado durable del ejecutor de esa misma experiencia y con los archivos de trabajo verificados. El auditor final requiere P10 en revisión, dos rondas válidas y evidencia de ingeniería vigente. Una clave consumida recupera su resultado original incluso si la tarea ya pasó a otra etapa.
