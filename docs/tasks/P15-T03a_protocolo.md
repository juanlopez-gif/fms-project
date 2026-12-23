# P15-T03a — Protocolo congelado de la línea base de P15, runner reanudable y piloto

Rama `task/P15-T03a-protocolo-linea-base`, base `main` caab0a0. Tipo SCIENTIFIC, riesgo HIGH.
Esta tarea **no lanza la campaña**: la lanza P15-T03b (desacoplada) y la recoge P15-T03c.

- Protocolo: `experiments/p15_baseline.yaml` (congelado el 2026-12-23; batería, semillas y presupuestos no se
  cambian después de P15-T03, AGENTS.md §13.1).
- Runner: `tools/p15_baseline/run.py` (+ `README.md`); estimador de coste: `tools/p15_baseline/estimate.py`.
- Piloto: `docs/tasks/P15-T03a_piloto/runs.jsonl` y `manifest.json` (planes y logs en `artifacts/`, sin versionar).
- Tests: `tests/integration/test_p15_baseline.py`.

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
  trabajo por segundo nominal); es el límite que fija el plan y sobre el que se exige reproducibilidad.
- `max_iterations` es solo un tope: el portfolio para antes, al agotar el plazo o tras una iteración sin mejora.
- `bound_seconds = min(bound_seconds_max, solver_config.max_time_seconds de la instancia)`: el recorte evita que
  `fms solve` rechace la ejecución (P-25). En el piloto: a 30 s, 3.0 s en todas salvo alvik_bottleneck (1.0 s, su tope); la instancia de estrés a 300 s, 16.0 s (su tope).
- `wall_cap_seconds` es el tope de pared de `fms solve` + `fms verify`; al superarlo el runner mata el grupo de
  procesos y la fila es `TIMEOUT`, `executable: false`, sin makespan.
- Se registran por fila los límites deterministas (`routing_seconds`, `max_iterations`, `bound_seconds`,
  `budget_limit_units`, `budget_used_units`, `budget_units_per_nominal_second`, `wall_safety_cap_hit`) y los de
  reloj (`budget_wall_seconds`, `wall_cap_seconds`, `wall_seconds`, `verify_wall_seconds`) y `nominal_per_wall`.

**Qué se registra por ejecución.** Primer plan válido (`first_valid_nominal_seconds` = primer punto de la curva),
mejor plan validado (`makespan`, solo si `fms solve` lo declara executable **y** `fms verify` sale con 0), cota
(`best_bound`, `bound_method`), brecha `gap = (makespan − best_bound) / makespan` nombrando la cota, memoria máxima
(`peak_rss_kib` = `ru_maxrss` del subproceso de `fms solve` por `os.wait4`), pared y curva de mejora
`[{nominal_seconds, makespan}]` tomada de `incumbent_history`. Las magnitudes no se combinan en una cifra.
Estados tal cual (`solve_status`); el runner solo añade `ERROR` (sin JSON con estado) y `TIMEOUT`; `OPTIMAL` solo
con `best_bound == makespan` (si no, `status` FEASIBLE y `solve_status` conserva lo dicho).

## 2. Declaración de coste (AGENTS.md §13.3)

Derivada del piloto con `python tools/p15_baseline/estimate.py experiments/p15_baseline.yaml
docs/tasks/P15-T03a_piloto/runs.jsonl`. Regla: la pared de una ejecución a W se estima escalando linealmente la
del piloto a 30 s (`fms solve` + `fms verify`), `min(wall_cap(W), pared_30 · W / 30)`; cada tramo dura
max(trabajo / procesos, su ejecución más larga); los tramos se lanzan uno tras otro. La regla es conservadora:
la instancia de estrés a 300 s tardó 87 s, frente a los 548 s que da el escalado lineal.

