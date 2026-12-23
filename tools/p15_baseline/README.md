# tools/p15_baseline — línea base de P15 (P15-T03)

`run.py` ejecuta el protocolo congelado `experiments/p15_baseline.yaml` (P15-T03a). Informe y declaración de
coste: `docs/tasks/P15-T03a_protocolo.md`.

```sh
# desde la raíz del árbol (el fms usado es el de <árbol>/src)
python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out DIR \
    [--budgets 30,300,1800] [--seeds 0,1,2] [--instances PATH,...] [--processes N] [--root ÁRBOL]
```

- Por (instancia, semilla, presupuesto): `fms solve --profile spatial-portfolio --routing-seconds R
  --max-iterations I --bound-seconds B --stage-profile` sobre una variante con la semilla fijada
  (`DIR/instances/`), y `fms verify` del plan publicado. Tope de pared `wall_cap_seconds` → `TIMEOUT`.
- Memoria: `peak_rss_kib` = `ru_maxrss` del subproceso de `fms solve` (`os.wait4`).
- Reanudable: cada ejecución terminada escribe `DIR/runs/<run_id>.json` de forma atómica. Al relanzar el
  mismo comando, las filas completas no se repiten; las ausentes o ilegibles sí.
- Al final: `DIR/runs.jsonl` (todas las filas de `DIR/runs/`, ordenadas por `run_id`) y `DIR/manifest.json`
  (`commit`, `protocol_sha256`, `runs_sha256`, `command`, `ortools_version`, `started`, `finished`, …).
- Planes y logs: `DIR/work/<run_id>/` y `DIR/logs/`. Nunca bajo el repositorio.
- Estados: los de `fms solve` tal cual (`solve_status`); el runner solo añade `ERROR` (sin JSON con estado) y
  `TIMEOUT`. `status` = `solve_status` salvo `OPTIMAL` sin `best_bound == makespan`, que queda `FEASIBLE`.
  `executable` = `fms solve` executable **y** `fms verify` con salida 0; si no, `makespan`, `gap` y
  `plan_sha256` son `null`.
