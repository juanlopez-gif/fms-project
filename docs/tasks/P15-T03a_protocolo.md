# P15-T03a / P15-T03a2 — Protocolo congelado de la línea base de P15, runner reanudable y piloto

Rama `task/P15-T03a2-pared-y-unidades` (continúa `task/P15-T03a-protocolo-linea-base`, 0c9b5a3), base `main`
caab0a0. Tipo SCIENTIFIC, riesgo HIGH. Esta tarea **no lanza la campaña**: la lanza P15-T03b (desacoplada) y la
recoge P15-T03c.

- Protocolo: `experiments/p15_baseline.yaml` (congelado el 2026-12-23; batería, semillas y presupuestos no se
  cambian después de P15-T03, AGENTS.md §13.1). `curve_clock: wall`.
- Runner: `tools/p15_baseline/run.py` (+ `README.md`); estimador de coste: `tools/p15_baseline/estimate.py`.
- Piloto (repetido en P15-T03a2): `docs/tasks/P15-T03a_piloto/runs.jsonl` y `manifest.json` (planes y logs en
  `artifacts/p15_t03a2_pilot/`, sin versionar).
- Tests: `tests/integration/test_p15_baseline.py`.

**Nota de corrección respecto a P15-T03a (V-1 de su verificación).** La versión anterior de este informe, del
runner y del piloto rotulaba la curva de mejora y el primer plan válido como segundos *nominales*. Era falso: esos
tiempos salen de `incumbent_history[].elapsed_seconds` y `first_validated_seconds` del plan, que fms mide con
`elapsed() = wall() − started` (`src/fms/routing/parallel.py`), y `work_budget.wall()` es `perf_counter`
(«Wall clock for telemetry only»). Son **segundos de PARED**: telemetría **no reproducible**, que depende de la
carga de la máquina y de los procesos simultáneos. Con `src/` de solo lectura no existe un tiempo nominal por
incumbente. Desde P15-T03a2 la curva es `[{wall_seconds, makespan}]`, el primer plan es
`first_valid_wall_seconds`, el protocolo declara `curve_clock: wall`, y la parte **reproducible**, sobre la que se
exige la reproducibilidad, es el reloj de trabajo determinista: `budget_limit_units` (= `routing_seconds` ×
`budget_units_per_nominal_second`) y `budget_used_units`, obligatorios en cada fila executable y copiados tal cual
de la metadata del plan (el runner no los calcula). También se quitó el último recurso de la curva de un punto que
convertía unidades deterministas en un tiempo (`budget_used_units / 5500`): sin `incumbent_history` el punto va en
`first_validated_seconds` (pared) o, si falta, en la pared de `fms solve` medida por el runner (cota superior
honesta). Selección de instancias, semillas, presupuestos y regla de traducción **no cambian**.

## 1. Protocolo en palabras

**Método.** `fms solve --profile spatial-portfolio --portfolio-strategy portfolio --stage-profile`, con el fms del
árbol (`PYTHONPATH=<árbol>/src`). No se usa `auto`: resuelve al `default_solver_profile` de cada instancia, que es
`processing` (CP-SAT sin rutas, sin `--routing-seconds` ni `--max-iterations`) en 25 de las 28 instancias de la
batería P14 y en 4 de las 8 elegidas; con `auto` los tres presupuestos no llegarían al planificador en esas
instancias. `spatial-portfolio` es el método actual que `auto` elige en la instancia de estrés y en las demos d05
(`fms solve --help`: «Current method: auto (spatial-portfolio)») y el que usó la campaña static de P14.

**Regla de selección (estructural, fijada antes de medir).** Entran siempre la instancia simulada de estrés de
P15-T01 (`instances/stress/two_alviks_high_load.yaml`, content_hash `de03bfa9…`) y las tres demos de la batería
P14. De cada una de las otras cuatro categorías (tiny_exact, tiny, perturbation, benchmark) entra una instancia:
la de más operaciones en total; empate, más vehículos; empate, la primera en el orden de la batería. No se mira
ningún resultado previo ni el nombre. Resultado (cada `content_hash` es el de `experiments/p14_battery.yaml`):

