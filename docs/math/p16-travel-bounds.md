# P16-T00b — Cotas certificadas con viaje mínimo obligatorio

Ámbito: el mismo de P15-T07 (`docs/math/p15-certified-bounds.md`): `validated_spatial_makespan`, el
makespan `Cmax = max_j D_sink(j).end` de todo plan espacial que acepta `fms.validation.spacetime.verify`
(que llama a `fleet.verify(spatial=True)` → `handling.verify` y a `spatial.verify` con el plan).
Se reutilizan la notación y los hechos F1–F7 de ese documento.

Productor: `src/fms/routing/certified_bounds.py` (familias `job_chain_travel` y `machine_window_travel`).
Verificador independiente: `src/fms/validation/bound_certificate.py` (no importa ortools, `fms.routing`,
`fms.scheduling` ni `fms.orchestration`; solo toma la constante `TOL` del propio validador
`fms.validation.spatial`, para que la cota siga al validador si esa tolerancia cambiara). Las dos familias
son opcionales (no están en `REQUIRED`): un certificado sin ellas, como los de P15, sigue siendo válido;
`schema_version` sigue en 1.

## 1. Hechos del validador que se usan (además de F1–F7)

- (T1) **Un tramo = una acción MOVE.** `handling.verify` construye la cadena esperada de la pieza `j` con
  exactamente una acción `MOVE` por misión (`ACTION_COVERAGE`: «exactly one action required») y exige
  que su ruta declarada sea `(origin_dock_id, destination_dock_id) = (muelle anterior, muelle siguiente)`
  (`TRANSPORT_ENDPOINTS`): `source_dock → dock(m_1)`, `dock(m_k) → dock(m_{k+1})`, `dock(m_n) → sink_dock`.
  La pieza no cambia de muelle de ninguna otra forma: `CONSERVATION` exige `a.destination = b.origin` entre
  acciones consecutivas; los brazos (C_source, D, L, U, C, D_sink) la llevan entre el punto de origen
  o destino de la célula, un muelle y los buffers/máquina **de la misma máquina** (`dock(m_k)` es fijo para
  D y C de `o_k`, F6); los buffers de entrada y salida pertenecen a la máquina y no son muelles. El radio
  de alcance de un brazo y las tolerancias de posición (`MOVE_ENDPOINT`, `SERVICE_DOCK`, TOL en los
  segmentos) no mueven la pieza entre muelles: el muelle de cada servicio es el declarado.
- (T2) **TRAVEL_DISTANCE** (`spatial.py`, función `travel_exceeds` y su llamada para cada acción
  `MOVE`/`EMPTY_MOVE` del plan): si `end > start`, el validador rechaza la acción cuando
  `dist(o, d)² > (speed·(end − start)·Δ + TOL)²`, evaluado en `Fraction` con `Fraction(float)` de
  `speed` (perfil del vehículo de la acción), de `seconds_per_tick = Δ`, de las coordenadas de los muelles
  `o = origin_dock_id`, `d = destination_dock_id` (posiciones de la instancia) y de `TOL = 1e-8`. Usa los
  extremos **declarados** de la acción, no los segmentos: aunque la trayectoria de la acción tenga varios
  segmentos (desvíos, giros, esperas), la condición se aplica una sola vez a la acción completa, con una
  sola TOL.
- (T3) **Ticks enteros.** `start`, `end` son `Tick = Annotated[int, ge=0]` en un `StrictModel`
  (`solution.py`, `fleet_solution.py`): el esquema estricto rechaza flotantes y cadenas, así que
  `T = end − start` es un entero. (Si el diccionario crudo llevara tiempos no numéricos,
  `travel_exceeds` no los evalúa, pero el esquema estricto de `fleet.verify` ya ha rechazado el plan.)
- (T4) **ZERO_TRAVEL.** Si `end = start`, el validador acepta la acción solo si
  `math.dist(o, d) <= TOL` en coma flotante.
- (T5) **Vehículo compatible.** El vehículo de la misión es compatible con la clase de carga de la pieza
  (`LOAD_COMPATIBILITY`), luego su velocidad es `<= v_j = max{speed(v) : v compatible con j}`.

## 2. Viaje mínimo entre dos muelles

Sea `d = dist(o, d')` la distancia euclídea exacta entre las posiciones (racionales exactos de los
flotantes) de dos muelles distintos, `r_j = v_j·Δ + TOL` (todo exacto). Se define

```text
travel_j(a, a) = 0
travel_j(a, b) = 0                                    si d² <= (2·TOL)²
travel_j(a, b) = min{ t entero >= 1 : (t·r_j)² >= d² }  en otro caso
```

