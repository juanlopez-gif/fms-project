# D-07 — P15: dónde invertir (decisión «D-04» del plan P15)

- **Estado:** decidido (P15-T04). Fecha: 2026-12-23.
- **Alcance:** decisión documental. No cambia código, tests, instancias, experimentos, resultados,
  herramientas, esquema ni oráculos. No relanza ni amplía la línea base. Interpreta
  `results/p15_baseline/runs.jsonl` con una regla congelada y decide qué tareas de P15-T05…P15-T08 se
  ejecutan y en qué orden.
- **Numeración:** el plan de fase `docs/phases/P15_MOTOR_Y_COTAS.md` (tarea P15-T04) llama a esta decisión
  «D-04: dónde invertir». El identificador D-04 ya está ocupado en el repositorio por
  `docs/decisions/D-04-estrategias-replanificacion.md` (P13-T07b), así que este ADR se numera **D-07** y es,
  a todos los efectos, la «D-04» del plan P15. La D-04 de P13 no se modifica.
- **Entradas:** `main` en `3ecedf6a9bbcb228d668999f64661b0c31d5d8a1` (Merge P15-T03c);
  `results/p15_baseline/runs.jsonl` (72 ejecuciones, 24 casos, sha256
  `ed8761db94531839ba3280a5993a3633e03ad81aac86054209e8765ea6c33e21`); `results/p15_baseline/summary.md`;
  `docs/tasks/P15-T03c_linea_base.md` (sección «Observaciones medidas»); protocolo congelado
  `experiments/p15_baseline.yaml` (presupuestos 30/300/1800 s, semillas 0, 1, 2).
- **Oráculo:** `check_t04.py` del contrato de P15-T04 recalcula la clasificación desde `runs.jsonl` y la
  compara con el bloque JSON de este documento.
- **Invariantes:** ninguno cambia ni se ejerce.

## Contexto

El plan P15 pide, con los datos de la línea base (P15-T03), clasificar cada caso por el síntoma que domina
y decidir qué tareas de T05–T08 se ejecutan y en qué orden, con esta tabla:

| Síntoma | Tareas que lo atacan |
|---|---|
| El primer plan válido tarda | P15-T05 (y optimizar la etapa propia que domine según el perfilado de T02) |
| El primer plan llega pronto y luego apenas mejora | P15-T06 |
| Hay buenos planes pero la cota queda lejos | P15-T05, P15-T07, P15-T08 |

Tareas que se deciden: **P15-T05** representación compacta del modelo de referencia (REFACTOR/CRITICAL);
**P15-T06** LNS en el método canónico (FEATURE/HIGH); **P15-T07** cotas inferiores por relajación con
certificado (FEATURE/CRITICAL); **P15-T08** segundo solver (CP-SAT, SCIP, HiGHS de OR-Tools) para la
relajación de T07 (SCIENTIFIC). Una tarea que los datos no justifican no se ejecuta y se registra aquí; eso
es un resultado válido.

La línea base son 8 instancias × 3 presupuestos (30, 300, 1800 s) × 3 semillas = 72 ejecuciones del perfil
`spatial-portfolio`; un caso es el par (instancia, presupuesto). Ninguna cifra de este documento es un
óptimo: los makespan son «mejor encontrado» y las brechas se miden contra la cota nombrada
`cp_sat_free_assignment_timing_relaxation`.

## Regla de clasificación

Regla congelada en el contrato de P15-T04 (no se cambia; la implementa el oráculo):

- **Fuente:** `results/p15_baseline/runs.jsonl` (sha256 arriba). **Caso** = (`instance_path`,
  `budget_wall_seconds`). **Ejecuciones válidas** = las de `executable == true`.
- Si un caso no tiene ninguna ejecución válida: `symptoms = []`, `dominant = NO_DATA`, métricas `null`
  (el caso se lista, no se omite).