| Categoría | Instancia | Operaciones | Vehículos |
|---|---|---|---|
| estrés (P15-T01) | instances/stress/two_alviks_high_load.yaml | 24 trabajos | — |
| demo | instances/demo/alvik_bottleneck.yaml | 4 | 1 |
| demo | instances/demo/cell_d05.yaml | 14 | 4 |
| demo | instances/demo/expanded_d05.yaml | 36 | 8 |
| tiny_exact | instances/tiny/p1_alternatives.yaml | 3 | 1 |
| tiny | instances/tiny/p2_competing.yaml | 3 | 1 |
| perturbation | instances/perturbations/portable_cell_d05.json | 1 (empate a 1/1: primera) | 1 |
| benchmark | instances/benchmarks/route_templates_d05.json | 3 | 1 |

**Semillas.** 0, 1 y 2 (de las 0..9 de P14). La semilla se fija como en P14: una variante de la instancia con
`solver_config.random_seed` y `seeds.solver` iguales a la semilla, escrita en `<out>/instances/`. El piloto usa la 0.

**Núcleos.** `processes: 4` ejecuciones simultáneas × `workers_per_process: 1` (las 8 instancias declaran
`solver_config.workers = 1`) = 4 de los 8 núcleos; el resto queda para el sistema y para no inflar la pared.

**Traducción reloj → determinista.** Con W el presupuesto de usuario de reloj (30, 300, 1800 s):

| W (s) | routing_seconds (nominales) = 0.7 W | max_iterations = W | bound_seconds_max = 0.1 W | wall_cap_seconds = 2 W + 60 |
|---|---|---|---|---|
| 30 | 21.0 | 30 | 3.0 | 120 |
| 300 | 210.0 | 300 | 30.0 | 660 |
| 1800 | 1260.0 | 1800 | 180.0 | 3660 |

- `routing_seconds` son segundos nominales del reloj de trabajo determinista de P12-T03 (5500 unidades de
  trabajo por segundo nominal; `budget_limit_units = routing_seconds × 5500`); es el límite que fija el plan y,
  con `budget_used_units`, aquello sobre lo que se exige reproducibilidad. No es el reloj de la curva.
- `max_iterations` es solo un tope: el portfolio para antes, al agotar el plazo o tras una iteración sin mejora.
- `bound_seconds = min(bound_seconds_max, solver_config.max_time_seconds de la instancia)`: el recorte evita que
  `fms solve` rechace la ejecución (P-25). En el piloto: a 30 s, 3.0 s en todas salvo alvik_bottleneck (1.0 s, su tope); la instancia de estrés a 300 s, 16.0 s (su tope).
- `wall_cap_seconds` es el tope de pared de `fms solve` + `fms verify`; al superarlo el runner mata el grupo de
  procesos y la fila es `TIMEOUT`, `executable: false`, sin makespan.
- Se registran por fila, por separado: (i) lo **determinista y reproducible**: los límites (`routing_seconds`,
  `max_iterations`, `bound_seconds`, `budget_limit_units`) y el consumo (`budget_used_units`,
  `budget_units_per_nominal_second`, `wall_safety_cap_hit`), copiados de la metadata del plan; (ii) la telemetría
  de **pared**, no reproducible: `budget_wall_seconds`, `wall_cap_seconds`, `wall_seconds`, `verify_wall_seconds`,
  la curva, el primer plan válido y `nominal_per_wall` (segundos nominales usados por segundo de pared).

**Qué se registra por ejecución.** Primer plan válido (`first_valid_wall_seconds`, segundos de PARED = primer punto
de la curva),
mejor plan validado (`makespan`, solo si `fms solve` lo declara executable **y** `fms verify` sale con 0), cota
(`best_bound`, `bound_method`), brecha `gap = (makespan − best_bound) / makespan` nombrando la cota, memoria máxima
(`peak_rss_kib` = `ru_maxrss` del subproceso de `fms solve` por `os.wait4`), pared (`wall_seconds`), curva de mejora
`[{wall_seconds, makespan}]` tomada de `incumbent_history` (PARED, `perf_counter` dentro de fms; no reproducible,
medida con los procesos simultáneos declarados) y consumo determinista (`budget_used_units`, `budget_limit_units`,
`budget_units_per_nominal_second`: lo reproducible). Las tres magnitudes no se combinan en una cifra.
Estados tal cual (`solve_status`); el runner solo añade `ERROR` (sin JSON con estado) y `TIMEOUT`; `OPTIMAL` solo
con `best_bound == makespan` (si no, `status` FEASIBLE y `solve_status` conserva lo dicho).

