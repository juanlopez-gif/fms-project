# P15-T09a — Protocolo congelado y piloto de la referencia compacta (`spatial-reference`)

Tarea SCIENTIFIC, riesgo HIGH. Primera de tres (T09a protocolo y piloto; T09b lanza la campaña; T09c la recoge).
Este informe **no** compara con la línea base ni evalúa H15-3: eso es de P15-T09c.

## 1. Protocolo

Fichero: `experiments/p15_reference.yaml` (sha256 `5c027a9ff9199c45443b8ac7e6969cb6486006a9095d29945768de27ef59cb0a`),
congelado el 2026-12-24 sobre `main` `ea21f18`.

- **Método:** `fms solve --profile spatial-reference --routing-seconds R --stage-profile` del árbol
  (`PYTHONPATH=<árbol>/src`), seguido de `fms verify` del plan publicado. `spatial-reference` rechaza
  `--max-iterations` y `--bound-seconds`: el runner no los pasa y la fila los deja en `null`.
- **Mismo pedido que la línea base (AGENTS.md §13.1):** las 8 instancias de `experiments/p15_baseline.yaml` con
  el mismo `path`, `content_hash` y orden; semillas `[0, 1, 2]`; presupuestos de usuario W = 30, 300 y 1800 s.
- **Procesos y memoria:** `processes: 2`, `memory_cap_mb: 5120` por ejecución (2 × 5120 = 10240 MB),
  `solver_workers: 1` (se escribe en `solver_config.workers` de la variante).

### Regla de traducción W → límites (sin constantes por instancia)

| W (s) | routing_seconds = 0,5 W | solver_seconds = 0,25 W | wall_cap_seconds = 2 W + 60 |
|---:|---:|---:|---:|
| 30 | 15,0 | 7,5 | 120 |
| 300 | 150,0 | 75,0 | 660 |
| 1800 | 900,0 | 450,0 | 3660 |

- `routing_seconds` se pasa como `--routing-seconds`, que en la referencia es el **plazo de pared de la
  construcción** (grafos de vehículo, autómatas y modelo CP-SAT conjunto; `spacetime_model.build_model`). Si se
  agota, fms devuelve `UNKNOWN` con `BUDGET_EXHAUSTED` y no invoca el solver; la fila lo copia tal cual.
- `solver_seconds` se escribe en `solver_config.max_time_seconds` de la variante de instancia: es el límite de
  **pared de cada pasada CP-SAT**. La referencia hace **hasta dos pasadas**, cada una con el límite completo:
  la primera minimiza el makespan; si encuentra solución, la segunda minimiza el movimiento con el makespan
  fijado. Por eso `solver_seconds` es 0,25 W: construcción + 2 pasadas ≤ 0,5 W + 2 × 0,25 W = W. Carga,
  publicación y `fms verify` quedan bajo el tope `wall_cap_seconds` (al superarlo, `TIMEOUT`).
- El `solver_config.max_time_seconds` propio de cada instancia no se usa; el mismo 0,5 W / 0,25 W vale para las
  ocho. Ninguna regla mira nombres ni resultados de instancia.
- **La búsqueda de la referencia es de reloj de pared y NO determinista.** Con la misma semilla y los mismos
  límites, estado, makespan, cota y tiempos pueden cambiar entre repeticiones y con la carga de la máquina
  (incluido cuántos procesos corren a la vez). Lo reproducible por fila son los límites declarados
  (`routing_seconds`, `solver_seconds`, `memory_cap_mb`, `wall_cap_seconds`), no el resultado.

### Tope de memoria (runner)

`tools/p15_baseline/run.py` suma `VmRSS` de `/proc` de todos los procesos del grupo de la ejecución en cada
vuelta del bucle de espera (cada 0,05 s) y mata el grupo al superar `memory_cap_mb`: la fila queda en `MEMOUT`,
estado del runner (no del solver; lo que dijo fms, si llegó a decir algo, queda en `solve_status`). También es
`MEMOUT` una ejecución cuyo `ru_maxrss` final supera el tope aunque el muestreo no lo viera. Las filas de este
protocolo añaden `solver_seconds`, `memory_cap_mb`, `solver_workers` y `peak_group_rss_kib` (máximo de la suma
muestreada). El protocolo de la línea base (sin esas claves) da las mismas órdenes y filas que antes
(`check_preserve.py`: PASS).

