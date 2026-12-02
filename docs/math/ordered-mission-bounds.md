# Cota por caminos de misiones

La cota primaria conserva en el modelo las alternativas de fabricación, la asignación por misión y el orden de los transportes. Su ámbito es el de los planes espaciales reproducidos con traslación exacta y continuidad exacta de las cadenas de poses. El identificador de ámbito es `exact_ordered_mission_spatial_makespan` y la versión de prueba es `exact-ordered-missions-v1`.

## Definición

Para cada misión \(m\), la ocupación del vehículo es \([C_m,D_m)\), donde \(C_m\) es el inicio de la carga y \(D_m\) el fin de la descarga. El núcleo de fabricación conserva las precedencias y las capacidades de máquinas, brazos, buffers y servicios en muelles. El objetivo es \(\max_j D_{sink,j}\), fin de la última descarga del lote. El aparcamiento sigue siendo una obligación del plan reproducido. Se relaja en la formulación de cota primaria.

Se agrupan vehículos por velocidad exacta y conjunto de clases de carga compatibles. Cada vehículo conserva una raíz propia con su posición inicial y el primer tick disponible \(A_v\). Las misiones se asignan a un grupo compatible. Una misión elegida tiene exactamente un predecesor, que puede ser una raíz o una misión del mismo grupo. Cada raíz y cada misión admiten como máximo un sucesor. No se construyen arcos de una misión a otra anterior de la misma pieza, pues su orden está impuesto por las precedencias de fabricación.

El arco de una raíz \(v\) a una primera misión \(m\) exige

\[
C_m \geq A_v + \left\lceil \frac{\lVert p_v-o_m\rVert}{s_v\Delta}\right\rceil.
\]

El arco de una misión \(i\) a una misión \(m\) en el grupo \(g\) exige

\[
C_m \geq D_i + \left\lceil \frac{\lVert d_i-o_m\rVert}{s_g\Delta}\right\rceil.
\]

Las posiciones \(o_m,d_i\) provienen de los modos de fabricación elegidos. Las distancias se redondean al alza a partir de cuadrados racionales y diferencias de tiempos enteras. La aritmética exacta emplea la representación decimal de cada dato numérico. El movimiento cargado tiene también una duración mínima de traslación por velocidad y modos compatibles.

## Proyección y desigualdad de capacidad

Cada plan en el ámbito aporta modos y tiempos al núcleo de fabricación. Su orden para cada vehículo induce un camino con la raíz de ese vehículo. Las cargas y descargas tienen duración positiva. Por tanto, cada arco entre misiones va de un comienzo de custodia estrictamente anterior a otro posterior y los ciclos son imposibles. Las raíces de posiciones y disponibilidades distintas permanecen etiquetadas. Todo el resto del camino puede agruparse porque las transiciones retienen únicamente velocidad y compatibilidad, propiedades comunes del grupo.

En cada paso, los segmentos exactos entre las poses de servicio conectan los extremos en el tiempo observado. La desigualdad triangular y el límite de velocidad prueban que ese tiempo cubre el mínimo directo. Cargar a cada misión su duración de custodia y su mínimo de acceso solo consume partes disjuntas del intervalo anterior al final del camino. Para la primera misión se incorpora además \(A_v\), que precede a su acceso. Todos los caminos desembocan en una descarga a más tardar en el makespan, porque cada descarga precede a la entrega final de su pieza. Entonces la suma de esas cargas para un grupo de \(n_g\) vehículos es como máximo \(n_g\) veces el makespan. Las trayectorias reales pueden incluir demoras, giros y desvíos adicionales.

La proyección conserva el makespan. Con ello el dual válido de CP-SAT para esta relajación es una cota inferior. El modelo omite las colisiones, la geometría de la ruta, giros, ocupación de vehículos en muelles fuera del servicio, aparcamiento y cinemática completa de brazos. Resolver la relajación a óptimo certifica su valor. La igualdad entre una cota válida y un plan reproducido del mismo ámbito certifica solo el objetivo primario de ese ámbito.

## Piso verificable por emparejamiento

Si se sueltan los tiempos y los caminos, las aristas elegidas de cualquier plan siguen formando un emparejamiento cuyos sucesores son todas las misiones. Las columnas de predecesores son cada vehículo inicial y cada misión, cada una con capacidad uno. Para una arista entre misiones se toma el menor acceso directo entre sus posibles muelles y la mayor velocidad compatible con ambas cargas. Se omite la obligación de que todos los modos elegidos por separado coincidan y de que el emparejamiento carezca de ciclos. Cada duración de custodia se subestima con una traslación cargada mínima y dos veces el servicio mínimo de cualquier brazo.

El programa exporta el emparejamiento óptimo y sus potenciales duales enteros. Para la fila \(i\) y columna \(j\), se comprueba \(v_j\leq0\) y \(u_i+v_j\leq c_{ij}\) en toda arista admitida, así como la igualdad de \(\sum_i u_i+\sum_j v_j\) con el coste primal. Al sumar el coste del emparejamiento a las custodias mínimas y dividir al alza por la flota disponible se obtiene un piso de makespan. La capacidad se aplica exclusivamente al trabajo hasta la última descarga.

## Testigo y lectura del certificado

`ordered_mission_bound` registra la instancia, el horizonte, el snapshot, la huella del modelo, los estados originales de CP-SAT, su cota e incumbente relajados y sus tiempos. Distribuye la autorización CP entre una etapa inicial de traslación cargada exacta y la cota ordenada. El piso de emparejamiento y la cota anterior son necesarios también en este ámbito, así que se incorporan al modelo ordenado y se conservan al interrumpir su resolución. Un plan validado puede aportar sugerencias de orden sin restringir las asignaciones. `gap_against_exact_mission_plan` vuelve a reproducir el plan, coteja la identidad de la instancia y comprueba el testigo racional. El testigo cubre por vehículo la posición inicial en el tick disponible, el horizonte completo, la continuidad entre segmentos, la velocidad exacta y las poses al principio y al fin de cada ocupación. La aproximación del verificador nominal puede admitir desplazamientos o discontinuidades pequeños en segmentos sucesivos. Esas trayectorias pueden quedar fuera del ámbito exacto. En ese caso la función devuelve `scope_unverified` y deja indisponible la brecha para ese plan.

El objetivo secundario permanece separado. El movimiento del plan incluye traslación cargada y vacía, giros y los tramos activos de retorno obligatorio. La cota aquí descrita solo certifica makespan. La evaluación de layouts nominales conserva sus cotas del ámbito nominal.
