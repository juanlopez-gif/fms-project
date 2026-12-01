# Especificación matemática y contrato físico

## 1. Alcance general y unidades

Formular una familia parametrizada de problemas flexible job shop con transporte y manipulación. General significa que las cardinalidades y compatibilidades son datos, no que todas las variantes de fabricación estén resueltas. Perfil base: lotes finitos, operaciones no preemptivas, máquinas unitarias, brazos unitarios, AMR de carga unitaria, rutas de proceso conocidas con máquinas alternativas. Permitir revisitas a una máquina. No incorporar ensamblajes de varias piezas, lotes de proceso, rework probabilístico, multicarga o recarga de baterías sin una extensión explícita y sus pruebas.

Tiempo entero t∈{0,…,H}, unidad Δ segundos/tick. Convertir duraciones mínimas mediante ceil(d/Δ), liberar trabajos no antes de ceil(release/Δ) y documentar redondeo de plazos si se activan. Conservar datos originales y convertidos. Intervalos semiabiertos [s,e). Justificar H y ampliarlo cuando sea razonable; una infactibilidad se refiere al horizonte, geometría, rutas candidatas y discretización usados.

## 2. Conjuntos y parámetros

- J: piezas; O_j=(o_j1,…,o_jn): operaciones ordenadas de j.
- M: máquinas; R: manipuladores; V: vehículos.
- B: buffers, incluyendo IN_m y OUT_m y, si existen, buffers globales de entrada/salida; K_b: capacidad.
- D: posiciones de acoplamiento; P: plazas de parking; cada plaza tiene huella y capacidad explícitas.
- L: posiciones candidatas de diseño; G_v=(N_v,E_v): grafo de movimiento derivado de geometría y perfil v.
- M_o: máquinas compatibles con o; p_om: procesamiento; release_j: disponibilidad.
- R_a: brazos compatibles con una acción de transferencia a, condicionado por layout, alcance, herramienta y carga.
- h_ar: duración de transferencia; σ_ab^r: reposicionamiento vacío del brazo entre dos acciones consecutivas, si se modela.
- τ_v(n,n'): duración de desplazamiento mínimo; trayectorias y recursos de conflicto cuando se activa el modelo espacial.
- Posiciones y disponibilidad inicial de vehículos/brazos, ocupaciones iniciales de buffers, calendarios opcionales.

El esquema debe distinguir capacidad física, compatibilidad y política. Un brazo no es compatible simplemente por proximidad euclídea si se conocen obstáculos o restricciones de poses. En el perfil geométrico simplificado declarar el alcance circular como aproximación, no como certificación cinemática de un brazo real.

## 3. Cadena de una pieza

Para cada operación o seleccionada en m:

AMR en destino → D_o: descarga AMR→IN_m → L_o: carga IN_m→máquina → P_o: proceso → U_o: retirada máquina→OUT_m → C_o: carga OUT_m→AMR → transporte a la siguiente operación o salida.

Antes de la primera operación hay carga de entrada C_source. Después de la última hay descarga final D_sink. Las acciones D y C ocupan simultáneamente brazo, vehículo y dock; L y U ocupan brazo y máquina. Si buffers compartidos exigen otros movimientos, estos deben representarse, no añadirse como retrasos invisibles.

Precedencias mínimas:

e(D_o) ≤ s(L_o), e(L_o) ≤ s(P_o), e(P_o) ≤ s(U_o), e(U_o) ≤ s(C_o).

Para transporte τ=(o,o'):

e(C_o) ≤ s(move_τ), e(move_τ) ≤ s(D_o').

Las esperas entre estos intervalos tienen ubicación explícita. En la versión temporal simplificada, s(D_o')≥e(C_o)+τ_v(origen,destino) es una relajación; no prueba una trayectoria ejecutable.

El perfil base exige pasar por buffers IN y OUT y K_b≥1 en buffers obligatorios. Capacidad cero se rechaza con diagnóstico claro hasta implementar transferencia directa como modo alternativo sincronizado. No representar transferencia directa con un intervalo de residencia de longitud cero: eso elimina restricciones físicas necesarias.

## 4. Asignación y proceso CP-SAT

Para cada o y m∈M_o, x_om∈{0,1}, Σ_m x_om=1. Crear intervalos opcionales de proceso I_om=[s_o,e_o), duración p_om, presencia x_om. Enlazar solo los intervalos presentes con las acciones y recursos de la alternativa seleccionada.

Transferencias, buffers, docks, brazos y extremos de transporte deben usar la misma alternativa. Puede utilizarse una variable de modo que combine (máquina, brazo, dock), o variables enlazadas con equivalencias explícitas. No basta una implicación en una sola dirección para garantizar activación coherente.

Separar proceso de ocupación de máquina:

Q_om=[s(L_o), e(U_o)), presente si x_om.

NoOverlap({Q_om : o compatible con m} ∪ indisponibilidades_m).

Esto mantiene ocupada la máquina después de procesar si no puede retirar la pieza. No usar únicamente I_om para la exclusión de máquinas. El brazo queda libre mientras la máquina procesa salvo requisito declarado de asistencia continua.

## 5. Manipulación y recursos simultáneos

Cada acción a selecciona exactamente un brazo compatible: Σ_r y_ar=presence_a. Crear intervalo opcional T_ar de duración h_ar y aplicar NoOverlap a todas las acciones del mismo brazo. Las acciones no presentes no deben reservar recursos.

Una transferencia puede pertenecer a varias restricciones de recursos simultáneamente: brazo+dock+AMR, o brazo+máquina. Sincronizar un mismo inicio/fin de acción, no tres acciones independientes.

Continuidad de pose del brazo: usar uno de dos perfiles documentados:

1. Cada transferencia empieza y termina en pose home segura, con tiempos medidos de retorno incluidos. No requiere setups entre acciones, pero es conservador.
2. Secuencia de acciones con arcos de sucesión y s_b≥e_a+σ_ab^r cuando a precede inmediatamente a b. Incluir pose inicial.

NoOverlap por sí solo no garantiza tiempo para reposicionar un brazo entre acciones.

## 6. Buffers y conservación

Convención conservadora de reserva:

W_IN,o=[s(D_o),e(L_o)); W_OUT,o=[s(U_o),e(C_o)).

La plaza se reserva al comenzar el depósito y se libera al acabar la retirada. Aplicar Cumulative a las ocupaciones presentes de cada buffer: Σ demanda_i·1[t∈W_i]≤K_b. Demanda=1 en el perfil unitario. Los intervalos abarcan espera y transferencia, no solo el tiempo de depósito. Reservas no equivalen a piezas duplicadas: el verificador debe distinguir recurso reservado y ubicación física de la pieza.

Las ocupaciones iniciales deben tener entradas trazables, continuidad y salida; no inventar buffers vacíos si la instancia declara piezas existentes. Si la extensión de estado inicial arbitrario no está implementada, rechazarla explícitamente.

Verificador: cada pieza está en exactamente un estado físico en cada instante: buffer, máquina, a bordo, brazo en transferencia o salida. Su secuencia de eventos no puede duplicar piezas, perderlas, transferirlas entre vehículos sin acción ni procesarlas antes de llegar. Usar orden de eventos consistente con [s,e), comprobando simultaneidad mediante procesamiento por lote de timestamp.

## 7. Vehículos: asignación y continuidad

Sea T el conjunto de misiones de transporte, incluyendo entrada y salida. z_τv∈{0,1}, Σ_v z_τv=presence_τ. Definir ocupación cargada K_τv=[s(C_origin),e(D_destination)), con presencia z_τv. Incluye carga, viaje, espera a bordo y descarga. Capacidad uno implica NoOverlap de estas ocupaciones por vehículo.

Esto es necesario pero NO suficiente. Para cada v, modelar una cadena de misiones con arcos q_αβv y un depósito ficticio 0. AddCircuit puede codificar una ruta abierta mediante retorno lógico al depósito; excluir temporalmente el arco de cierre, que NO representa un retorno físico gratuito. Si se exige retorno físico, añadir su misión y tiempo. Nodos no seleccionados deben llevar self-loop activo; depósito y vehículo ocioso requieren tratamiento explícito. Probar casos de cero, una y varias misiones.

Para arcos de sucesión reales:

q_αβv ⇒ s(C_β) ≥ e(D_α)+empty_travel_v(dest_α,orig_β).

Para primera misión: s(C_β)≥availability_v+travel(initial_v,orig_β).

Si origen/destino dependen de máquinas elegidas, seleccionar tiempos y trayectos coherentes por modo, elementos indexados o tablas permitidas. No utilizar una matriz fija desconectada de x_om.

En el modelo espacial representar también los viajes vacíos, los desplazamientos al parking, las esperas y la ocupación final. No existe teletransporte al terminar una misión.

## 8. Rutas, geometría y parkings

Separar dos niveles y declararlos en cada resultado:

A. TEMPORAL_RELAXATION: tiempos mínimos de viaje sin certificación de colisiones.
B. SPATIOTEMPORAL_VALIDATED: trayectorias y ocupaciones verificadas contra geometría y movimientos simultáneos.

Implementar para casos pequeños un modelo CP-SAT espacio-tiempo de referencia: variables de posición/estado de cada vehículo por tick, transiciones permitidas, espera donde proceda, duración de movimiento, estado de orientación si lo requiere el perfil, y presencia en docks durante servicio. Movimientos de duración >1 deben ocupar aristas/zonas durante toda su ejecución mediante estados de tránsito o intervalos; no saltar entre nodos sin ocupar el tramo.

Conflictos a evitar: mismo vértice, intercambio frontal, cruce de aristas geométricas, proximidad insuficiente durante movimiento, barrido en giros y ocupación por vehículos estacionados. Inflar obstáculos por huella+margen o usar geometría equivalente. La discretización debe justificarse; comprobar trayectorias interpoladas o volúmenes barridos independientemente, no solo posiciones en ticks.

Todas las esperas deben tener lugar: dock, parking o nodo habilitado. Parkings tienen capacidad y huella; no son buffers de piezas. No forzar a aparcar entre todas las misiones si existe continuidad factible. Mantener ocupación de vehículos ya terminados hasta el horizonte común de la validación o estacionarlos en estados finales no conflictivos. Los vehículos nunca usados también ocupan su posición inicial.

Para escalar, permitir descomposición scheduling→rutas→refinamiento. Cada iteración conserva asignaciones, conflictos y cortes. Un fallo de un planificador heurístico no prueba infactibilidad; un conflicto de una ruta concreta no autoriza prohibir todas las asignaciones equivalentes. Utilizar cortes válidos condicionados o etiquetar restricciones heurísticas. No declarar completitud u optimalidad global para este método sin prueba.

No usar penalización por choque: evitar colisiones es una restricción dura. Si ninguna trayectoria válida se encuentra dentro del presupuesto, no exportar un plan como ejecutable.

## 9. Objetivos y resultados

C_j=e(D_sink,j); Cmax=max_j C_j. Minimizar Cmax. Secundario: suma de tiempos de desplazamiento cargado y vacío, sin contar esperas como movimiento. Reportar además tiempo de espera, bloqueo de máquina, utilización, tiempo de cálculo y tasa de factibilidad.

Lexicografía: resolver objetivo primario. Si es OPTIMAL, fijar Cmax=Cmax* y minimizar el secundario. Si solo es FEASIBLE, se puede fijar el mejor Cmax hallado para mejorar ese incumbente, pero no afirmar óptimo lexicográfico. Alternativamente usar pesos solo con cotas probadas y sin overflow entero.

Guardar status CP-SAT, modelo/perfil, horizonte, objetivo, best_bound, wall_time, semilla, workers y gap definido. Cuando no hay incumbente, objetivo y gap son null. Conservar diferencias entre INFEASIBLE, MODEL_INVALID, UNKNOWN, FEASIBLE y OPTIMAL. La optimalidad se limita al modelo y discretización utilizados.

## 10. Layout como nivel exterior

Variables X_eℓ∈{0,1}, Σ_ℓ X_eℓ=1 para equipos móviles entre ensayos. Excluir solapamientos, falta de acceso, alcance imposible y caminos desconectados. Decidir explícitamente si buffers se mueven con la máquina o son candidatos independientes; implementar una opción base coherente antes de la extensión.

Para cada layout L y escenario ω, resolver/evaluar operación con presupuesto comparable. Seleccionar L minimizando una agregación declarada, por ejemplo media de Cmax en escenarios de diseño. Separar escenarios de evaluación. Una simulación fallida o infactible no puede tener coste cero ni confundirse con un timeout; registrar tasas y razones, y definir elegibilidad de layouts.

Fijar cantidades de máquinas, brazos, vehículos y capacidad total para comparaciones principales. Cambiar recursos es análisis de sensibilidad separado. Invalidar cachés cuando cambien geometría, alcance, perfil móvil o discretización.

El nivel exterior puede comenzar con enumeración de pocos candidatos y continuar con búsqueda local. Llamarlo método descompuesto o heurístico cuando corresponda. No denominarlo CP-SAT integrado exacto si no lo es.

## 11. Perturbaciones y ejecución

La visión actualiza estado observado; no toma decisiones por sí sola. Replanificación con estado inicial observado, acciones en curso congeladas o tratadas con una política física explícita, reservas conciliadas y timestamps. No alterar retrospectivamente el pasado. Retrasos pueden invalidar reservas futuras: el controlador debe detenerse de forma segura en simulación y reparar, sin afirmar garantía física universal.

Distinguir bloqueos temporales admisibles, deadlocks por espera circular y falta de eventos por error del simulador. Un timeout de ejecución no basta para diagnosticar deadlock. Registrar grafo de espera y recursos involucrados cuando sea posible.
