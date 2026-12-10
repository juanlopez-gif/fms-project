# P13-T07d4 — S0: `run_plan(..., on_deviation='shift')` (right-shift sin replanificación)

Rediseño de P13-T07d3 (abortada por un defecto del oráculo, verificado por el Decisor). Parte del commit
adoptado `7fae56a` (P13-T07d/T07d2/T07d3) sin cambios de lógica en `src/`: esta tarea añade
`tests/integration/test_plan_execution_shift.py`, este informe y la enmienda de D-04
(`docs/decisions/D-04-estrategias-replanificacion.md`, sección «Enmienda P13-T07d4», solo adición).

## Qué hace S0

`run_plan(instance, plan, config=None, *, max_events=100000, on_deviation='hold')`. Con `'hold'` (por
defecto) nada cambia: la primera desviación produce `SAFE_STOP`. Con `'shift'` se ejecuta `ShiftExecution`;
cualquier otro valor lanza `ValueError` antes de escribir nada. `validate_input` sigue rechazando
`fail_action_type`, `job_cancelled` y `new_job` también en modo `'shift'`.

En cada tick (candidatas en orden de plan) arranca una acción pendiente (también las filas `EMPTY_MOVE`)
solo si: (i) el tick es ≥ su tick planificado y ≥ el del motor; (ii) han terminado todas sus predecesoras
en el orden nominal de cada recurso (máquina, brazo, dock, AMR), ordenado por `(start, end, id)`, de modo que
una fila de duración 0 precede a la que empieza en su mismo tick; (iii) ha terminado su predecesora en la
cadena física de la pieza; (iv) una copia transaccional del `Engine` la acepta y, si hay perturbación
declarada, el interbloqueo la admite. Ninguna acción iniciada se reescribe (INV-009); ejecución no
expropiativa y descarga solo con la `D`/`D_sink` de su misión (INV-010). El plan terminal se reconstruye
de la historia física (intervalos del `Engine`, `vehicle_timeline` y trayectorias realizadas) con los ids
nominales, y lo juzga `verify_execution`.

Estados: `FEASIBLE` si se ejecutan todas las acciones y `verify_execution` acepta; `INVALID` si se ejecutan
todas y rechaza (no pasa por `verify_hold`); si quedan acciones sin poder arrancar y sin eventos futuros,
`DEADLOCK` con el certificado de `classify_dispatch_wait` (P13-T06) cuando lo cubre o `UNKNOWN`, ambos con
retención certificada por `verify_hold` (si no, `SAFE_STOP_FAILED`). Nunca `INFEASIBLE`. Sin reloj de
pared ni búsqueda: misma instancia, plan y semilla dan la misma traza y el mismo plan terminal.

## Diseño del interbloqueo (`NominalOrderInterlock`) y por qué cumple (a)–(f)

Cada AMR recorre ocupaciones W0, A1, W1, …, An, Wn: espera inicial (pose de partida), acción física
(movimiento o servicio en dock, con su huella barrida nominal), espera estacionaria entre acciones y
aparcamiento final hasta el horizonte. Cada ocupación lleva el dock o aparcamiento que retiene.

- **(a) Orden espacial nominal.** Para cada par de ocupaciones de AMR distintos cuyas huellas se cortan sin
  mirar el tiempo (`fms.validation.spatial._segments_distance` ≤ suma de radio+margen + tolerancia) o que
  retienen el mismo dock/aparcamiento, y que en el plan nominal son disjuntas en el tiempo, se registra una
  precedencia: la posterior no se entra hasta que el AMR de la anterior ha entrado en su ocupación
  siguiente. Arrancar Ak entra en Ak y, a su fin, en Wk, así que se comprueban las dos. Esto conserva el
  orden nominal de ocupación de cada dock y aparcamiento (sin él el `Engine` rechaza llegadas a docks
  ocupados).
- **(b) Causal.** Solo lee el plan nominal (precalculado en el constructor), el estado del `Engine`
  (acciones activas y completadas), las rutas realizadas de los movimientos ya iniciados (como
  `Controller.execute`) y la distribución de transporte declarada. Nunca la duración realizada de una acción
  sin terminar, el retraso sembrado de un movimiento no iniciado, la semilla, el caso ni la instancia.
