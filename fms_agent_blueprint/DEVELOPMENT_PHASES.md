# Fases de desarrollo con puertas de aceptación

Cada fase sigue el bucle de AGENTS.md. Las pruebas indicadas son obligatorias y deben completarse con dos rondas de revisión independiente del snapshot final. Conservar resultados y costes; no avanzar con un error que invalide la base matemática.

## P0 — Contrato, repositorio y supervisor mínimo

Crear estructura Python, entorno fijado, CLI, CI, schemas, decisiones y matriz de trazabilidad. Implementar máquina de estados mínima del supervisor y backend de agente o integración con el runtime anfitrión. Establecer comandos de instalación/pruebas y perfiles de recursos. Definir semántica de transferencias, buffers, fin de lote y unidades.

Aceptación: instalar en entorno limpio; esquema rechaza datos incoherentes; tarea real recorre plan→ejecución→revisión→aceptación; fallo y reanudación preservan tarea; no hay secretos ni aprobaciones ficticias.

## P1 — Job shop CP-SAT de referencia

Máquinas alternativas, precedencias, releases, procesamiento, calendarios opcionales y makespan. Sin transporte aún; exportar claramente perfil simplificado. Usar intervalos opcionales y exclusión por máquina. Crear ejemplos mínimos con solución manual y enumerador independiente para instancias diminutas.

Aceptación: al menos un óptimo comprobado por enumeración; selección de alternativa coherente; pruebas de casos infeasibles y timeout; exportación distingue estado, cota y objetivo; renombrar IDs conserva resultado.

## P2 — Brazos, buffers y cadena física

Añadir carga/descarga de entrada/salida, IN→máquina, máquina→OUT, brazos compartidos y ocupación extendida de máquinas. Implementar reservas finitas y perfil de brazo con retorno home. El transporte entre docks puede ser un recurso abstracto temporal en esta fase, etiquetado.

Aceptación: OUT lleno bloquea máquina; brazo compartido no ejecuta dos acciones; dos depósitos no ocupan la última plaza a la vez; ninguna pieza desaparece; transferencias incluyen todos los recursos. Rechazar buffer cero no soportado.

## P3 — Flota temporal y secuencias

Asignar misiones a vehículos, modelar posición inicial, continuidad, viajes vacíos, carga, descarga y esperas a bordo. Crear cadenas de misiones con formulación validada. Incluir docks unitarios y estados finales. No afirmar aún ausencia de colisiones.

Aceptación: detectar teletransporte; vehículo sin misiones conserva posición; misión única no produce ciclos temporales imposibles; incompatibilidad de carga rechazada; makespan incluye descarga final. Comparación pequeña con enumeración y schedule manual.

## P4 — Simulador y validador independientes

Construir motor de eventos discretos con estado de piezas, brazos, vehículos, máquinas y buffers. El simulador recibe instancia+plan exportado; no importa el constructor CP-SAT. Permitir replay estricto y ejecución de políticas locales. Emitir traza, métricas, Gantt y estados inspeccionables.

Aceptación: replay determinista coincide con tiempos y makespan del plan; validador detecta corrupción intencional de cada familia temporal; simulación no fuerza acciones imposibles solo porque figuren en el plan. Diagnóstico reproducible de bloqueo y recurso culpable.

## P5 — Geometría y movimiento

Definir obstáculos, huellas, docks, parkings, orientaciones y perfiles móviles. Generar grafos desde espacio libre. Implementar reproducción espacial y detector de colisiones por barridos/interpolación con tolerancias documentadas. Mostrar una animación 2D local con pausa, reloj y estado de piezas; exportar HTML autocontenido o formato reproducible equivalente, además de PNG/Gantt.

Aceptación: detecta choques entre ticks, intercambio frontal, cruces geométricos y estacionado que bloquea paso; obstáculos y giro respetados; rutas imposibles reportadas. La animación reproduce la traza real, no movimientos decorativos interpolados que oculten esperas.

## P6 — Scheduling y rutas coordinados

