# P14-T05a — Diseño congelado de la campaña P14 (P14-T05)

Estado: **DISEÑO CONGELADO (P14-T05a2)**. Las configs, el plan y el piloto son los medidos; el diseño no se
ajustó tras ver resultados del piloto (ver «Historia»).

## Coste declarado del piloto (antes de ejecutarlo)

Ejecutado una vez, secuencial, 1 proceso, en `~/fms_project` (rama de la tarea, `src/` e `instances/` = c4a03ce,
árbol limpio: `dirty=false` en los tres manifest), con
`PYTHONPATH=$PWD/src ~/fms_venv/bin/python -m fms.cli experiment run /tmp/t05a_pilot/cfg/<k>.yaml --out /tmp/t05a_pilot/out_<k>`.
Declarado: ≈112 ejecuciones static (≲30 min), 3 instancias × 4 estrategias × 2 perturbaciones (≲20 min),
4 externas × ≈121 s (≈8 min); < 1 GB RAM. Medido: static 6 min 35 s (RSS máx. 231 MB), simulation 29 s
(118 MB), external 8 min 8 s (428 MB).

## Diseño (congelado antes del piloto)

| Tramo | Config | Batería | Métodos | Semillas | Extra |
|---|---|---|---|---|---|
| static | `experiments/p14_campaign_static.yaml` | p14_battery (28) | decomposed, parallel, missions, portfolio/portfolio; `max_iterations: 8` en los cuatro; `routing_seconds` por defecto | 0..9 | timeout 600 s (> máx. presupuesto 170 s) |
| simulation | `experiments/p14_campaign_simulation.yaml` | portable_cell_d05, narrow_access_d05, blocked_access_d05 | portfolio/portfolio, `max_iterations: 8` | 0..9 | S0–S3 × {delay_low, delay_high} × realization_seeds 0..9 |
| external_a | `experiments/p14_campaign_external_a.yaml` | EX11–EX54 (20) | fleet | 0..9 | timeout 600 s (> 120 s) |
| external_b | `experiments/p14_campaign_external_b.yaml` | EX61–EX104 (20) | fleet | 0..9 | timeout 600 s |

Perturbaciones (sin `seed`, `realization_key: job_sequence`): delay_low = proceso U[0,2], manipulación U[0,1],
transporte U[0,1]; delay_high = proceso U[0,6], manipulación U[0,3], transporte U[0,3] (ticks).

## Coste declarado

Procesos simultáneos = 1; tramos secuenciales en el orden de `experiments/p14_campaign_plan.json`;
estimación = cota que implica el piloto (misma fórmula que el oráculo) × 1,3 de margen. Memoria declarada
1024 MB por tramo (RSS máx. medido 428 MB).

| Tramo | Ejecuciones | Sim. | Presupuesto por ejecución | Cota del piloto (s) | Estimado (s) |
|---|---|---|---|---|---|
| static | 1120 | 0 | effective_budget por instancia (10–170 s, 8 iteraciones), igual en los 4 métodos | 3668,3 | 4769 |
| simulation | 30 | 2400 | 40 s, 8 iteraciones; simulate ≤ 600 s | 1693,2 | 2202 |
| external_a | 200 | 0 | 120 s (2 × 60 s CP-SAT) | 24235,8 | 31507 |
| external_b | 200 | 0 | 120 s | 24235,8 | 31507 |
| **Total** | 1550 | 2400 | | | **69985 (19,4 h)** |

Cada tramo ≤ 12 h y total ≤ 48 h. Orden con que P14-T05b lanzaría cada tramo (no se lanza aquí):

```
fms experiment run experiments/p14_campaign_static.yaml --out <dir fuera del repo>/static
fms experiment run experiments/p14_campaign_simulation.yaml --out <dir fuera del repo>/simulation
fms experiment run experiments/p14_campaign_external_a.yaml --out <dir fuera del repo>/external_a
fms experiment run experiments/p14_campaign_external_b.yaml --out <dir fuera del repo>/external_b
```

### Piloto (tal cual, `docs/tasks/P14-T05a_piloto/`)

