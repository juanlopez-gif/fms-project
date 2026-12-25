# P15-T09c — Referencia compacta frente a la línea base (informe)

## Procedencia
- Campaña (P15-T09b): `/home/iselenovo/fms_agent_runs/tasks/P15-T09b/p15_reference/`, copiada byte a byte a `results/p15_reference/`.
- `runs.jsonl` sha256 `45fc217d368ba70c0eaabda789f7174a2cd377e0f1e0b740ea853c389c79982a` (72 filas); `manifest.json` sha256 `6cddfea2e46508f37c322756eb4cedd6812755cfa296a7934c45f1d88a8db3d5`.
- Commit de la campaña `11d6f5a3111cf040d38be212b34091b50f505847`; protocolo `experiments/p15_reference.yaml` sha256 `5c027a9ff9199c45443b8ac7e6969cb6486006a9095d29945768de27ef59cb0a`.
- OR-Tools 9.15.6755, Python 3.12.3, ventana 2026-12-24 22:52:04–23:31:31 UTC, 2 procesos × 1 worker, tope 5120 MB por ejecución.
- Línea base: `results/p15_baseline/summary.csv` de main (P15-T03c). Sin cómputo nuevo.

## Regeneración
```
python tools/p15_baseline/summarize.py --runs results/p15_reference/runs.jsonl --out results/p15_reference
python tools/p15_reference/compare.py --baseline results/p15_baseline/summary.csv --reference results/p15_reference/summary.csv --out results/p15_reference
```
`budget_used_units_median` y `budget_limit_units` salen vacías en `summary.csv` de la referencia: spatial-reference no tiene límite determinista de presupuesto.

## Tabla de comparison.csv (plan y cota; el coste está en `comparison.csv`/`comparison.md`)
| instance_path | budget_seconds | baseline_status_counts | reference_status_counts | baseline_makespan_best | reference_makespan_best | plan_verdict | baseline_best_bound | reference_best_bound | bound_verdict |
|---|---|---|---|---|---|---|---|---|---|
| instances/benchmarks/route_templates_d05.json | 30 | FEASIBLE=3 | FEASIBLE=3 | 24 | 35 | REFERENCE_WORSE | 18 | 24 | REFERENCE_BETTER |
| instances/benchmarks/route_templates_d05.json | 300 | FEASIBLE=3 | OPTIMAL=3 | 24 | 24 | EQUAL | 18 | 24 | REFERENCE_BETTER |
| instances/benchmarks/route_templates_d05.json | 1800 | FEASIBLE=3 | OPTIMAL=3 | 24 | 24 | EQUAL | 18 | 24 | REFERENCE_BETTER |
| instances/demo/alvik_bottleneck.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 197 | - | REFERENCE_NO_PLAN | 36 | - | REFERENCE_NO_BOUND |
| instances/demo/alvik_bottleneck.yaml | 300 | FEASIBLE=3 | MEMOUT=3 | 197 | - | REFERENCE_NO_PLAN | 36 | - | REFERENCE_NO_BOUND |
| instances/demo/alvik_bottleneck.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 197 | - | REFERENCE_NO_PLAN | 36 | - | REFERENCE_NO_BOUND |
| instances/demo/cell_d05.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 153 | - | REFERENCE_NO_PLAN | 51 | - | REFERENCE_NO_BOUND |
| instances/demo/cell_d05.yaml | 300 | FEASIBLE=3 | UNKNOWN=3 | 150 | - | REFERENCE_NO_PLAN | 51 | - | REFERENCE_NO_BOUND |
| instances/demo/cell_d05.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 150 | - | REFERENCE_NO_PLAN | 51 | - | REFERENCE_NO_BOUND |
| instances/demo/expanded_d05.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 284 | - | REFERENCE_NO_PLAN | 74 | - | REFERENCE_NO_BOUND |
| instances/demo/expanded_d05.yaml | 300 | FEASIBLE=3 | MEMOUT=3 | 281 | - | REFERENCE_NO_PLAN | 74 | - | REFERENCE_NO_BOUND |
| instances/demo/expanded_d05.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 281 | - | REFERENCE_NO_PLAN | 74 | - | REFERENCE_NO_BOUND |
| instances/perturbations/portable_cell_d05.json | 30 | FEASIBLE=3 | UNKNOWN=3 | 12 | - | REFERENCE_NO_PLAN | 10 | 0 | REFERENCE_WORSE |
| instances/perturbations/portable_cell_d05.json | 300 | FEASIBLE=3 | OPTIMAL=3 | 12 | 12 | EQUAL | 10 | 12 | REFERENCE_BETTER |
| instances/perturbations/portable_cell_d05.json | 1800 | FEASIBLE=3 | OPTIMAL=3 | 12 | 12 | EQUAL | 10 | 12 | REFERENCE_BETTER |
| instances/stress/two_alviks_high_load.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 1258 | - | REFERENCE_NO_PLAN | 186 | - | REFERENCE_NO_BOUND |
| instances/stress/two_alviks_high_load.yaml | 300 | FEASIBLE=3 | MEMOUT=3 | 1250 | - | REFERENCE_NO_PLAN | 186 | - | REFERENCE_NO_BOUND |
| instances/stress/two_alviks_high_load.yaml | 1800 | FEASIBLE=3 | MEMOUT=3 | 1250 | - | REFERENCE_NO_PLAN | 186 | - | REFERENCE_NO_BOUND |
| instances/tiny/p1_alternatives.yaml | 30 | ERROR=3 | MODEL_INVALID=3 | - | - | NO_PLAN_BOTH | - | - | NO_BOUND_BOTH |
| instances/tiny/p1_alternatives.yaml | 300 | ERROR=3 | MODEL_INVALID=3 | - | - | NO_PLAN_BOTH | - | - | NO_BOUND_BOTH |
| instances/tiny/p1_alternatives.yaml | 1800 | ERROR=3 | MODEL_INVALID=3 | - | - | NO_PLAN_BOTH | - | - | NO_BOUND_BOTH |
| instances/tiny/p2_competing.yaml | 30 | FEASIBLE=3 | UNKNOWN=3 | 22 | - | REFERENCE_NO_PLAN | 21 | 0 | REFERENCE_WORSE |
| instances/tiny/p2_competing.yaml | 300 | FEASIBLE=3 | UNKNOWN=3 | 22 | - | REFERENCE_NO_PLAN | 21 | 19 | REFERENCE_WORSE |
| instances/tiny/p2_competing.yaml | 1800 | FEASIBLE=3 | OPTIMAL=3 | 22 | 22 | EQUAL | 21 | 22 | REFERENCE_BETTER |