- Métricas por caso (redondeadas a 4 decimales):
  - `first_valid_fraction` = mediana de `first_valid_wall_seconds / budget_wall_seconds`;
  - `budget_used_fraction` = mediana de `budget_used_units / budget_limit_units`;
  - `gap_best` = (mínimo `makespan` − máximo `best_bound`) / mínimo `makespan`, con la cota
    `cp_sat_free_assignment_timing_relaxation`.
- Síntomas:
  - **A** (el primer plan tarda): `first_valid_fraction > 0.10`. Motivación: si más de una décima del
    presupuesto se va antes de tener un plan ejecutable, el usuario con poco presupuesto no tiene plan; es
    un problema de coste de construir/validar, no de calidad.
  - **B** (la búsqueda se detiene sin agotar el presupuesto y queda brecha): `budget_used_fraction < 0.50` y
    `gap_best > 0.05`. Motivación: la búsqueda deja más de la mitad del presupuesto determinista sin usar
    aunque aún hay margen de mejora frente a la cota; es lo que ataca una búsqueda de vecindad más larga
    (LNS).
  - **C** (la cota queda lejos): `gap_best >= 0.20`. Motivación: una brecha de un 20 % o más no permite
    afirmar nada sobre la calidad del plan; hace falta mejorar la cota, el plan o ambos.
- **Dominante** con prioridad **A > C > B**: A si A; si no C si C; si no B si B; si no NONE. A va primero
  porque sin plan no hay nada que mejorar ni que acotar; C antes que B porque, con la cota lejos, no se sabe
  si la mejora que buscaría B existe.
- `dominant_stage` (solo con A): la etapa de `stage_profile.stages` (el perfilado de etapas de T02) con
  mayor mediana de `wall_seconds` (empate: nombre mayor); si no, `null`.
- Tareas justificadas: P15-T05 si algún caso tiene A o C; P15-T06 si alguno tiene B; P15-T07 y P15-T08 si
  alguno tiene C. `not_executed` = {T05…T08} − justificadas.
- Sensibilidad: el conjunto justificado con los cuatro umbrales multiplicados por 0,5 y por 2.

## Clasificación por caso

Tabla legible (los valores son los del bloque JSON, que es el que comprueba el oráculo). «Ejec.» =
ejecuciones válidas de 3.

| Instancia | Presupuesto (s) | Ejec. | first_valid_fraction | budget_used_fraction | gap_best | Síntomas | Dominante | Etapa dominante |
|---|---|---|---|---|---|---|---|---|
| `instances/benchmarks/route_templates_d05.json` | 30 | 3 | 0,0056 | 0,0559 | 0,2500 | B, C | C | — |
| `instances/benchmarks/route_templates_d05.json` | 300 | 3 | 0,0005 | 0,0056 | 0,2500 | B, C | C | — |
| `instances/benchmarks/route_templates_d05.json` | 1800 | 3 | 0,0001 | 0,0009 | 0,2500 | B, C | C | — |
| `instances/demo/alvik_bottleneck.yaml` | 30 | 3 | 0,0069 | 0,3698 | 0,8173 | B, C | C | — |
| `instances/demo/alvik_bottleneck.yaml` | 300 | 3 | 0,0010 | 0,0370 | 0,8173 | B, C | C | — |
| `instances/demo/alvik_bottleneck.yaml` | 1800 | 3 | 0,0002 | 0,0062 | 0,8173 | B, C | C | — |
| `instances/demo/cell_d05.yaml` | 30 | 3 | 0,0530 | 0,9882 | 0,6667 | C | C | — |
| `instances/demo/cell_d05.yaml` | 300 | 3 | 0,0051 | 0,2057 | 0,6600 | B, C | C | — |
| `instances/demo/cell_d05.yaml` | 1800 | 3 | 0,0011 | 0,0343 | 0,6600 | B, C | C | — |
| `instances/demo/expanded_d05.yaml` | 30 | 3 | 0,1768 | 1,0036 | 0,7394 | A, C | A | `validation` |
| `instances/demo/expanded_d05.yaml` | 300 | 3 | 0,0177 | 0,8245 | 0,7367 | C | C | — |
| `instances/demo/expanded_d05.yaml` | 1800 | 3 | 0,0035 | 0,1374 | 0,7367 | B, C | C | — |
| `instances/perturbations/portable_cell_d05.json` | 30 | 3 | 0,0032 | 0,0060 | 0,1667 | B | B | — |
| `instances/perturbations/portable_cell_d05.json` | 300 | 3 | 0,0003 | 0,0006 | 0,1667 | B | B | — |
| `instances/perturbations/portable_cell_d05.json` | 1800 | 3 | 0,0001 | 0,0001 | 0,1667 | B | B | — |
| `instances/stress/two_alviks_high_load.yaml` | 30 | 3 | 0,2181 | 0,9939 | 0,8521 | A, C | A | `validation` |
| `instances/stress/two_alviks_high_load.yaml` | 300 | 3 | 0,0301 | 0,9993 | 0,8512 | C | C | — |
| `instances/stress/two_alviks_high_load.yaml` | 1800 | 3 | 0,0065 | 0,2249 | 0,8512 | B, C | C | — |
| `instances/tiny/p1_alternatives.yaml` | 30 | 0 | — | — | — | — | NO_DATA | — |
| `instances/tiny/p1_alternatives.yaml` | 300 | 0 | — | — | — | — | NO_DATA | — |
| `instances/tiny/p1_alternatives.yaml` | 1800 | 0 | — | — | — | — | NO_DATA | — |
| `instances/tiny/p2_competing.yaml` | 30 | 3 | 0,0092 | 0,0839 | 0,0455 | — | NONE | — |
| `instances/tiny/p2_competing.yaml` | 300 | 3 | 0,0009 | 0,0084 | 0,0455 | — | NONE | — |
| `instances/tiny/p2_competing.yaml` | 1800 | 3 | 0,0002 | 0,0014 | 0,0455 | — | NONE | — |