| Concepto | Valor |
|---|---|
| Ejecuciones | 72 = 8 instancias × 3 semillas × 3 presupuestos |
| Presupuesto por ejecución | 30 s, 300 s o 1800 s de usuario (límites deterministas de la tabla anterior); tope de pared 120 / 660 / 3660 s |
| Procesos simultáneos | 4 (× 1 worker CP-SAT) |
| Memoria esperada | pico del piloto 236 MB (estrés a 300 s); declarado 944 MB por proceso (× 4 de margen para 1800 s); 3776 MB con 4 procesos (< 10 240 MB) |
| Duración estimada | 11 426 s (≈ 3,2 h) |
| Peor caso | 26 640 s (≈ 7,4 h): todas las ejecuciones agotan su tope de pared |
| Tramos (reanudables) | `b30` 24 ejecuciones ≈ 118 s; `b300` 24 ≈ 1180 s; `b1800_s0`, `b1800_s1`, `b1800_s2` 8 cada uno ≈ 3376 s |

H-T03a (de diseño): **POSITIVE** — el protocolo cubre estrés, las tres demos y una instancia de cada categoría,
3 semillas y 30/300/1800 s, y su duración estimada (3,2 h; peor caso 7,4 h) cabe en 24 h con 4 núcleos y
< 10 GB. No hizo falta ninguna reducción.

## 3. Piloto

Árbol de la tarea, commit `7bb61b537630644bc80575fd2f91157b127ced52` (src/ e instances/ idénticos a main caab0a0 y
a la cabeza de la rama), OR-Tools 9.15.6755, Python 3.12.3, 4 procesos. Comandos (desde la raíz):

```sh
python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out artifacts/p15_t03a_pilot --budgets 30 --seeds 0
python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out artifacts/p15_t03a_pilot --budgets 300 --seeds 0 --instances instances/stress/two_alviks_high_load.yaml
```

Después del piloto solo cambió el bloque `cost` del protocolo (y el texto de `translation_rule` con la relación
medida); los límites no cambiaron, así que no se repitió: `manifest.json` lleva `protocol_sha256` del protocolo
congelado y `pilot_protocol_sha256` (f6ca9643…) del que usó el piloto.

| Instancia | W | Estado | executable | makespan | cota (nombre) | gap | primer plan (s nom.) | puntos curva | pico memoria (MB) | pared (s) | nominal usado (s) | pared/nominal | parada |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| instances/demo/alvik_bottleneck.yaml | 30 | FEASIBLE | true | 197 | 36 (cp_sat_free_assignment_timing_relaxation) | 0.8173 | 0.21 | 13 | 126 | 5.613 | 7.77 | 0.723 | NEIGHBORHOODS_SAMPLED |
| instances/demo/cell_d05.yaml | 30 | FEASIBLE | true | 153 | 51 (cp_sat_free_assignment_timing_relaxation) | 0.6667 | 1.09 | 11 | 163 | 27.855 | 20.75 | 1.342 | NEIGHBORHOODS_SAMPLED |
| instances/demo/expanded_d05.yaml | 30 | FEASIBLE | true | 284 | 74 (cp_sat_free_assignment_timing_relaxation) | 0.7394 | 3.85 | 11 | 172 | 54.909 | 21.08 | 2.605 | BUDGET_EXHAUSTED |
| instances/tiny/p1_alternatives.yaml | 30 | **ERROR** | false | — | — | — | — | 0 | 108 | 1.457 | — | — | — |
| instances/tiny/p2_competing.yaml | 30 | FEASIBLE | true | 22 | 21 (cp_sat_free_assignment_timing_relaxation) | 0.0455 | 0.18 | 2 | 123 | 2.261 | 1.76 | 1.284 | NEIGHBORHOODS_SAMPLED |
| instances/perturbations/portable_cell_d05.json | 30 | FEASIBLE | true | 12 | 10 (cp_sat_free_assignment_timing_relaxation) | 0.1667 | 0.07 | 1 | 121 | 1.859 | 0.13 | 14.754 | NEIGHBORHOODS_SAMPLED |
| instances/benchmarks/route_templates_d05.json | 30 | FEASIBLE | true | 24 | 18 (cp_sat_free_assignment_timing_relaxation) | 0.25 | 0.12 | 2 | 122 | 2.163 | 1.17 | 1.842 | NEIGHBORHOODS_SAMPLED |
| instances/stress/two_alviks_high_load.yaml | 30 | FEASIBLE | true | 1258 | 186 (cp_sat_free_assignment_timing_relaxation) | 0.8521 | 6.46 | 3 | 209 | 54.811 | 20.87 | 2.626 | NEIGHBORHOODS_SAMPLED |
| instances/stress/two_alviks_high_load.yaml | 300 | FEASIBLE | true | 1257 | 186 (cp_sat_free_assignment_timing_relaxation) | 0.852 | 5.15 | 7 | 235 | 86.971 | 209.84 | 0.414 | NEIGHBORHOODS_SAMPLED |

