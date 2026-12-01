# P2 — Cadena de manipulación y buffers

Acciones por operación o: D_o → L_o → P_o → U_o → C_o, con fuente C_source
antes de primera operación y D_sink después de la última. Las precedencias se
expresan con fin de predecesora ≤ inicio de sucesora. El viaje dirigido exige
s(D_dest) ≥ e(C_origin)+tau(origin,dest), nunca limitar únicamente e(D_dest).

Para alternativa m: x_om ∈ {0,1}, sum_m x_om=1. Cada acción a de esa alternativa
selecciona brazo compatible con sum_r y_o,m,a,r=x_om. Las acciones ausentes no
reservan recursos. Duración home h_ar=ceil(service_seconds_r / Δ).

Q_om=[s(L_o),e(U_o)), presente x_om, con NoOverlap por máquina junto a unión de
calendarios. No añadir P/L/U como competidores contra su propia Q.
IN_o=[s(D_o),e(L_o)); OUT_o=[s(U_o),e(C_o)). Cumulative por buffer con demanda1
y capacidad K≥1. La reserva abarca depósito, espera y retirada.

Brazos y docks unitarios usan NoOverlap sobre acciones presentes. D/C comparten
el mismo inicio/fin de brazo, dock y portador abstracto; L/U, brazo y máquina.
Portador de misión=[s(C_origin),e(D_dest)), incluyendo viaje y espera a bordo.
En P2 los portadores son independientes; no representan una flota asignada.

Cmax=max_j e(D_sink,j). Es fin de descarga en salida para la relajación temporal;
no constituye certificación espacial. Viajes vacíos y continuidad de vehículos
se incorporan en P3, rutas y colisiones en P5/P6.

Checker: reconstruir acciones obligatorias y ubicaciones de cada pieza,
transferencias como estado único, precedencias y recursos; barrer reservas por
timestamp liberando intervalos terminados antes de adquirir los siguientes,
según semántica [s,e). Detectar mutaciones con acción/recurso/timestamp. No usar
funciones del constructor como oráculo. Fixtures deben demostrar bloqueo OUT e
IN completo de forma reproducible, no solo ausencia casual de conflicto.
