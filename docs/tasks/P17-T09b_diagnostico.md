# P17-T09b — Diagnóstico de las 310 ejecuciones no completas de la campaña de políticas

T09B-REPRODUCED: REPRODUCED

Resultado: `results/p17_policies/t09b_diagnosis.json` (esquema `p17-t09b-diagnosis-v1`, ligado al sha256 de
`results/p17_policies/manifest.json`). Herramienta: `tools/p17_policies/diagnose_t09b.py`. Todo lo que se
mide aquí es una célula **simulada** (simulador de eventos discretos con perturbaciones sembradas); no hay
nada físico. Esta tarea solo diagnostica: no cambia `src/`, el protocolo, el runner ni los resultados de la
campaña, y no reclasifica ningún estado. Las correcciones y certificados que se proponen son tareas
posteriores.

## Pregunta del operador

Respuesta del operador del 29-dic-2026 (punto 3): «P17-T09b: diagnóstico y estado completo o certificado
para UNKNOWN, TIMEOUT y NO_NOMINAL_PLAN». P17-GATE exige que toda ejecución pase el comprobador independiente
y que las comparaciones estén completas para todas las combinaciones declaradas; 310 de las 1344 filas de la
campaña no tienen bundle verificable ni certificado: 177 UNKNOWN, 49 TIMEOUT y 84 NO_NOMINAL_PLAN. ¿Por qué,
y qué desenlace honesto cabe para cada causa?

## Población y regla de firmas (fijadas antes de diagnosticar)

- Población: las filas del manifiesto con `status` UNKNOWN, TIMEOUT o NO_NOMINAL_PLAN (310). Recibos: los
  gzip de la campaña P17-T06b (`<unidad>.json.gz`, existen para las 177 UNKNOWN).
- Firma: UNKNOWN → `UNKNOWN|<estrategia>|` + los códigos únicos y ordenados de `receipt['diagnostics']`
  (`d['code']` si es un dict; si no, el texto con los dígitos cambiados por `#`, 60 caracteres); TIMEOUT →
  `TIMEOUT|<configuración>`; NO_NOMINAL_PLAN → `NO_NOMINAL_PLAN|<instancia>`. Salen 11 firmas.
- Una firma tiene una sola causa (varias firmas pueden compartirla si el mecanismo es el mismo). Desenlaces de
  lista cerrada: CERTIFIED_DEADLOCK, FEASIBLE_AFTER_FIX, UNSUPPORTED, DETERMINISTIC_WORK_CAP, REMAINS_UNKNOWN,
  NEEDS_DECISION.
- Reproducción: una por firma, la primera unidad de la firma en orden de nombre, con el código del árbol de
  la rama y tal como `tools/p17_policies/run.py` (`run.py --worker`, config de la perturbación + semilla,
  plan nominal de P17-T06b con su sha256 comprobado contra el manifiesto), tope de pared 900 s.
  `reproduced` = REPRODUCED si en todas `status_observed` es el estado de la campaña.

## Tabla por firma