Implementar modelo espacio-tiempo CP-SAT de referencia para casos pequeños, acoplado con servicios. Añadir modo descompuesto para casos mayores con reservas, conflictos, refinamiento y presupuesto. Incluir todos los movimientos vacíos y ocupación de vehículos parados hasta horizonte común.

Aceptación: referencia pequeña verificada por enumeración o comparación exhaustiva acotada; ningún plan etiquetado ejecutable falla replay geométrico; refinamiento no elimina soluciones mediante cortes injustificados; timeout del ruteador no se informa como prueba de infactibilidad. Conflictos reparados quedan registrados.

## P7 — Optimización de layout

Generar posiciones candidatas de máquinas, brazos y parkings; buffers asociados a máquinas como perfil base. Validar huellas, alcance y conectividad. Evaluador operativo llama al pipeline anterior. Enumerar caso pequeño y luego implementar búsqueda local con cache versionada. Separar diseño y evaluación fuera de muestra.

Aceptación: encuentra el mejor candidato enumerado en un caso pequeño; modificación de layout invalida cache; cantidades/capacidades constantes; layouts inviables se descartan con razones; resultados no se etiquetan óptimos globales sin certificado. Registrar presupuesto equivalente de comparaciones.

## P8 — Baselines y experimentos

Implementar: layout por distancia+despacho local; mismo layout+scheduling coordinado; método con layout evaluado operacionalmente. Reglas locales incluyen vehículo factible más cercano y mayor espera; no utilizar IDF multicarga si los vehículos son unitarios.

Las ablaciones mantienen recursos: parking fijo frente a optimizado; admisión local a buffer frente a reservas; despacho local de brazos frente a coordinado; diseño sin congestión frente a diseño con tráfico. Aumentar brazos o buffers es sensibilidad separada.

Generar escenarios con variaciones en número de vehículos, piezas, mezcla, capacidades y proporción transporte/proceso. Usar seeds emparejadas, ejecuciones repetidas cuando haya aleatoriedad, intervalos de incertidumbre y registro de timeouts/fallos. No ocultar escenarios donde no hay mejora. No exigir que el método gane para aceptar la implementación: exigir evaluación correcta y análisis de resultados.

Aceptación: script reproduce tablas, gráficas y datos fuente; mismos recursos y seguridad; evaluación fuera de muestra; casos pequeños con óptimos/cotas y casos mayores con presupuesto; artefactos trazables al commit, configuración y seed.

## P9 — Perturbaciones y portabilidad simulada

Introducir retrasos de proceso, manipulación y observación mediante distribución configurable. Replanificar desde estado observado, conservando acciones iniciadas y continuidad. Interfaces de visión/hardware con timestamps, órdenes, confirmación, errores e idempotencia. Probar dos perfiles móviles con diferente huella/velocidad/giro sin modificar algoritmo ni tener condicionales por marca.

Aceptación: retraso no cambia historia; no duplicación de comandos ni piezas; fallo tiene estado seguro en simulación; replanificación conserva ocupaciones; ambos perfiles completan escenarios compatibles y rechazan los incompatibles. Etiquetar resultados como simulados.

## P10 — Automatización completa y auditoría final

Endurecer el supervisor: persistencia, locks, presupuesto, reanudación, informes, integración secuencial y revisión por hash. Documentar proveedor configurado y comandos. Ejecutar desde entorno limpio toda la demostración de célula, validación, baselines y pipeline de aceptación. Auditor final nuevo revisa el snapshot congelado.

Aceptación: contrato global de ACCEPTANCE_CONTRACT.md satisfecho; dos rondas finales limpias; cero hallazgos obligatorios abiertos; comandos reproducibles; límites y extensiones no implementadas explícitos. Generar informe final, manifiesto y estado completed comprobado por código.

## Alcance posterior, no requisito para cerrar el software base

Hardware real con autorización; multicarga; ensamblajes; buffers cero y entregas directas; baterías; layouts físicamente reconfigurados durante un lote; garantías robustas ante incertidumbre; planificación cinemática completa de brazos; garantías de completitud para búsqueda descompuesta. Estas extensiones no pueden utilizarse para alargar indefinidamente el contrato base ni afirmarse ya resueltas.
