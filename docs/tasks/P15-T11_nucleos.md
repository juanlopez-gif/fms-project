# P15-T11 — Reparto de núcleos (informe)

## Coste declarado frente al real

Declarado: 96 ejecuciones (3 brazos × (24 + 8)), W = 30 s, brazos uno tras otro, ≈25–35 min, peor caso 6720 s.
Real: 96 ejecuciones; pared de la campaña principal 314 s (p1w4), 202 s (p2w2) y 144 s (p4w1) más las repeticiones
de la semilla 0; total ≈ 17 min. Memoria máxima por proceso 263 MB (p1w4), algo por encima de los 250 MB esperados (263412 KiB); sin consecuencias con 15 GB de RAM.

Al medir: `nproc` = 4; `uptime` al lanzar: load average 0,49 0,27 0,38 (sin otra campaña viva).

## Comandos

```sh
for ARM in p1w4 p2w2 p4w1; do
  ~/fms_venv/bin/python tools/p15_baseline/run.py --protocol experiments/p15_cores_$ARM.yaml --out CAMPAIGN/$ARM/main
  ~/fms_venv/bin/python tools/p15_baseline/run.py --protocol experiments/p15_cores_$ARM.yaml --seeds 0 --out CAMPAIGN/$ARM/repeat_s0
done
python tools/p15_cores/analyze.py --results results/p15_cores --out results/p15_cores
```

## Resultados

| brazo | procesos × workers | ejecutables / filas | pared (s) | ejecutables/h | determinista | mediana rel. makespan | RSS máx. (KiB) | elegible |
|---|---|---|---|---|---|---|---|---|
| p1w4 | 1 × 4 | 21 / 24 | 314 | 240,764 | no | 0,0 | 263412 | no |
| p2w2 | 2 × 2 | 21 / 24 | 202 | 374,257 | no | 0,0 | 243704 | no |
| p4w1 | 4 × 1 | 21 / 24 | 144 | 525,0 | sí | 0,0 | 211548 | sí |

La mediana de la diferencia relativa de makespan frente a p4w1 es 0,0 en los dos brazos, pero los makespans NO
coinciden en todos los pares (21 pares ejecutables por brazo): p1w4 difiere en 5 pares (entre −1,01 % y +2,61 %) y
p2w2 en 7 pares (entre −2,55 % y +0,24 %; mejor que p4w1 en 6 de ellos). Son diferencias de «mejor encontrado», no
de óptimo; con tres semillas no permiten concluir calidad. Los brazos con más de un worker difieren
en `budget_used_units` entre repeticiones de la semilla 0 en 3 instancias (`alvik_bottleneck`, `p2_competing`,
`route_templates_d05`), por lo que no son deterministas. Las tres filas ERROR de cada brazo son las de
`p1_alternatives` (como en la línea base).

recommended: p4w1
H-T11: POSITIVE

Decisión: `docs/decisions/D-08-reparto-nucleos.md` (`DEFAULT_EVALUATOR: p4w1`).

## Amenazas a la validez

- La pared no es reproducible y la máquina se comparte con otras sesiones.
- Un solo presupuesto (W = 30 s); 5 y 30 min no se miden aquí.
- 4 núcleos en vez de los 8 de AGENTS.md §13.3.
- La instancia de estrés es SIMULADA.
- Ningún makespan es óptimo demostrado (mejor encontrado).
- Un solo conjunto de ejecuciones por brazo: la ventaja en tasa por hora no lleva intervalo de confianza.

## Verificación local

ORACLE PASS (3 arms, p1w4 exec/h=240.764 det=False, p2w2 exec/h=374.257 det=False, p4w1 exec/h=525.0 det=True, recommended p4w1, H-T11: POSITIVE)