- **(c) Seguro bajo incertidumbre.** Un movimiento solo arranca si, para todos los retrasos que permite la
  distribución de transporte declarada (de `minimum` a `maximum`), su ruta nominal trasladada al tick
  actual no se acerca a: las rutas de los movimientos ya iniciados (realizadas), las de los movimientos del
  mismo lote (todas sus variantes) y la pose actual de cada AMR parado, prolongadas estacionariamente hasta
  que terminan todas esas rutas. No hay apuestas sobre la salida a tiempo de otro AMR; las maniobras
  acopladas del nominal se resuelven con rutas ya comprometidas o esperando.
- **(d) Sin perturbación de duración declarada** (ni `process`, ni `handling`, ni `transport` con máximo
  > 0, ni ventanas, ni bloqueos de ruta) el interbloqueo no se instancia: el plan nominal validado es su
  propio certificado y se reproduce exactamente (test y oráculo: acciones idénticas en ambos planes).
- **(e)** `check_prefix_geometry` no se usa en `plan_execution.py` (AC9); solo se usan, sin modificarlas,
  las funciones geométricas `_segments_distance` y `_closest` de `fms.validation.spatial`.
- **(f)** Si no puede arrancar, el AMR espera parado en su pose y se reintenta en el siguiente evento
  (fin de una acción activa, tick planificado de una pendiente, fin de ventana o de calendario). El juez
  final es `verify_execution`.

Que el interbloqueo es necesario lo prueba `test_interlock_is_what_keeps_the_canonical_stop_safe`: con
`admits` anulado (todo arranque admitido), el caso `process` del plan canónico termina en
`SAFE_STOP_FAILED` (`LOCATION_CAPACITY` en `dock_M1` y colisiones en la retención); experimento completo
sobre los 22 casos del oráculo sin interbloqueo: los 11 de `cell.yaml` acaban en `SAFE_STOP_FAILED`; en
`parallel_two_jobs`, 8 en `SAFE_STOP_FAILED`, `transport` en `INVALID` (`VEHICLE_COLLISION`) y solo
`process` y `all3_seed5` en `FEASIBLE` (con el interbloqueo, 11/11 `FEASIBLE`).

## Ciclo de docks del plan canónico y por qué S0 se detiene

Plan `spatial-portfolio --portfolio-strategy portfolio` de `instances/demo/cell.yaml` (makespan nominal 144).
Su orden nominal de docks contiene este ciclo (recalculado sobre el plan con `dock_cycle.py` de
P13-T07d2; el oráculo también lo detecta: `dock precedence cycle = True`):

```
AMR3 MOVE source_dock->dock_M2 [56,67]  ==>  AMR1 EMPTY_MOVE sink_dock->source_dock [54,78]   (source_dock: AMR1 entra tras salida de AMR3 (nominal 56 <= 78))
AMR1 EMPTY_MOVE sink_dock->source_dock [54,78]  ==>  AMR1 MOVE source_dock->dock_M2 [79,90]   (AMR1: llega a source_dock (78) antes de salir (79) [estricta])
AMR1 MOVE source_dock->dock_M2 [79,90]  ==>  AMR0 EMPTY_MOVE sink_dock->source_dock [70,94]   (source_dock: AMR0 entra tras salida de AMR1 (nominal 79 <= 94))
AMR0 EMPTY_MOVE sink_dock->source_dock [70,94]  ==>  AMR2 MOVE dock_M2->sink_dock [66,81]   (sink_dock: AMR2 entra tras salida de AMR0 (nominal 70 <= 81))
AMR2 MOVE dock_M2->sink_dock [66,81]  ==>  AMR3 MOVE source_dock->dock_M2 [56,67]   (dock_M2: AMR3 entra tras salida de AMR2 (nominal 66 <= 67))
Contiene arista estricta: el ciclo exige start(x) > start(x): ninguna ejecución sin apuestas existe.
```