calculado sin raíz flotante, comparando cuadrados de racionales (productor: `isqrt` del cociente y ajuste;
verificador: duplicación y bisección; los dos dan el mismo entero, se exige igualdad).

**Lema.** Toda acción MOVE que el validador acepta de `a` a `b` para la pieza `j` dura `T >= travel_j(a, b)`.

*Prueba.* Muelles iguales: trivial (`T >= 0`). Si `d <= 2·TOL`, `travel = 0 <= T`. Si `d > 2·TOL`:

1. `T >= 1`. Si `T = 0`, por T4 se necesitaría `math.dist(o, d') <= TOL`. Las coordenadas son flotantes
   exactos; cada resta en coma flotante tiene error relativo `<= 2⁻⁵³` y `math.dist` (CPython 3.12)
   un error `< 1 ulp`, así que el valor calculado es `>= d·(1 − 2⁻⁵²)² > d/2 > TOL`. Luego T4 rechaza la
   acción, y `T >= 1` por T3. Esta es la razón del umbral `2·TOL` en lugar de `TOL`: una distancia
   apenas mayor que `TOL` podría redondearse hacia abajo y pasar como viaje de 0 ticks; la cota da 0 en
   ese caso, del lado seguro.
2. Con `T >= 1`, T2 exige `d <= s·T·Δ + TOL`, con `s <= v_j` (T5), y para `T >= 1`
   `s·T·Δ + TOL <= T·(v_j·Δ + TOL) = T·r_j`. Por tanto `d <= T·r_j`, es decir `(T·r_j)² >= d²`, y por la
   minimalidad de la definición `T >= travel_j(a, b)`. ∎

**Tolerancia (tolerance).** La tolerancia del validador entra una sola vez por acción (T2) y la fórmula la
concede entera en cada tick (`t·TOL` en lugar de `TOL`), lo que es más débil y por tanto seguro. Una
distancia exactamente igual a `k·v_j·Δ` da `k` (la holgura no resta un tick: `k·r_j >= k·v_j·Δ` y
`(k−1)·r_j < k·v_j·Δ` mientras `(k−1)·TOL < v_j·Δ`); una distancia `k·v_j·Δ + 10·TOL` con `k < 10` da `k + 1`.

**Cadena de varias acciones MOVE.** Por T1 el validador no permite que la pieza llegue de un muelle a otro
mediante varias acciones MOVE (ni con escalas en muelles o buffers intermedios): cada tramo es una sola
acción con la ruta declarada. Aun así la fórmula también acota una cadena hipotética de `k` acciones con
duraciones enteras `T_i >= 1` y `Σ T_i = T`: por la desigualdad triangular y T2,
`d <= Σ (s·T_i·Δ + TOL) = s·T·Δ + k·TOL <= T·(v_j·Δ + TOL) = T·r_j` porque `k <= T`. (Lo que no cubriría
es una cadena con acciones de 0 ticks entre posiciones distintas a menos de TOL; T1 la excluye.)

**Velocidad, unidades y redondeo.** Se usan los mismos valores exactos que el validador:
`Fraction(speed)`, `Fraction(seconds_per_tick)` y `Fraction` de cada coordenada del muelle tal como la
carga la instancia (no `Fraction` de la cadena decimal: con `0.1` la diferencia existe y la cota usa el
valor que usa el validador). La velocidad es la mayor de los vehículos compatibles con la pieza. La
distancia es en línea recta: se relajan obstáculos, rutas, giros y paradas.

**Instancias sin geometría utilizable.** El ámbito es el makespan validado espacialmente; en ese modo
`fleet.verify(spatial=True)` no usa tablas de viaje (`DockTravel`/`travel_times`): solo cuenta T2. Todo
muelle tiene posición obligatoria en el esquema (`Body.position`), así que la geometría siempre existe y no
se inventa ningún viaje. Las instancias sin `source_dock_id`/`sink_dock_id` explícitos siguen sin
certificado (`UNSUPPORTED`), como en P15.

## 3. Cotas

Para la pieza `j` con operaciones `o_1 … o_n`, sea `M(o_k)` el conjunto de alternativas utilizables y,
para `m ∈ M(o_k)`, `c_k(m) = 4·arm[m] + p(o_k, m)` (cota del tramo D+L+PROCESS+U+C en `m`, F2–F3).
Con `dock_0 = source_dock` y `dock_{n+1} = sink_dock`:

```text
P_k(m) = min sobre m_1..m_{k-1} de  Σ_{i<k} c_i(m_i) + Σ_{i<=k} travel_j(dock(m_{i-1}), dock(m_i))   (m_k = m)
S_k(m) = min sobre m_{k+1}..m_n de  Σ_{i>k} c_i(m_i) + Σ_{i>=k} travel_j(dock(m_i), dock(m_{i+1}))   (m_k = m)
TOTAL_j = min_m P_k(m) + c_k(m) + S_k(m)    (igual para todo k; programación dinámica por capas)
```