| Firma | Filas | Causa | Desenlace propuesto | Reproducción (unidad → estado observado) |
|---|---|---|---|---|
| `NO_NOMINAL_PLAN\|instances/tiny/p1_alternatives.yaml` | 84 | NOMINAL_SOLVE_KEYERROR_NO_EXPLICIT_DOCKS | UNSUPPORTED | `p1_alternatives__delay_high__0__S0` → NO_NOMINAL_PLAN, exit 2 KeyError(None) en handling_model.py:108 |
| `TIMEOUT\|S1_blocking_earliest` | 21 | S1_WALL_CAP_BEFORE_WORK_BUDGET | DETERMINISTIC_WORK_CAP | `two_alviks_high_load__delay_high__0__S1_blocking_earliest` → TIMEOUT, matado a 900 s |
| `TIMEOUT\|S1_blocking_nearest` | 21 | S1_WALL_CAP_BEFORE_WORK_BUDGET | DETERMINISTIC_WORK_CAP | `two_alviks_high_load__delay_high__0__S1_blocking_nearest` → TIMEOUT, matado a 900 s |
| `TIMEOUT\|S3_periodic` | 7 | S3_WALL_CAP_REPLAN_COST | DETERMINISTIC_WORK_CAP | `two_alviks_high_load__delay_low__0__S3_periodic` → TIMEOUT, matado a 900 s |
| `UNKNOWN\|S0\|UNKNOWN: S# right-shift cannot start any of # pending action` | 9 | TERMINAL_PARKING_PAST_HORIZON_S0 | NEEDS_DECISION | `alvik_bottleneck__delay_high__1__S0` → UNKNOWN, run_digest igual al del manifiesto, diagnósticos idénticos |
| `UNKNOWN\|S1\|DOCK_WAIT_REJECTED` | 16 | S1_HORIZON_EXHAUSTED_UNCERTIFIED | NEEDS_DECISION | `alvik_bottleneck__delay_high__3__S1_blocking_earliest` → UNKNOWN, run_digest igual al del manifiesto, diagnósticos idénticos |
| `UNKNOWN\|S1\|DOCK_WAIT_REJECTED\|SPATIAL_INTERLOCK` | 112 | S1_ZERO_LENGTH_MOVE_DELAY_WITHOUT_TRAJECTORY | FEASIBLE_AFTER_FIX | `p2_competing__delay_high__0__S1_blocking_earliest` → UNKNOWN, run_digest igual al del manifiesto, diagnósticos idénticos |
| `UNKNOWN\|S1\|DOCK_WAIT_REJECTED\|TIME` | 16 | S1_HORIZON_EXHAUSTED_UNCERTIFIED | NEEDS_DECISION | `alvik_bottleneck__delay_high__2__S1_blocking_earliest` → UNKNOWN, run_digest igual al del manifiesto, diagnósticos idénticos |
| `UNKNOWN\|S1\|no admissible local intent; not an infeasibility proof` | 12 | S1_HORIZON_EXHAUSTED_UNCERTIFIED | NEEDS_DECISION | `alvik_bottleneck__delay_high__0__S1_blocking_earliest` → UNKNOWN, run_digest igual al del manifiesto, diagnósticos idénticos |
| `UNKNOWN\|S2\|UNKNOWN: S# right-shift cannot start any of # pending action` | 9 | TERMINAL_PARKING_PAST_HORIZON_S0 | NEEDS_DECISION | `alvik_bottleneck__delay_high__1__S2` → UNKNOWN, run_digest igual al del manifiesto, diagnósticos idénticos |
| `UNKNOWN\|S3\|UNKNOWN: S# right-shift cannot start any of # pending action` | 3 | TERMINAL_PARKING_PAST_HORIZON_S0 | NEEDS_DECISION | `alvik_bottleneck__delay_low__1__S3_event` → UNKNOWN, run_digest igual al del manifiesto, diagnósticos idénticos |

Desenlaces propuestos (filas): DETERMINISTIC_WORK_CAP 49, FEASIBLE_AFTER_FIX 112, NEEDS_DECISION 65, UNSUPPORTED 84.

## Causas

### TERMINAL_PARKING_PAST_HORIZON_S0 (21 filas, NEEDS_DECISION)

alvik_bottleneck con S0 (9), S2 (9) y S3_event (3) bajo retrasos. Las 4 piezas se entregan, pero el último
traslado del plan, el EMPTY_MOVE terminal `missions/timeline/32` de Alvik0 a `park0`, no arranca nunca: el plan
nominal (makespan 197, horizonte 300) lo programa en [278, 300] tras una espera `parallel/layover/32`, así que
termina justo en el horizonte. S0 desplaza a la derecha y nunca adelanta una acción; al prepararla con su
retraso de transporte realizado (`controller.py:66`) cualquier retraso > 0 lleva el fin a 301 o más, y la
prueba de `_select` (`plan_execution.py:442-456`) la rechaza con TIME «invalid scheduled interval»
(`engine.py:92`, `end > horizon`). Sin acciones activas ni eventos futuros, `_blocked`
(`plan_execution.py:470-487`) llama a `classify_dispatch_wait`, que devuelve STALLED_ENGINE
(`diagnostics.py:4`): no hay ciclo de espera que certificar. Reproducción auxiliar en proceso (S0,
delay_high, semilla 1): la única violación es `TIME` de `missions/timeline/32` en el tick 278 con fin 301.
No es un atasco entre recursos sino el fin del horizonte: por eso no queda certificado como DEADLOCK.