Resumen: dominante **C** en 13 casos, **A** en 2, **B** en 3, **NONE** en 3 (`p2_competing`, brecha 0,0455)
y **NO_DATA** en 3 (`p1_alternatives`, las 9 ejecuciones en ERROR). Por síntoma (no exclusivos): A en 2
casos, B en 13, C en 15.

<!-- D07-CLASSIFICATION-BEGIN -->
```json
{
 "decision_id": "D-07",
 "plan_label": "D-04 (P15)",
 "source": "results/p15_baseline/runs.jsonl",
 "source_sha256": "ed8761db94531839ba3280a5993a3633e03ad81aac86054209e8765ea6c33e21",
 "thresholds": {
  "first_valid_fraction": 0.1,
  "budget_used_fraction": 0.5,
  "stagnation_min_gap": 0.05,
  "bound_far_gap": 0.2
 },
 "cases": [
  {
   "instance_path": "instances/benchmarks/route_templates_d05.json",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0056,
   "budget_used_fraction": 0.0559,
   "gap_best": 0.25,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/benchmarks/route_templates_d05.json",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0005,
   "budget_used_fraction": 0.0056,
   "gap_best": 0.25,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/benchmarks/route_templates_d05.json",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0001,
   "budget_used_fraction": 0.0009,
   "gap_best": 0.25,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/alvik_bottleneck.yaml",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0069,
   "budget_used_fraction": 0.3698,
   "gap_best": 0.8173,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/alvik_bottleneck.yaml",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.001,
   "budget_used_fraction": 0.037,
   "gap_best": 0.8173,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/alvik_bottleneck.yaml",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0002,
   "budget_used_fraction": 0.0062,
   "gap_best": 0.8173,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/cell_d05.yaml",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.053,
   "budget_used_fraction": 0.9882,
   "gap_best": 0.6667,
   "symptoms": [
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/cell_d05.yaml",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0051,
   "budget_used_fraction": 0.2057,
   "gap_best": 0.66,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/cell_d05.yaml",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0011,
   "budget_used_fraction": 0.0343,
   "gap_best": 0.66,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/expanded_d05.yaml",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.1768,
   "budget_used_fraction": 1.0036,
   "gap_best": 0.7394,
   "symptoms": [
    "A",
    "C"
   ],
   "dominant": "A",
   "dominant_stage": "validation"
  },
  {
   "instance_path": "instances/demo/expanded_d05.yaml",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0177,
   "budget_used_fraction": 0.8245,
   "gap_best": 0.7367,
   "symptoms": [
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/demo/expanded_d05.yaml",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0035,
   "budget_used_fraction": 0.1374,
   "gap_best": 0.7367,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/perturbations/portable_cell_d05.json",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0032,
   "budget_used_fraction": 0.006,
   "gap_best": 0.1667,
   "symptoms": [
    "B"
   ],
   "dominant": "B",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/perturbations/portable_cell_d05.json",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0003,
   "budget_used_fraction": 0.0006,
   "gap_best": 0.1667,
   "symptoms": [
    "B"
   ],
   "dominant": "B",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/perturbations/portable_cell_d05.json",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0001,
   "budget_used_fraction": 0.0001,
   "gap_best": 0.1667,
   "symptoms": [
    "B"
   ],
   "dominant": "B",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/stress/two_alviks_high_load.yaml",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.2181,
   "budget_used_fraction": 0.9939,
   "gap_best": 0.8521,
   "symptoms": [
    "A",
    "C"
   ],
   "dominant": "A",
   "dominant_stage": "validation"
  },
  {
   "instance_path": "instances/stress/two_alviks_high_load.yaml",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0301,
   "budget_used_fraction": 0.9993,
   "gap_best": 0.8512,
   "symptoms": [
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/stress/two_alviks_high_load.yaml",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0065,
   "budget_used_fraction": 0.2249,
   "gap_best": 0.8512,
   "symptoms": [
    "B",
    "C"
   ],
   "dominant": "C",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/tiny/p1_alternatives.yaml",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 0,
   "first_valid_fraction": null,
   "budget_used_fraction": null,
   "gap_best": null,
   "symptoms": [],
   "dominant": "NO_DATA",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/tiny/p1_alternatives.yaml",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 0,
   "first_valid_fraction": null,
   "budget_used_fraction": null,
   "gap_best": null,
   "symptoms": [],
   "dominant": "NO_DATA",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/tiny/p1_alternatives.yaml",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 0,
   "first_valid_fraction": null,
   "budget_used_fraction": null,
   "gap_best": null,
   "symptoms": [],
   "dominant": "NO_DATA",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/tiny/p2_competing.yaml",
   "budget_wall_seconds": 30,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0092,
   "budget_used_fraction": 0.0839,
   "gap_best": 0.0455,
   "symptoms": [],
   "dominant": "NONE",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/tiny/p2_competing.yaml",
   "budget_wall_seconds": 300,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0009,
   "budget_used_fraction": 0.0084,
   "gap_best": 0.0455,
   "symptoms": [],
   "dominant": "NONE",
   "dominant_stage": null
  },
  {
   "instance_path": "instances/tiny/p2_competing.yaml",
   "budget_wall_seconds": 1800,
   "runs": 3,
   "executable_runs": 3,
   "first_valid_fraction": 0.0002,
   "budget_used_fraction": 0.0014,
   "gap_best": 0.0455,
   "symptoms": [],
   "dominant": "NONE",
   "dominant_stage": null
  }
 ],
 "justified_tasks": [
  "P15-T05",
  "P15-T06",
  "P15-T07",
  "P15-T08"
 ],
 "not_executed": [],
 "sensitivity": {
  "x0.5": [
   "P15-T05",
   "P15-T06",
   "P15-T07",
   "P15-T08"
  ],
  "x2": [
   "P15-T05",
   "P15-T06",
   "P15-T07",
   "P15-T08"
  ]
 },
 "order": [
  "P15-T07",
  "P15-T05",
  "P15-T08",
  "P15-T06"
 ],
 "order_reasons": {
  "P15-T07": "C es el síntoma dominante (13 de 24 casos, 15 con C) y la brecha se mide contra la relajación cp_sat_free_assignment_timing_relaxation, igual en los tres presupuestos: hay que saber primero qué parte de la brecha es de la cota.",
  "P15-T05": "Los dos casos con A (expanded_d05 y two_alviks_high_load a 30 s) tienen validation como etapa dominante; T05 ataca A y el lado del plan de C, y su efecto en C se lee bien solo con la cota de T07.",
  "P15-T08": "Resuelve con un segundo solver la relajación de T07 para comprobar que la cota y su certificado no dependen de CP-SAT; sin la relajación de T07 no tiene objeto, por eso va detrás de T07.",
  "P15-T06": "B aparece en 13 casos porque stop_reason es NEIGHBORHOODS_SAMPLED en 59 de 63 ejecuciones válidas (presupuesto sin usar), pero 10 de ellos también tienen C: se ejecuta cuando T07 diga si la brecha es mejorable por el plan."
 }
}
```
<!-- D07-CLASSIFICATION-END -->