| instancia | método | estado | presupuesto (s, iter) | pared (s) |
|---|---|---|---|---|
| instances/demo/alvik_bottleneck.yaml | decomposed | FEASIBLE | 13.0, 8 | 1.25 |
| instances/demo/alvik_bottleneck.yaml | parallel | FEASIBLE | 13.0, 8 | 1.723 |
| instances/demo/alvik_bottleneck.yaml | missions | FEASIBLE | 13.0, 8 | 2.37 |
| instances/demo/alvik_bottleneck.yaml | portfolio | FEASIBLE | 13.0, 8 | 3.678 |
| instances/demo/cell_d05.yaml | decomposed | FEASIBLE | 90.0, 8 | 1.834 |
| instances/demo/cell_d05.yaml | parallel | FEASIBLE | 90.0, 8 | 9.178 |
| instances/demo/cell_d05.yaml | missions | FEASIBLE | 90.0, 8 | 18.564 |
| instances/demo/cell_d05.yaml | portfolio | FEASIBLE | 90.0, 8 | 22.284 |
| instances/demo/expanded_d05.yaml | decomposed | FEASIBLE | 150.0, 8 | 3.638 |
| instances/demo/expanded_d05.yaml | parallel | FEASIBLE | 150.0, 8 | 37.589 |
| instances/demo/expanded_d05.yaml | missions | FEASIBLE | 150.0, 8 | 80.647 |
| instances/demo/expanded_d05.yaml | portfolio | FEASIBLE | 150.0, 8 | 69.761 |
| instances/tiny/p6_joint_d05.json | decomposed | FEASIBLE | 40.0, 8 | 1.126 |
| instances/tiny/p6_joint_d05.json | parallel | FEASIBLE | 40.0, 8 | 1.144 |
| instances/tiny/p6_joint_d05.json | missions | FEASIBLE | 40.0, 8 | 1.211 |
| instances/tiny/p6_joint_d05.json | portfolio | FEASIBLE | 40.0, 8 | 1.223 |
| instances/tiny/p1_single.yaml | decomposed | ERROR | 10.0, 8 | 0.911 |
| instances/tiny/p1_single.yaml | parallel | ERROR | 10.0, 8 | 0.952 |
| instances/tiny/p1_single.yaml | missions | ERROR | 10.0, 8 | 0.919 |
| instances/tiny/p1_single.yaml | portfolio | ERROR | 10.0, 8 | 0.948 |
| instances/tiny/p1_competing.yaml | decomposed | ERROR | 15.0, 8 | 0.935 |
| instances/tiny/p1_competing.yaml | parallel | ERROR | 15.0, 8 | 0.917 |
| instances/tiny/p1_competing.yaml | missions | ERROR | 15.0, 8 | 0.919 |
| instances/tiny/p1_competing.yaml | portfolio | ERROR | 15.0, 8 | 0.92 |
| instances/tiny/p1_alternatives.yaml | decomposed | ERROR | 15.0, 8 | 0.902 |
| instances/tiny/p1_alternatives.yaml | parallel | ERROR | 15.0, 8 | 0.909 |
| instances/tiny/p1_alternatives.yaml | missions | ERROR | 15.0, 8 | 0.911 |
| instances/tiny/p1_alternatives.yaml | portfolio | ERROR | 15.0, 8 | 0.929 |
| instances/tiny/p1_calendar.yaml | decomposed | ERROR | 10.0, 8 | 0.917 |
| instances/tiny/p1_calendar.yaml | parallel | ERROR | 10.0, 8 | 0.92 |
| instances/tiny/p1_calendar.yaml | missions | ERROR | 10.0, 8 | 0.916 |
| instances/tiny/p1_calendar.yaml | portfolio | ERROR | 10.0, 8 | 0.921 |
| instances/tiny/p2_single.yaml | decomposed | FEASIBLE | 10.0, 8 | 1.146 |
| instances/tiny/p2_single.yaml | parallel | FEASIBLE | 10.0, 8 | 1.2 |
| instances/tiny/p2_single.yaml | missions | FEASIBLE | 10.0, 8 | 1.262 |
| instances/tiny/p2_single.yaml | portfolio | FEASIBLE | 10.0, 8 | 1.281 |
| instances/tiny/p0.yaml | decomposed | ERROR | 10.0, 8 | 0.925 |
| instances/tiny/p0.yaml | parallel | ERROR | 10.0, 8 | 0.926 |
| instances/tiny/p0.yaml | missions | ERROR | 10.0, 8 | 0.916 |
| instances/tiny/p0.yaml | portfolio | ERROR | 10.0, 8 | 0.912 |
| instances/tiny/p2_competing.yaml | decomposed | FEASIBLE | 20.0, 8 | 1.203 |
| instances/tiny/p2_competing.yaml | parallel | FEASIBLE | 20.0, 8 | 1.251 |
| instances/tiny/p2_competing.yaml | missions | FEASIBLE | 20.0, 8 | 1.526 |
| instances/tiny/p2_competing.yaml | portfolio | FEASIBLE | 20.0, 8 | 1.648 |
| instances/tiny/p2_shared.yaml | decomposed | ERROR | 15.0, 8 | 0.933 |
| instances/tiny/p2_shared.yaml | parallel | ERROR | 15.0, 8 | 0.956 |
| instances/tiny/p2_shared.yaml | missions | ERROR | 15.0, 8 | 0.97 |
| instances/tiny/p2_shared.yaml | portfolio | ERROR | 15.0, 8 | 0.999 |
| instances/tiny/p3_single.yaml | decomposed | ERROR | 10.0, 8 | 1.013 |
| instances/tiny/p3_single.yaml | parallel | ERROR | 10.0, 8 | 1.091 |
| instances/tiny/p3_single.yaml | missions | ERROR | 10.0, 8 | 1.054 |
| instances/tiny/p3_single.yaml | portfolio | ERROR | 10.0, 8 | 1.164 |
| instances/tiny/p5_differential.yaml | decomposed | FEASIBLE | 10.0, 8 | 1.144 |
| instances/tiny/p5_differential.yaml | parallel | ERROR | 10.0, 8 | 0.99 |
| instances/tiny/p5_differential.yaml | missions | ERROR | 10.0, 8 | 0.995 |
| instances/tiny/p5_differential.yaml | portfolio | ERROR | 10.0, 8 | 1.026 |
| instances/tiny/p5_spatial.yaml | decomposed | FEASIBLE | 10.0, 8 | 1.155 |
| instances/tiny/p5_spatial.yaml | parallel | ERROR | 10.0, 8 | 1.009 |
| instances/tiny/p5_spatial.yaml | missions | ERROR | 10.0, 8 | 0.999 |
| instances/tiny/p5_spatial.yaml | portfolio | ERROR | 10.0, 8 | 1.026 |
| instances/tiny/p5_terminal.yaml | decomposed | FEASIBLE | 10.0, 8 | 1.153 |
| instances/tiny/p5_terminal.yaml | parallel | ERROR | 10.0, 8 | 0.997 |
| instances/tiny/p5_terminal.yaml | missions | ERROR | 10.0, 8 | 1.008 |
| instances/tiny/p5_terminal.yaml | portfolio | ERROR | 10.0, 8 | 1.037 |
| instances/tiny/mission_bounded_buffer_d05.json | decomposed | FEASIBLE | 21.0, 8 | 1.118 |
| instances/tiny/mission_bounded_buffer_d05.json | parallel | FEASIBLE | 21.0, 8 | 1.181 |
| instances/tiny/mission_bounded_buffer_d05.json | missions | FEASIBLE | 21.0, 8 | 1.326 |
| instances/tiny/mission_bounded_buffer_d05.json | portfolio | FEASIBLE | 21.0, 8 | 1.68 |
| instances/tiny/mission_handoff_d05.json | decomposed | FEASIBLE | 11.0, 8 | 1.09 |
| instances/tiny/mission_handoff_d05.json | parallel | FEASIBLE | 11.0, 8 | 1.207 |
| instances/tiny/mission_handoff_d05.json | missions | FEASIBLE | 11.0, 8 | 1.322 |
| instances/tiny/mission_handoff_d05.json | portfolio | FEASIBLE | 11.0, 8 | 1.371 |
| instances/tiny/mission_interleaving_d05.json | decomposed | FEASIBLE | 21.0, 8 | 1.129 |
| instances/tiny/mission_interleaving_d05.json | parallel | FEASIBLE | 21.0, 8 | 1.187 |
| instances/tiny/mission_interleaving_d05.json | missions | FEASIBLE | 21.0, 8 | 1.311 |
| instances/tiny/mission_interleaving_d05.json | portfolio | FEASIBLE | 21.0, 8 | 1.63 |
| instances/tiny/mission_interleaving_detour_d05.json | decomposed | FEASIBLE | 21.0, 8 | 1.129 |
| instances/tiny/mission_interleaving_detour_d05.json | parallel | FEASIBLE | 21.0, 8 | 1.261 |
| instances/tiny/mission_interleaving_detour_d05.json | missions | FEASIBLE | 21.0, 8 | 1.457 |
| instances/tiny/mission_interleaving_detour_d05.json | portfolio | FEASIBLE | 21.0, 8 | 1.759 |
| instances/tiny/mission_wait_d05.json | decomposed | FEASIBLE | 11.0, 8 | 1.099 |
| instances/tiny/mission_wait_d05.json | parallel | FEASIBLE | 11.0, 8 | 1.205 |
| instances/tiny/mission_wait_d05.json | missions | FEASIBLE | 11.0, 8 | 1.284 |
| instances/tiny/mission_wait_d05.json | portfolio | FEASIBLE | 11.0, 8 | 1.282 |
| instances/tiny/parallel_static_blocker_d05.json | decomposed | FEASIBLE | 70.0, 8 | 1.118 |
| instances/tiny/parallel_static_blocker_d05.json | parallel | FEASIBLE | 70.0, 8 | 1.176 |
| instances/tiny/parallel_static_blocker_d05.json | missions | FEASIBLE | 70.0, 8 | 1.23 |
| instances/tiny/parallel_static_blocker_d05.json | portfolio | FEASIBLE | 70.0, 8 | 1.252 |
| instances/tiny/parallel_two_jobs_d05.json | decomposed | FEASIBLE | 170.0, 8 | 1.126 |
| instances/tiny/parallel_two_jobs_d05.json | parallel | FEASIBLE | 170.0, 8 | 1.436 |
| instances/tiny/parallel_two_jobs_d05.json | missions | FEASIBLE | 170.0, 8 | 1.6 |
| instances/tiny/parallel_two_jobs_d05.json | portfolio | FEASIBLE | 170.0, 8 | 2.02 |
| instances/perturbations/portable_cell_d05.json | decomposed | FEASIBLE | 40.0, 8 | 1.131 |
| instances/perturbations/portable_cell_d05.json | parallel | FEASIBLE | 40.0, 8 | 1.129 |
| instances/perturbations/portable_cell_d05.json | missions | FEASIBLE | 40.0, 8 | 1.2 |
| instances/perturbations/portable_cell_d05.json | portfolio | FEASIBLE | 40.0, 8 | 1.22 |
| instances/perturbations/narrow_access_d05.json | decomposed | FEASIBLE | 40.0, 8 | 1.105 |
| instances/perturbations/narrow_access_d05.json | parallel | FEASIBLE | 40.0, 8 | 1.129 |
| instances/perturbations/narrow_access_d05.json | missions | FEASIBLE | 40.0, 8 | 1.23 |
| instances/perturbations/narrow_access_d05.json | portfolio | FEASIBLE | 40.0, 8 | 1.242 |
| instances/perturbations/blocked_access_d05.json | decomposed | ERROR | 40.0, 8 | 0.94 |
| instances/perturbations/blocked_access_d05.json | parallel | ERROR | 40.0, 8 | 0.974 |
| instances/perturbations/blocked_access_d05.json | missions | ERROR | 40.0, 8 | 0.971 |
| instances/perturbations/blocked_access_d05.json | portfolio | ERROR | 40.0, 8 | 0.985 |
| instances/benchmarks/route_templates_d05.json | decomposed | FEASIBLE | 50.0, 8 | 1.136 |
| instances/benchmarks/route_templates_d05.json | parallel | FEASIBLE | 50.0, 8 | 1.179 |
| instances/benchmarks/route_templates_d05.json | missions | FEASIBLE | 50.0, 8 | 1.476 |
| instances/benchmarks/route_templates_d05.json | portfolio | FEASIBLE | 50.0, 8 | 1.586 |
| instances/benchmarks/traffic_blocking_d05.json | decomposed | ERROR | 40.0, 8 | 0.975 |
| instances/benchmarks/traffic_blocking_d05.json | parallel | ERROR | 40.0, 8 | 1.072 |
| instances/benchmarks/traffic_blocking_d05.json | missions | ERROR | 40.0, 8 | 1.061 |
| instances/benchmarks/traffic_blocking_d05.json | portfolio | ERROR | 40.0, 8 | 1.189 |

