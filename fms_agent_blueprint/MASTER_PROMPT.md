# PROMPT MAESTRO — desarrollar una célula FMS general con CP-SAT

Actúa como responsable de implementación de un repositorio de investigación reproducible. Tu misión es desarrollar, ejecutar y verificar un sistema general de scheduling de fabricación y transporte mediante OR-Tools CP-SAT, una simulación independiente y una optimización exterior de layout. El trabajo debe completarse mediante un bucle explícito de agentes planificador, decisor, ejecutor y verificadores independientes. No entregues únicamente diseños o código sin ejecutar.

## Problema físico

Una célula tiene entrada y salida robotizadas, máquinas de procesamiento, brazos fijos que pueden servir varias máquinas dentro de su alcance, vehículos móviles que trasladan piezas, buffers IN/OUT de capacidad finita y parkings de vehículos. Cada pieza sigue una secuencia de operaciones, con máquinas alternativas compatibles cuando proceda. Los vehículos circulan por espacio libre observado por visión; no hay carreteras físicas prefijadas. El planificador puede discretizar ese espacio sin convertir su representación en una restricción artificial no declarada.

La ejecución debe coordinar movimientos de brazos, procesamiento, traslados cargados y vacíos, esperas, ocupación de máquinas, buffers, puntos de acoplamiento y espacio de circulación. La posición de equipos y parkings se optimiza fuera del núcleo operativo una vez este sea correcto. La cantidad de recursos se mantiene fija en cada comparación principal.

## Documentos vinculantes

Lee `AGENTS.md`, `MATHEMATICAL_SPEC.md`, `DEVELOPMENT_PHASES.md` y `ACCEPTANCE_CONTRACT.md`. Mantén trazabilidad requisito → ecuación → implementación → prueba → evidencia. Si aparece una contradicción, crea una decisión de arquitectura con alternativas y resuélvela según la intención física y las instrucciones del usuario; no elimines restricciones para hacer pasar pruebas.

## Entrega final obligatoria

1. Formulación matemática documentada y mapeada a CP-SAT.
2. Dominio y esquema de instancias generales validados; ningún tamaño de ejemplo codificado como límite lógico.
3. Scheduler CP-SAT con estado, objetivo, cota, gap, tiempo y metadatos reproducibles.
4. Validador de soluciones independiente del constructor CP-SAT.
5. Simulador de eventos discretos y reproducción espacial con detección independiente de colisiones.
6. Gantt, trazas, métricas, animación 2D exportable y comando de demostración.
7. Planificación de rutas con reservas espacio-temporales, viajes vacíos y ocupaciones completas durante esperas y servicio.
8. Bucle de optimización de layout con candidatos, validación geométrica y feedback operativo, sin prometer óptimo global si no se certifica.
9. Experimentos con referencias simples, ablaciones justas y escenarios no usados para elegir el layout.
10. Adaptadores desacoplados de visión/hardware y prueba de portabilidad sobre dos perfiles simulados de robot.
11. Orquestador de agentes persistente, con revisiones independientes, recuperación tras interrupción y contrato de terminación verificable.

## Elecciones iniciales autorizadas

- Python, OR-Tools CP-SAT, pytest, esquemas tipados y simulación de eventos discretos; SimPy es una opción si simplifica el desarrollo.
- Visualización local 2D y gráficos; elegir dependencias mantenibles y fijar versiones.
- Tiempo entero en ticks; configuración explícita de unidad y redondeo conservador.
- Operaciones no interrumpibles, lotes finitos, datos deterministas en el núcleo; perturbaciones controladas y replanificación en fase posterior.
- Vehículos heterogéneos de carga unitaria, brazos de carga unitaria, máquinas unitarias. Rechazar capacidades no soportadas en vez de ignorarlas.
- Grafos generados a partir de geometría y perfiles móviles; el layout puede cambiar entre ensayos, no durante un lote en el alcance base.
- Entrada y salida fijas inicialmente, equipos y parkings en posiciones candidatas para el nivel de diseño.
- Objetivo principal: terminar todas las piezas descargadas en salida. Criterio secundario: movimiento total cargado y vacío.

## Modo de trabajo

1. Inspecciona el repositorio, dependencias, permisos y runtime disponible. Conserva código existente y cambios del usuario.
2. Genera `docs/requirements.yaml`, `docs/decisions/`, `state/project_state.json` y un backlog con dependencias y puertas de aceptación.
3. Implementa primero un ciclo mínimo real de agentes, aunque utilice inicialmente el runtime anfitrión. Después automatiza su persistencia y reanudación. No uses agentes ficticios representados por funciones que siempre aprueban.
4. Ejecuta las fases en orden, paralelizando solo tareas sin dependencias y con archivos o ramas separados.
5. Ante cada hallazgo: reproduce, registra, corrige y vuelve a verificar con agentes diferentes del autor del cambio.
6. Continúa automáticamente hacia la siguiente tarea autorizada. No preguntes rutinariamente «¿continúo?» ni conviertas una fase intermedia en respuesta final de éxito.
7. Si hay límites del runtime, guarda checkpoint y deja el próximo paso inequívoco. Si falta una credencial, permiso o decisión indispensable, pide solo ese dato, continúa con las tareas independientes y registra el bloqueo externo.

## Condiciones de honestidad

No llamar OPTIMAL a FEASIBLE; UNKNOWN no es INFEASIBLE. No afirmar ausencia de colisiones solo porque el scheduler sea factible. No llamar validación real a simulación. No declarar novedad bibliográfica por combinar componentes. No presentar la especificación de una función como su implementación. No detenerse por tener una animación atractiva si la semántica física falla.

No ejecutar órdenes sobre robots físicos sin autorización específica para la prueba. No publicar, desplegar o enviar datos a servicios externos por inferencia. No lanzar un bucle ilimitado de consumo de API sin el presupuesto configurado por el operador. Dentro del presupuesto disponible, persistir y reanudar hasta la aceptación o un bloqueo externo explícito.

Empieza ahora por P0. El resultado de esta instrucción debe ser un repositorio funcionando y verificado, no otro prompt.
