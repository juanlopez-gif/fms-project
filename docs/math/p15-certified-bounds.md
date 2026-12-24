# P15-T07 — Cotas inferiores certificadas por relajación

Ámbito: `validated_spatial_makespan`, el mismo de `fms.routing.parallel_bounds.SCOPE`: el makespan
`Cmax = max_j D_sink(j).end` de todo plan espacial que acepta el validador independiente
`fms.validation.spacetime.verify` (que llama a `fleet.verify(spatial=True)` y a `handling.verify`).

Productor: `src/fms/routing/certified_bounds.py`. Verificador independiente:
`src/fms/validation/bound_certificate.py` (no importa ortools, `fms.routing`, `fms.scheduling` ni
`fms.orchestration`). Comandos:

```text
fms bound-certificate --instance I --out C.json      # escribe C.json solo si el verificador lo acepta
fms verify-bound --instance I --certificate C.json [--makespan M]   # exit 0 válido, 1 no válido
```

## 1. Hechos del validador que se usan

Para cada pieza `j` con operaciones `o_1 … o_n` y máquina elegida `m_k` para `o_k`, el validador exige
exactamente la cadena

```text
C_source, MOVE, D(o_1), L(o_1), PROCESS(o_1), U(o_1), C(o_1), MOVE, D(o_2), …, C(o_n), MOVE, D_sink
```

con precedencia `a.end <= b.start` entre acciones consecutivas (`PRECEDENCE`), tiempos enteros (ticks)
y además:

- (F1) `C_source.start >= ceil(release_j / Δ)` (`RELEASE`).
- (F2) Cada acción con brazo (C_source, D, L, U, C, D_sink) dura exactamente `ceil(service_duration/Δ)`
  del brazo elegido (`DURATION`), y el brazo cumple el permiso lógico: `serves_source` para C_source,
  `serves_sink` para D_sink y `m_k ∈ compatible_machines` para D, L, U, C de `o_k` (`ARM_COMPATIBILITY`).
  Por tanto cada una dura al menos el mínimo sobre los brazos permitidos.
- (F3) PROCESS dura exactamente `ceil(duration(o_k, m_k)/Δ)`; `m_k` es una alternativa de `o_k`.
- (F4) Máquina: reserva `[L.start, U.end)`, capacidad 1 por máquina (barrido `MACHINE_CAPACITY`).
- (F5) Vehículo: la misión `k` (carga C/C_source, MOVE, descarga D/D_sink) reserva su vehículo en
  `[carga.start, descarga.end)`; las reservas de un vehículo no se solapan (`VEHICLE_CAPACITY` y la
  línea de tiempo secuencial), y el vehículo es compatible con la clase de carga (`LOAD_COMPATIBILITY`).
- (F6) Muelle: cada servicio C_source, C, D, D_sink tiene una entrada de la línea de tiempo del vehículo
  en su muelle (C_source en el muelle origen, D_sink en el muelle destino, D y C de `o_k` en
  `dock(m_k)`; `TIMELINE_ENDPOINT`, `TRANSPORT_ENDPOINTS`). Esa estancia ocupa el muelle durante
  `[start, end)` y las ocupaciones de vehículos distintos no se solapan (`DOCK_CAPACITY`, capacidad 1 en el
  esquema); las de un mismo vehículo tampoco, porque su línea de tiempo es secuencial.
- (F7) MOVE dura `>= 0` ticks. Todas las acciones de la pieza terminan `<= D_sink.end <= Cmax` y empiezan
  `>= 0`.

## 2. Datos enteros comunes

Con `Δ = seconds_per_tick` y `⌈x⌉` calculado con `Fraction(str(x))` (exacto, sin flotantes):

- `src = min{⌈svc(a)/Δ⌉ : a.serves_source}`, `snk = min{⌈svc(a)/Δ⌉ : a.serves_sink}`;
- `arm[m] = min{⌈svc(a)/Δ⌉ : m ∈ a.compatible_machines}`; una alternativa es **utilizable** si `arm[m]`
  existe (si no, ningún plan válido la usa por F2);
- para cada operación `o` con alternativas utilizables `M(o)`:
  `armo(o) = min_{m∈M(o)} arm[m]`, `occ(o) = min_{m∈M(o)} (2·arm[m] + p(o,m))`,
  `chain(o) = min_{m∈M(o)} (4·arm[m] + p(o,m))`, `docks(o) = {dock(m) : m ∈ M(o)}`.