Suma de pared por método (1 semilla, 28 instancias): decomposed 33.3 s, parallel 75.9 s, missions 130.7 s, portfolio 127.0 s
Estados static: {'FEASIBLE': 67, 'ERROR': 45}

Plan nominal del piloto de simulación:

| instancia | estado | pared (s) |
|---|---|---|
| instances/perturbations/portable_cell_d05.json | FEASIBLE | 1.277 |
| instances/perturbations/narrow_access_d05.json | FEASIBLE | 1.245 |
| instances/perturbations/blocked_access_d05.json | ERROR | 0.998 |

| instancia | estrategia | perturbación | estado | ejecutable | pared (s) |
|---|---|---|---|---|---|
| instances/perturbations/portable_cell_d05.json | S0 | delay_low | FEASIBLE | true | 0.787 |
| instances/perturbations/portable_cell_d05.json | S0 | delay_high | FEASIBLE | true | 0.781 |
| instances/perturbations/portable_cell_d05.json | S1 | delay_low | FEASIBLE | true | 1.19 |
| instances/perturbations/portable_cell_d05.json | S1 | delay_high | FEASIBLE | true | 1.213 |
| instances/perturbations/portable_cell_d05.json | S2 | delay_low | FEASIBLE | true | 0.79 |
| instances/perturbations/portable_cell_d05.json | S2 | delay_high | FEASIBLE | true | 0.861 |
| instances/perturbations/portable_cell_d05.json | S3 | delay_low | FEASIBLE | true | 1.253 |
| instances/perturbations/portable_cell_d05.json | S3 | delay_high | FEASIBLE | true | 1.403 |
| instances/perturbations/narrow_access_d05.json | S0 | delay_low | FEASIBLE | true | 0.791 |
| instances/perturbations/narrow_access_d05.json | S0 | delay_high | FEASIBLE | true | 0.786 |
| instances/perturbations/narrow_access_d05.json | S1 | delay_low | FEASIBLE | true | 1.162 |
| instances/perturbations/narrow_access_d05.json | S1 | delay_high | FEASIBLE | true | 1.23 |
| instances/perturbations/narrow_access_d05.json | S2 | delay_low | FEASIBLE | true | 0.787 |
| instances/perturbations/narrow_access_d05.json | S2 | delay_high | FEASIBLE | true | 0.822 |
| instances/perturbations/narrow_access_d05.json | S3 | delay_low | FEASIBLE | true | 1.326 |
| instances/perturbations/narrow_access_d05.json | S3 | delay_high | FEASIBLE | true | 1.402 |
| instances/perturbations/blocked_access_d05.json | S0 | delay_low | NO_NOMINAL_PLAN | false | 0.0 |
| instances/perturbations/blocked_access_d05.json | S0 | delay_high | NO_NOMINAL_PLAN | false | 0.0 |
| instances/perturbations/blocked_access_d05.json | S1 | delay_low | NO_NOMINAL_PLAN | false | 0.0 |
| instances/perturbations/blocked_access_d05.json | S1 | delay_high | NO_NOMINAL_PLAN | false | 0.0 |
| instances/perturbations/blocked_access_d05.json | S2 | delay_low | NO_NOMINAL_PLAN | false | 0.0 |
| instances/perturbations/blocked_access_d05.json | S2 | delay_high | NO_NOMINAL_PLAN | false | 0.0 |
| instances/perturbations/blocked_access_d05.json | S3 | delay_low | NO_NOMINAL_PLAN | false | 0.0 |
| instances/perturbations/blocked_access_d05.json | S3 | delay_high | NO_NOMINAL_PLAN | false | 0.0 |

