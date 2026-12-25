# tools/p15_analysis

Regeneración con un comando de las tablas derivadas de `results/p15_*`
(solo biblioteca estándar; no ejecuta ninguna campaña ni toca `results/`):

    python tools/p15_analysis/regenerate.py OUT_DIR [--results DIR]

`OUT_DIR` debe no existir o estar vacío (si no, exit 2). Se escribe en
`OUT_DIR/<dir>/` y se compara byte a byte con `results/<dir>/` (salvo
`runs.jsonl`, `manifest.json` y subdirectorios, que son entrada en bruto).
Última línea de stdout: JSON con `all_match`, `mismatches` y `script_failures`.
Exit 0 si todo coincide, 1 si no, 2 por error de uso.

Regenera (17 ficheros):

- `p15_baseline`: curves.csv, summary.csv, summary.md (`tools/p15_baseline/summarize.py`)
- `p15_reference`: summary.csv, summary.md, curves.csv (`summarize.py`);
  comparison.csv, comparison.md (`tools/p15_reference/compare.py`)
- `p15_final`: summary.csv, summary.md, curves.csv (`summarize.py`);
  analysis.md, effects.json, pairs.csv (`tools/p15_final/analyze.py`)
- `p15_cores`: summary.json, summary.md (`tools/p15_cores/analyze.py`)
- `p15_relaxation_solvers`: summary.md (`tools/p15_relaxation_solvers/report.py`)
