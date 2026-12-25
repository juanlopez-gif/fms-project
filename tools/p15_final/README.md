# tools/p15_final — análisis emparejado del motor final (P15-T12c)

`analyze.py` compara la campaña del motor final (`results/p15_final/runs.jsonl`) con la línea base de P15-T03
(`results/p15_baseline/runs.jsonl`) con el plan de análisis congelado en `experiments/p15_final.yaml` (P15-T12a).
Solo biblioteca estándar; salida determinista.

```sh
python tools/p15_final/analyze.py --baseline results/p15_baseline/runs.jsonl \
    --final results/p15_final/runs.jsonl --out results/p15_final
```

Produce en `--out` (se crea si falta):

- `pairs.csv`: una fila por par (instancia, semilla, presupuesto) con primer plan válido (pared), mejor plan
  (makespan, `outcome` WIN/LOSS/TIE/NO_CASE, `d`) y cota/brecha de cada lado por separado.
- `effects.json`: bootstrap pareado (10000 remuestras, confianza 0,95, semilla 20261225), H15-1, H15-2 y veredictos.
- `analysis.md`: tablas por presupuesto, recuentos, tamaños de efecto y veredictos.

Las tablas de la campaña se generan con el resumidor existente:

```sh
python tools/p15_baseline/summarize.py --runs results/p15_final/runs.jsonl --out results/p15_final
```

`runs.jsonl` y `manifest.json` son copia byte a byte de la campaña de P15-T12b.