Desenlace: **NEEDS_DECISION**. Ninguna corrección de código da un estado completo sin tocar algo congelado (el
plan nominal fija el arranque, las estrategias no adelantan). Opciones: (a) un certificado nuevo de horizonte
agotado, verificado de forma independiente (tarea CRITICAL), y decidir si ese estado certificado cuenta como
completo en P17-GATE (no es DEADLOCK según D-04); (b) aceptarlas como no completas explicadas.

### S1_HORIZON_EXHAUSTED_UNCERTIFIED (44 filas, NEEDS_DECISION)

S1 (las cuatro combinaciones de políticas dan la misma traza, como ya mostró P17-T09-NF3) en alvik_bottleneck
delay_high (40) y p2_competing delay_high semilla 9 (4). La ejecución llega muy cerca del horizonte (ticks
281–300 de 300; 80 de 80) y la siguiente acción necesaria no cabe: la búsqueda de ruta tiene como límite de
llegada el horizonte (`reservations.py:131`) y devuelve ROUTING_NOT_FOUND, o el Engine rechaza la acción con
TIME (`engine.py:92`). Tres firmas, un mecanismo:

- `no admissible local intent; not an infeasibility proof` (12): todas las piezas entregadas, falla el
  traslado terminal a `park0`; `local.py:388` pone UNKNOWN sin bloqueadores y `local.py:402` escribe el texto
  por defecto.
- `DOCK_WAIT_REJECTED` (16) y `DOCK_WAIT_REJECTED|TIME` (16): queda una pieza; sin intención admisible ni evento
  futuro, `classify_dispatch_wait` no certifica ciclo y el certificado dock_wait se rechaza
  (`local.py:371`) con DOCK_WAIT_OPEN (`order_deadlock.py:475`): la pieza no espera a ningún muelle ocupado
  (`blocked_by` vacío). S1 no rechaza la espera en muelle por un fallo, sino porque no es una espera: es el fin
  del horizonte.

Desenlace: **NEEDS_DECISION**, con el mismo certificado de horizonte agotado (cota inferior del tiempo
restante — servicios pendientes más distancia en línea recta entre velocidad — mayor que H − t). El horizonte
de la instancia y las realizaciones están congelados; no se propone cambiarlos.

### S1_ZERO_LENGTH_MOVE_DELAY_WITHOUT_TRAJECTORY (112 filas, FEASIBLE_AFTER_FIX)

S1 en p2_competing (68) y route_templates_d05 (44). Un traslado de duración nominal 0 (el AMR ya está en la
posición del muelle: el EMPTY_MOVE inicial de v1 en p2_competing en el tick 0; un MOVE entre muelles
coincidentes en route_templates_d05, tick 54) recibe un retraso de transporte realizado > 0. `prepare` alarga
la acción (`controller.py:66`), pero `realize_movement` solo añade la espera estacionaria si hay segmentos
(`perturbations.py:170`): con la ruta vacía la acción [t, t+d] queda sin trayectoria. `check_prefix_geometry`
(`validation/perturbations.py:402`) aplica el validador espacial, que exige cobertura exacta de toda acción de
duración > 0 (`spatial.py:387`, ACTION_COVERAGE «transport/service action lacks exact trajectory coverage»), y
`controller.py:203` lo convierte en SPATIAL_INTERLOCK. Todas las intenciones repiten el fallo y el certificado
dock_wait se rechaza. Reproducción auxiliar en proceso: en las dos instancias la acción activa rechazada
(`policy/1` EMPTY_MOVE [0, 3] en p2_competing; `policy/32` MOVE [54, 57] en route_templates_d05) llega con la
lista de segmentos pendientes vacía. Las realizaciones con retraso 0 en ese traslado salen FEASIBLE.

Desenlace: **FEASIBLE_AFTER_FIX**. BUGFIX (HIGH, simulación): con ruta sin segmentos y retraso d > 0, insertar la
espera estacionaria [t, t+d] en la pose actual del AMR, con test de regresión. No cambia protocolo, umbrales
ni realizaciones. FEASIBLE es lo esperado, no está demostrado hasta repetir las 112 unidades.

