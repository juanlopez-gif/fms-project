# P14-T05c — Resultados de la campaña P14 y evaluación de H1–H3

Tarea SCIENTIFIC, riesgo HIGH. No se ha ejecutado ninguna parte de la campaña ni `fms solve`/`fms experiment run`:
solo se han copiado, sin editar, los ficheros agregados a `results/p14_campaign/` (58 ficheros, ≈2,1 MB) y se han
evaluado las hipótesis con las reglas congeladas de `docs/tasks/P14-T05a_diseno_campana.md` (sección Hipótesis).

## (a) Procedencia

- Etiqueta `p14-campaign` → commit `c099b380c9f11e723fe2d4e8f79173a91ab7b1d3`, clon limpio
  (`fms_project_p14_campaign`); `dirty=false` en los 4 `manifest.json`.
- PID 394677. Inicio 2026-12-17T15:01:34-05:00, fin 2026-12-18T04:27:25-05:00 (`driver.log`).
- OR-Tools 9.15.6755, Python 3.12.3, hash del lock `52d1a2ba4fd7dd590623a3055dd1b6f0c2e285fdf38f455cdc789efc4d5e4efb`.

| Tramo | Inicio | Fin | Exit | Duración real (s) | Declarada (s) |
|---|---|---|---|---|---|
| static | 15:01:34 | 16:10:58 | 0 | 4164 | 4769 |
| simulation | 16:10:58 | 16:51:26 | 0 | 2428 | 2202 |
| external_a | 16:51:26 | 22:14:36 | 0 | 19390 | 31507 |
| external_b | 22:14:36 | 04:27:25 (18-dic) | 0 | 22369 | 31507 |
| **Total** | | | | **48351** (≈13,4 h) | **69985** (≈19,4 h) |

El coste real fue ≈69 % del declarado.

## (b) Recuentos de estados (tal cual)

| Tramo | Filas | Estados |
|---|---|---|
| static | 1120 | 670 FEASIBLE, 450 ERROR |
| simulation (planes) | 30 | 20 FEASIBLE, 10 ERROR (blocked_access_d05) |
| simulation (simulaciones) | 2400 | 1600 FEASIBLE, 800 NO_NOMINAL_PLAN |
| external_a | 200 | 58 OPTIMAL, 142 FEASIBLE |
| external_b | 200 | 53 OPTIMAL, 147 FEASIBLE |

Los 450 ERROR de static (todos `executable=false`) son las 12 instancias ya declaradas en el piloto P14-T05a2, con los
mismos códigos de `solve_exit_code`: salida 2 (200 filas: p0, p1_single, p1_competing, p1_alternatives, p1_calendar,
los cuatro métodos); salida 4 (160 filas: p2_shared, p3_single, blocked_access_d05, traffic_blocking_d05, los cuatro
métodos); salida 1 (90 filas: p5_differential, p5_spatial, p5_terminal en parallel, missions y portfolio, no en
decomposed). Los 800 NO_NOMINAL_PLAN son blocked_access_d05 (4 estrategias × 2 perturbaciones × 100 realizaciones).

## (c) No medido

Una ejecución sin resultado ejecutable no es un resultado: se publica como «no medido». Instancias no medidas
(toda instancia static en la que algún método no tiene ninguna ejecución ejecutable, y la instancia sin plan nominal
en simulación):

- p0, p1_single, p1_competing, p1_alternatives, p1_calendar (salida 2)
- p2_shared, p3_single, blocked_access_d05, traffic_blocking_d05 (salida 4)
- p5_differential, p5_spatial, p5_terminal (salida 1; en estas decomposed sí es ejecutable, pero no los otros métodos)
- blocked_access_d05 en simulación (sin plan nominal: 800 simulaciones NO_NOMINAL_PLAN)

Total: 12 instancias distintas (blocked_access_d05 aparece en static y en simulación).

## (d) Subconjunto definitivo de cada hipótesis