Cada eslabón es un cruce «en vuelo» que el nominal se permite porque allí las duraciones son ciertas. Con
(a)+(c) cada movimiento hacia un dock espera a que el ocupante anterior haya salido, y cada AMR llega a un
dock antes de salir de él (arista estricta): el ciclo exige start(x) > start(x). Con cualquier perturbación
de duración declarada ninguna política causal sin apuestas lo completa, así que S0 se detiene de forma
honesta. En los 11 casos del oráculo: `UNKNOWN` (certificado `STALLED_ENGINE` de `classify_dispatch_wait`,
no es un interbloqueo certificado ni una prueba de infactibilidad), detenido en t=144 con 52 de 112
acciones físicas terminadas y 60 pendientes (primera `action:["J0",null,"MOVE",2]`), retención válida por
`verify_hold`; ningún arranque antes de su tick planificado. Hallazgo de origen: **P13-T07d2-NF1**. La
enmienda de **D-04** registra que esto es un resultado de S0 que P13-T08 mide (tasa de compleción).

## Fallo de transporte (EMPTY_MOVE de duración nominal 0) — causa raíz y corrección (7fae56a)

En `parallel_two_jobs` AMR0 empieza con `timeline:0` `EMPTY_MOVE` source_dock→source_dock [0,0] (sin
segmentos) y `C_source` de J1 [0,1]. El mundo aplica el retraso de transporte sembrado también a ese
movimiento (semántica 9: no se suprime ni se altera el sorteo); con `seed=3`, transporte 1..4, dura [0,4].
`realize_movement` devuelve los segmentos tal cual cuando no hay ninguno, así que [0,4] quedaba sin
trayectoria (`COVERAGE`, `ACTION_COVERAGE`) y el resultado era `SAFE_STOP_FAILED`. Corrección:
`ShiftExecution._route` añade, para un movimiento sin segmentos nominales alargado por el retraso, un
segmento estacionario en la pose actual del AMR durante el intervalo real (del tipo del movimiento, ligado a
`timeline/<id>`), igual que la espera que `realize_movement` antepone a un movimiento con ruta. Resultado
(test `test_transport_delay_lengthens_movements_and_zero_duration_row_keeps_physical_order`):

| AMR | acción | nominal | terminal |
|---|---|---|---|
| AMR0 | `timeline:0` EMPTY_MOVE | [0,0] | [0,4] |
| AMR0 | `C_source` J1 | [0,1] | [4,5] |
| AMR0 | `MOVE` J1 0 | [1,6] | [5,13] |
| AMR1 | `timeline:10` EMPTY_MOVE | [2,8] | [13,23] |
| AMR1 | `C_source` J0 | [8,9] | [23,24] |

(AMR1 espera hasta t=13 a que el MOVE de AMR0 que sale de `source_dock` haya terminado: interbloqueo (a)+(c).)
Además, si se ejecutan todas las acciones y `verify_execution` rechaza, el estado es `INVALID` y no se pasa
por `verify_hold` (antes salía `SAFE_STOP_FAILED`); lo cubre
`test_all_actions_executed_but_bundle_rejected_is_invalid`.

En modo `'hold'` el mismo EMPTY_MOVE retrasado queda también sin trayectoria en la retención
(**P13-T07d3-NF1**); no se corrige aquí porque `'hold'` conserva su comportamiento.

## Defecto del oráculo de P13-T07d3 y definición (10)

El oráculo de P13-T07d3 comparaba, por recurso, las listas de acciones ordenadas por `(start, id)`. En el
nominal de `parallel_two_jobs`, `timeline:0` [0,0] y `C_source` [0,1] empatan en `start` en AMR0 y el
desempate por id ponía `C_source` primero (`'action:' < 'timeline:'`), orden que no es el físico (el
`vehicle_timeline` pone primero el EMPTY_MOVE y el `Engine` rechaza el inverso con `VEHICLE_BUSY`). Con el
retraso aplicado al movimiento de duración 0, ninguna implementación correcta podía pasar. El Decisor
verificó el defecto y sustituyó la comprobación por la semántica (10), sin desempates:

- (O1) para todo par de acciones que comparten recurso y están estrictamente ordenadas en el nominal
  (`fin(a) <= inicio(b)` y no `fin(b) <= inicio(a)`), el plan terminal cumple `fin(a) <= inicio(b)` (sin
  solape); dos filas de duración 0 en el mismo instante no están ordenadas;
- (O2) por AMR, las filas no WAIT del `vehicle_timeline` terminal aparecen en el orden nominal y son
  cronológicas.

El test nuevo implementa (O1)/(O2) por su cuenta (no copia el oráculo) y las exige en cada caso FEASIBLE.

## Salida del oráculo (`check_s0_shift.py`, sobre la rama de esta tarea)

