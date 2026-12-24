# P15-T08 — Segundo solver para la relajación de P15-T07

Contrato: `P15-T08` (SCIENTIFIC, riesgo CRITICAL). Modelo: `src/fms/routing/relaxation_assignment.py`.
Protocolo congelado: `experiments/p15_relaxation_solvers.yaml`. Resultados: `results/p15_relaxation_solvers/`.

> **Alcance (INV-011).** Todo `OPTIMAL` de este documento es el óptimo de la **relajación de asignación**,
> no un óptimo del FMS ni de ningún plan. Un valor solo queda cubierto por un certificado verificable
> (`fms bound-certificate` / `fms verify-bound`, P15-T07) cuando es `OPTIMAL` **e igual** a la cota T07 de su
> familia (campo `certified`). Ningún valor no certificado se publica como cota ni entra en un gap.

## 1. Pregunta

D-07 y el plan P15 piden comprobar que la cota no depende de CP-SAT: formular la relajación de carga de
P15-T07 en su forma exacta, resolverla con CP-SAT, SCIP y HiGHS (incluidos en OR-Tools 9.15.6755) en la
batería congelada de P15, con los mismos casos, presupuestos y semillas, y comparar calidad de la cota y
tiempo.

## 2. Formulación

Datos: los de `fms.routing.certified_bounds._Data(instance)` (importados, sin modificar): `arm[m]`,
`min_arm(usable)`, `source`, `sink`, `source_dock`, `sink_dock`, `machine_dock[m]`, `dock_capacity[d]` y por
pieza `vehicles` y `operations = [(op, {m: p(o,m)})]` con solo las alternativas utilizables.

Ítems por familia:

- **machine_load:** un ítem por (pieza, operación), elegible en cada `m` utilizable, peso `2·arm[m] + p(o,m)`.
- **vehicle_load:** por pieza con operaciones `o_1..o_n` y `a_k = min_arm(usable(o_k))`, `n+1` misiones de
  pesos `[src + a_1, a_1 + a_2, …, a_{n-1} + a_n, a_n + snk]` (si `n = 0`, una misión `src + snk`), cada una
  elegible en los vehículos compatibles de la pieza con el mismo peso.
- **dock_load:** por pieza un ítem `{source_dock: src}`, un ítem `{sink_dock: snk}` y, por operación, un ítem
  elegible en cada muelle `d ∈ {dock(m) : m utilizable}` con peso `2·min{arm[m] : m utilizable, dock(m) = d}`.

Modelo: `x[i,r] ∈ {0,1}` por ítem y recurso elegible, `Σ_r x[i,r] = 1`, `Σ_i w[i,r]·x[i,r] ≤ cap(r)·C`
(`cap = 1` para máquinas y vehículos, `cap = dock_capacity[d]` para muelles), `C` entera `≥ 0`, minimizar `C`.
Valor de la relajación de la familia `F`: `R_F = min C`.

Backends: `CP_SAT` (`cp_model`, `num_workers = 1`, `random_seed`, `max_time_in_seconds`); `SCIP` y `HIGHS`
(`pywraplp`, `SetNumThreads(1)`, `SetTimeLimit(ms)`, `RELATIVE_MIP_GAP = 0` para que `OPTIMAL` sea óptimo
probado). Semilla de SCIP: `randomization/randomseedshift = <semilla>`. Semilla de HiGHS:
`random_seed = <semilla>` por la cadena de parámetros de `pywraplp`; la llamada devuelve `False`, pero la
opción se aplica en `Solve()` (con 1 hilo el número de nodos cambia con la semilla de forma determinista y la
semilla 0 coincide con el valor por defecto de HiGHS; test `test_highs_seed_changes_search`), por lo que se
registra `seed_applied = true` (véase §8, hallazgo). Estados sin reinterpretar; los códigos de `pywraplp`
distintos de OPTIMAL/FEASIBLE/INFEASIBLE/MODEL_INVALID se registran como `UNKNOWN`. `best_bound_ticks =
ceil(cota dual − 1e-6)`, válida porque `C` es entera. Instancia sin certificado T07 (`BoundUnavailable`):
`UNSUPPORTED`, sin resolver.

## 3. Prueba de validez: `T07_F ≤ R_F ≤ Cmax` de todo plan válido

Se usan solo los hechos del validador F2–F7 de `docs/math/p15-certified-bounds.md` §1.

