# P15-T12: motor final frente a la línea base (análisis emparejado)

Generado por `tools/p15_final/analyze.py` con el plan de análisis congelado en `experiments/p15_final.yaml`. Cada par es (instancia, semilla, presupuesto). Las tres magnitudes (primer plan válido, mejor plan, cota y brecha) van por separado y no se combinan. «Mejor» significa mejor plan encontrado, no demostrado.

## Cotas

- Línea base: `cp_sat_free_assignment_timing_relaxation`. Es una relajación CP-SAT que no tiene certificado: su brecha es una referencia, no una demostración.
- Motor final: `job_chain`, `machine_window`. Solo la cota del motor final está certificada (P15-T07); `uncertified_lower_bound` no entra en ningún cálculo.
- `gap = (makespan - cota) / makespan` de cada lado con su propia cota; `gap_diff = gap_base - gap_final`. Las dos cotas son de distinta naturaleza.

## Presupuesto 30 s

| instancia | pares | V | D | E | sin caso | primer plan válido PARED (no reproducible) base / final (s, mediana) | mejor plan base / final (makespan, mediana) | d mediana | gap base / final (mediana) | gap base con cota certificada (mediana) |
|---|---|---|---|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 3 | 0 | 0 | 3 | 0 | 0.169 / 0.137 | 24.000 / 24.000 | 0.0000 | 0.2500 / 0.3333 | 0.3333 |
| instances/demo/alvik_bottleneck.yaml | 3 | 0 | 0 | 3 | 0 | 0.208 / 0.159 | 197.000 / 197.000 | 0.0000 | 0.8173 / 0.8579 | 0.8579 |
| instances/demo/cell_d05.yaml | 3 | 3 | 0 | 0 | 0 | 1.589 / 1.375 | 157.000 / 154.000 | 0.0191 | 0.6752 / 0.6883 | 0.6943 |
| instances/demo/expanded_d05.yaml | 3 | 0 | 0 | 3 | 0 | 5.305 / 4.404 | 284.000 / 284.000 | 0.0000 | 0.7394 / 0.7535 | 0.7535 |
| instances/perturbations/portable_cell_d05.json | 3 | 0 | 0 | 3 | 0 | 0.097 / 0.090 | 12.000 / 12.000 | 0.0000 | 0.1667 / 0.3333 | 0.3333 |
| instances/stress/two_alviks_high_load.yaml | 3 | 0 | 2 | 1 | 0 | 6.542 / 5.609 | 1261.000 / 1263.000 | -0.0016 | 0.8525 / 0.8559 | 0.8557 |
| instances/tiny/p1_alternatives.yaml | 3 | 0 | 0 | 0 | 3 | - / - | - / - | - | - / - | - |
| instances/tiny/p2_competing.yaml | 3 | 0 | 0 | 3 | 0 | 0.277 / 0.231 | 22.000 / 22.000 | 0.0000 | 0.0455 / 0.1364 | 0.1364 |

## Presupuesto 300 s

| instancia | pares | V | D | E | sin caso | primer plan válido PARED (no reproducible) base / final (s, mediana) | mejor plan base / final (makespan, mediana) | d mediana | gap base / final (mediana) | gap base con cota certificada (mediana) |
|---|---|---|---|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 3 | 0 | 0 | 3 | 0 | 0.158 / 0.137 | 24.000 / 24.000 | 0.0000 | 0.2500 / 0.3333 | 0.3333 |
| instances/demo/alvik_bottleneck.yaml | 3 | 0 | 0 | 3 | 0 | 0.301 / 0.247 | 197.000 / 197.000 | 0.0000 | 0.8173 / 0.8579 | 0.8579 |
| instances/demo/cell_d05.yaml | 3 | 0 | 0 | 3 | 0 | 1.525 / 1.330 | 154.000 / 154.000 | 0.0000 | 0.6688 / 0.6883 | 0.6883 |
| instances/demo/expanded_d05.yaml | 3 | 0 | 0 | 3 | 0 | 5.319 / 4.392 | 281.000 / 281.000 | 0.0000 | 0.7367 / 0.7509 | 0.7509 |
| instances/perturbations/portable_cell_d05.json | 3 | 0 | 0 | 3 | 0 | 0.097 / 0.088 | 12.000 / 12.000 | 0.0000 | 0.1667 / 0.3333 | 0.3333 |
| instances/stress/two_alviks_high_load.yaml | 3 | 0 | 0 | 3 | 0 | 9.031 / 6.614 | 1257.000 / 1257.000 | 0.0000 | 0.8520 / 0.8552 | 0.8552 |
| instances/tiny/p1_alternatives.yaml | 3 | 0 | 0 | 0 | 3 | - / - | - / - | - | - / - | - |
| instances/tiny/p2_competing.yaml | 3 | 0 | 0 | 3 | 0 | 0.276 / 0.223 | 22.000 / 22.000 | 0.0000 | 0.0455 / 0.1364 | 0.1364 |

