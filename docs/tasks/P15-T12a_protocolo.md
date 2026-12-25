# P15-T12a — Protocolo congelado y piloto de la evaluación final emparejada

Tarea SCIENTIFIC, riesgo HIGH. Base: `main` 16d232e. Protocolo: `experiments/p15_final.yaml`
(sha256 `b2c89c1f05b6da0c007494ca61a194ce75fc1b847eff39234ba35d672d13e22f`). Runner:
`tools/p15_baseline/run.py` (modo `method.budget_selection`). Piloto: `docs/tasks/P15-T12a_piloto/`.
La campaña de 72 ejecuciones la lanza P15-T12b; la recoge y analiza P15-T12c. Este informe **no evalúa
H15-1 ni H15-2 y no compara cifras con la línea base**.

## 1. Protocolo

- **Motor final:** `fms solve --profile auto --budget-seconds W --decision both` del árbol (PYTHONPATH =
  `<árbol>/src`), tabla versionada `p15-t10a-v1` de P15-T10a (`spatial_portfolio` + `certified_bound` +
  `analytic_relaxation`), seguido de `fms verify` del plan. `--stage-profile` como en la línea base (telemetría
  fuera del `plan_hash`). Evaluador por defecto del ADR D-08: p4w1 (4 procesos simultáneos × 1 worker;
  `solver_workers: 1`).
- **Emparejado con** `experiments/p15_baseline.yaml` (P15-T03): las mismas 8 instancias (misma ruta,
  `content_hash` y orden), las mismas semillas `[0, 1, 2]`, los mismos presupuestos de usuario 30 / 300 / 1800 s y
  los mismos topes de pared `wall_cap_seconds` 120 / 660 / 3660 s. Nada de eso se cambia (AGENTS.md §13.1).
- **Sin** `routing_seconds`, `max_iterations` ni `bound_seconds_max` en los presupuestos: `fms solve
  --budget-seconds` los rechaza y los elige la tabla. El runner los rechaza también al cargar el protocolo.

### Regla de traducción

W va tal cual a `--budget-seconds`. La tabla `p15-t10a-v1` reparte W por etapas (plan 0,85 W; cota certificada
0,05 W; relajación analítica 0,05 W; el resto es reserva) y traduce la parte del plan a límites deterministas del
reloj de trabajo: segundos nominales n (regla lineal de T10a en función de 0,85 W y del número de misiones de
transporte), `budget_limit_units = ceil(n × 5500)` y `max_iterations = max(1, ceil(W))`. No usa nombres ni
resultados. El runner copia lo que eligió la selección (`budget_table_version`, `routing_seconds` = n,
`max_iterations`, `budget_limit_units`, `budget_used_units`, ganadores y cota certificada con nombre). La
reproducibilidad se exige sobre esos límites y consumos y sobre el makespan, **nunca sobre la pared**. La pared de
`fms solve` y la de `fms verify` se registran tal cual junto a la tolerancia de T10a, 1,2 W
(`wall_tolerance_seconds`, `within_wall_tolerance`, calculado sobre la pared de `fms solve`); si con 4 procesos se
supera, se publica así y no se toca la tabla en esta campaña.

### Plan de análisis (congelado antes de la campaña)

- **Emparejamiento:** por (instancia, semilla, presupuesto), es decir el mismo `run_id`, con
  `results/p15_baseline/runs.jsonl`: 72 pares. Un par incompleto se informa como ausente, sin imputar.
- **Primer plan válido:** `first_valid_wall_seconds` (pared, no reproducible), solo descriptivo.
- **Mejor plan:** makespan validado (`executable` = solve executable y `fms verify` exit 0). Diferencia relativa
  pareada d = (M_base − M_final) / M_base en pares con plan en ambos lados. Victoria del motor final si tiene plan y
  la base no, o ambos y M_final < M_base; derrota en el caso simétrico; empate si son iguales; sin caso si ninguno
  tiene plan.
- **Cota y brecha, sin mezclar:** la línea base publica `cp_sat_free_assignment_timing_relaxation` (relajación CP
  **sin certificado**); el motor final publica en `best_bound` / `bound_method` solo la **cota certificada**
  ganadora (P15-T07, aceptada por el verificador independiente) con su nombre; la relajación analítica sin
  certificado queda aparte (`uncertified_lower_bound`, `uncertified_bound_name`) y nunca entra en el gap. Cada gap
  = (Cmax − LB) / Cmax nombra su cota. Comparación primaria: gap publicado de cada lado con su cota; secundaria con
  la misma cota en ambos lados (la certificada solo depende de la instancia: (M_base − LB_cert) / M_base frente al
  gap del motor final).
- **Filas no ejecutables:** cuentan en las tablas de estados y como derrota del lado sin plan; fuera de las
  medianas de d y de gap (se informa cuántas).
