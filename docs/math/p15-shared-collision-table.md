# P15-T05a — Tabla de colisiones compartida entre ticks (modelo de referencia)

Afecta solo al bloque de colisiones entre vehículos de `build_model`
(`src/fms/routing/spacetime_model.py`), con la representación en
`src/fms/routing/spacetime_tables.py`. Invariante protegido: INV-006 (seguridad frente a colisiones).

## Qué se guardaba antes

Para cada pareja de vehículos `(v, w)` (con `v` antes que `w` en `instance.vehicles`) se calculaba

    F = {(i, j) : conflict(T_v[i], T_w[j], r, τ)}

con `r` = suma de `radius + margin` de los dos vehículos y `τ = max(1e-8, spatial_config.tolerance)`,
y en **cada** tick `t ∈ {0..H-1}` se añadía `add_forbidden_assignments([tr_v[t], tr_w[t]], F)`.
El modelo guardaba `H · |F|` tuplas por pareja.

## Qué se guarda ahora

1. **Códigos.** Cada par de transiciones `(i, j)` tiene el código `c(i, j) = i·|T_w| + j`. La aplicación
   `c : [0,|T_v|) × [0,|T_w|) → [0, |T_v|·|T_w|)` es biyectiva (división euclídea:
   `(i, j) = divmod(c, |T_w|)`).
2. **Rangos.** `collision_table` recorre los pares en orden creciente de código, evalúa el **mismo**
   predicado `spacetime_model.conflict` con el mismo `r` y `τ`, y guarda `c(F)` como la lista ordenada de
   rangos maximales disjuntos `[s_k, e_k)` de códigos consecutivos. `forbidden_pairs()` decodifica esos
   rangos (no vuelve a evaluar el predicado).
3. **Una vez por pareja:** un intervalo fijo `[s_k, e_k)` por rango con demanda `H`.
4. **Por tick (número constante):** una variable `k_t ∈ [0, |T_v|·|T_w|-1]` con
   `k_t = tr_v[t]·|T_w| + tr_w[t]` y un intervalo de tamaño 1 `[k_t, k_t+1)` con demanda 1.
5. Un único `add_cumulative` con todos esos intervalos y capacidad `H`.

Si `F` es vacío (o `H = 0`) no se añade nada, igual que antes.

## Equivalencia

Sea `σ` una asignación de las variables `tr`. Afirmación: `σ` satisface la codificación nueva **si y solo
si** satisface la original (para todo `t`, `(tr_v[t], tr_w[t]) ∉ F`).

*Parte 1 — si `σ` es admisible en la original, lo es en la nueva.* Por la biyección, `k_t = c(tr_v[t],
tr_w[t]) ∉ c(F)` para todo `t`, así que ningún punto `x ∈ [k_t, k_t+1)` cae en un rango (los rangos
tienen extremos enteros y `k_t` es entero: `[k_t, k_t+1)` corta a `[s, e)` si y solo si `s ≤ k_t < e`).
En cualquier punto `x` la carga es, por tanto, la de los intervalos de tick que contienen `x`, como mucho
`H` (hay `H` intervalos de demanda 1), o la de un rango (`H`, sin tick que lo solape); los rangos son
disjuntos entre sí. La carga nunca supera `H`: el acumulativo se cumple.

*Parte 2 — si `σ` es admisible en la nueva, lo es en la original.* Si hubiera un `t` con
`(tr_v[t], tr_w[t]) ∈ F`, entonces `k_t ∈ c(F)`, es decir `s ≤ k_t < e` para un rango, y en el punto
`k_t` la carga sería al menos `H + 1 > H`: el acumulativo se violaría. Contradicción.

Las restricciones añadidas (variables `k_t`, igualdad lineal, intervalos) solo determinan `k_t` a partir
de `tr` y no restringen nada más (`k_t` está siempre en su dominio porque `0 ≤ tr_v[t] < |T_v|` y
`0 ≤ tr_w[t] < |T_w|`). Luego el conjunto de valores admisibles de todas las demás variables es idéntico y
el óptimo lexicográfico (makespan, movimiento) no cambia. El orden `(v, w)` es el mismo que antes y
`c` usa `|T_w|`; invertirlo daría otro código y por eso la tabla es de una pareja **ordenada**.

Comprobaciones independientes: `check_t05_pairs.py` (igualdad exacta de pares con la fuerza bruta en 4
instancias, 3 radios y submuestreos), `check_t05_equiv.py` (mismo óptimo que `enumerate_joint` en 6
casos, incluidos 14/6 e INFEASIBLE, y `verify_bundle`), y el test
`tests/unit/test_shared_spacetime_tables.py`, que además enumera con CP-SAT todas las soluciones de la
codificación en un caso sintético (rangos de longitud 1 y largos, con H = 1, 2, 3) y las compara con el
conjunto permitido.

## Coste en memoria (medido con `check_t05_size.py`, H = 400, modelo exportado)

| Instancia | Antes (base 54e659b) | Sin colisiones | Límite | Ahora |
|---|---:|---:|---:|---:|
| `parallel_two_jobs_d05` | 6 574 452 | 4 502 852 | 4 917 172 | 4 637 189 |
| `mission_handoff_d05` | 5 490 652 | 3 037 852 | 3 528 412 | 3 192 732 |

La cuota de colisiones pasa de 2 071 600 a 134 337 bytes y de 2 452 800 a 154 880 bytes. Antes crecía como
`H · |F|`; ahora como `(número de rangos) + c · H` con `c` constante (≈150 bytes por tick medidos en el
test, frente a ≈5 200 bytes por tick de la tabla original en `parallel_two_jobs_d05`). Dos construcciones
del mismo modelo dan bytes idénticos.

## Qué NO cambia

La firma de `build_model` y `solve`, `spacetime_model.conflict` (misma firma y semántica), la tabla de
movimiento por vehículo, los servicios en muelles, el aparcamiento, el objetivo lexicográfico y la
extracción y exportación del plan.