### 3.1 `job_chain_travel`

- **Conserva:** la cadena de la pieza (F1–F3, precedencia), la elección de máquina por operación y el
  viaje cargado mínimo entre muelles consecutivos (lema). **Relaja:** todas las capacidades; viaje más
  allá de la línea recta a la velocidad máxima compatible (obstáculos, rutas, giros); viajes en vacío;
  disponibilidad de vehículos y calendarios; alcance de brazos y obstáculos.
- **Fórmula:** `LB = max_j (⌈release_j/Δ⌉ + src + TOTAL_j + snk)`.
- **Prueba.** Sea `m_k` la máquina que el plan usa para `o_k`. Por precedencia (las acciones consecutivas
  no se solapan), `D_sink.end >= C_source.start + Σ duraciones`. `C_source.start >= ⌈release_j/Δ⌉` (F1),
  C_source `>= src`, D_sink `>= snk`, el tramo de `o_k` en `m_k` `>= c_k(m_k)` y el MOVE `k`
  `>= travel_j(dock(m_{k−1}), dock(m_k))` (lema, T1). La suma es `>= TOTAL_j` por ser este el mínimo sobre
  todas las elecciones. Como `TOTAL_j >= Σ chain(o_k)`, `job_chain_travel >= job_chain`.
- **Testigo:** `travel` (cada tramo entre muelles distintos de capas consecutivas que la minimización
  evalúa: `vehicles` compatibles, `origin`, `destination`, `travel_ticks`) y por pieza `release_ticks`,
  `source_ticks`, `machines` (la secuencia de máquinas lexicográficamente menor que alcanza el mínimo),
  `operations_ticks = Σ c_k(m_k)`, `travel_ticks = TOTAL_j − operations_ticks`, `sink_ticks`,
  `lower_bound_ticks`.

### 3.2 `machine_window_travel`

- **Conserva:** capacidad de las máquinas (F4), la cadena de cada pieza y el viaje mínimo para cabezas y
  colas. **Relaja:** capacidades de brazos, muelles, buffers y vehículos; viaje más allá de la línea
  recta; viajes en vacío; disponibilidad; calendarios; alcance y obstáculos.
- Cabeza de `o_k`: `h = ⌈release_j/Δ⌉ + src + min_{m∈M(o_k)} (P_k(m) + arm[m])`, cota de `L(o_k).start`
  (le preceden C_source, los tramos y MOVE anteriores, el MOVE hasta `dock(m_k)` y `D(o_k)`, que dura
  `>= arm[m_k]`). Cola: `q = min_{m∈M(o_k)} (arm[m] + S_k(m)) + snk`, cota de `Cmax − U(o_k).end` (le
  siguen `C(o_k)`, el MOVE siguiente, los tramos posteriores y `D_sink`). Ocupación `occ(o_k)` como en P15.
- **Fórmula:** igual que `machine_window` con estas cabezas y colas:
  `LB(S) = min h + ⌈Σ occ/|S|⌉ + min q`, `LB = max_S LB(S)`.
- **Prueba.** La de `machine_window` (P15 §3.5) con `h` y `q` válidas para la máquina realmente usada:
  `L(o_k).start >= ⌈release_j/Δ⌉ + src + P_k(m_k) + arm[m_k] >= h` y
  `Cmax − U(o_k).end >= arm[m_k] + S_k(m_k) + snk >= q`. Como `P_k(m) >= Σ_{i<k} chain(o_i)`,
  `arm[m] >= armo(o_k)` y `S_k(m) >= Σ_{i>k} chain(o_i)`, cada cabeza y cola es `>=` la de P15 y
  `machine_window_travel >= machine_window`.
- **Testigo:** `travel` (como arriba), por operación `machines`, `head_ticks`, `min_occupancy_ticks`,
  `tail_ticks`, y por conjunto `machines`, `capacity`, `work_ticks`, `min_head_ticks`, `min_tail_ticks`,
  `lower_bound_ticks`.

## 4. Verificación

El verificador recalcula desde la instancia, en enteros y `Fraction`, cada viaje (por bisección, no por la
misma rutina del productor), las tablas `P` (hacia delante) y `S` (hacia atrás), reconstruye la secuencia
de máquinas de forma voraz con `S` y exige igualdad exacta (con tipos) de valor y testigo. Cualquier
mutación ±1 de un entero del testigo, un `relaxes` vacío, un viaje sustituido por un flotante o una familia
repetida se rechazan. Si la cota resultante supera el horizonte no se publica certificado (`INFEASIBLE`,
honesto: ningún plan válido existe).