## Decisión

**Se ejecutan las cuatro tareas: P15-T05, P15-T06, P15-T07 y P15-T08**, en este orden:

1. **P15-T07** (cotas por relajación con certificado).
2. **P15-T05** (representación compacta del modelo de referencia).
3. **P15-T08** (segundo solver para la relajación de T07).
4. **P15-T06** (LNS en el método canónico).

Justificación con los datos:

- **El síntoma que domina es C** (13 de 24 casos dominantes y 15 con C). En todas las instancias con
  datos salvo `portable_cell_d05` (0,1667) y `p2_competing` (0,0455), `gap_best` está entre 0,25
  (`route_templates_d05`) y 0,85 (`two_alviks_high_load`), y **no cambia con el presupuesto**: la cota es la
  misma en los tres presupuestos y el mejor makespan solo baja en `cell_d05` (153 → 150), `expanded_d05`
  (284 → 281) y `two_alviks_high_load` (1258 → 1250).
- **La brecha usa la relajación `cp_sat_free_assignment_timing_relaxation`**, que libera la asignación y
  relaja la temporización: una brecha alta no distingue entre un plan malo y una cota débil (p. ej.
  `alvik_bottleneck`: mejor encontrado 197 frente a cota 36; `two_alviks_high_load`: 1250 frente a 186).
  Por eso **P15-T07 va primero**: es la única tarea que puede decir qué parte de la brecha es de la cota.
  Sin ella, cualquier mejora de T05 o T06 se mediría contra una cota que no sabemos si está cerca.
  **P15-T08 va después de P15-T07** porque resuelve la relajación de T07 con un segundo solver: comprueba
  que el valor y el certificado de la cota no dependen de CP-SAT; sin la relajación de T07 no tiene objeto.