Estados sim: {'FEASIBLE': 16, 'NO_NOMINAL_PLAN': 8}

| instancia externa | estado | presupuesto (s) | pared (s) |
|---|---|---|---|
| instances/external/bilge_ulusoy/EX11.json | FEASIBLE | 120.0 | 121.113 |
| instances/external/bilge_ulusoy/EX44.json | FEASIBLE | 120.0 | 121.175 |
| instances/external/bilge_ulusoy/EX73.json | FEASIBLE | 120.0 | 121.183 |
| instances/external/bilge_ulusoy/EX104.json | FEASIBLE | 120.0 | 121.204 |

Mediana de pared externa: 121.179

Los ERROR del piloto static se publican tal cual (no se excluye ninguna instancia). Los de salida 4 son
`fms solve` con estado UNKNOWN y `executable: false` que el runner registra como ERROR porque solo copia el
estado cuando la salida es 0 (hallazgo propuesto, sin tocar código).

## Hipótesis

Preregistradas para P14-T05c/T06 (no se evalúan aquí):

- **H1** portfolio frente a decomposed con presupuesto efectivo igual. Métrica: makespan mediano sobre las 10
  semillas por instancia, solo ejecuciones ejecutables. Unidad: instancia con ambos métodos ejecutables en ≥ 1
  semilla. Regla: POSITIVE si portfolio es estrictamente menor en ≥ 60 % de esas instancias y no peor en
  ninguna en más de un 5 %; NEGATIVE si es menor en ≤ 40 %; INCONCLUSIVE en otro caso o con < 5 instancias.
