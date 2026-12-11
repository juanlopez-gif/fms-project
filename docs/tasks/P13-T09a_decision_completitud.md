# P13-T09a — Decisión de completitud de S0–S3 en las demos (enmienda P13-T09 de D-04)

Fecha: 2026-12-11. Tipo DOCUMENTATION, riesgo HIGH. Base: `main` `f9a9941`. Primera tarea de la serie
P13-T09 autorizada por el usuario el 11-dic-2026 (opción (a)). No cambia código, tests, herramientas,
instancias ni resultados: solo añade la sección `## Enmienda P13-T09 — completitud de S0–S3 en las demos` al
final de `docs/decisions/D-04-estrategias-replanificacion.md` (las 640 líneas anteriores no cambian) y este
informe.

## Qué se decidió

- **Resultado completo** = la ejecución termina el lote (`FEASIBLE` y `executable`), o acaba en `INFEASIBLE`
  o `DEADLOCK` certificado por un comprobador independiente con retención válida. `UNKNOWN` y `TIMEOUT` no
  cuentan.
- **S0** no cambia su ejecución; en la parada emite un certificado de espera de orden (`order_wait`) con un
  testigo por acción pendiente ((i) recurso, (ii) cadena, (a) orden de ocupaciones, (c) holgura frente a un
  AMR parado). Si el comprobador lo acepta: `DEADLOCK` con alcance «política S0», nunca leído como
  inviabilidad de la instancia.
- **S1**: presupuesto determinista en unidades de trabajo de `fms.routing.work_budget`,
  `S1_WORK_BUDGET = 20 000 000`; el reloj de pared solo se registra. Al agotarlo, `TIMEOUT` (no completo).
  Se declara con evidencia que S1 previsiblemente seguirá sin completar `cell`/`expanded`, y que completarlo
  exigiría cambiar S1 o un presupuesto sin cota conocida: pregunta abierta para el usuario.
- **S2** no puede romper el ciclo por su definición (solo retemporiza; su orden de arranque se deriva del plan
  nominal). Hereda la parada de S0 con el mismo certificado; no gana disparo, desvío ni CP-SAT.
- **S3** gana un disparo `STALL` en la condición exacta de parada de S0: desvío determinista de un AMR vacío
  del conjunto cerrado a un aparcamiento libre, retemporización con `solve_residual` y adopción solo si el
  comprobador ya no encuentra un conjunto de espera cerrado en el plan adoptado. Cupo propio de 5 llamadas.
- **Comprobador** `verify_order_deadlock` en `fms.validation`, sin el `Engine`: repite la traza con `History`,
  recalcula las precedencias desde el plan y la geometría y verifica cada testigo.
- **Oráculo** `tools/p13_evaluation/completeness.py` con la regla PASS por ejecución y las mutaciones M1–M4.
- **Batería** congelada de P13-T08 sin cambios; P13-T08b escribe en `results/p13_evaluation_b/`.
- **H1**: nada se ajusta para mejorar el makespan de S3 frente a S1.
- **Tareas**: P13-T09b (comprobador y oráculo, CRITICAL, 6 ficheros), P13-T09c (certificado S0/S2 y
  presupuesto S1, HIGH, 7), P13-T09d (S3 `STALL`, HIGH, 6) y P13-T08b (repetición). La serie P13-T09 queda en
  cuatro tareas.

## Comandos y salidas resumidas

Entorno: worktree limpio de `main` en `/tmp/p13t09a_wt` (sin `state/`), `~/fms_venv/bin/python` con
`PYTHONPATH=/tmp/p13t09a_wt/src` (cada script comprueba que `fms` se importa del árbol). Salidas en
`/tmp/p13t09a_diag/`; scripts y salidas copiados en `~/fms_agent_runs/tasks/P13-T09a/diag/` (fuera del
repositorio). Configuración de `tools/p13_evaluation/run_evaluation.py`: `delay_low` (process U(0,2),
handling U(0,1), transport U(0,1)) o `delay_high` (U(0,5), U(0,2), U(0,3)), `seed` 0..8,
`realization_key=job_sequence`, `max_events=100000`.