- **Síntoma A solo a 30 s y con la etapa `validation` dominante.** Los dos casos con A son
  `expanded_d05` a 30 s (`first_valid_fraction` 0,1768; mediana del primer plan ≈ 5,3 s) y
  `two_alviks_high_load` a 30 s (0,2181; ≈ 6,5 s). En ambos la etapa propia dominante según el perfil de
  etapas de T02 (`stage_profile`) es **`validation`** (medianas ≈ 29,0 s y ≈ 31,3 s), por delante de
  `search` (≈ 25,4 s y ≈ 17,6 s) y de `model_build` (≈ 8,8 s y ≈ 12,8 s). A 300 y 1800 s el tiempo absoluto
  del primer plan es parecido y la fracción baja de 0,10: A es un síntoma de presupuestos cortos en las
  instancias grandes. Implicación para **P15-T05**: además de compactar el modelo (que reduce
  `model_build` y el coste de cada réplica), su contrato debe medir y atacar el coste de `validation`
  (réplicas de validación), que es la etapa que domina; una T05 que solo reduzca variables y restricciones
  sin bajar `validation` no resolvería A. T05 va segunda porque ataca A y, por el lado del plan, C, y su
  efecto en C solo se puede leer bien con la cota de T07.
- **`stop_reason` es `NEIGHBORHOODS_SAMPLED` en casi todos los casos** (59 de las 63 ejecuciones válidas;
  `BUDGET_EXHAUSTED` solo en las 3 de `expanded_d05` a 30 s y en 1 de `two_alviks_high_load` a 30 s): la
  búsqueda para porque agota las vecindades que muestrea, no el presupuesto. Por eso hay B en 13 casos
  (p. ej. `alvik_bottleneck` usa el 0,6 % del presupuesto a 1800 s y `portable_cell_d05` el 0,01 %). Para
  **P15-T06** significa que hoy no hay ningún mecanismo que convierta presupuesto sobrante en búsqueda: un
  LNS que siga destruyendo y reparando mientras quede presupuesto es lo que los datos piden. Va la última
  porque en los 10 casos con B y C a la vez no se sabe aún si la brecha es mejorable por el lado del plan
  (eso lo dice T07), y el único caso con B sin C (`portable_cell_d05`, brecha 0,1667 en los tres
  presupuestos) es una instancia pequeña.