### S1_WALL_CAP_BEFORE_WORK_BUDGET (42 filas, DETERMINISTIC_WORK_CAP)

S1 con `blocking_buffer_first` (nearest_free y earliest_completion) en two_alviks_high_load: las 21
realizaciones de cada una agotan los 1800 s de pared del runner (`run.py:264-272`), mientras `oldest_request`
llega a DEADLOCK certificado en 200–300 s. `blocking_buffer_first` (`policy_interface.py:116`) evita el atasco
temprano y la ejecución sigue despachando. D-04 quiere que el TIMEOUT de S1 lo decida el reloj de trabajo
determinista (`S1_WORK_BUDGET` = 20 000 000 unidades, `strategies.py:124`; `local.py:115-117`), pero ese reloj
solo cuenta búsquedas de ruta y grafo y una unidad por iteración de decisión. La preparación de cada acción en
`Controller.execute` (copias profundas del Engine, `controller.py:180` y `:199`, y `check_prefix_geometry` sobre
toda la trayectoria acumulada, `:202`) no se cuenta y crece con la longitud de la ejecución. Medido en la
reproducción: tras 871–872 s de pared el reloj de trabajo marcaba 14 892 y 14 950 unidades (0,07 % de las 20 000 000; unas 17 unidades/s frente a las 5500 de la calibración) y la traza tenía 663–665 eventos (493 a los 451 s: el ritmo baja según crece la ejecución; las ejecuciones S0 FEASIBLE de la instancia acaban con trazas de 1188 eventos; comprobado en las semillas 0–2 de delay_high). La pared se agota muy lejos del presupuesto determinista.

Desenlace: **DETERMINISTIC_WORK_CAP**: que decida un tope determinista fijado antes de medir e igual para todas
las estrategias (contar el trabajo de preparación por acción en el reloj, o un tope común de decisiones o
eventos), con la pared solo como red de seguridad. Cambia la contabilidad del presupuesto S1 de D-04 y el papel
de `timeout_seconds` del protocolo congelado: necesita aprobación del operador. El resultado sería
reproducible (terminado o TIMEOUT determinista); no se sabe si terminaría.

### S3_WALL_CAP_REPLAN_COST (7 filas, DETERMINISTIC_WORK_CAP)

S3_periodic en two_alviks_high_load delay_low semillas 0–6. Las otras 14 ejecuciones S3_periodic de la
instancia terminan FEASIBLE en 1537–1707 s, y S3_event delay_high en 1609–1741 s: el tope de 1800 s es marginal
y pasar o no depende de la carga de la máquina (4 procesos en la campaña), no de la ejecución simulada. Con
trigger periodic (periodo 25) S3 llama a `solve_residual` (`reoptimization.py:208`) en cada múltiplo de 25 hasta
`MAX_REOPTIMIZATIONS` = 20 (`:71`; las demás quedan SKIPPED), cada una con 10 s de tiempo determinista como
máximo (`:73`), un trabajador y semilla fija. Medido en la reproducción: 13 llamadas en 870 s de pared, de 70,4 s a 52,7 s cada una (media unos 61 s); 20 llamadas son del orden de 1200 s más la ejecución base. S3_event, sin llamadas
en delay_low, tarda 100–130 s. Nada en S3 lee la pared: el resultado no depende del tope.

Desenlace: **DETERMINISTIC_WORK_CAP**: S3 ya está acotada de forma determinista (20 × 10 s deterministas más el
presupuesto de rutas); basta con que decida ese presupuesto y la pared sea una red holgada. Cambia el papel de
`timeout_seconds` del protocolo (decisión del operador).

### NOMINAL_SOLVE_KEYERROR_NO_EXPLICIT_DOCKS (84 filas, UNSUPPORTED)

p1_alternatives no declara `layout.source_dock_id` ni `sink_dock_id`. El solve nominal (`run.py:210`) llega a
`production_seed` (`decomposed.py:49`) → `build_model`, que toma `source = None` (`handling_model.py:106`) y
evalúa `docks[source]` (`handling_model.py:108`): la clave que es None es `layout.source_dock_id`, y el KeyError
lo captura el CLI (`cli.py:783`), que sale con código 2 sin plan. `validate_profile`
(`handling_model.py:21-22`), que rechazaría esa instancia con un mensaje explícito, no se llama en este camino.
S1 declara UNSUPPORTED en el mismo caso (`local.py:141`). La reproducción captura la pila con `sys.settrace`
(ver la tabla).