**`R_F ≤ Cmax`.** Sea un plan válido con makespan `Cmax`. Basta construir una asignación factible con
`C = Cmax`; como `R_F` es el mínimo, `R_F ≤ Cmax`.

- *machine_load.* Asígnese el ítem de `o_k` a la máquina `m_k` elegida por el plan (utilizable por F2: tiene
  brazo permitido). Por F2–F4 su ocupación `[L.start, U.end)` mide `L + PROCESS + U ≥ 2·arm[m_k] + p(o_k,m_k)`
  = peso del ítem en `m_k`. Por F4 las ocupaciones de una máquina son disjuntas y por F7 están en `[0, Cmax]`:
  la suma de pesos asignados a cada máquina es `≤ Cmax = 1·C`.
- *vehicle_load.* La misión `k` de la pieza (carga C/C_source, MOVE, descarga D/D_sink; F5) ocupa su vehículo,
  compatible con la clase de carga (F5, luego elegible), durante `[carga.start, descarga.end)`, que mide al
  menos la suma de sus dos servicios (MOVE `≥ 0`, F7). Por F2, `C_source ≥ src`, `D_sink ≥ snk` y D, C de
  `o_k` en `m_k` duran `≥ arm[m_k] ≥ a_k`: la misión mide `≥` su peso. Asígnese cada misión al vehículo del
  plan; las reservas de un vehículo son disjuntas (F5) y están en `[0, Cmax]` (F7): carga `≤ Cmax`.
- *dock_load.* Por F6, C_source ocupa el muelle origen, D_sink el destino, y D y C de `o_k` el muelle
  `d = dock(m_k)`, cada uno durante toda su duración (F2) dentro de `[0, Cmax]` (F7). C_source `≥ src`,
  D_sink `≥ snk`, y D + C de `o_k` duran `≥ 2·arm[m_k] ≥ 2·min{arm[m] : dock(m) = d}` = peso del ítem en `d`.
  Asígnese cada ítem al muelle que usa el plan. En cada muelle las ocupaciones no se solapan más allá de su
  capacidad (F6), luego la carga de `d` es `≤ capacity(d)·Cmax`.

En los tres casos `x` del plan y `C = Cmax` (entero) cumplen todas las restricciones.

**`R_F ≥ T07_F`.** La cota T07 es `max_S ⌈W(S)/cap(S)⌉` sobre conjuntos `S` de recursos, con `W(S)` la suma
de los pesos mínimos de los elementos cuyos recursos posibles están contenidos en `S`. En toda solución
`(x, C)` de la relajación, cada ítem con recursos elegibles `⊆ S` está asignado a un recurso de `S` con peso
`≥` su peso mínimo en T07 (machine_load: `occ(o) = min_m (2·arm[m] + p)`; vehicle_load: la suma de los pesos de
las misiones de la pieza es exactamente `w_j = src + snk + Σ_k 2·armo(o_k)` y todas van a `P_j ⊆ S`;
dock_load: `2·min{arm[m] : dock(m) = d} ≥ 2·armo(o)`, y los servicios de origen y destino tienen el mismo
peso). Sumando sobre `S`: `W(S) ≤ Σ_{r∈S} carga(r) ≤ cap(S)·C`, y como `C` es entera `C ≥ ⌈W(S)/cap(S)⌉`.

Por tanto `T07_F ≤ R_F ≤ Cmax`. `R_F` es una cota inferior válida del makespan validado, pero **no está
certificada** salvo que coincida con `T07_F` (el certificado T07 es el único verificable de forma
independiente).

## 4. Coste de cómputo declarado antes de medir (AGENTS.md §13.3)

Declarado en el contrato y el protocolo congelado antes de ejecutar: 648 filas (8 instancias × 3 familias ×
3 solvers × 3 presupuestos × 3 semillas), 576 resoluciones (las 81 filas de `p1_alternatives` son
`UNSUPPORTED` sin resolver), presupuesto por resolución 30/300/1800 s de pared como límite del solver,
1 hilo, 1 proceso simultáneo, memoria < 1 GB, duración esperada < 10 min (prototipo del Decisor: < 0,05 s por
modelo). Se midió primero el tramo de 30 s para comprobar la condición de parada (más de 4 combinaciones no
OPTIMAL); no se activó. Coste real: 216 filas de 30 s en ≈ 2 s de pared; las 432 de 300/1800 s en pocos
segundos más.

## 5. Comandos de regeneración

Desde la raíz del árbol:

```bash
PYTHONPATH=src python tools/p15_relaxation_solvers/run.py \
    --protocol experiments/p15_relaxation_solvers.yaml --out results/p15_relaxation_solvers/runs.jsonl
python tools/p15_relaxation_solvers/report.py --runs results/p15_relaxation_solvers/runs.jsonl \
    --out results/p15_relaxation_solvers/summary.md \
    --manifest results/p15_relaxation_solvers/manifest.json --protocol experiments/p15_relaxation_solvers.yaml
```

`run.py` es reanudable (no repite claves presentes en `--out`); `--budgets 30 --seeds 0` repite un tramo.
`summary.md` sale byte a byte igual de `report.py` sobre el mismo `runs.jsonl`.

## 6. Resultados

648 filas; los tres solvers dan `OPTIMAL` en las 189 resoluciones de cada solver de las 7 instancias
soportadas (63 por presupuesto), con `best_bound_ticks = objective_ticks`; los tres solvers dan el mismo
valor en cada (instancia, familia) y ese valor es igual a la cota T07 de la familia en los 21 pares
(`certified = true` en las 567 filas resueltas). Ningún valor supera un makespan validado de la línea base.

| Instancia | machine_load (T07 = R) | vehicle_load (T07 = R) | dock_load (T07 = R) |
|---|---|---|---|
| `instances/stress/two_alviks_high_load.yaml` | 160 | 104 | 32 |
| `instances/demo/alvik_bottleneck.yaml` | 12 | 16 | 4 |
| `instances/demo/cell_d05.yaml` | 42 | 10 | 12 |
| `instances/demo/expanded_d05.yaml` | 50 | 12 | 12 |
| `instances/tiny/p1_alternatives.yaml` | UNSUPPORTED | UNSUPPORTED | UNSUPPORTED |
| `instances/tiny/p2_competing.yaml` | 15 | 12 | 6 |
| `instances/perturbations/portable_cell_d05.json` | 4 | 4 | 2 |
| `instances/benchmarks/route_templates_d05.json` | 12 | 10 | 6 |

Tiempo (telemetría de pared, no reproducible; detalle en `summary.md`): mediana por solver y presupuesto
entre 0,001 y 0,006 s; máximo 0,385 s (CP-SAT, primera resolución de la instancia de estrés). Calidad y
tiempo se reportan por separado: en calidad los tres solvers empatan en todos los casos.

## 7. Hipótesis (congeladas en el protocolo; se publican con el resultado que sale)

Regla de H-T08-1: OPTIMAL en todas las resoluciones de 30 s de las instancias soportadas → POSITIVE; si no,
NEGATIVE. Regla de H-T08-2: alguna fila OPTIMAL por encima de la cota T07 → POSITIVE; ninguna y todos los
pares cubiertos por un OPTIMAL → NEGATIVE; si no, INCONCLUSIVE.

- H-T08-1: POSITIVE — las 189 resoluciones de 30 s (7 instancias × 3 familias × 3 solvers × 3 semillas) son
  OPTIMAL.
- H-T08-2: NEGATIVE — ninguna fila OPTIMAL supera la cota T07 de su familia y los 21 pares tienen filas
  OPTIMAL: en esta batería la forma exacta de asignación no mejora las cotas de carga de T07.

Lectura: la cota T07 de carga no depende de CP-SAT (tres solvers independientes confirman el mismo valor de
la relajación exacta) y en esta batería las fórmulas cerradas de promedio ya alcanzan el valor exacto de la
relajación de asignación. No se abre ninguna tarea para cambiar este resultado (AGENTS.md §13.2).

## 8. Limitaciones y hallazgos

- El resultado cubre solo la batería congelada de P15 (8 instancias, 7 con certificado) y las tres familias
  de carga; `job_chain` y `machine_window` no son relajaciones de carga y quedan fuera.
- Hallazgo: con OR-Tools 9.15.6755, `SetSolverSpecificParametersAsString` de `pywraplp` devuelve `False` para
  HiGHS incluso con opciones válidas, pero la cadena se aplica en `Solve()` (una opción inválida como
  `random_seed: 1` hace fallar la resolución con `MODEL_INVALID_SOLVER_PARAMETERS`, y `random_seed = k` cambia
  el número de nodos). El valor de retorno no sirve para saber si la semilla se aplicó.
- HiGHS escribe su cabecera por la salida estándar del proceso aunque se llame a `SuppressOutput()`; `run.py`
  escribe las filas solo en `--out` y el progreso por la salida de error.
