# P3: formulación y trazabilidad temporal

Para cada misión t y vehículo compatible v: Σ_v z_tv=1. K_tv=[s(C_t),e(D_t))
es opcional en z_tv y NoOverlap por vehículo. La misma identidad figura en C,
MOVE, D y estado a bordo, incluyendo espera. Los extremos son los docks de las
alternativas x de máquina; duración cargada se impone por conjunción z_tv ∧ x_origen
∧ x_destino. No se reutiliza la matriz abstracta P2.

Por vehículo AddCircuit sobre {0}∪T: self-loop(t)=¬z_tv; self-loop(0)=idle_v;
idle_v ⇔ Σ_t z_tv=0. Arcos reales implican selección de sus extremos. Así, todas
las misiones seleccionadas pertenecen a una cadena única. El cierre t→0 no es
movimiento físico y no recibe desigualdad temporal. Tests parametrizados incluyen
cero, una y varias misiones independientemente de la cadena completa de una pieza.

Para primera misión t: depart_initial≥ceil(availability_v/Δ),
arrive_t=depart_initial+ceil(empty_v(initial,origin_t)/Δ), arrive_t≤s(C_t).
Para sucesión t→u: depart_t≥e(D_t),
arrive_u=depart_t+ceil(empty_v(dest_t,origin_u)/Δ), arrive_u≤s(C_u).
Para MOVE cargado e(M)=s(M)+ceil(loaded_v(origin,dest)/Δ),
e(C)≤s(M) y e(M)≤s(D). Todos los intervalos están dentro [0,H].

Estancias dock: [arrive_t,s(M_t)) y [e(M_t),depart_t). Initial reserva desde cero
hasta primera salida; idle reserva [0,H). Última misión sin parking fija depart=H.
Con parking: llegada=depart+empty(dest,parking), plaza [llegada,H). NoOverlap de
cada dock/plaza incluye esperas, servicio y estados finales de todos los vehículos.
El exportador divide estancias en servicios/WAIT y el checker fusiona estancias
adyacentes para contrastar reservas, sin fusionar solapamientos.

Cmax=max_j e(D_sink,j). Segunda pasada fija Cmax incumbente y minimiza suma de
loaded+empty, incluido parking, excluido WAIT. Se guardan ambas cotas, estados,
tiempos y allowances efectivos; lexicographic_optimal requiere dos OPTIMAL.
Cmax certificado es óptimo solo del modelo temporal; nunca certifica rutas.

Implementación: domain/{schemas,fleet_solution}, scheduling/{handling_model,
fleet_model}. Verificación alternativa: validation/{handling,fleet}; oráculo
validation/fleet_enumeration. Pruebas tests/unit/test_fleet.py: manual 19 ticks,
movimiento 8 (initial3+loaded2+empty0+loaded3), disponibilidad inicial 2; calendario,
clases, alternativas, vacío dirigido, idle, parking, dock terminal, IN con dos
vehículos, corruptelas y IDs arbitrarios. El fixture se descarga a 19:
WAIT0..2, EMPTY2..5, C5..6, MOVE6..8, D8..9, L9..10, PROCESS10..13,
U13..14, C14..15, MOVE15..18, D_sink18..19. Entre misiones hay empty d1→d1=0.
Los tiempos de espera pueden variar entre soluciones igualmente óptimas.

MATH-085/087/091/093/095 y PHASE-025/027 se implementan aquí. MATH-030/040
mantienen semántica heredada P2. MATH-118/120/122 corresponden a objetivo y
honestidad de resultados. MATH-097 espacial permanece pendiente P5/P6.

Corrección de revisión B1: cada pasada exporta gap aritmético y valida estado,
incumbente, bound y allowance. OPTIMAL requiere igualdad absoluta de cota y
objetivo (no basta un gap relativo pequeño). UNKNOWN secundaria no puede informar
cota superior al movimiento de la solución primaria retenida. Metadatos primarios,
suma de runtimes y objetivo secundario se enlazan al resultado; estas comprobaciones
rechazan contradicciones, no constituyen prueba independiente de optimalidad.
Diferencias de reservas se reportan individualmente con recurso, vehículo, misión,
intervalo y acción/timeline cuando existe. Coberturas de terminales, secuencias y
timeline indican vehículo y timestamp, también para registros ausentes o extra.
Regresiones: tests/adversarial/test_fleet_metadata_diagnostics.py.

Corrección A3-P3-TERMINAL-PARKING-HORIZON: además de NoOverlap en [0,H),
para cada dock/plaza r se impone Σ_v 1[terminal_v=r]≤capacity_r en el estado
terminal H. Los literales provienen de idle, cierre lógico de misión condicionado
por alternativa de destino, o parking seleccionado. Esta restricción no depende
de duración de la estancia: llegada exactamente H ocupa físicamente el recurso.
No se añade un tick artificial ni se prohíbe llegar a H cuando queda libre.
El checker cuenta independientemente terminales reconstruidos por vehículo desde
initial/secuencia/destino final, además de contrastar terminal_states y timeline.
Regresión original completa y fronteras H/H−1: tests/adversarial/test_fleet_terminal_boundary.py.