Desenlace: **UNSUPPORTED**. BUGFIX (INV-011): que el solve declare UNSUPPORTED en lugar del KeyError. Aun así
no hay plan nominal posible sin cambiar la instancia (congelada) y `run.py` seguiría escribiendo
NO_NOMINAL_PLAN: el operador decide si p1_alternatives × {S0, S2, S3} se declara UNSUPPORTED y queda fuera de
las combinaciones que la puerta exige completas.

## Coste real de las reproducciones

Declarado: 11 reproducciones, ≤ 3 procesos, ≤ 900 s cada una, total ≤ 1 h. Real (la tanda que quedó en el
JSON, `--reproduce --processes 3`): de 20:50:42 a 21:06 (≈ 16 min de pared). Las 8 reproducciones cortas
tardaron entre 0,9 y 6,2 s cada una (el solve de p1_alternatives 1,4 s más 2,6 s bajo `sys.settrace`); las 3
TIMEOUT corrieron en paralelo hasta el tope de 900 s. Una tanda anterior (2 procesos) se interrumpió a los
≈ 5,5 min. La memoria no se midió en estas reproducciones (la campaña registró un pico de 1342 MB en la
instancia de carga alta). En la reproducción S3_periodic la cifra «eventos de traza» del hilo de progreso vale
1188 desde el principio porque un Engine auxiliar recorre el plan entero; para S3 no mide progreso (sí lo miden
las llamadas a `solve_residual`).

Ejecuciones auxiliares, todas de menos de 1 minuto y una a la vez (dentro del presupuesto de 3 procesos):
el solve de p1_alternatives bajo `sys.settrace` (la herramienta lo repite), S0 alvik_bottleneck delay_high
semilla 1 con la prueba de `_select` instrumentada, y S1_blocking_earliest en p2_competing delay_high 0 y
route_templates_d05 delay_high 0 con `check_prefix_geometry` instrumentado. Una primera tanda de
reproducciones sin el hilo de progreso se interrumpió a los 5 minutos para añadirlo (sus 8 reproducciones
cortas dieron los mismos estados). Lectura de los TIMEOUT: con el tope de 900 s (la mitad de los 1800 s de la
campaña) una reproducción TIMEOUT solo muestra que la unidad no termina en 900 s; la explicación se apoya en el
progreso medido y en las paredes del manifiesto.

## Propuesta ordenada de tareas siguientes

1. **BUGFIX S1_ZERO_LENGTH_MOVE_DELAY_WITHOUT_TRAJECTORY** (HIGH, `src/fms/simulation`): espera estacionaria para
   traslados de duración 0 con retraso; test de regresión. Sin decisión del operador.
2. **BUGFIX NOMINAL_SOLVE_KEYERROR_NO_EXPLICIT_DOCKS** (INV-011): UNSUPPORTED explícito en el solve sin muelles
   de origen/destino. **Decisión del operador**: p1_alternatives × {S0, S2, S3} fuera de las combinaciones
   exigidas (UNSUPPORTED) o no.
3. **Decisión del operador sobre el tope que decide** (TIMEOUT, 49 filas): aprobar un tope determinista fijado
   antes de medir e igual para todas las estrategias, con la pared como red de seguridad; luego una tarea
   que lo implemente (contabilidad de trabajo en `Controller.execute` para S1; el presupuesto de S3 ya es
   determinista).
4. **Decisión del operador sobre el horizonte agotado** (65 filas, TERMINAL_PARKING_PAST_HORIZON_S0 y
   S1_HORIZON_EXHAUSTED_UNCERTIFIED): si se quiere, un certificado de horizonte agotado con comprobador
   independiente (CRITICAL) y su lectura en P17-GATE; si no, se publican como no completas explicadas.
5. **P17-T06d** repetiría: las 112 unidades S1 de p2_competing y route_templates_d05 tras (1); las 42 S1
   blocking_* y las 7 S3_periodic de two_alviks_high_load tras (3); las 84 de p1_alternatives solo si (2)
   cambia la lectura; las 65 de horizonte solo si (4) introduce el certificado.