## 2. Piloto (semilla 0, W = 30 s, 8 instancias, 2 procesos, tope 5120 MB)

Comando (desde la raíz, con el commit `6ff5524` que contiene protocolo y runner, árbol limpio):

```sh
python tools/p15_baseline/run.py --protocol experiments/p15_reference.yaml --out artifacts/p15_t09a_pilot \
    --seeds 0 --budgets 30
```

Filas: `docs/tasks/P15-T09a_piloto/runs.jsonl`; manifiesto: `docs/tasks/P15-T09a_piloto/manifest.json`
(commit `6ff55242e22f73d2b0678456c32e4b724d938f2a`, OR-Tools 9.15.6755, Python 3.12.3, `protocol_sha256` del
protocolo final). Duración del piloto: 58 s de pared.

Después del piloto, el runner solo cambió en cómo decide `--max-iterations` y `--bound-seconds` para perfiles
que aceptan uno y no el otro (`spatial-decomposed`); para `spatial-reference` (ninguno) y `spatial-portfolio`
(ambos) la orden es la misma, y el protocolo no cambió, así que el piloto no se repitió.

Estados copiados tal cual de `fms solve` (ninguno es estado del runner en este piloto). Pared = `fms solve`
medido por el runner; RSS = `ru_maxrss` de `fms solve`. Etapa dominante = la de mayor `wall_seconds` en
`stage_profile.stages` (siempre `search`, que en la referencia engloba construcción y CP-SAT); entre paréntesis,
lo que dice el plan: `build_runtime` y si se invocó el solver.

| instancia | estado | executable | makespan | best_bound | bound_method | pared (s) | RSS máx. (MB) | etapa dominante |
|---|---|---|---:|---:|---|---:|---:|---|
| two_alviks_high_load | UNKNOWN | false | — | null | joint_cp_sat | 18,2 | 2708 | search (construcción 15,1 s, BUDGET_EXHAUSTED, solver no invocado) |
| alvik_bottleneck | UNKNOWN | false | — | 0,0 | cp_sat_joint | 22,7 | 4909 | search (construcción 13,0 s, solver invocado sin solución) |
| cell_d05 | UNKNOWN | false | — | null | joint_cp_sat | 17,9 | 2252 | search (construcción 15,0 s, BUDGET_EXHAUSTED, solver no invocado) |
| expanded_d05 | UNKNOWN | false | — | null | joint_cp_sat | 17,8 | 2368 | search (construcción 15,0 s, BUDGET_EXHAUSTED, solver no invocado) |
| p1_alternatives | MODEL_INVALID | false | — | null | joint_cp_sat | 1,5 | 103 | search (`ValueError: spatial source/sink docks required`) |
| p2_competing | UNKNOWN | false | — | 0,0 | cp_sat_joint | 10,7 | 1009 | search (construcción 1,1 s, solver invocado sin solución) |
| portable_cell_d05 | UNKNOWN | false | — | 0,0 | cp_sat_joint | 9,7 | 451 | search (construcción 0,3 s, solver invocado sin solución) |
| route_templates_d05 | OPTIMAL | true (verify 0) | 24 | 24,0 | cp_sat_joint | 8,1 | 168 | search (construcción 0,3 s) |

- Las 8 ejecuciones terminaron con estado registrado, todas por debajo de W = 30 s de pared y del tope de
  120 s. Ninguna superó el tope de memoria (máximo 4909 MB, alvik_bottleneck, el 96 % de 5120 MB). La suma
  muestreada del grupo (`peak_group_rss_kib`) coincide con `ru_maxrss` en todas (un solo proceso por ejecución).
- Que la referencia dé plan en 1 de 8 casos a 30 s **no** decide la hipótesis de diseño: es un dato para P15-T09c.

## 3. Coste (AGENTS.md §13.3)

| concepto | valor |
|---|---|
| ejecuciones | 72 (8 instancias × 3 semillas × 3 presupuestos) |
| presupuesto por ejecución | W = 30 / 300 / 1800 s (construcción 0,5 W + 2 pasadas de 0,25 W); tope de pared 2 W + 60 |
| procesos simultáneos | 2 |
| memoria esperada | ≤ 5120 MB por proceso (tope que el runner aplica), ≤ 10240 MB simultáneos |
| duración estimada | 25 560 s ≈ 7,1 h |
| peor caso | 53 280 s ≈ 14,8 h (< 24 h) |