## Presupuesto 1800 s

| instancia | pares | V | D | E | sin caso | primer plan válido PARED (no reproducible) base / final (s, mediana) | mejor plan base / final (makespan, mediana) | d mediana | gap base / final (mediana) | gap base con cota certificada (mediana) |
|---|---|---|---|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 3 | 0 | 0 | 3 | 0 | 0.170 / 0.202 | 24.000 / 24.000 | 0.0000 | 0.2500 / 0.3333 | 0.3333 |
| instances/demo/alvik_bottleneck.yaml | 3 | 0 | 0 | 3 | 0 | 0.359 / 0.338 | 197.000 / 197.000 | 0.0000 | 0.8173 / 0.8579 | 0.8579 |
| instances/demo/cell_d05.yaml | 3 | 0 | 0 | 3 | 0 | 2.065 / 1.951 | 154.000 / 154.000 | 0.0000 | 0.6688 / 0.6883 | 0.6883 |
| instances/demo/expanded_d05.yaml | 3 | 0 | 0 | 3 | 0 | 6.286 / 5.651 | 281.000 / 281.000 | 0.0000 | 0.7367 / 0.7509 | 0.7509 |
| instances/perturbations/portable_cell_d05.json | 3 | 0 | 0 | 3 | 0 | 0.141 / 0.123 | 12.000 / 12.000 | 0.0000 | 0.1667 / 0.3333 | 0.3333 |
| instances/stress/two_alviks_high_load.yaml | 3 | 0 | 0 | 3 | 0 | 11.735 / 8.279 | 1257.000 / 1257.000 | 0.0000 | 0.8520 / 0.8552 | 0.8552 |
| instances/tiny/p1_alternatives.yaml | 3 | 0 | 0 | 0 | 3 | - / - | - / - | - | - / - | - |
| instances/tiny/p2_competing.yaml | 3 | 0 | 0 | 3 | 0 | 0.292 / 0.285 | 22.000 / 22.000 | 0.0000 | 0.0455 / 0.1364 | 0.1364 |

## Recuento por presupuesto

| presupuesto_s | pares | victorias | derrotas | empates | sin caso | d mediana | pares con gap_diff | gap_diff mediana |
|---|---|---|---|---|---|---|---|---|
| 30 | 24 | 3 | 2 | 16 | 3 | 0.0 | 21 | -0.040609 |
| 300 | 24 | 0 | 0 | 21 | 3 | 0.0 | 21 | -0.040609 |
| 1800 | 24 | 0 | 0 | 21 | 3 | 0.0 | 21 | -0.040609 |

Pares completos: 72; pares incompletos: 0.

## Tamaños de efecto (bootstrap pareado)

10000 remuestras, confianza 0.95, semilla 20261225; intervalo percentil (posiciones 250 y 9749 de los estadísticos ordenados).

- H15-1 (W = 300 s): casos 21, victorias 0, derrotas 0, empates 21; proporción de victorias 0.0 IC [0.0, 0.0].
- d mediana (W = 300 s, 21 pares): 0.0 IC [0.0, 0.0].
- H15-2 (tres presupuestos, 63 pares con gap en ambos lados): mediana de gap_base - gap_final = -0.040609 IC [-0.083333, -0.019481].

## Veredictos

- H15-1: NEGATIVE (victorias 0/21)
- H15-2: NEGATIVE (63 pares)

Reglas: H15-1 POSITIVE si victorias x 2 > casos; si no, NEGATIVE si el extremo superior del IC de la proporción es < 0,5; INCONCLUSIVE en el resto o con menos de 12 casos. H15-2 POSITIVE si el extremo inferior del IC de la mediana es > 0; NEGATIVE si el superior es <= 0; INCONCLUSIVE en el resto o con menos de 12 pares. H15-3 no se decide aquí.
