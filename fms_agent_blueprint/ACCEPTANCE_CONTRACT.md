# Contrato de aceptación verificable

## Estructura objetivo del repositorio

El ejecutor puede ajustar nombres con una decisión registrada, manteniendo separación funcional:

```text
src/fms/
  domain/          # entidades, unidades, schemas, compatibilidad
  scheduling/      # CP-SAT y exportación
  routing/         # grafos, espacio-tiempo, reservas
  layout/          # candidatos, validación, búsqueda exterior
  validation/      # comprobación independiente de planes
  simulation/      # eventos, estado, replay, perturbaciones
  visualization/   # Gantt, animación, métricas
  adapters/        # visión y hardware, implementaciones simuladas
  experiments/     # baselines, escenarios, métricas
  orchestration/   # supervisor y backend de agentes
  cli.py
tests/{unit,integration,adversarial,orchestration}/
instances/{tiny,regression,demo,benchmarks}/
prompts/
docs/{math,decisions,requirements}/
state/
artifacts/
```

Prohibir que `validation/` y `simulation/` importen `scheduling/model_builder`. Pueden compartir tipos y unidades, pero no utilizar las mismas funciones de restricciones como única fuente de verdad. Para las propiedades críticas, el checker debe implementar una comprobación alternativa simple.

## Contrato de instancia

JSON/YAML versionado con schema validado. Campos mínimos: instance_id, schema_version, time_unit, horizon, layout, obstacles, machines, arms, vehicles, buffers, docks, parking_slots, jobs, policies, solver_config, seeds. IDs únicos y referencias válidas.

Cada job contiene release y operaciones con alternativas (machine_id, duration). La geometría y la compatibilidad determinan transferencias factibles; no duplicar parámetros contradictorios sin validación. Cada vehículo tiene posición inicial, perfil geométrico/cinemático y capacidad soportada. Cada brazo tiene alcance/modelo compatible, pose inicial y tiempos de servicio o perfil home. Máquinas y buffers definen posiciones/huellas y enlaces. Configuración explicita semántica de reservas y entrega final.

Distinguir schema general de extensiones soportadas: si una instancia pide multicarga, buffer cero o estado inicial arbitrario aún no implementados, devolver UNSUPPORTED_FEATURE y explicación, no ignorar el campo.

## Contrato de solución

Un artefacto exportado incluye: instance_hash, code_snapshot, solver_version, schema_version, execution_profile, time_unit, horizon, status, objective, best_bound, gap, runtime, seeds, workers, assignments, actions, vehicle_sequences, trajectories, resource_reservations, terminal_states, validation_report.

Cada acción tiene ID, tipo, pieza, origen/destino, recursos, start/end y presencia elegida. La secuencia debe reconstruirse sin leer el modelo. En fases sin rutas, `execution_profile=TEMPORAL_RELAXATION` y no hay certificado de ejecutabilidad. Un plan completo solo recibe `SPATIOTEMPORAL_VALIDATED` después del checker y replay, no por la salida del solver.

## Instancias y pruebas mínimas

Crear fixtures pequeños legibles, con resultado esperado razonado, para:

1. Una pieza, una máquina, un vehículo, entrada y salida; tiempo final calculable a mano.
2. Dos operaciones compiten por máquina y un óptimo verificable por enumeración.
3. Máquinas alternativas con duraciones/ubicaciones distintas y compatibilidad de brazo restringida.
4. Dos máquinas comparten brazo; no existe manipulación simultánea.
5. OUT de capacidad uno causa bloqueo y prolonga ocupación de máquina.
6. Dos vehículos compiten por la última plaza de IN.
7. Dos misiones separadas temporalmente requieren un viaje vacío no nulo.
8. Vehículo sin misiones y vehículo con misión única; inicio/final físicamente ocupados.
9. Conflicto frontal, cruce perpendicular, movimiento diagonal y colisión entre ticks.
10. Parking ocupado bloquea un paso; planner debe desviar, esperar o declarar que no encontró plan.
11. Duraciones fraccionarias y fronteras de eventos simultáneos. Regresión de llegada: carga termina en 10, viaje origen→destino dura 5 y descarga dura 3; descarga no empieza antes de 15 ni termina antes de 18. Incluir tiempos asimétricos para detectar extremos invertidos.
12. Capacidad cero/multicarga no soportadas: rechazo explícito.
13. Demanda imposible por incompatibilidad frente a horizonte insuficiente; diagnósticos diferenciados.
14. UNKNOWN/MODEL_INVALID y falta de incumbente no se convierten en solución válida.
15. Replanificación después de retraso conserva pasado, pieza a bordo y tarea en curso.
16. Cambio de layout invalida tiempos/rutas/alcances cacheados.