## 2. Declaración de coste (AGENTS.md §13.3)

Derivada del piloto repetido con `python tools/p15_baseline/estimate.py experiments/p15_baseline.yaml
docs/tasks/P15-T03a_piloto/runs.jsonl`. Regla: la pared de una ejecución a W se estima escalando linealmente la
del piloto a 30 s (`fms solve` + `fms verify`), `min(wall_cap(W), pared_30 · W / 30)`; cada tramo dura
max(trabajo / procesos, su ejecución más larga); los tramos se lanzan uno tras otro. La regla es conservadora:
la instancia de estrés a 300 s tardó 86,7 s, frente a los 571 s que da el escalado lineal.

| Concepto | Valor |
|---|---|
| Ejecuciones | 72 = 8 instancias × 3 semillas × 3 presupuestos |
| Presupuesto por ejecución | 30 s, 300 s o 1800 s de usuario (límites deterministas de la tabla anterior: 115 500, 1 155 000 y 6 930 000 unidades); tope de pared 120 / 660 / 3660 s |
| Procesos simultáneos | 4 (× 1 worker CP-SAT) |
| Memoria esperada | pico del piloto 235 MB (estrés a 300 s); declarado 940 MB por proceso (× 4 de margen para 1800 s); 3760 MB con 4 procesos (< 10 240 MB) |
| Duración estimada | 11 747 s (≈ 3,3 h) |
| Peor caso | 26 640 s (≈ 7,4 h): todas las ejecuciones agotan su tope de pared |
| Tramos (reanudables) | `b30` 24 ejecuciones ≈ 123 s; `b300` 24 ≈ 1226 s; `b1800_s0`, `b1800_s1`, `b1800_s2` 8 cada uno ≈ 3466 s |

H-T03a2 (de diseño): **POSITIVE** — el protocolo cubre la instancia simulada de estrés, las tres demos y una
instancia de cada categoría, 3 semillas y 30/300/1800 s, y su duración estimada (3,3 h; peor caso 7,4 h) cabe en
24 h con 4 núcleos y < 10 GB. No hizo falta ninguna reducción.

## 3. Piloto (repetido con el runner corregido)

Árbol de la tarea, commit `54a89fb648e78315385e3cb287dcc0e46ce83554` (runner corregido; `src/` e `instances/`
idénticos a main caab0a0 y a la cabeza de la rama), OR-Tools 9.15.6755, Python 3.12.3, 4 procesos. Comandos
(desde la raíz, con `~/fms_venv/bin/python`; el runner pone `<árbol>/src` en el `PYTHONPATH` de cada subproceso):

```sh
python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out artifacts/p15_t03a2_pilot --budgets 30 --seeds 0
python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out artifacts/p15_t03a2_pilot --budgets 300 --seeds 0 --instances instances/stress/two_alviks_high_load.yaml
```

Después del piloto solo cambió el bloque `cost` del protocolo (y sus comentarios); método, instancias, semillas,
`curve_clock` y límites no cambiaron, así que no se repitió: `manifest.json` lleva `protocol_sha256` del protocolo
congelado y `pilot_protocol_sha256` (76e3ef97…) del que usó el piloto.

Columnas: primer plan y pared en **segundos de pared** (no reproducibles); unidades = `budget_used_units` /
`budget_limit_units` del reloj de trabajo (reproducibles); pared/nominal = `wall_seconds` de `fms solve` /
(`budget_used_units` / 5500).