- Ningún estado OPTIMAL, UNKNOWN ni TIMEOUT. Un **ERROR**: `p1_alternatives` sale con código 2
  (`{"error": "KeyError", "detail": "None"}`), igual que en la campaña P14 (hallazgo abierto P14-T05a-NF2). Se
  publica tal cual; la regla de selección no se cambia por ello.
- Todas las curvas salen de `incumbent_history` (ninguna ejecución necesitó la curva de un solo punto).
- Los makespans son los mejores planes encontrados con este presupuesto; nada aquí es óptimo ni demostrado. La
  instancia de estrés es una **instancia simulada**: no hay célula física.
- Relación pared/nominal por instancia (pared de `fms solve` / segundos nominales usados): alvik_bottleneck 0.72,
  cell_d05 1.34, expanded_d05 2.61, p2_competing 1.28, portable_cell_d05 14.75 (0.13 s nominales: la pared es
  carga y publicación), route_templates_d05 1.84, estrés 2.63 a 30 s y 0.41 a 300 s. No es constante: depende del
  trabajo no contado (construir modelos CP, reproducir candidatos) y de la carga de la máquina (a 30 s corrían 4
  procesos; a 300 s, uno). Por eso la reproducibilidad se exige sobre el límite determinista y la pared solo se
  registra; en las instancias pesadas una ejecución de «30 s» tarda ≈ 55 s de pared.

## 4. Cómo lanzar la campaña (P15-T03b)

Sobre un clon o worktree del commit de `main` que integre esta tarea, sin `state/`, desde su raíz y con el
`fms_venv` (el runner pone `<árbol>/src` en `PYTHONPATH` de cada subproceso):

```sh
OUT=$HOME/fms_agent_runs/tasks/P15-T03b/p15_baseline   # fuera del repositorio
setsid nohup "$HOME/fms_venv/bin/python" tools/p15_baseline/run.py \
    --protocol experiments/p15_baseline.yaml --out "$OUT" > "$OUT.log" 2>&1 &
echo $! > "$HOME/fms_agent_runs/tasks/P15-T03b/campaign.pid"
```

- Reanudación: relanzar **el mismo comando** con el mismo `--out`. Las filas completas de `$OUT/runs/` no se
  repiten; las ausentes o ilegibles (ejecución interrumpida) se repiten desde cero. `runs.jsonl` y
  `manifest.json` se reescriben al final de cada invocación con todas las filas presentes.
- Por tramos: `--budgets 30` (b30), `--budgets 300` (b300), `--budgets 1800 --seeds 0` (b1800_s0), etc.
- Resultado para P15-T03c: `$OUT/runs.jsonl` (72 filas) y `$OUT/manifest.json`; `$OUT/work/` y `$OUT/logs/`
  quedan como evidencia local (no se versionan).

## 5. Salida del oráculo

`"$HOME/fms_venv/bin/python" -I /home/iselenovo/fms_agent_runs/tasks/P15-T03a/check_t03a.py` en la raíz del árbol:

```
ORACLE PASS (8 instances, 3 seeds, 3 budgets, 72 runs, estimated 11426 s, 4 processes, pilot 9 runs)
```
