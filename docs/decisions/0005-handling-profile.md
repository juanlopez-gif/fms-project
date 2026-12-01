# ADR 0005 — P2: cadena física con transporte abstracto dirigido

P0 y P1 aceptadas sobre c9f230caad4d8c10b21226347acb6caa361aef9ecfd8c563490176ded32d649e
antes de begin(P2). Se mantienen disponibles los perfiles anteriores.

Se añaden referencias source_dock_id y sink_dock_id explícitas, opcionales para
PROCESSING_ONLY y obligatorias en HANDLING_ABSTRACT_TRANSPORT. No se deducen
recursos por coincidencias de coordenadas. Las transferencias necesitan permiso
lógico del brazo y alcance circular sobre ambos extremos. Se rechazan obstáculos
en este perfil inicial; P5 incorporará geometría, sin afirmar cinemática real.

Duración de servicio de cada brazo incluye retorno home. Alternativas de máquina,
IN/OUT, dock, duración y acciones se enlazan a la misma selección. La máquina
queda ocupada desde carga hasta fin de retirada, incluido bloqueo posterior al
proceso. El brazo puede servir otras máquinas mientras transcurre proceso.

Transporte: matriz dirigida de duraciones mínimas explícitas. Cada misión posee
un portador abstracto propio con reserva desde inicio de carga hasta fin de
descarga; no se inventa identidad de vehículo real. Asignación de flota, capacidad
agregada, desplazamientos vacíos y continuidad entre misiones permanecen omitidos
hasta P3. No se usa P2 para comparar recursos ni certificar ejecución.

Las acciones de carga/descarga incluyen brazo+dock+portador abstracto y las de
carga/retirada de máquina brazo+máquina. Se exportan viajes, esperas a bordo y
reservas reconstruibles; reserva de buffer no equivale a pieza duplicada.

El estado terminal de pieza es salida tras D_sink y Cmax incluye esta descarga,
pero execution_profile sigue TEMPORAL_RELAXATION y executable=false. El checker
independiente verificará la cadena y recursos sin importar el constructor CP-SAT.
