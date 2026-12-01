# Paquete de arranque: FMS CP-SAT y simulación

Este paquete es una especificación ejecutable por agentes, no un optimizador ya implementado. Copiar su contenido a la raíz del nuevo repositorio y usar `MASTER_PROMPT.md` como instrucción inicial. El agente debe construir el software, el orquestador y las evidencias siguiendo los demás documentos.

## Contenido y orden de lectura

1. `MASTER_PROMPT.md`: misión y orden de ejecución.
2. `AGENTS.md`: roles, bucle de desarrollo y verificación independiente.
3. `MATHEMATICAL_SPEC.md`: contrato matemático y semántica física.
4. `DEVELOPMENT_PHASES.md`: fases, entregables y puertas de aceptación.
5. `ACCEPTANCE_CONTRACT.md`: artefactos, pruebas y criterio de terminación.

No se necesita elegir primero un modelo de lenguaje o proveedor. El orquestador debe exponer un adaptador de agente y un modo de reproducción local; la ejecución real necesitará el proveedor o runtime de agentes autorizado en el entorno. No fabricar revisiones independientes si ese runtime no está disponible.

## Instrucción de arranque abreviada

> Lee MASTER_PROMPT.md y los documentos que referencia. Construye el repositorio por fases mediante el bucle de agentes especificado en AGENTS.md. No te limites a entregar un plan. Implementa, ejecuta, verifica, corrige y conserva evidencias hasta satisfacer el contrato de aceptación. Empieza por inspeccionar el repositorio y registrar el estado de P0. No declares terminación mientras haya requisitos obligatorios pendientes.

## Alcance y límites

- Caso general parametrizable: números arbitrarios de piezas, operaciones, máquinas, brazos, vehículos y buffers dentro de la escala computacional medida.
- Primer perfil físico: una pieza por vehículo y una pieza por brazo; máquinas de capacidad uno; operaciones no interrumpibles. No se afirma soporte de capacidades arbitrarias no implementadas.
- Layout fijo para validar primero la operación; optimización de posiciones candidatas en fases posteriores.
- Simulación física simplificada de robots móviles y simulación de eventos discretos, con un verificador separado.
- Adaptadores de hardware, visión y control preparados y probados con dobles de prueba. Sin robots conectados no se puede declarar validación física real.
- Autonomía persistente con checkpoints. Un prompt no elimina límites de contexto, credenciales, cuota o duración del runtime. El supervisor debe reanudar el trabajo y registrar cualquier bloqueo externo sin convertirlo en éxito.

## Referencias técnicas de implementación

Verificar la API contra la versión instalada y fijarla en el archivo de dependencias:

- https://developers.google.com/optimization/scheduling/job_shop
- https://developers.google.com/optimization/cp/cp_solver
- https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model
- https://github.com/google/or-tools/blob/stable/ortools/sat/docs/scheduling.md

Estas referencias respaldan las herramientas CP-SAT; no demuestran la novedad científica del proyecto. Esta se evaluará en una revisión bibliográfica separada.