- **H1** (decomposed y portfolio ejecutables en ≥1 semilla): 16 instancias — route_templates_d05, alvik_bottleneck,
  cell_d05, expanded_d05, narrow_access_d05, portable_cell_d05, mission_bounded_buffer_d05, mission_handoff_d05,
  mission_interleaving_d05, mission_interleaving_detour_d05, mission_wait_d05, p2_competing, p2_single, p6_joint_d05,
  parallel_static_blocker_d05, parallel_two_jobs_d05. Coincide con las 16 previstas según el piloto.
- **H2** (pares (instancia, perturbación) con S0 y S2 o S3 ejecutables): 4 pares — (narrow_access_d05, delay_low),
  (narrow_access_d05, delay_high), (portable_cell_d05, delay_low), (portable_cell_d05, delay_high); 100 realizaciones
  por estrategia y par. blocked_access_d05 queda fuera (no medido).
- **H3**: las 40 instancias externas (EX11… de Bilge–Ulusoy, repartidas en external_a y external_b), 10 semillas
  cada una, todas con `valid=true`.

## (e) Veredictos

**H1** — makespan mediano sobre semillas por instancia, solo filas ejecutables. Portfolio es estrictamente menor que
decomposed en 10 de 16 instancias (62,5 % ≥ 60 %) y en ninguna es mayor que 1,05 × decomposed (0 peores). La
regla POSITIVE se cumple.

VERDICT H1: POSITIVE

**H2** — mediana de `completion_delay_sum` por (instancia, perturbación, estrategia). Con 4 pares, min(mediana S2,
mediana S3) < mediana S0 en 0 de 4: S2 y S3 dan la misma mediana que S0 en los cuatro pares (17,0 en delay_high;
5,5 en delay_low). 0/4 ≤ 1/3: NEGATIVE. (S1, fuera de la regla, da 15,5 y 5,0; no decide.)

VERDICT H2: NEGATIVE

**H3** — mediana por instancia de `diff_vs_published` (filas válidas) y mediana de las 40 medianas: 0,0907
(≤ 0,10). Rango de las medianas por instancia: 0,0014 – 0,3451; 19 de 40 superan 0,10 y 5 superan 0,25. La regla
POSITIVE se cumple por margen estrecho (0,0907 frente al umbral 0,10).

VERDICT H3: POSITIVE

## (f) Amenazas a la validez

Las del diseño (CP-SAT con tiempo límite y varios trabajadores no es determinista; `wall_seconds` incluye arranque de
subprocesos y `fms verify`; el runner no es reanudable; no se cubren despacho voraz ni factores no variados;
solo perturbaciones de retardo), más lo observado:

- 12 de 28 instancias de la batería static no producen resultado ejecutable con todos los métodos (450 ERROR); H1
  se evalúa sobre 16, no sobre las 28. No se infiere nada sobre las no medidas.
- H2 se apoya en 4 pares (2 instancias × 2 perturbaciones) porque blocked_access_d05 no tiene plan nominal; las 100
  realizaciones por par no son independientes entre pares de la misma instancia. S2 y S3 coinciden con S0 en las
  medianas, así que el resultado NEGATIVE significa «sin mejora medible en estos 4 pares».
- H3: el margen frente al umbral es pequeño (0,0907 vs 0,10) y 5 instancias están por encima de 0,25. 20 de las 400
  filas externas (las de EX71 y EX74) tienen valor publicado FEASIBLE, no óptimo; `diff_vs_published` es una
  diferencia relativa respecto al valor publicado, no una cota ni un gap. Ninguna fila queda por debajo de un
  óptimo publicado (`below_published_optimal` = false en las 400).
- Un FEASIBLE de nuestra salida no se llama óptimo; solo hay OPTIMAL donde el solver lo declara (111 filas externas).

## (g) Cómo regenerar

```
fms experiment reproduce results/p14_campaign/<tramo> --out <dir nuevo>
```

con `<tramo>` en static, simulation, external_a, external_b. Resultado: `all_match: true` en los 4 tramos (ejecutado
con `PYTHONPATH=src python -m fms.cli experiment reproduce …`, exit 0 en cada uno).

## (h) Salida del oráculo

```
ORACLE PASS (4 segments identical to campaign; H1=POSITIVE 10/16 less, 0 worse>5%; H2=NEGATIVE 0/4 pairs; H3=POSITIVE median diff 0.0907; 12 no-medido instances)
```