- **H2** S2/S3 frente a S0 bajo perturbación. Métrica: mediana de completion_delay_sum sobre las
  realizaciones, por (instancia, perturbación). Regla: POSITIVE si S2 o S3 tienen menor mediana que S0 en
  ≥ 2/3 de los pares (instancia, perturbación) con ejecuciones ejecutables; NEGATIVE si en ≤ 1/3;
  INCONCLUSIVE en otro caso.
- **H3** diferencia con el valor publicado (benchmark externo). Métrica: mediana de diff_vs_published por
  instancia. Regla: POSITIVE si la mediana sobre las 40 instancias es ≤ 0,10; NEGATIVE si > 0,25;
  INCONCLUSIVE entre ambas. Es una diferencia, nunca una cota ni un gap.

## Amenazas a la validez

- CP-SAT con límite de tiempo y varios trabajadores no es determinista (P14-T04c): la misma semilla puede dar
  otro resultado.
- `wall_seconds` incluye el arranque de subprocesos y `fms verify`.
- El runner no es reanudable: un tramo caído pierde su directorio entero.
- Métodos y factores del plan de fase que la campaña NO cubre: despacho voraz; factores no variados
  (presupuesto, nº de iteraciones, layout); solo perturbaciones de retardo.
- blocked_access_d05 no tiene plan nominal ejecutable con spatial-portfolio (ver «Instancia sin plan nominal»).
- Estados ERROR del piloto static, publicados tal cual: 45 de 112 ejecuciones (67 FEASIBLE). Instancias y
  código de salida de `fms solve` (`solve_exit_code`): salida 2 en los cuatro métodos para p1_single, p1_competing,
  p1_alternatives, p1_calendar y p0; salida 4 en los cuatro métodos para p2_shared, p3_single,
  blocked_access_d05 y traffic_blocking_d05; salida 1 en parallel, missions y portfolio (no en decomposed) para
  p5_differential, p5_spatial y p5_terminal. Ninguna instancia se excluye de la campaña. Regla fijada ahora,
  antes de la campaña: H1–H3 se evalúan solo sobre las instancias con resultado ejecutable en ambos lados de la
  comparación; el subconjunto previsto según el piloto para H1 son las 16 instancias de la batería con
  decomposed y portfolio ejecutables (28 menos las 12 anteriores); el subconjunto definitivo se declara en
  P14-T05c con los datos de la campaña y las excluidas se publican como «no medido».