| Instancia | W | Estado | executable | makespan | cota (nombre) | gap | primer plan (s de pared) | puntos curva | unidades usadas / límite | pico memoria (MB) | pared fms solve (s) | pared fms verify (s) | pared/nominal | parada |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| instances/demo/alvik_bottleneck.yaml | 30 | FEASIBLE | true | 197 | 36 (cp_sat_free_assignment_timing_relaxation) | 0.8173 | 0.21 | 13 | 42 708 / 115 500 | 126 | 5.487 | 0.503 | 0.707 | NEIGHBORHOODS_SAMPLED |
| instances/demo/cell_d05.yaml | 30 | FEASIBLE | true | 153 | 51 (cp_sat_free_assignment_timing_relaxation) | 0.6667 | 1.07 | 11 | 114 121 / 115 500 | 163 | 29.655 | 1.858 | 1.429 | NEIGHBORHOODS_SAMPLED |
| instances/demo/expanded_d05.yaml | 30 | FEASIBLE | true | 284 | 74 (cp_sat_free_assignment_timing_relaxation) | 0.7394 | 3.54 | 11 | 115 916 / 115 500 | 173 | 56.431 | 1.325 | 2.678 | BUDGET_EXHAUSTED |
| instances/tiny/p1_alternatives.yaml | 30 | **ERROR** | false | — | — | — | — | 0 | — / — | 108 | 1.461 | — | — | — |
| instances/tiny/p2_competing.yaml | 30 | FEASIBLE | true | 22 | 21 (cp_sat_free_assignment_timing_relaxation) | 0.0455 | 0.17 | 2 | 9 688 / 115 500 | 123 | 2.259 | 0.452 | 1.282 | NEIGHBORHOODS_SAMPLED |
| instances/perturbations/portable_cell_d05.json | 30 | FEASIBLE | true | 12 | 10 (cp_sat_free_assignment_timing_relaxation) | 0.1667 | 0.07 | 1 | 693 / 115 500 | 121 | 1.865 | 0.502 | 14.802 | NEIGHBORHOODS_SAMPLED |
| instances/benchmarks/route_templates_d05.json | 30 | FEASIBLE | true | 24 | 18 (cp_sat_free_assignment_timing_relaxation) | 0.25 | 0.17 | 2 | 6 460 / 115 500 | 122 | 3.568 | 0.856 | 3.038 | NEIGHBORHOODS_SAMPLED |
| instances/stress/two_alviks_high_load.yaml | 30 | FEASIBLE | true | 1258 | 186 (cp_sat_free_assignment_timing_relaxation) | 0.8521 | 6.18 | 3 | 114 790 / 115 500 | 208 | 55.973 | 1.154 | 2.682 | NEIGHBORHOODS_SAMPLED |
| instances/stress/two_alviks_high_load.yaml | 300 | FEASIBLE | true | 1257 | 186 (cp_sat_free_assignment_timing_relaxation) | 0.852 | 5.12 | 7 | 1 154 146 / 1 155 000 | 235 | 86.665 | 1.705 | 0.413 | NEIGHBORHOODS_SAMPLED |

- Ningún estado OPTIMAL, UNKNOWN ni TIMEOUT. Un **ERROR**: `p1_alternatives` sale con código 2
  (`{"error": "KeyError", "detail": "None"}`), igual que en la campaña P14 (hallazgo abierto P14-T05a-NF2). Se
  publica tal cual; la regla de selección no se cambia por ello. Sus campos de unidades son `null`.
- Todas las curvas salen de `incumbent_history` (ninguna ejecución necesitó la curva de un solo punto). En todas,
  el último punto de la curva es ≤ la pared de su ejecución.
- `budget_limit_units` = `routing_seconds` × 5500 en todas las filas executable (115 500 a 30 s; 1 155 000 a 300 s).
  `expanded_d05` consume 115 916 unidades, 416 más que su límite (`BUDGET_EXHAUSTED`): el reloj de trabajo se
  comprueba entre pasos, no a mitad de uno; se registra tal cual.
- **Reproducibilidad comprobada.** Las 9 ejecuciones repiten las del piloto de P15-T03a (commit 7bb61b5, misma
  semilla, mismos límites): `budget_used_units` idéntico en las 9 y la misma secuencia de makespans de la curva en
  las 9; solo cambian los tiempos de pared (p. ej. estrés a 30 s: primer plan 6.46 → 6.18 s, pared 54.8 → 56.0 s),
  como se espera de telemetría de pared.