```sh
W=/tmp/p13t09a_wt; D=~/fms_agent_runs/tasks/P13-T09a/diag; PY=~/fms_venv/bin/python; export PYTHONPATH=$W/src
cd /tmp/p13t09a_diag
# 1. Planes nominales (mismo comando que run_evaluation.py)
$PY -m fms.cli --root $W solve --profile spatial-portfolio --portfolio-strategy portfolio \
    --instance $W/instances/demo/cell.yaml --out nominal_cell          # ≈ 19 s
$PY -m fms.cli --root $W solve --profile spatial-portfolio --portfolio-strategy portfolio \
    --instance $W/instances/demo/expanded.yaml --out nominal_expanded
# 2. run_strategy S0/S2/S3 sobre cell delay_low semilla 0
for s in S0 S2 S3; do $PY $D/diag.py $W $s $W/instances/demo/cell.yaml nominal_cell/plan.json > cell_$s.json; done
# 3. Ciclo del interbloqueo en la parada de S0
$PY $D/cycle.py $W $W/instances/demo/cell.yaml nominal_cell/plan.json 0
# 4. Cierre del conjunto de espera (18 ejecuciones por instancia)
for p in delay_low delay_high; do for s in 0 1 2 3 4 5 6 7 8; do
  $PY $D/closure.py $W $W/instances/demo/cell.yaml nominal_cell/plan.json $s $p
  $PY $D/closure.py $W $W/instances/demo/expanded.yaml nominal_expanded/plan.json $s $p; done; done
# 5. La acción de expanded sin testigo (i)/(ii)/(a)
$PY $D/why.py $W $W/instances/demo/expanded.yaml nominal_expanded/plan.json 'action:["J11",null,"MOVE",2]'
# 6. S1 con tope de pared 1800 s y contadores deterministas (instrumentación externa, sin cambiar S1)
$PY $D/diag_s1.py $W $W/instances/demo/cell.yaml nominal_cell/plan.json 1800 > s1_cell_1800.json
```

Salidas resumidas:

1. Digest de programación (el de `run_evaluation.schedule_digest`) igual al del manifiesto de P13-T08:
   `cell` `77d733a1fc8b…`, `expanded` `fbe29e0f1b6a…`.
2. `cell`, `delay_low`, semilla 0: S0 `UNKNOWN` (1,3 s), 52 START y 52 END, último evento t=73, 60 pendientes
   (54 acciones del plan y 6 filas EMPTY_MOVE), ninguna en curso, `verify_hold` válido; certificado de
   `classify_dispatch_wait`: `STALLED_ENGINE`, `closed_jobs = []` (AMR1 vacío figura como alternativa libre
   para J1 y J5). S2 `UNKNOWN` (11 `REPAIRED`), mismo estado. S3 `UNKNOWN` (27,8 s; 18 llamadas `OPTIMAL`, 18
   adoptadas, 3,817 s deterministas), mismo número de pendientes.
3. Parada (tick del motor 144, el último inicio planificado): AMR0 en `dock_M2` con J3, AMR1 vacío en
   `sink_dock`, AMR2 en `dock_M1` con J0, AMR3 en `source_dock` con J2. Precedencias no cumplidas:
   AMR0 `J3 MOVE 3` ← AMR1 deja `sink_dock`; AMR1 `timeline:78` ← AMR3 termina `J2 MOVE 0`;
   AMR3 `J2 MOVE 0` ← AMR0 deja `dock_M2` y AMR2 termina `J0 MOVE 2`; AMR2 `J0 MOVE 2` ← AMR0 deja `dock_M2`.
   Ciclo AMR0 → AMR1 → AMR3 → AMR0 sobre `sink_dock`, `source_dock` y `dock_M2` (P13-T07d2-NF1).
