# ADR 0007 — P3 flota temporal sobre núcleo físico compartido

Decisor /root/continuation_coordinator, decisión P3-DECISION-001, tarea
P3-temporal-fleet iniciada después de P2 accepted en snapshot
89db14f601538985ee46ecc8be000d88a52a8c898dfc5a0096ff36792add4652.
Implementa la propuesta artifacts/p3/planner_notes.md, pendiente de revisión.

Se elige proveedor de transporte sobre handling_model.build_model(fleet=True).
El núcleo conserva acciones, alternativas, brazos, reservas IN/OUT, máquina y
calendario. El proveedor P3 no construye intervalos de transporte ni reservas de
portador/dock P2; su matriz abstracta no restringe la flota. P1/P2 siguen invocables.

fleet_transport contiene mínimos dirigidos por vehículo, modo loaded/empty y
extremos tipados dock/parking/initial. Initial identifica la posición del vehículo,
no otra coordenada duplicada. Falta de entrada requerida y referencias ambiguas
son errores de entrada; clases de carga incompatibles producen diagnóstico de
infactibilidad NO_COMPATIBLE_VEHICLE. Un vehículo incompatible ocioso no necesita
filas de viaje. Duraciones distintas de cero entre posiciones iguales y cero
entre posiciones distintas se rechazan como incoherencias del perfil temporal.

AddCircuit incluye self-loops de misiones no asignadas y depósito idle iff ninguna
misión. El arco final a depósito es lógico, sin viaje ni desigualdad de retorno.
Cada arco inicial/intermisión genera EMPTY_MOVE con duración exacta y localización.
La flota espera solo en posición inicial, dock de servicio o parking final.
No se modelan desvíos/parkings entre misiones en este perfil temporal. Una estancia
vacía comienza al llegar y termina al partir, extendiendo servicios P2 sin doble
reserva; terminales e idle ocupan hasta H. Si initial coincide con dock/parking,
initial_location_ref es obligatorio y validado contra coordenadas. Parking final
es opcional por vehículo; si se elige terminal_parking_id se realiza viaje físico
vacío y se reserva la plaza hasta H. No se exige parking entre misiones.

Dos pasadas CP-SAT instrumentadas por leases: Cmax de descarga final, luego
movimiento con Cmax fijado. Solo dos OPTIMAL certifican lexicografía; primary
status/cota se conservan incluso si secundaria no obtiene incumbente. El objetivo
primario no incluye parking posterior, pero el horizonte sí debe permitirlo y
el movimiento secundario sí cuenta ese viaje. No existe certificado espacial.

El checker reutiliza únicamente reconstrucción física pura de P2, con ubicaciones
vehiculares y sin leer matriz abstracta. Reconstruye continuidad y ocupación desde
exportación tipada, sin importar scheduler ni OR-Tools. El enumerador independiente
limita explícitamente su alcance a una pieza/un vehículo, enumera alternativas,
brazos e inicios enteros con poda por incumbente; max_nodes agotado nunca certifica.
Las pruebas integradas de varias piezas/vehículos complementan este oráculo.