- **Tamaño de efecto:** bootstrap pareado (remuestreo de pares completos), intervalo de percentiles al 95 %,
  10000 remuestras, semilla 20261225; estadísticos: mediana de d, proporción de victorias y mediana de
  (gap_base − gap_final).
- **H15-1** (W = 300 s; casos = pares con plan en al menos un lado): POSITIVE si las victorias son más de la mitad
  de los casos; NEGATIVE si no y el extremo superior del intervalo de la proporción de victorias es < 0,5;
  INCONCLUSIVE en el resto o con < 12 casos.
- **H15-2** (pares de los tres presupuestos con gap en ambos lados): POSITIVE si el extremo inferior del intervalo
  de la mediana de (gap_base − gap_final) es > 0; NEGATIVE si el superior es ≤ 0; INCONCLUSIVE si contiene valores
  positivos y no positivos o hay < 12 pares. Se publica nombrando las dos cotas y diciendo que la de la base no está
  certificada.

## 2. Cambios en el runner

Con `method.budget_selection` la orden es `fms solve --instance <variante> --out <work> --budget-seconds W
--decision both --stage-profile`; la variante con semilla se construye igual que en la línea base. La fila añade
`budget_seconds`, `decision` (del protocolo), `budget_table_version`, `winner_plan`, `winner_bound`,
`certified_lower_bound`, `certified_bound_name` (de `budget_selection.json`) y, como información,
`uncertified_lower_bound`, `uncertified_bound_name`, `wall_tolerance_seconds`, `within_wall_tolerance` y
`selection_gap`. Sin `budget_selection.json` (exit 2 en `p1_alternatives`, sin modelo espacial) la fila queda en
`ERROR` tal cual y los campos de la selección en `null`. El manifiesto añade `budget_selection`,
`budget_table_version` y `lock_sha256`. Los protocolos sin `budget_selection` (línea base, referencia) dan las
mismas órdenes y filas (`check_preserve.py` PASS; tests de la línea base y la referencia sin cambios en verde).

## 3. Piloto

Comando (desde la raíz del árbol, commit `25afd05`, OR-Tools 9.15.6755, Python 3.12.3):

```sh
python tools/p15_baseline/run.py --protocol experiments/p15_final.yaml --out /tmp/p15t12a/pilot2 --budgets 30 --seeds 0
```

8 ejecuciones, semilla 0, W = 30 s, 4 procesos simultáneos; duración total 34 s. Pared = `fms solve` + `fms
verify`; tolerancia de T10a 1,2 W = 36 s. RSS = `ru_maxrss` de `fms solve`.

| Instancia | Estado | executable | Makespan | Cota certificada (nombre) | Gap (cota) | límite / usado (u) | n (s nom.) | Pared solve + verify (s) | ≤ 1,2 W | RSS (MB) | Ganadores plan / cota | stop_reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `alvik_bottleneck.yaml` | FEASIBLE | true | 197 | 28 (job_chain) | 0.8579 (job_chain) | 182166 / 42708 | 33.121 | 4.9 + 0.5 = 5.4 | sí | 122 | spatial_portfolio / certified_bound | NEIGHBORHOODS_SAMPLED |
| `cell_d05.yaml` | FEASIBLE | true | 152 | 48 (machine_window) | 0.6842 (machine_window) | 127721 / 125758 | 23.222 | 24.8 + 2.0 = 26.8 | sí | 157 | spatial_portfolio / certified_bound | NEIGHBORHOODS_SAMPLED |
| `expanded_d05.yaml` | FEASIBLE | true | 284 | 70 (machine_window) | 0.7535 (machine_window) | 70290 / 70298 | 12.78 | 33.0 + 1.1 = 34.0 | sí | 159 | spatial_portfolio / certified_bound | BUDGET_EXHAUSTED |
| `p1_alternatives.yaml` | ERROR | false | — | — | — | — / — | — | 1.2 + 0.0 = 1.2 | sí | 101 | — / — | — |
| `p2_competing.yaml` | FEASIBLE | true | 22 | 19 (machine_window) | 0.1364 (machine_window) | 195338 / 9688 | 35.516 | 2.1 + 0.5 = 2.5 | sí | 119 | spatial_portfolio / certified_bound | NEIGHBORHOODS_SAMPLED |
| `portable_cell_d05.json` | FEASIBLE | true | 12 | 8 (job_chain) | 0.3333 (job_chain) | 227535 / 693 | 41.37 | 1.7 + 0.7 = 2.4 | sí | 117 | spatial_portfolio / certified_bound | NEIGHBORHOODS_SAMPLED |
| `route_templates_d05.json` | FEASIBLE | true | 24 | 16 (machine_window) | 0.3333 (machine_window) | 202582 / 6460 | 36.833 | 3.3 + 0.8 = 4.1 | sí | 118 | spatial_portfolio / certified_bound | NEIGHBORHOODS_SAMPLED |
| `two_alviks_high_load.yaml` | FEASIBLE | true | 1258 | 182 (machine_window) | 0.8553 (machine_window) | 30229 / 30836 | 5.496 | 29.4 + 1.2 = 30.6 | sí | 204 | spatial_portfolio / certified_bound | BUDGET_EXHAUSTED |

