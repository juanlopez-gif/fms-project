# P14-T06 — Análisis de la campaña P14: tamaños de efecto con intervalos

Análisis descriptivo de H1–H3 sobre los CSV de `results/p14_campaign/` (commit `2ecd3f6`). No cambia ni
reinterpreta los veredictos preregistrados (P14-T05a/T05c).

## Método

- Mediana: `statistics.median` (media de los dos centrales si n es par).
- IC por estadísticos de orden (`order_statistic_binomial`): x ordenado ascendente, n valores;
  k = mayor entero ≥ 1 con P(Bin(n, 0.5) ≤ k−1) ≤ 0.025; ci_low = x_(k), ci_high = x_(n−k+1);
  cobertura exacta = 1 − 2·P(Bin(n, 0.5) ≤ k−1). Si no existe k, los tres valen null.
- Wilson 95 % (z = 1.959963984540054): p = k/n, d = 1 + z²/n, centro = (p + z²/(2n))/d,
  h = z·sqrt(p(1−p)/n + z²/(4n²))/d, intervalo = centro ± h.
- Sin aleatoriedad, fechas ni rutas absolutas: la salida es idéntica byte a byte al regenerar.

## Regenerar

    python tools/p14_analysis/effects.py [OUT_DIR]

Desde la raíz del repo; por defecto escribe `results/p14_campaign/analysis/effects.json` y `effects.md`
(registra el sha256 de los 4 CSV de entrada).

## Datos declarados

- Las semillas son 0..9 (plan y realization_seed). El presupuesto es efectivo por instancia e igual entre métodos
  (`comparability.csv` COMPARABLE en static; columnas budget_seconds y budget_iterations por instancia en
  `effects.md`); externo 120 s. La simulación no usa solver.
- Estados: se cuentan tal cual (`status_counts`); en la campaña todo lo ejecutable es FEASIBLE salvo
  el externo, que mezcla OPTIMAL y FEASIBLE. Ningún FEASIBLE se llama óptimo.

H1 usa estas 16 instancias (las que tienen filas ejecutables en ambos métodos):

- instances/benchmarks/route_templates_d05.json
- instances/demo/alvik_bottleneck.yaml
- instances/demo/cell_d05.yaml
- instances/demo/expanded_d05.yaml
- instances/perturbations/narrow_access_d05.json
- instances/perturbations/portable_cell_d05.json
- instances/tiny/mission_bounded_buffer_d05.json
- instances/tiny/mission_handoff_d05.json
- instances/tiny/mission_interleaving_d05.json
- instances/tiny/mission_interleaving_detour_d05.json
- instances/tiny/mission_wait_d05.json
- instances/tiny/p2_competing.yaml
- instances/tiny/p2_single.yaml
- instances/tiny/p6_joint_d05.json
- instances/tiny/parallel_static_blocker_d05.json
- instances/tiny/parallel_two_jobs_d05.json

## Resultados

| Hipótesis | Efecto | Estimación | IC 95 % (orden) | Cobertura exacta |
|---|---|---|---|---|
| H1 | mediana de rel_diff (portfolio−decomposed)/decomposed, n=16 | −0.2188 | [−0.4878, 0.0] | 0.9787 |
| H1 | victorias de portfolio, 10/16 | 0.625 | Wilson [0.3864, 0.8152] | — |
| H2 | δ emparejado S1−S0, delay_high (2 instancias) | −2 | [−3, −2] | 0.9648 (n=100 por par) |
| H2 | δ emparejado S1−S0, delay_low | 0 | [−1, 0] | 0.9648 (n=100 por par) |
| H2 | δ emparejado S2−S0 y S3−S0 (4 pares) | 0 | [0, 0] | 0.9648 (n=100 por par) |
| H3 | mediana de medianas de diff_vs_published, n=40 | 0.0907 | [0.0494, 0.1688] | 0.9615 |

Detalle por instancia, par y estrategia en `results/p14_campaign/analysis/effects.md`.

## Veredictos preregistrados (sin cambios)

VERDICT H1: POSITIVE
VERDICT H2: NEGATIVE
VERDICT H3: POSITIVE

## Interpretación honesta (descriptiva)

- H1: el IC de la mediana de la diferencia relativa llega hasta 0 (el extremo superior es 0.0) y el
  intervalo de Wilson de las victorias (10/16) incluye 0,5. El efecto es una reducción mediana de makespan
  de ≈22 %, pero con 16 instancias no excluye la ausencia de efecto en la mediana.
- H2: S2 y S3 no difieren de S0 en ningún par emparejado (100/100 diferencias nulas en cada par). Solo S1
  mejora sobre S0 (δ mediana −2 en delay_high); en delay_low el IC toca 0.
- H3: el IC de la mediana (0.0494–0.1688) cruza el umbral 0,10, así que el tamaño del efecto respecto al
  umbral no queda acotado; las medianas por instancia usan la cota best_bound_seconds para el gap, y
  `diff_vs_published` no es una cota ni un gap.
- Estos intervalos son descriptivos; no sustituyen ni modifican las reglas ni los veredictos de P14-T05a.

## Salida literal del oráculo


    ORACLE PASS (H1 n=16 median rel diff -0.2188 [-0.4878, 0.0000]; H2 4 pairs; H3 n=40 median 0.0907)