## Observaciones (medidas por separado)
**(i) Plan.** La referencia da plan en 6 de 24 casos: route_templates_d05 (30 s: 35 frente a 24 de la línea base; 300 y 1800 s: 24), portable_cell_d05 (300 y 1800 s: 12) y p2_competing (1800 s: 22). Sin plan en 18 casos: 7 casos con MEMOUT en sus 3 ejecuciones (21 ejecuciones; tope de 5120 MB), 8 casos con UNKNOWN en las 3 ejecuciones (24 ejecuciones: alvik_bottleneck, cell_d05, expanded_d05 y two_alviks_high_load a 30 s, cell_d05 a 300 s, portable_cell_d05 a 30 s y p2_competing a 30 y 300 s) y 3 casos de p1_alternatives con MODEL_INVALID (la línea base da ERROR; NO_PLAN_BOTH). Veredictos de plan: EQUAL en 5, REFERENCE_WORSE en 1 (route_templates_d05, 30 s), REFERENCE_NO_PLAN en 15, NO_PLAN_BOTH en 3; ningún REFERENCE_BETTER ni REFERENCE_ONLY.

**(ii) Cota.** La cota de la referencia es mayor en 6 casos: route_templates_d05 (24 frente a 18, en 30/300/1800 s), portable_cell_d05 (12 frente a 10, en 300 y 1800 s) y p2_competing 1800 s (22 frente a 21). Son la cota dual informada por CP-SAT del modelo conjunto, sin certificado verificable (no son cotas demostradas). En portable_cell_d05 30 s y p2_competing 30/300 s la cota de la referencia (0, 0 y 19) es menor que la de la línea base (10, 21, 21).

**(iii) Coste.** Memoria máxima: la línea base no pasa de 276 924 KiB (≈0,26 GiB); la referencia llega a ≈5,0 GiB (5 247 384–5 270 324 KiB) en los casos MEMOUT (tope de 5120 MB), a 0,44–4,2 GiB (462 444–4 426 876 KiB) en los casos UNKNOWN y a 0,10–1,75 GiB (105 636–1 839 484 KiB) en los casos con plan o MODEL_INVALID. Primer plan válido (PARED, no reproducible): línea base 0,1–11,7 s; referencia 13,3–17,1 s en route_templates_d05, 32,6–32,8 s en portable_cell_d05 y 197,2 s en p2_competing (1800 s).

**(iv) Duración.** La campaña duró ≈39 min frente a ≈7,1 h estimadas. Los datos muestran la causa: 24 casos-ejecución UNKNOWN y 21 MEMOUT terminan antes de agotar el presupuesto (MEMOUT al alcanzar el tope de memoria; los UNKNOWN no registran su causa).

## H-T09c
La referencia da mejor cota que la línea base en 6 casos y mejor plan en ninguno: resultado **POSITIVE** por la regla fijada (solo por la cota, numérica y descriptiva, sin certificado).

Línea del oráculo:

`ORACLE PASS (72 runs, 24 cases, plan REFERENCE_BETTER=0 REFERENCE_ONLY=0, bound REFERENCE_BETTER=6 REFERENCE_ONLY=0, H-T09c: POSITIVE)`

## Datos para H15-3
Permiten: ver en qué casos la referencia compacta (CP-SAT conjunto) alcanza plan o cota, con su estado y coste, frente a la línea base canónica. No permiten concluir: no hay ejecuciones emparejadas de la representación original en esta batería, así que no se puede atribuir ninguna diferencia a la representación. H15-3 no se decide aquí (ni H15-1 ni H15-2).

## Amenazas a la validez
- Búsqueda de PARED no determinista y máquina compartida con otras sesiones (nproc = 4).
- Cotas de la referencia sin certificado verificable: no son cotas demostradas (AGENTS.md §13.4).
- Dos nombres para el mismo método de cota (`cp_sat_joint` y `joint_cp_sat`).
- Las filas UNKNOWN no registran su causa (hallazgo P15-T09a-V-NF1).
- La instancia de estrés es SIMULADA y ningún plan de la línea base es demostrado como mejor posible: son «mejor encontrado».