Regla de estimación (a priori, no depende de resultados por instancia; `estimate.py` no se ha cambiado porque su
regla escala el piloto a 30 s y aquí se declara una cota independiente del piloto):

- estimado = Σ_W W × 24 ejecuciones / 2 procesos = (30 + 300 + 1800) × 24 / 2 = 25 560 s: cada ejecución consume
  su W completo (construcción + dos pasadas) y los procesos van siempre llenos;
- peor caso = Σ_W wall_cap_seconds × 24 / 2 = (120 + 660 + 3660) × 24 / 2 = 53 280 s;
- memoria por proceso = `memory_cap_mb` (el tope corta la ejecución).

Tramos declarados en el protocolo (`cost.segments`): b30 (24 ejecuciones, 360 s estimados, 1440 s peor caso),
b300 (24, 3600 s, 7920 s), y b1800 por semilla (8 cada uno, 7200 s, 14 640 s). Cada tramo cabe en una sesión
salvo el peor caso de b1800 (4,1 h por semilla), que es el que T09b debe lanzar desacoplado.

Contraste con el piloto: el tramo b30 de la semilla 0 estimaba 8 × 30 / 2 = 120 s; el piloto duró 58 s
(suma de paredes 106,7 s / 2). La regla es conservadora porque las ejecuciones que agotan la construcción o no
tienen solución terminan antes de W.

## 4. Amenazas a la validez

1. **Búsqueda de pared no reproducible.** CP-SAT se limita con `max_time_in_seconds` (pared) y el plazo de
   construcción también es de pared: repetir una fila puede dar otro estado, makespan o cota, y la carga
   (2 procesos simultáneos) influye. En T09c solo los límites son comparables fila a fila.
2. **Construcción que agota `routing_seconds`.** A 30 s, 3 de 8 instancias (two_alviks_high_load, cell_d05,
   expanded_d05) acaban `UNKNOWN` con `BUDGET_EXHAUSTED` sin invocar el solver; el plazo se comprueba entre
   pasos y puede excederse un poco (15,11 s frente a 15,0 s en two_alviks_high_load).
3. **Memoria.** La RSS crece con la construcción: a 30 s cell_d05 llega a 2,2 GB cortando a 15 s, y
   alvik_bottleneck al 96 % del tope. Con 150 s o 900 s de construcción es esperable que varias ejecuciones
   acaben en `MEMOUT`: es un resultado registrado del protocolo, no un fallo. El muestreo es cada 0,05 s; un
   pico más corto lo recoge la comprobación de `ru_maxrss` final (que también da `MEMOUT`). La suma de `VmRSS`
   cuenta dos veces las páginas compartidas, lo que solo puede adelantar el corte (conservador).
4. **Instancia sin dock fuente/sumidero.** p1_alternatives es `MODEL_INVALID` para la referencia
   (`spatial source/sink docks required`): es estructural y no cambiará con el presupuesto.
5. **Cotas triviales.** En las ejecuciones `UNKNOWN` con solver invocado `best_bound` es 0,0: es la cota que da
   fms y se copia tal cual; no es informativa.
6. **Máquina.** Esta sesión ve 4 núcleos (`nproc`) y 15,8 GB, no los 8 núcleos y 13 GB de AGENTS.md §13.3. Con
   2 procesos de 1 worker cada uno el protocolo cabe en ambos casos; la telemetría de pared depende de ello.
7. **Cambio de límite de la instancia.** La variante sustituye el `solver_config.max_time_seconds` de cada
   instancia por `solver_seconds` (cambia el hash de la variante, no el de la instancia del protocolo). El
   esquema solo exige que sea positivo; el runner valida la variante con el esquema antes de ejecutarla.

## 5. Resultado

El oráculo `check_t09a.py` acepta protocolo, piloto, manifiesto e informe; el peor caso (14,8 h) cabe en 24 h
con 2 procesos y 10 240 MB simultáneos, y el piloto a 30 s terminó las 8 ejecuciones con estado registrado sin
superar el tope de memoria.

RESULTADO H-T09a: POSITIVE