4. `cell`: 18/18 `closed: true` (60 pendientes, 52 terminadas, 0 en curso). `expanded` con testigos (i), (ii)
   y (a): 18/18 con una pendiente sin testigo (`J11 MOVE 2`); añadiendo el testigo (c) (`closure.py` actual):
   18/18 `closed: true` (205 pendientes, 69 terminadas, 0 en curso). El script de `cell` se ejecutó antes de
   añadir (c); con (c) el resultado es el mismo porque ya estaba cerrado sin él.
5. `J11 MOVE 2` (AMR3, `dock_M3`→`dock_M0`, J11 a bordo): sin predecesoras (i)/(ii)/(a) pendientes, el
   `Engine` la aceptaría, la rechaza la regla (c) por AMR4 parado vacío en `dock_M2`, cuya siguiente acción
   `J2 C` está pendiente.
6. S1: `TIMEOUT` a 1800,4 s; `work_budget.used()` = 18 600 227 unidades; 145 llamadas a
   `reservations.route` (44 `FOUND`, 101 `BUDGET_EXHAUSTED` por `max_states = 200000`), 18 598 525
   expansiones; 26 acciones terminadas, último evento t=77, 0 de 6 `D_sink`. Muestras (llamada, tick,
   segundos, unidades): 25/19/244/2,39 M; 50/26/628/6,37 M; 75/49/914/9,35 M; 100/65/1296/13,33 M;
   125/69/1658/17,12 M. En P13-T08 (120 s) S1 fue `TIMEOUT` en sus 40 ejecuciones de `cell` y `expanded`.

## Hallazgos citados

- **P13-T07d2-NF1** (ciclo de precedencias de docks del plan canónico): confirmado y medido; es un conjunto de
  espera cerrado en las 36 paradas S0 de `cell` y `expanded`.
- **P13-T08-NF2** (S0/S2/S3 sin completar en las demos): explicado: la parada sale `UNKNOWN` porque el único
  certificado disponible es el de custodia del despachador serial, que no modela la espera de orden.
- **P13-T08-V-NF1** (S1 `TIMEOUT` por el límite de pared): medido con 1800 s; el coste lo dominan búsquedas de
  ruta que agotan `max_states`, y quince veces más tiempo no entrega ningún trabajo.

## Nuevos hallazgos (para el Documentador)

- S1 en `cell` no entrega ningún trabajo ni con 1800 s; 101 de 145 búsquedas de ruta agotan 200 000 estados
  frente a AMR parados retenidos hasta el horizonte. Con solo un presupuesto determinista, S1 previsiblemente
  seguirá sin completar; completarlo exige cambiar S1 (decisión del usuario).
- `ShiftExecution._blocked` solo certifica esperas de custodia (`classify_dispatch_wait`); las esperas de
  orden del interbloqueo, que son las que paran S0/S2/S3 en las demos, quedan como `UNKNOWN`.
- S3 no tiene disparo en una parada sin eventos: en el atasco nunca llama al residual.

## Riesgos abiertos

- El `DEADLOCK` certificado es de la política de la estrategia (asignación y orden fijos, sin apuestas), no
  una prueba de que la instancia no tenga continuación. La enmienda lo publica con su alcance; si el usuario
  entiende la condición 3 como inviabilidad física, S0/S2 no serían completos y habría que preguntarle.
- S1: ver arriba. Si P13-T08b confirma `TIMEOUT`, la puerta no se cumple para S1 sin una nueva instrucción.
- S3: que el desvío a aparcamiento rompa el ciclo es una hipótesis razonada (AMR1 está vacío y hay cuatro
  aparcamientos libres en la parada de `cell`), no medida; la mide P13-T09d. Si no basta, S3 termina en
  `DEADLOCK` certificado con su alcance o en `UNKNOWN`.
- El comprobador recalcula las precedencias del interbloqueo de forma independiente; una divergencia entre su
  cálculo y `NominalOrderInterlock` haría rechazar certificados válidos (fallo seguro: `UNKNOWN`).
- Coste de P13-T08b (≈ 5 h) dominado por S1; la estimación de S3 en `expanded` con el disparo `STALL` es
  aproximada.
