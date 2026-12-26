# INVARIANTS — fms_project

Solo propiedades fundamentales que el código pretende garantizar. Objetivos futuros van al ROADMAP.
Estado según la auditoría del 2-dic-2026 (lectura de código y tests que pasan); **no** comprobado de nuevo
en esta entrega. `implemented+verified` = hay validador/test independiente; `partial` = implementado con un
hueco conocido (ID de hallazgo); `target` = objetivo de una fase, hoy no garantizado.

| ID | Propiedad | Estado | Alcance | Evidencia / hueco |
|---|---|---|---|---|
| INV-001 | PRECEDENCE — una operación no empieza antes de que termine su predecesora requerida | implemented+verified | planes de todos los perfiles | `validation/jobshop.py`, `validation/handling.py`, tests de mutación |
| INV-002 | MACHINE EXCLUSIVITY — una máquina no procesa operaciones incompatibles a la vez | implemented+verified | planes | validadores + `NoOverlap`; mutación de máquina |
| INV-003 | HANDLING RESOURCE EXCLUSIVITY — un brazo no ejecuta acciones incompatibles a la vez | implemented+verified | planes | `validation/handling.py`; mutación de brazo |
| INV-004 | AMR CAPACITY — un AMR no lleva más carga que su capacidad declarada | implemented+verified (capacidad 1) | carga unitaria | `validation/fleet.py`; capacidad > 1 no representable |
| INV-005 | UNIQUE PART LOCATION — una pieza no está en dos ubicaciones incompatibles | implemented+verified | motor de eventos | `simulation/engine.py` transaccional con retroceso |
| INV-006 | COLLISION SAFETY — dos vehículos no ocupan configuraciones incompatibles según el modelo geométrico activo | implemented+verified (modelo de disco) | planes espaciales | `validation/spatial.py` analítico continuo; sin aceleración ni error de localización |
| INV-007 | EXECUTABLE REQUIRES INDEPENDENT VALIDATION — ningún plan es executable sin el validador independiente | implemented+verified | bundle espacial | replay antes de `executable`; etiquetas de `plan.json` inconsistentes (P-15) |
| INV-008 | REPLAY CONSISTENCY — un plan validado se reproduce y alcanza el estado final declarado | partial | modo espacial | el motor acepta cualquier duración de movimiento en modo espacial (P-14) |
| INV-009 | REPLANNING PAST IMMUTABILITY — replanificar no modifica acciones completadas | target (P13) | replanificación | hoy no existe replanificación del scheduler (P-06) |
| INV-010 | RUNNING WORK PRESERVATION — una acción iniciada se preserva según la semántica declarada | target (P13) | replanificación | ídem |
| INV-011 | STATUS HONESTY — FEASIBLE, OPTIMAL, INFEASIBLE, UNKNOWN, MODEL_INVALID, UNSUPPORTED no se reinterpretan | partial | solver y salidas | sin heurística etiquetada OPTIMAL; pero `best_bound: 0.0` impreso, `solver_invoked=false` falso, INFEASIBLE→UNKNOWN (P-15, P-20) |
| INV-012 | EXPERIMENT TRACEABILITY — todo resultado científico aceptado se asocia a commit, config, instancia, semilla y versión de solver/dependencias | target (P12/P14) | campañas | conductores sin versionar (P-11); tiempos dentro del hash (P-13) |
| INV-013 | ARM SEPARATION — para toda pareja de brazos, distancia entre bases ≥ alcance_a + alcance_b + `spatial_config.tolerance` (sin épsilon; incluye R_source/R_sink) | implemented+verified | instancias y planes | D-05; `src/fms/validation/arm_separation.py` (`check_arm_separation`); bloqueante en el validador independiente de planes (P14-T00j): `spatial_replay` (`simulation/spatial_replay.py`), `verify_bundle` (`simulation/spacetime_replay.py`) y `verify_execution` (`validation/perturbations.py`) dan executable=false con diagnostic ARM_SEPARATION por pareja; `fms validate-instance` rechaza la instancia; tests de mutación `tests/unit/test_arm_separation_plan.py` |
| INV-014 | COMPARISON HONESTY — el veredicto A/B nunca dice PROVEN_* sin la desigualdad estricta que exige la tabla (PROVEN_BETTER: UB_B < LB_A; PROVEN_NOT_BETTER: LB_B ≥ UB_A), sin ambos planes con validación independiente (validated, SPATIOTEMPORAL_VALIDATED), sin cota certificada BOUND del mismo alcance (instancia propia y objetivo last_delivery_ticks) o con pedidos/modelos distintos o desconocidos (order_hash/model_hash); en esos casos es NOT_COMPARABLE y dice qué falta | implemented+verified | `fms compare` (comparison.json schema 2) | P16-T04; función pura `src/fms/layout/verdict.py` (`verdict`), textos en `src/fms/editor/strings.py`; test exhaustivo de intervalos, empates, cotas ausentes y los 8 códigos `tests/unit/test_verdict.py` |