## Tareas no ejecutadas

Ninguna. Las cuatro tareas P15-T05, P15-T06, P15-T07 y P15-T08 quedan justificadas por los datos con la
regla congelada (`not_executed = []`), y lo siguen estando con los umbrales ×0,5 y ×2 (sección siguiente).

## Sensibilidad

Los umbrales los fijó el Decisor habiendo visto ya `summary.md`; por eso se recalcula la decisión con los
cuatro umbrales multiplicados por 0,5 y por 2 (claves `x0.5` y `x2` del bloque JSON):

| Umbrales | A (casos) | B (casos) | C (casos) | Tareas justificadas | ¿Cambia la decisión? |
|---|---|---|---|---|---|
| ×0,5 (0,05; 0,25; 0,025; 0,10) | 3 | 15 | 18 | P15-T05, P15-T06, P15-T07, P15-T08 | No |
| ×1 (0,10; 0,50; 0,05; 0,20) | 2 | 13 | 15 | P15-T05, P15-T06, P15-T07, P15-T08 | — |
| ×2 (0,20; 1,00; 0,10; 0,40) | 1 | 17 | 12 | P15-T05, P15-T06, P15-T07, P15-T08 | No |

Con ×0,5 se añade A en `cell_d05` a 30 s (etapa dominante también `validation`), C en `portable_cell_d05`
y B en `p2_competing`; `alvik_bottleneck` a 30 s pierde B. Con ×2, A queda solo en `two_alviks_high_load` a
30 s (`validation`), C sale de `route_templates_d05` y `portable_cell_d05` (que conservan B) y B se añade a
los casos que agotaban entre el 50 % y el 100 % del presupuesto. El conjunto de tareas justificadas no cambia en ningún caso; el orden
tampoco, porque C sigue siendo el síntoma más frecuente y la etapa dominante de A sigue siendo
`validation`.

## Amenazas a la validez

- **Pared no reproducible:** la línea base corrió con 4 procesos simultáneos en 4 CPU reales; el primer plan
  válido (síntoma A) y las curvas dependen de la carga. El presupuesto determinista (B) y el makespan sí se
  reprodujeron en la repetición de control de P15-T03c (H-T03c POSITIVE), solo para semilla 0 y 30 s.
- **`p1_alternatives` sin datos:** sus 9 ejecuciones terminan en ERROR (hallazgo P14-T05a-NF2); sus tres
  casos son NO_DATA y no aportan a la decisión.
- **Instancia de estrés SIMULADA:** `two_alviks_high_load` es sintética; uno de los dos casos con A sale de
  ella.
- **Umbrales fijados viendo los datos:** el Decisor fijó 0,10 / 0,50 / 0,05 / 0,20 tras ver `summary.md`; la
  sección de sensibilidad muestra que la decisión no cambia al dividirlos o multiplicarlos por 2.
- **Nada es óptimo:** los makespan son «mejor encontrado» y ninguna brecha está demostrada; la cota es una
  relajación (`cp_sat_free_assignment_timing_relaxation`), por lo que las brechas son altas en parte por la
  cota.
- **Tres semillas por caso:** las medianas se calculan sobre 3 ejecuciones; un caso cerca de un umbral puede
  cambiar de síntoma con otras semillas.