Pruebas de mutación: partir de plan válido y corromper precedencia, duración, máquina, brazo, buffer, dock, viaje vacío, trayectoria, carga, posición inicial o descarga final. Cada corrupción debe ser detectada con acción/recurso/timestamp identificables.

Pruebas metamórficas: renombrar IDs conserva resultado; duplicar un recurso opcional idéntico o ampliar buffer no empeora el óptimo demostrado en instancias diminutas. No exigir monotonicidad de incumbentes heurísticos a tiempo fijo: pueden variar por búsqueda. No usar resultados no certificados como oráculo de optimalidad.

## Demostraciones y escalabilidad

- Tiny: casos de 1–3 piezas para enumeración exacta, sin forzar que todos los casos tengan ese tamaño.
- Demo funcional: 4 AMR, 3 máquinas, 2 brazos de proceso compartidos según alcance más entrada y salida; buffers finitos y rutas de varias operaciones.
- Demo ampliada objetivo: 8 AMR, 6 máquinas, 4 brazos de proceso más entrada/salida, buffers IN/OUT por máquina y parkings. Definir 12 piezas con secuencias variadas y geometría factible construida explícitamente. Usar método descompuesto si el monolítico no escala; no exigir probar óptimo para esta demo.
- Si la demo ampliada falla, reducir a un contraejemplo para diagnóstico y mejorar hasta cumplirla. No sustituir silenciosamente el entregable por la demo pequeña. Declarar límites medidos si el presupuesto externo impide terminar; estado no completed.
- Dos perfiles simulados de hardware para portabilidad; ambos con geometría y tiempos coherentes, rutas regeneradas y sin lógica por nombre comercial.

Antes de benchmarks fijar presets de presupuesto (tiny, ci, demo, benchmark) compatibles con la máquina disponible y documentarlos. Tests CI acotados; campañas largas separadas. Registrar tamaño, variables, restricciones, tiempo, memoria si disponible, status, cota y gap. Evitar cifras de velocidad/seguridad arbitrarias presentadas como medidas de Alvik.

## Comandos que debe implementar el repositorio

```bash
python -m fms.cli validate-instance --instance instances/demo/cell.yaml
python -m fms.cli solve --instance instances/demo/cell.yaml --out artifacts/demo
python -m fms.cli verify --instance instances/demo/cell.yaml --plan artifacts/demo/plan.json
python -m fms.cli simulate --instance instances/demo/cell.yaml --plan artifacts/demo/plan.json --out artifacts/demo/replay
python -m fms.cli visualize --trace artifacts/demo/replay/trace.json --out artifacts/demo/view.html
python -m fms.cli optimize-layout --config experiments/layout.yaml --out artifacts/layout
python -m fms.cli benchmark --config experiments/comparison.yaml --out artifacts/benchmarks
python -m fms.cli orchestrate --config orchestration.yaml --resume
python -m fms.cli acceptance --out artifacts/acceptance
```

Son interfaces objetivo a implementar, no comandos existentes en este paquete. Códigos de salida no cero para error de schema, plan inválido y aceptación fallida. No confundir un solve sin solución con un crash; usar resultados estructurados y códigos documentados.

## Condición exacta de terminación

`completed` requiere simultáneamente:

1. P0–P10 accepted con evidencias del snapshot correspondiente y dependencias válidas.
2. Matriz de requisitos obligatorios sin pendientes, simulados mediante stubs o saltados sin justificación de alcance.
3. Instalación limpia, pruebas obligatorias y comandos de aceptación ejecutados con éxito.
4. Demos funcional y ampliada con planes válidos, replay sin violaciones y visualización derivada de trazas.
5. Experimentos reproducibles y portabilidad simulada completados, aunque no demuestren superioridad.
6. Supervisor real verificable con backend operativo invocable por él: tareas a agentes en sesiones independientes, persistencia/reanudación y checks contra falso éxito. Ejecutar un ciclo real con hallazgo, corrección y revisión posterior; coordinación manual o adaptador sin conexión no satisfacen este requisito. Replay de backend solo cuenta como prueba del supervisor, no como ejecución real de agentes.
7. Dos rondas finales independientes limpias sobre snapshot congelado; sin hallazgos críticos/altos ni incumplimientos obligatorios abiertos.
8. Informe final que enumera resultados, comandos, hashes, límites, funciones no soportadas y distinción entre simulación y hardware real.

Los cambios posteriores invalidan la evidencia afectada. El supervisor debe calcular esta condición a partir de registros validados. Un agente no puede escribir `completed=true` para evitar verificaciones.

## Informe científico mínimo

Incluir definición del problema, supuestos, ecuaciones, algoritmo, arquitectura, complejidad observada, baselines, métricas, escenarios de diseño/evaluación, resultados negativos y amenazas a validez. Separar cumplimiento de ingeniería de éxito de la hipótesis científica. No afirmar novedad ni aceptación de paper sin investigación y evaluación correspondientes.