- Los makespans son los mejores planes encontrados con este presupuesto; nada aquí es óptimo ni demostrado. La
  instancia de estrés es una **instancia simulada**: no hay célula física.
- **Ejecuciones que superan en pared su presupuesto de usuario** (se declara; no se corrige cambiando límites):
  2 de 9 con la pared de `fms solve` (`expanded_d05` 56.4 s y estrés 56.0 s, ambas a W = 30 s), y 3 de 9 si se
  suma `fms verify` (además `cell_d05`, 29.7 + 1.9 = 31.5 s a W = 30 s). Ninguna llega a su `wall_cap_seconds`.
- Relación pared/nominal por instancia (pared de `fms solve` / segundos nominales usados): alvik_bottleneck 0.71,
  cell_d05 1.43, expanded_d05 2.68, p2_competing 1.28, portable_cell_d05 14.80 (0.13 s nominales: la pared es
  carga y publicación), route_templates_d05 3.04, estrés 2.68 a 30 s y 0.41 a 300 s. No es constante: depende del
  trabajo no contado (construir modelos CP, reproducir candidatos) y de la carga de la máquina (a 30 s corrían 4
  procesos; a 300 s, uno). Por eso la reproducibilidad se exige sobre `budget_limit_units`/`budget_used_units` y
  la pared solo se registra.

## 4. Cómo lanzar la campaña (P15-T03b)

Sobre un clon o worktree del commit de `main` que integre esta tarea, sin `state/`, desde su raíz y con el
`fms_venv` (el runner pone `<árbol>/src` en `PYTHONPATH` de cada subproceso):

```sh
OUT=$HOME/fms_agent_runs/tasks/P15-T03b/p15_baseline   # fuera del repositorio
PID_FILE=$HOME/fms_agent_runs/tasks/P15-T03b/campaign.pid
mkdir -p "$OUT"
setsid nohup "$HOME/fms_venv/bin/python" tools/p15_baseline/run.py \
    --protocol experiments/p15_baseline.yaml --out "$OUT" --pid-file "$PID_FILE" \
    > "$OUT.log" 2>&1 < /dev/null &
```

- El fichero de PID lo escribe el propio `run.py` con `os.getpid()` (`--pid-file`), así que contiene el PID del
  proceso `run.py` y no el de `setsid` (hallazgo NF-2 de la verificación de P15-T03a: `echo $!` puede guardar el
  de `setsid`). La campaña ha terminado cuando `! kill -0 "$(cat "$PID_FILE")"`.
- Detener la campaña: cada `fms solve` corre en una sesión y un grupo de procesos propios, así que matar `run.py`
  no los detiene. Primero se anotan sus hijos, luego se mata `run.py` y después el grupo de cada `fms solve`:
  `P=$(cat "$PID_FILE"); C=$(pgrep -P "$P"); kill -KILL "$P"; for c in $C; do kill -KILL -- "-$c"; done`.
- Reanudación: relanzar **el mismo comando** con el mismo `--out`. Las filas completas de `$OUT/runs/` no se
  repiten; las ausentes o ilegibles (ejecución interrumpida) se repiten desde cero. `runs.jsonl` y
  `manifest.json` se reescriben al final de cada invocación con todas las filas presentes.
- Por tramos: `--budgets 30` (b30), `--budgets 300` (b300), `--budgets 1800 --seeds 0` (b1800_s0), etc.
- Resultado para P15-T03c: `$OUT/runs.jsonl` (72 filas) y `$OUT/manifest.json`; `$OUT/work/` y `$OUT/logs/`
  quedan como evidencia local (no se versionan).

## 5. Salida del oráculo

`"$HOME/fms_venv/bin/python" -I /home/iselenovo/fms_agent_runs/tasks/P15-T03a2/check_t03a2.py` en la raíz del árbol:

```
ORACLE PASS (8 instances, 3 seeds, 3 budgets, 72 runs, estimated 11747 s, 4 processes, pilot 9 runs)
```