Sin certificado (exit ≠ 0, ningún fichero): instancia sin `source_dock_id`/`sink_dock_id` explícitos
(`UNSUPPORTED`, p. ej. `instances/tiny/p1_single.yaml`); ningún brazo de origen o destino, operación sin
alternativa utilizable o pieza sin vehículo compatible (`INFEASIBLE`: ningún plan válido existe); cota
mayor que el horizonte (`INFEASIBLE`). Nunca se publica una cota 0 o inventada.

## 3. Cotas

En todas, para un conjunto `S` de recursos idénticos de capacidad unitaria, «obligatoria en `S`» quiere
decir que todo plan válido la coloca en un recurso de `S`. Los conjuntos `S` que se evalúan son los
conjuntos de recursos posibles de cada elemento y su unión (orden: tamaño y nombres).

### 3.1 `machine_load`

- **Conserva:** capacidad unitaria de las máquinas (F4) y la duración mínima de cada ocupación.
- **Relaja:** precedencias, fechas de liberación y viajes; capacidades de brazos, muelles, buffers y
  vehículos; calendarios; alcance de brazos y obstáculos (solo se conserva el permiso lógico).
- **Fórmula:** `W(S) = Σ_{o : M(o) ⊆ S} occ(o)`, `LB = max_S ⌈W(S)/|S|⌉`.
- **Prueba.** Por F2–F4, la ocupación de `o` en su máquina mide `L+PROCESS+U >= occ(o)` y está en
  `[0, Cmax]` (F7). Si `M(o) ⊆ S`, esa ocupación está en una máquina de `S`. Las ocupaciones de una
  máquina son disjuntas, así que cada máquina aporta como mucho `Cmax`: `W(S) <= |S|·Cmax`, y como `Cmax`
  es entero, `Cmax >= ⌈W(S)/|S|⌉`.
- **Testigo:** `arm_ticks_by_machine`, por operación `min_occupancy_ticks` y por conjunto `machines`,
  `capacity`, `work_ticks`, `lower_bound_ticks`.

### 3.2 `vehicle_load`

- **Conserva:** capacidad unitaria de cada vehículo y compatibilidad de clase de carga (F5); duración
  mínima de los servicios de carga y descarga de cada misión.
- **Relaja:** precedencias y liberación; todo el tiempo de viaje (MOVE cuenta 0); disponibilidad de los
  vehículos; capacidades de máquinas, brazos, muelles y buffers; alcance de brazos y obstáculos.
- **Intervalo de cada misión:** `[carga.start, descarga.end)` en el vehículo asignado (F5). La pieza `j`
  tiene `n_j + 1` misiones: misión 0 = C_source … D(o_1); misión k = C(o_k) … D(o_{k+1}); misión n_j =
  C(o_n) … D_sink. Como carga, MOVE y descarga son consecutivas en la cadena, la misión dura al menos
  la suma de sus dos servicios. Sumando, las misiones de `j` ocupan al menos
  `w_j = src + snk + Σ_k 2·armo(o_k)` (cada operación aporta su D y su C, ambos `>= armo(o_k)` por F2).
- **Fórmula:** `P_j` = vehículos compatibles con la clase de `j`; `W(P) = Σ_{j : P_j ⊆ P} w_j`,
  `LB = max_P ⌈W(P)/|P|⌉`.
- **Prueba.** Las misiones de `j` usan vehículos de `P_j ⊆ P`; las reservas de un vehículo son
  disjuntas y están en `[0, Cmax]` (F7), luego `W(P) <= |P|·Cmax`.
- **Testigo:** `source_ticks`, `sink_ticks`, por pieza `vehicles`, `missions`, `work_ticks`, y por
  conjunto `vehicles`, `capacity`, `work_ticks`, `lower_bound_ticks`.

### 3.3 `dock_load`

- **Conserva:** capacidad de los muelles para los servicios de carga/descarga (F6).
- **Relaja:** precedencias y liberación; viajes y capacidad de vehículos; capacidades de máquinas, brazos
  y buffers; alcance de brazos y obstáculos.
- **Servicios:** por pieza, C_source en el muelle origen (`>= src`), D_sink en el muelle destino
  (`>= snk`) y, por operación `o`, D y C en el mismo muelle `dock(m) ∈ docks(o)` (`>= armo(o)` cada uno).
- **Fórmula:** `W(S) = Σ_{servicios con muelles posibles ⊆ S} duración mínima`,
  `LB = max_S ⌈W(S)/Σ_{d∈S} capacity(d)⌉`.
