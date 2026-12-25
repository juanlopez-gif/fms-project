# tools/p15_reference

`compare.py` compara, caso a caso (instancia × presupuesto), el resumen de la campaña de `spatial-reference`
con el de la línea base P15-T03. Solo biblioteca estándar, salida determinista.

```
python tools/p15_reference/compare.py --baseline results/p15_baseline/summary.csv \
    --reference results/p15_reference/summary.csv --out results/p15_reference
```

Produce `comparison.csv` (16 columnas; `plan_verdict` y `bound_verdict` por separado) y `comparison.md`.
Sale con código ≠ 0 si los dos resúmenes no tienen exactamente los mismos casos.

Los resúmenes de la referencia se generan con el resumidor existente:

```
python tools/p15_baseline/summarize.py --runs results/p15_reference/runs.jsonl --out results/p15_reference
```
