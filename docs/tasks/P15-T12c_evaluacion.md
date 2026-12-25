# P15-T12c — Evaluación del motor final frente a la línea base

## Procedencia

- Campaña (P15-T12b): `/home/iselenovo/fms_agent_runs/tasks/P15-T12b/p15_final/runs.jsonl`
  (sha256 `6d3caac9f3e952672c55ea073afe81438a79782335adfbae9c4887b81b6bca4d`) y `manifest.json`
  (sha256 `6db856a7701afee92ad2dabaf9f6d11d005ba16aa1caa45fde3bca7c72477dd4`), copiados byte a byte a `results/p15_final/`.
- Commit de la campaña `5367faf68d0f119c01760149087587529f729839`, protocolo `experiments/p15_final.yaml`
  (sha256 `b2c89c1f…`), OR-Tools 9.15.6755, Python 3.12.3, 2026-12-25 12:46:44–12:58:17 UTC, 4 procesos × 1 worker.
- Línea base: `results/p15_baseline/runs.jsonl` sin cambios. No se ejecutó ninguna ejecución nueva.

## Regeneración

```sh
python tools/p15_baseline/summarize.py --runs results/p15_final/runs.jsonl --out results/p15_final
python tools/p15_final/analyze.py --baseline results/p15_baseline/runs.jsonl \
    --final results/p15_final/runs.jsonl --out results/p15_final
```

## Tablas

Por presupuesto (72 pares; detalle por instancia en `results/p15_final/analysis.md`):

| presupuesto_s | pares | victorias | derrotas | empates | sin caso | d mediana | gap_diff mediana (pares) |
|---|---|---|---|---|---|---|---|
| 30 | 24 | 3 | 2 | 16 | 3 | 0,0 | −0,040609 (21) |
| 300 | 24 | 0 | 0 | 21 | 3 | 0,0 | −0,040609 (21) |
| 1800 | 24 | 0 | 0 | 21 | 3 | 0,0 | −0,040609 (21) |

## Observaciones por separado

1. **Primer plan válido (PARED, no reproducible).** Descriptivo: las medianas del motor final son algo menores en casi
   todas las instancias; depende de 4 procesos simultáneos y no se usa para concluir.
2. **Mejor plan.** A W = 30 s: 3 victorias (`cell_d05`) y 2 derrotas (`two_alviks_high_load`, +2 y +17 de makespan).
   A W = 300 s y 1800 s todos los pares con caso empatan (21 de 21). «Mejor encontrado», sin optimalidad demostrada.
3. **Cota y brecha.** Línea base: `cp_sat_free_assignment_timing_relaxation`, una relajación CP-SAT sin certificado.
   Motor final: `job_chain` y `machine_window`, certificadas (P15-T07). La cota certificada es más débil, así que la
   brecha del motor final es mayor. Cota con nombre y distinta naturaleza en cada lado; la brecha de la línea base
   respecto de la cota certificada (`baseline_gap_certified` en `pairs.csv`) es descriptiva.

## Hipótesis (bootstrap pareado, 10000 remuestras, confianza 0,95, semilla 20261225)

- H15-1 (W = 300 s): 21 casos, 0 victorias, 0 derrotas, 21 empates; proporción 0,0, IC [0,0; 0,0] → **NEGATIVE**.
- H15-2 (63 pares): mediana de gap_base − gap_final = −0,040609, IC [−0,083333; −0,019481] → **NEGATIVE**
  (la cota del motor final es certificada y más débil que la relajación sin certificado de la línea base).

Se publican con el resultado que salió (AGENTS.md §13.2); no bloquean la puerta. H15-3 no se decide aquí.
No se abre trabajo de cotas nuevas; la propuesta P16-T00 del usuario se cita solo como dato.

## Duración de la campaña

≈12 min frente a ≈1,8 h estimadas. Causa que muestran los datos: `stop_reason` es `NEIGHBORHOODS_SAMPLED` en 54 de las
63 ejecuciones con plan (15 a 30 s, 18 a 300 s, 21 a 1800 s) y `BUDGET_EXHAUSTED` en 9 (6 a 30 s, 3 a 300 s). La búsqueda
termina por agotar los vecindarios, usando `budget_used_units` ≈ 42 708 de `budget_limit_units` ≈ 2,1 M (300 s) y
≈ 12,7 M (1800 s) (mediana 42 708 en ambos; máximo 1,0003 del límite a 300 s y 0,48 a 1800 s). `within_wall_tolerance`
tal cual: 60 verdadero, 3 falso, 9 nulo (ERROR). Las 3 filas falsas son `expanded_d05` a W = 30 s (41,7–44,2 s de
pared frente a tolerancia 36 s, es decir > 1,2 W).

## Amenazas a la validez

- Pared con 4 procesos en máquina compartida (nproc = 4): primer plan válido y tiempos no reproducibles.
- Reglas de traducción distintas en cada lado: igual W de usuario, no igual esfuerzo nominal.
- Cotas de distinta naturaleza (relajación sin certificado frente a cota certificada).
- Instancia de estrés SIMULADA; ningún plan con optimalidad demostrada («mejor encontrado»).
- 8 instancias y 3 semillas; a 300 y 1800 s el motor final converge al mismo plan, así que los presupuestos no son independientes.
- `p1_alternatives` (ERROR en ambos lados) no aporta caso.

## Invariantes

INV-012: cada fila queda ligada a commit, protocolo, `content_hash`, semilla y OR-Tools por el manifiesto copiado.
INV-011: los estados se publican tal cual; ningún plan se llama demostrado.

## Oráculo

```
ORACLE PASS (72 pairs, H15-1: NEGATIVE (wins 0/21), H15-2: NEGATIVE (63 pairs))
```