- **Prueba.** Por F6, cada servicio ocupa su muelle durante toda su duración (F2) dentro de `[0, Cmax]`,
  y en cada muelle `d` las ocupaciones son disjuntas (capacidad 1 = `capacity(d)`), luego
  `W(S) <= Σ_{d∈S} capacity(d) · Cmax`.
- **Testigo:** `source_dock_service_ticks`, `sink_dock_service_ticks` y por conjunto `docks`,
  `capacity`, `services`, `work_ticks`, `lower_bound_ticks`.

### 3.4 `job_chain` (adicional: ruta por pieza)

- **Conserva:** la cadena de la pieza (F1, F2, F3, precedencia). **Relaja:** todas las capacidades, viajes,
  disponibilidad, calendarios, alcance y obstáculos.
- **Fórmula:** `LB = max_j (⌈release_j/Δ⌉ + src + Σ_k chain(o_k) + snk)`.
- **Prueba.** `D_sink.end >= C_source.start + Σ duraciones de la cadena` (precedencia y MOVE `>= 0`);
  `C_source.start >= ⌈release_j/Δ⌉` (F1); cada D, L, U, C de `o_k` dura `>= arm[m_k]` y PROCESS
  `p(o_k, m_k)`, así que el tramo de `o_k` dura `>= chain(o_k)`.

### 3.5 `machine_window` (adicional: máquinas con cabezas y colas)

- **Conserva:** capacidad de las máquinas (F4) y la cadena de cada pieza para cabezas y colas.
  **Relaja:** capacidades de brazos, muelles, buffers y vehículos; viajes; disponibilidad; calendarios;
  alcance y obstáculos.
- Para `o_k` de la pieza `j`: cabeza `h = ⌈release_j/Δ⌉ + src + Σ_{i<k} chain(o_i) + armo(o_k)` (cota de
  `L(o_k).start`: le preceden C_source, los tramos anteriores y `D(o_k)`); cola
  `q = armo(o_k) + Σ_{i>k} chain(o_i) + snk` (cota de `Cmax − U(o_k).end`: le siguen `C(o_k)`, los tramos
  posteriores y `D_sink`).
- **Fórmula:** para cada `S`, con las operaciones obligatorias en `S`:
  `LB(S) = min h + ⌈Σ occ/|S|⌉ + min q`; `LB = max_S LB(S)`.
- **Prueba.** Toda ocupación de una operación obligatoria en `S` está en `[min h, Cmax − min q]`; en cada
  máquina son disjuntas, luego `Σ occ <= |S|·(Cmax − min h − min q)` y, por ser enteros,
  `Cmax >= min h + ⌈Σ occ/|S|⌉ + min q`.

## 4. Certificado

JSON sin ningún número flotante (enteros, cadenas, listas, objetos), escrito con claves ordenadas e
indentación 2; sin tiempos de pared, fechas ni rutas: es byte a byte determinista.

```text
kind = "fms-lower-bound-certificate", schema_version = 1, scope = "validated_spatial_makespan",
proof = "docs/math/p15-certified-bounds.md", instance_id, instance_hash = Instance.content_hash(),
horizon, lower_bound_ticks = max de las cotas, bound_name = primera cota (en el orden machine_load,
vehicle_load, dock_load, job_chain, machine_window) que alcanza el máximo,
bounds = [{name, relaxes: [..no vacía..], lower_bound_ticks, witness: {...enteros...}}]
```

El verificador recalcula desde la instancia cada cota y **cada entero** de cada testigo y exige igualdad
exacta (también de tipos: `true` no vale como `1`, `12.0` no vale como `12`); exige `instance_hash`,
`instance_id` y `horizon` iguales, las tres cotas obligatorias una sola vez, `relaxes` no vacío,
`lower_bound_ticks` igual al máximo y `bound_name` que lo alcanza. Cualquier alteración, al alza o a la
baja, se rechaza.

## 5. Gap

`fms verify-bound … --makespan M` (entero `M > 0`, makespan de un plan validado) añade, si el certificado
es válido (AGENTS.md §6, el gap nombra la cota):

```text
gap = {makespan_ticks: M, lower_bound_ticks: LB, bound_name, numerator: M − LB, denominator: M,
       value: (M − LB)/M, makespan_respects_bound: M >= LB}
```

`numerator/denominator` es el valor exacto; `value` es solo su representación decimal en la salida (no
forma parte del certificado).