`$HOME/fms_venv/bin/python -I $HOME/fms_agent_runs/tasks/P13-T07d4/check_s0_shift.py "$PWD"` → exit 0.
Líneas de resultado (el resto de la salida es el JSON de `solve`):

```
A cell: dock precedence cycle = True
A process: UNKNOWN
A handling: UNKNOWN
A transport: UNKNOWN
A all3_seed1: UNKNOWN
A all3_seed2: UNKNOWN
A all3_seed3: UNKNOWN
A all3_seed4: UNKNOWN
A all3_seed5: UNKNOWN
A all3_seed6: UNKNOWN
A all3_seed7: UNKNOWN
A all3_seed8: UNKNOWN
B process: FEASIBLE
B handling: FEASIBLE
B transport: FEASIBLE
B all3_seed1: FEASIBLE
B all3_seed2: FEASIBLE
B all3_seed3: FEASIBLE
B all3_seed4: FEASIBLE
B all3_seed5: FEASIBLE
B all3_seed6: FEASIBLE
B all3_seed7: FEASIBLE
B all3_seed8: FEASIBLE
B feasible: 11/11
ORACLE PASS
```

Todos los casos de B son FEASIBLE: no hay ninguno detenido del que informar par bloqueante.

## Makespan de los casos FEASIBLE (B, `parallel_two_jobs`, nominal 38)

| caso | makespan terminal | nominal |
|---|---|---|
| process | 43 | 38 |
| handling | 50 | 38 |
| transport | 61 | 38 |
| all3_seed1 | 61 | 38 |
| all3_seed2 | 61 | 38 |
| all3_seed3 | 65 | 38 |
| all3_seed4 | 60 | 38 |
| all3_seed5 | 62 | 38 |
| all3_seed6 | 55 | 38 |
| all3_seed7 | 57 | 38 |
| all3_seed8 | 54 | 38 |

(makespan = fin del último `D_sink`; `objective` del plan terminal.)

## Tests (`tests/integration/test_plan_execution_shift.py`)

Planes resueltos en `tmp_path` con `spatial-portfolio --portfolio-strategy portfolio`, como el oráculo.

- valor desconocido → `ValueError`; modo por defecto sigue en `SAFE_STOP`;
- `fail_action_type`, `job_cancelled` y `new_job` rechazados en modo `'shift'`;
- sin perturbación declarada, `cell.yaml` y `parallel_two_jobs` reproducen las acciones nominales;
- `parallel_two_jobs` con retraso de proceso y de manipulación: FEASIBLE aceptado por `verify_execution`,
  asignaciones y secuencias de vehículo conservadas, mismo tipo/recursos/vehículo, right-shift, (O1)/(O2),
  plan = intervalos físicos, alguna acción desplazada;
- transporte (`seed=3`, 1..4): algún movimiento alargado y regresión del EMPTY_MOVE de duración 0;
- `realization_key='job_sequence'` con los tres retrasos: FEASIBLE con las mismas comprobaciones;
- determinismo (plan terminal, traza y hash);
- `cell.yaml` con retraso de proceso: `DEADLOCK`/`UNKNOWN` con `safe_stop_report` válido;
- interbloqueo anulado por monkeypatch: deja de ser una parada honesta certificada;
- `verify_execution` forzado a rechazar con todas las acciones ejecutadas: `INVALID`, no `SAFE_STOP_FAILED`.

## Referencias y hallazgos

- **D-04** §S0 y «Enmienda P13-T07d4» (sustituye el punto «Colisiones»; parada honesta ante ciclos).
- **P13-T07a-NF3**: el modo de parada (`'hold'`) no completa casos con perturbación; S0 (`'shift'`) es el
  modo que P13-T08 compara.
- **P13-T07d2-NF1**: ciclo de precedencias de docks del plan canónico de `cell.yaml` (arriba).
- **P13-T07d2-NF2**: `ShiftExecution` no aplica la negativa del mundo a arrancar movimientos por una ruta con
  `path_blocked` activo (`Controller.execute` sí); el resultado sería `INVALID` honesto. No se corrige aquí.
- **P13-T07d3-NF1**: en modo `'hold'` el EMPTY_MOVE de duración nominal 0 con retraso de transporte queda
  sin trayectoria en la retención. No se corrige aquí.
