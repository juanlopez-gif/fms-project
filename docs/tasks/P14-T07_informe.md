# P14-T07 — Informe P14 en EXPERIMENTS.md

Tarea DOCUMENTATION, riesgo HIGH. Se añade a `EXPERIMENTS.md` la sección «P14 — Campaña científica» y se corrigen
las dos afirmaciones obsoletas («no contiene cifras», «`results/` está vacío por ahora»). No se ha ejecutado ni
recalculado nada; las secciones de política y las de P13 se conservan byte a byte.

## Fuentes

- `docs/tasks/P14-T05c_resultados.md` (procedencia, recuentos, no medidos, veredictos, amenazas).
- `docs/tasks/P14-T06_analisis.md` y `results/p14_campaign/analysis/effects.json` (tamaños de efecto, medianas).
- `results/p14_campaign/static/summary.csv` (gap_median y `bound_methods` del portfolio, 16 instancias).

## Contenido añadido

Procedencia, declaración de comparaciones (semillas 0..9, presupuesto, 40 instancias EX), estados tal cual, tabla H1 con
gap y cota nombrada, tamaños de efecto con intervalos, veredictos (H1 POSITIVE, H2 NEGATIVE, H3 POSITIVE), resultados
negativos, no medido (12 instancias), amenazas a la validez y comandos de regeneración.

## Salida del oráculo

```
ORACLE PASS (P14 section: verdicts, effects, H1 table with gap+bound, negatives, threats, no-medido, regeneration)
```
