# tools/p15_cores — reparto de núcleos (P15-T11)

`analyze.py` (solo biblioteca estándar) resume la campaña de tres brazos de P15-T11: `p1w4` (1 proceso × 4 workers
CP-SAT), `p2w2` (2 × 2) y `p4w1` (4 × 1), todos a W = 30 s sobre la batería de la línea base. Lee
`results/p15_cores/<brazo>/{main,repeat_s0}/{runs.jsonl,manifest.json}` y escribe `summary.json` y `summary.md`
deterministas (sin fechas ni rutas). Sale con código ≠ 0 si falta algún fichero. Regla de H-T11 y del brazo
recomendado: `experiments/p15_cores_*.yaml` y `docs/decisions/D-08-reparto-nucleos.md`.

## Campaña (desde la raíz del árbol, brazos uno tras otro, nunca a la vez)

```sh
for ARM in p1w4 p2w2 p4w1; do
  python tools/p15_baseline/run.py --protocol experiments/p15_cores_$ARM.yaml --out CAMPAIGN/$ARM/main
  python tools/p15_baseline/run.py --protocol experiments/p15_cores_$ARM.yaml --seeds 0 --out CAMPAIGN/$ARM/repeat_s0
done
# copiar SOLO runs.jsonl y manifest.json de cada directorio a results/p15_cores/$ARM/{main,repeat_s0}/
```

## Regeneración del resumen

```sh
python tools/p15_cores/analyze.py --results results/p15_cores --out results/p15_cores
```
