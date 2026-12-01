# ADR 0003 — P1: referencia de procesamiento y oráculo independiente

Decisor /root, planificador /root/planner. P0 aceptada en snapshot
35330ebd00d521146695c79671d238bda813fef0466f79791d601811a7007113.
Se registró begin(P1-reference-jobshop) antes de estos cambios.

P1 implementa la relajación de procesamiento prevista en DEVELOPMENT_PHASES.
execution_profile=TEMPORAL_RELAXATION y model_profile=PROCESSING_ONLY. El objetivo
es fin del último proceso, NO la terminación física del lote descargado. Brazos,
buffers, transporte y docks aún no son restricciones del solver P1. Sus campos
se validan como dominio pero no se declaran físicamente satisfechos.

El modelo selecciona exactamente una alternativa por operación con intervalos
opcionales, precedencias de job, releases, exclusión por máquina y calendarios.
Ventanas de indisponibilidad se interpretan como unión; ventanas solapadas no
crean una incompatibilidad artificial entre intervalos fijos.

Oráculo tiny: enumerar alternativas e inicios enteros con poda directa. Cada
rama sigue precedencias de jobs; verifica solapamientos mediante comparaciones
simples, sin importar el constructor ni consultar CP-SAT. Si se agota el
presupuesto, exhaustive=false y NO se usa el resultado como óptimo demostrado.
El scheduler no tiene un límite de tamaño copiado de un ejemplo. Alternativa
rechazada inicialmente: enumerar órdenes por máquina, que requiere más prueba
de completitud frente a calendarios/ciclos y no es necesaria para tiny.

Los hashes globales invalidan conservadoramente P0 tras estos cambios. Antes de
aceptar P1 se revalidará P0 sobre el mismo snapshot final; revisores independientes
pueden evaluar ambos alcances con informes separados por tarea y dos rondas
nuevas. Las aprobaciones anteriores se conservan como historia, no se reutilizan
para código modificado. No se relaja ninguna puerta.
