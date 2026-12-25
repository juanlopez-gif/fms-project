# D-08 — Reparto de núcleos del evaluador (P15-T11)

## Contexto

P15-T11 mide si compensa dedicar los núcleos a una búsqueda paralela o repartirlos entre evaluaciones
independientes. La máquina tiene 4 núcleos (no 8 como dice AGENTS.md §13.3; hallazgo P15-T09a-NF2), así que los
tres brazos usan 4 núcleos: `p1w4` (1 proceso × 4 workers), `p2w2` (2 × 2) y `p4w1` (4 × 1, la línea base).
Protocolos congelados `experiments/p15_cores_*.yaml` (batería, semillas y presupuesto W = 30 s de la línea base).

## Datos (`results/p15_cores/summary.json`)

| brazo | procesos | workers | ejecutables / filas | pared (s) | ejecutables por hora | determinista | mediana rel. makespan vs p4w1 | RSS máx. (KiB) | memoria total (KiB) | elegible |
|---|---|---|---|---|---|---|---|---|---|---|
| p1w4 | 1 | 4 | 21 / 24 | 314 | 240,764 | no (3 ejecuciones) | 0,0 | 263412 | 263412 | no |
| p2w2 | 2 | 2 | 21 / 24 | 202 | 374,257 | no (3 ejecuciones) | 0,0 | 243704 | 487408 | no |
| p4w1 | 4 | 1 | 21 / 24 | 144 | 525,0 | sí | 0,0 | 211548 | 846192 | sí |

Las tres filas `ERROR` de cada brazo son las de `p1_alternatives` (MODEL_INVALID, igual que en la línea base).
La pared y las tasas por hora no son reproducibles; los makespans son «mejor encontrado».

## Regla (fijada en el contrato antes de medir)

Elegible = determinista (la repetición de la semilla 0 reproduce `status`, `executable`, `makespan` y
`budget_used_units`), con al menos tantas ejecuciones ejecutables como p4w1 y mediana de la diferencia relativa de
makespan frente a p4w1 ≤ 0,02. Se recomienda el elegible con más ejecutables por hora de pared (empate: menos
workers). H-T11 es POSITIVE si es p4w1.

## Decisión

p1w4 y p2w2 no son deterministas: con más de un worker CP-SAT cambia `budget_used_units` entre repeticiones
(y por tanto no son elegibles); además dan menos ejecuciones por hora. Se adopta p4w1 como evaluador por defecto de
P16 y P19 a presupuesto fijo (W = 30 s) en esta máquina. Alcance: solo W = 30 s y 4 núcleos; reevaluar si cambia la
máquina o el presupuesto. No se cambia ningún valor por defecto del código.

DEFAULT_EVALUATOR: p4w1
processes: 4
solver_workers: 1