Observaciones (descriptivas, sin comparar con la línea base):

- 8/8 ejecuciones con estado registrado; 7 ejecutables (`fms verify` exit 0). `p1_alternatives` sale con exit 2
  (`--budget-seconds with --decision both needs a spatial instance`): estado `ERROR` tal cual, campos de la
  selección en `null`, sin tumbar el runner.
- En las 7 ejecutables ganó la cota certificada y el gap la nombra; ninguna cota certificada supera su makespan. En
  `alvik_bottleneck` la relajación analítica sin certificado (30) es mayor que la certificada (28): queda solo en
  `uncertified_lower_bound` y no entra en el gap.
- Todas las paredes de solve + verify quedan ≤ 1,2 W con 4 procesos simultáneos (la mayor, `expanded_d05`, 34,0 s).
- En `expanded_d05` y `two_alviks_high_load` el consumo supera el límite en 8 y 607 unidades (la última carga de
  trabajo se cobra entera, comportamiento de fms); se registra tal cual.
- **Reproducibilidad:** un piloto previo con la misma orden y el protocolo antes de fijar el bloque `cost` dio las
  mismas cifras deterministas en las 8 filas (estado, executable, makespan, `budget_limit_units`,
  `budget_used_units`, cota certificada y ganadores); `check_determinism.py` repite `cell_d05` s0 b30 con 1 proceso
  y da PASS.

## 4. Coste (AGENTS.md §13.3)

| Concepto | Valor |
|---|---|
| Ejecuciones | 72 (8 instancias × 3 semillas × 3 presupuestos) |
| Presupuesto por ejecución | W = 30 / 300 / 1800 s; tope de pared 120 / 660 / 3660 s |
| Procesos simultáneos | 4 (p4w1, 1 worker CP-SAT por proceso) |
| Memoria esperada | 940 MB por proceso declarados (pico del piloto 204 MB); 3760 MB simultáneos (< 10 GB; máquina 13 GB) |
| Duración estimada | 6580 s ≈ 1,8 h (tramos b30 74 s, b300 740 s, b1800_s0/s1/s2 1922 s cada uno) |
| Peor caso | 26640 s ≈ 7,4 h (todas las ejecuciones agotan su tope: (120 + 660 + 3660) × 24 / 4) |

Estimación: `python tools/p15_baseline/estimate.py experiments/p15_final.yaml PILOTO/runs.jsonl` sobre el piloto
preliminar (mismas órdenes y límites que el final): la pared de cada ejecución a W se escala linealmente desde la de
30 s, recortada por su tope; cada tramo dura max(trabajo / 4, su ejecución más larga); los tramos van uno tras otro.
Es una aproximación: las ejecuciones que paran pronto por `NEIGHBORHOODS_SAMPLED` probablemente no escalen con W
(sobreestima), y las que agotan el presupuesto escalan con él. La memoria declarada es el máximo entre la regla de
`estimate.py` (pico × 4 = 784 MB) y los 940 MB declarados para la línea base, que usa el mismo planificador y midió
270 MB a 1800 s. La campaña es reanudable y se lanza por tramos (P15-T12b).

## 5. Amenazas a la validez

- **Pared con 4 procesos simultáneos:** la pared y el primer plan válido dependen de la carga; solo los límites,
  consumos y makespans son reproducibles. Ambos lados se midieron con 4 procesos, pero en momentos distintos.
- **Reglas de traducción distintas:** la línea base usó límites fijados por el protocolo (0,7 W nominales,
  `max_iterations` = W, relajación CP de 0,1 W); el motor final usa la regla de T10a (≈ 0,85 W de pared para el plan
  con la regla lineal por misiones). La comparación es de interfaces a igual presupuesto de usuario W, no de igual
  esfuerzo nominal.
- **Cotas de distinta naturaleza:** relajación CP sin certificado en la base frente a cota certificada en el motor
  final; por eso el plan de análisis añade la comparación con la misma cota certificada en ambos lados y prohíbe
  decir "demostrado" con la relajación.
- **Instancia sin modelo espacial** (`p1_alternatives`): sin plan en el motor final por diseño de `--decision
  both`; cuenta como fila no ejecutable.
- **Coste estimado desde 30 s:** el escalado lineal es grueso; el peor caso declarado sí es una cota.

## 6. Resultado

H-T12a (de diseño): hay un protocolo congelado y emparejado con la línea base, con plan de análisis escrito antes
de medir, cuyo peor caso (7,4 h) cabe en 24 h con 3760 MB simultáneos, y cuyo piloto a 30 s registra el estado de
las 8 ejecuciones y lo que hizo la selección en cada fila, con la parte determinista reproducible.

RESULTADO H-T12a: POSITIVE