Regla «no medido»: una ejecución cortada por timeout, un tramo caído o una simulación sin plan nominal
(NO_NOMINAL_PLAN) no es un resultado; se informa como «no medido».

## Instancia sin plan nominal

`blocked_access_d05` no tiene plan nominal ejecutable con spatial-portfolio: su plan en
`docs/tasks/P14-T05a_piloto/simulation/raw_runs.csv` es ERROR, `executable=false`, `solve_exit_code` 4. El runner
escribe por tanto sus simulaciones como **NO_NOMINAL_PLAN** con `wall_seconds` 0.0 sin lanzar `fms simulate`.
La instancia sigue en el tramo simulation (no se quita ninguna): sus 800 simulaciones de campaña
(10 semillas de plan × 4 estrategias × 2 perturbaciones × 10 realization_seeds) saldrán NO_NOMINAL_PLAN y se
informan como «no medido»; no contribuyen a la estimación de coste ni a H2 (el piloto tiene 8 filas así).

## Historia

P14-T05a se abortó por defecto del oráculo (exigía `wall_seconds > 0` en toda fila de `sim_runs.csv`, incompatible
con NO_NOMINAL_PLAN). P14-T05a2 corrige el oráculo (acepta NO_NOMINAL_PLAN solo con wall 0 y plan no ejecutable;
exige este informe declare la instancia y contenga la salida real) y adopta sin rehacer configs, plan y piloto.

## Salida del oráculo

`~/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T05a2/check_t05a2.py`:

```
ORACLE PASS (4 segments, 1550 runs + 2400 sim runs, total 69985 s, 1 simulation instances without nominal plan)
```
