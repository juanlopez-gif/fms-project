# D-04 — Estrategias de replanificación S0–S3 y su descomposición en tareas

- **Estado:** decidido (P13-T07b). Fecha: 2026-12-06.
- **Alcance:** decisión documental. No cambia código, tests, esquema, invariantes ni planes de fase; no
  ejecuta campañas y no cita ninguna cifra de makespan como resultado.
- **Entradas:** el código de `main` en `67adb7d`, `docs/decisions/0013-observed-residual-control.md`,
  `docs/decisions/D-02-metodo-produccion.md`, los informes de P13-T05, P13-T06 y P13-T07a y
  `docs/BACKLOG.md` (P13-T07a-NF1, P13-T07a-NF3, P13-T05-NF2, P13-T05-NF5).
- **Invariantes afectados:** INV-009 (pasado inmutable) e INV-010 (trabajo en curso preservado). Este
  documento define cómo los cumplirán S0–S3; no cambia su texto.

## Contexto

El plan de P13 pide en P13-T07 cuatro estrategias comparables: S0 sin replanificación, S1 voraz (la actual),
S2 reparación local y S3 reoptimización CP-SAT del trabajo residual con el pasado congelado. Hoy solo hay un
S0 parcial (se detiene en la primera desviación) y S1. S2 y S3 no existen, su semántica no está escrita y S3
choca con un límite del esquema: no se puede declarar un estado inicial con piezas a medio procesar, buffers
ocupados ni AMR cargados. AGENTS.md §12 prohíbe crear arquitectura sin decisión. Este documento fija la
semántica de cada estrategia contra el código real, cómo cada una cumple la puerta de P13 (ejecución
verificada por el comprobador independiente, pasado inmutable, trabajo en curso preservado, estados honestos)
y las tareas de implementación.

Reglas comunes a S0–S3 (se aplican además de lo que dice cada sección):

1. **Un solo mundo.** Todas las estrategias se ejecutan sobre el `Engine` del controlador (`Controller`),
   que parte del estado inicial de la instancia y aplica las perturbaciones sembradas. Nadie sustituye la
   instancia por otra con estado inicial arbitrario ni reinicia trabajos (ADR 0013).
2. **Ejecución no expropiativa.** Una acción iniciada termina en su fin real; ninguna estrategia la
   interrumpe, la retrasa ni le cambia recursos. Una pieza a bordo de un AMR solo puede descargarse en el
   destino de su `MOVE` ya iniciado.
3. **Plan terminal reconstruido.** El plan que se publica es el reconstruido a partir de la historia física
   (acciones, `vehicle_timeline`, trayectorias realizadas), como hace hoy `dispatch` con `assemble`. Es el
   único plan que `verify_execution` acepta, porque exige que cada acción del plan coincida con su intervalo
   físico.
4. **Verificación independiente.** El estado `FEASIBLE` de una ejecución solo se publica si
   `verify_execution` (repetidor `History`, sin `Engine`) la acepta. Si la estrategia termina antes, la
   retención se certifica con `verify_hold`, como hoy.
5. **Estados sin reinterpretar.** Ninguna estrategia publica `INFEASIBLE` salvo S3 cuando CP-SAT lo prueba
   sobre su modelo residual, y entonces con ese alcance. `UNKNOWN` y `TIMEOUT` nunca se leen como
   `INFEASIBLE`.
6. **Realizaciones emparejadas.** Toda comparación usa `realization_key=job_sequence` (P13-T07a): la misma
   operación física (trabajo, tipo, ordinal) recibe el mismo retraso sea cual sea la estrategia.

## Punto de partida

Lo que hay hoy, leído en el código (solo rutas existentes):

- `src/fms/simulation/plan_execution.py` (`run_plan`, `PlanExecution`): ejecuta un plan `FLEET_SPATIAL`
  arrancando cada acción y cada fila `EMPTY_MOVE` en su tick planificado con su duración real sembrada. Si una
  acción sigue en curso en su fin planificado (`PLAN_DEVIATION`), no arranca nada más, drena lo empezado y se
  detiene (`SAFE_STOP`, o `SAFE_STOP_FAILED` si `verify_hold` rechaza la retención). No retemporiza ni
  reencamina nada. `validate_input` rechaza `fail_action_type`, `job_cancelled` y `new_job` sobre un plan
  dado. Es el S0 parcial: con perturbaciones no produce resultados completos (P13-T07a-NF3: con los tres
  retrasos activos, en 7 de 8 semillas no completa ninguna acción).
- `src/fms/simulation/controller.py` (`Controller`, `run`): bucle cerrado sobre un `Engine` del mundo con
  perturbaciones, observaciones con latencia, adaptador simulado, checkpoints verificados en vivo con
  `History` y reconciliación del prefijo observado. `run` delega la decisión en `dispatch`. Es S1.
- `src/fms/experiments/local.py` (`dispatch`): despachador serial voraz que, con controlador, enumera
  intenciones residuales a partir de la creencia observada (`Controller.belief`), las prueba con un
  pre-chequeo nominal y un interbloqueo espacial (`check_prefix_geometry`), y al final reconstruye el plan con
  `assemble` y lo pasa a `verify_execution`. Su presupuesto (`max_seconds`) es de pared (`time.monotonic`),
  también en la construcción de grafos y rutas; agotarlo da `TIMEOUT`. Sin intención admisible ni eventos
  futuros certifica `DEADLOCK` con `classify_dispatch_wait` (P13-T06) o deja `UNKNOWN`.
- `src/fms/simulation/diagnostics.py` (`classify_dispatch_wait`): certificado de espera circular sobre
  custodia de máquinas, buffers y vehículos en las etapas C_source, C, L, U y D; fuera de eso, `UNKNOWN`.
- `src/fms/scheduling/replan.py`: `restore` autentica un checkpoint con `verify_checkpoint` y reconstruye el
  `Engine` reproduciendo la traza; `replan` solo llama a `controller.run(checkpoint=…)`. No hay otra
  replanificación del planificador. Su docstring lo dice: los estados iniciales arbitrarios siguen
  rechazados.
- `src/fms/simulation/fms_state.py` (`FMSState`, P13-T01): vista tipada y validada de un snapshot del
  motor (trabajos, operaciones, acciones en curso con `planned_end`, máquinas, brazos, AMR con carga,
  buffers, docks, transportes, acciones completadas). Hoy no la usa ningún otro módulo de `src/`.
- `src/fms/domain/schemas.py`: `Vehicle.initial_load` y `Buffer.initial_jobs` existen pero cualquier valor
  no vacío da `UNSUPPORTED_FEATURE` (arbitrary initial vehicle load / buffer state).
- `src/fms/simulation/engine.py` (`Engine`): estado inicial siempre construido desde la instancia (piezas en
  `source`, buffers vacíos, AMR sin carga); transiciones transaccionales; `next_ordinal` para
  `job_sequence`.
- `src/fms/simulation/perturbations.py` (`PerturbationConfig`): retrasos de proceso, manipulación,
  transporte y observación, ventanas de indisponibilidad, rutas bloqueadas, cancelaciones, trabajos nuevos y
  `realization_key` (`action` o `job_sequence`).
- `src/fms/validation/perturbations.py` (`verify_execution`, `verify_hold`, `verify_checkpoint`) y
  `src/fms/validation/history.py` (`History`): comprobador independiente (P13-T05). `verify_execution` repite
  la traza con `History`, exige traza `COMPLETED`, que el plan cubra exactamente las acciones físicas y que
  ninguna acción del plan reescriba su intervalo, y valida la geometría con el validador espacial.
- `src/fms/scheduling/fleet_model.py` (`build_model`, `solve`): modelo CP-SAT temporal de asignación y
  secuencias de flota desde el estado inicial de la instancia; usa `max_time_in_seconds` (pared) y omite
  colisiones espaciales.
- `src/fms/routing/portfolio.py` (`solve`, método de producción de D-02) y
  `src/fms/routing/work_budget.py` (reloj de trabajo determinista de P12-T03): el portafolio acepta
  `warm_start` de un plan completo validado, pero no un prefijo fijado ni un estado intermedio.
- `src/fms/routing/parallel_timing.py`: reparación CP-SAT de desplazamientos enteros de excursiones de un
  plan completo validado con rutas fijas (`fixed_excursion_offsets`), con presupuesto determinista.
- `src/fms/cli.py`: `simulate --plan` con perturbaciones usa `run_plan`; `--replan` usa `controller.run`;
  `--plan` junto con `--replan` se rechaza ("replanning over a supplied plan is not implemented").
- Tests que fijan lo actual: `tests/integration/test_plan_execution.py`
  (`test_deviation_holds_without_retiming`), `tests/integration/test_controller_deadlock.py` y
  `tests/unit/test_paired_realizations.py`.

## S0

Sin replanificación: conserva las asignaciones (máquina por operación, AMR por misión), la secuencia de cada
recurso y las rutas geométricas del plan nominal, y solo desplaza en el tiempo (right-shift). Sustituye a la
parada en la primera desviación como estrategia comparada; el modo actual de `run_plan` (parada) se conserva
como opción por defecto para no cambiar `test_deviation_holds_without_retiming`, y S0 es un modo explícito
(`on_deviation='shift'`).

- Disparo: ninguno. S0 no decide nada nuevo; en cada tick arranca la siguiente acción pendiente de cada
  recurso cuando se cumplen sus condiciones de arranque (abajo). Una desviación no detiene la ejecución.
- Pasado: S0 no reescribe nada: solo elige el tick de arranque de acciones aún no iniciadas, nunca antes de
  su tick planificado ni antes del tick actual del motor. Las acciones completadas quedan en la traza del
  `Engine` y el plan terminal se reconstruye de ella (regla común 3), de modo que INV-009 se cumple por
  construcción y lo comprueba `verify_execution`.
- En curso: no expropiativa (regla común 2). Una acción pendiente arranca solo si: (i) todas las acciones
  anteriores del mismo recurso en el plan nominal (máquina, brazo, AMR, buffer) han terminado; (ii) su
  predecesora en la cadena física de la pieza ha terminado; (iii) el `Engine` la acepta. Así una pieza a
  bordo solo se descarga con la `D`/`D_sink` de su misión, en su AMR y en su dock (INV-010).
- Colisiones: las trayectorias de una acción desplazada son las nominales trasladadas en el tiempo; antes
  de arrancar un movimiento se prueba su ruta realizada contra las ya comprometidas y las poses de espera con
  `check_prefix_geometry`, como en `Controller.execute`. Si no pasa, la acción espera (el AMR queda parado en
  su pose, segmento estacionario) y se reintenta en el siguiente evento. La geometría final la valida
  `verify_execution`.
- Verificación: el plan terminal reconstruido y el bundle pasan por `verify_execution` (repetidor `History`,
  sin el `Engine` que los produjo). Si no se completa, `verify_hold` certifica la retención.
- INFEASIBLE: nunca. Si una espera no se resuelve sin eventos futuros, `DEADLOCK` con el certificado de
  P13-T06 (`classify_dispatch_wait` sobre el estado físico) cuando lo cubre; si no, `UNKNOWN` (por ejemplo,
  un bloqueo espacial entre AMR que esperan). Ambos con retención verificada.
- Determinismo: no hay búsqueda ni presupuesto de pared; las condiciones de arranque se evalúan en orden
  (tick, id). Misma instancia, plan y semilla dan la misma traza, el mismo plan terminal y las mismas
  métricas.

## S1

`controller.run` tal como está, sin cambios de semántica.

- Disparo: cada vez que el despachador puede decidir: tras cada fin de acción observado, cada observación
  entregada y cada evento del mundo que lo despierta (`resume_world`: fin de ventana, cancelación, trabajo
  nuevo). No hay plan explícito que se rehaga: cada checkpoint a mitad de una acción de duración positiva
  (y cada `restore`) añade a `replans` una reconciliación `status='RESIDUAL_DISPATCH'`.
- Pasado: `_record_reconciliation` exige que el checkpoint sea un prefijo exacto y autenticado de la traza y
  nunca reescribe eventos; las acciones completadas no se tocan (INV-009). Lo comprueba
  `verify_checkpoint` en vivo con `History` y `verify_execution` al final.
- En curso: `belief` no decide mientras una acción propia de duración positiva no esté observada terminada;
  `finish_active` drena sin reiniciar; la custodia de la pieza a bordo se conserva (INV-010, ADR 0013).
- Colisiones: cada intención pasa el pre-chequeo nominal y `check_prefix_geometry` (`SPATIAL_INTERLOCK`)
  antes del arranque físico; `PATH_BLOCKED` rechaza un movimiento que cruza un bloqueo activo.
- Verificación: `dispatch` reconstruye el plan con `assemble` y llama a `verify_execution`; `FEASIBLE`
  solo si es `executable`.
- INFEASIBLE: nunca. Publica `TIMEOUT`, `UNKNOWN` o `DEADLOCK` (certificado de P13-T06) con retención
  verificada por `verify_hold`.
- Determinismo: las decisiones son deterministas, pero el presupuesto de `dispatch` es de pared
  (`time.monotonic`, también en grafos y rutas). Misma semilla da mismas trazas y métricas solo en las
  ejecuciones que terminan sin `TIMEOUT`; P13-T08 registra cada `TIMEOUT` como tal y no lo repite hasta que
  salga otro resultado. Cambiar este presupuesto sería cambiar S1 y queda fuera de D-04.

## S2

Reparación local: ante una perturbación solo se recalculan las acciones afectadas; el resto conserva el plan
vigente (asignación, secuencia por recurso, ruta y tick).

- Disparo: (a) desviación: una acción sigue en curso en su fin planificado (el mismo evento que hoy produce
  `PLAN_DEVIATION`), o su fin real se observa antes; (b) evento del mundo observado: inicio de una ventana
  de indisponibilidad de máquina o AMR, ruta bloqueada, cancelación o trabajo nuevo. Sin disparo, S2 ejecuta
  como S0.
- Pasado: igual que S0: lo completado y lo iniciado nunca entra en el conjunto reparable; el plan vigente
  solo cambia en acciones no iniciadas. INV-009 por construcción y `verify_execution` al final.
- En curso: no expropiativa. Las acciones en curso se tratan como intervalos fijos con fin estimado
  `planned_end` de `FMSState.running` (o el tick actual + 1 si ya lo superó); la misión de una pieza a bordo
  conserva AMR y destino (INV-010).
- Colisiones: las acciones reparadas se reencaminan o retemporizan contra todas las trayectorias no
  reparables (fijas) y pasan `check_prefix_geometry` antes de arrancar; si una reparación no pasa, sus
  acciones esperan como en S0.
- Verificación: como S0: plan terminal reconstruido y `verify_execution`; `verify_hold` si se detiene.
- INFEASIBLE: nunca; la reparación es heurística. Si no encuentra reparación admisible para un disparo,
  registra `REPAIR_NOT_FOUND` en `replans` y sigue con el plan vigente desplazado (S0); si la espera no se
  resuelve, `DEADLOCK` (certificado P13-T06) o `UNKNOWN`.
- Determinismo: el conjunto afectado y la reparación son funciones del estado observado y del plan vigente,
  recorridos en orden (tick, id); presupuesto de trabajo (contador), no de pared. Misma semilla, mismos
  planes y métricas.

Definición operativa de **acción afectada** en un disparo en el tick `t` (cierre transitivo, solo acciones
no iniciadas):

1. semillas: las acciones no iniciadas que usan el recurso perturbado (máquina o AMR indisponible, el AMR o
   la máquina de la acción retrasada) y cuyo intervalo planificado empieza antes del fin estimado de la
   perturbación; las del trabajo cancelado; las que cruzan una ruta bloqueada activa; para un trabajo nuevo,
   ninguna (sus acciones se insertan detrás de las existentes);
2. se añade toda acción no iniciada que sigue a una afectada en la secuencia de un mismo recurso o en la
   cadena de la misma pieza y cuyo arranque planificado sea anterior al fin estimado de su predecesora;
3. se añade todo movimiento no iniciado cuya trayectoria, desplazada al nuevo tick, entra en conflicto
   geométrico con otra trayectoria comprometida.

Las demás acciones conservan asignación, secuencia, ruta y tick. Solo las afectadas pueden cambiar de
recurso alternativo (máquina alternativa, otro AMR compatible) o de tick.

## S3

Reoptimización CP-SAT (componentes del método de D-02) del trabajo residual a partir del estado observado
(`FMSState`) en el disparo, con las acciones completadas congeladas y las acciones en curso como intervalos
fijos no expropiables. Entre disparos ejecuta el plan vigente como S0.

- Disparo: los mismos eventos que S2. Además, como máximo un disparo por tick y un mínimo de ticks entre
  reoptimizaciones fijado en la tarea de implementación (para acotar el número de llamadas al solver).
- Pasado: las acciones completadas entran en el modelo residual como constantes (inicio y fin reales,
  recurso elegido), no como variables; el plan residual solo contiene acciones no iniciadas con inicio
  ≥ `t`. El plan terminal se reconstruye de la traza (regla común 3), así que INV-009 se comprueba con
  `verify_execution`, no se supone.
- En curso: cada acción de `FMSState.running` es un intervalo fijo con su recurso y fin estimado
  `max(planned_end, t + 1)`; las decisiones ligadas a ella quedan fijadas (máquina de la operación en
  curso y su `U`; AMR, destino y `D`/`D_sink` de una misión con pieza a bordo). No son expropiables
  (INV-010). Si el fin real supera la estimación, es un nuevo disparo.
- Colisiones: las rutas de los movimientos residuales se planifican con las trayectorias comprometidas
  (realizadas y en curso) y las poses de espera como reservas fijas; el plan residual completo pasa el
  validador espacial antes de adoptarse y cada movimiento pasa `check_prefix_geometry` antes de arrancar.
  Un plan residual que no lo pasa no se adopta (se sigue con el vigente).
- Verificación: plan terminal reconstruido y `verify_execution` (sin `Engine`); `verify_hold` si se
  detiene. Cada plan residual adoptado se guarda en `replans` con su estado de solver, su presupuesto y su
  diferencia con el anterior.
- INFEASIBLE: si CP-SAT devuelve `INFEASIBLE` sobre el modelo residual, se publica ese estado para ese
  disparo con su alcance ("modelo residual en `t`, horizonte de la instancia, duraciones nominales del
  residuo"), la ejecución sigue con el plan vigente y, si no puede completarse, termina en retención
  verificada. `UNKNOWN` (presupuesto agotado sin solución) conserva el plan vigente y se registra como
  `UNKNOWN`; nunca se lee como `INFEASIBLE`. `MODEL_INVALID` se publica como tal.
- Determinismo: presupuesto determinista de P12-T03 (`work_budget`, unidades de trabajo y
  `max_deterministic_time` de CP-SAT) con un solo worker y semilla fija; el tiempo de pared es solo
  telemetría. Misma semilla da mismos planes residuales, misma traza y mismas métricas; si el tope de pared
  de seguridad actúa, `work_budget` lo registra y la ejecución se marca no reproducible.
- Estado residual: **modelo interno de residuo, sin cambiar el esquema científico.** El modelo residual es
  el de la instancia original completa (todos los trabajos desde `source` en el tick 0, como construye hoy
  el `Engine`) en el que el prefijo físico se fija: acciones completadas como intervalos constantes con su
  duración real y acciones en curso como intervalos fijos; solo lo no iniciado es variable. No hace falta
  declarar piezas a medio procesar, buffers ocupados ni AMR cargados, porque se deducen del prefijo fijado.
  Motivos en el código: `schemas.py` rechaza `initial_load` e `initial_jobs` con `UNSUPPORTED_FEATURE`;
  `replan.restore` rechaza estados iniciales arbitrarios; el `Engine` siempre parte del estado de la
  instancia y `verify_execution` repite una única traza desde ese estado, de modo que una instancia residual
  con estado inicial rompería la verificación de la ejecución completa. Extender el esquema sería riesgo
  CRITICAL y tarea propia, y no es necesario para S3. Coste: los constructores CP-SAT (`fleet_model`, las
  etapas del portafolio) imponen hoy duraciones nominales y no aceptan intervalos fijados; la tarea P13-T07g
  añade esa entrada interna (intervalos fijados por clave física trabajo/tipo/ordinal, la de
  `realization_owner`) sin tocar el esquema. Si los componentes del portafolio no admiten el prefijo fijado
  sin reescribirlos, la alternativa mínima es el modelo temporal de `fleet_model` con prefijo fijado más el
  enrutado de los movimientos residuales con reservas fijas, y la tarea lo declara con evidencia.

## Evaluación (P13-T08)

- Realizaciones: las mismas para S0–S3, con `realization_key=job_sequence`; misma instancia, mismo plan
  nominal (el de D-02 con presupuesto determinista) y misma configuración de perturbaciones por semilla.
  Antes de apoyar P13-T08 en la clave se resuelve **P13-T07a-NF1** (tarea P13-T07c: caso con trabajos de
  ≥ 2 operaciones y retrasos de proceso y manipulación que hace fallar a un validador que ignore el ordinal).
- **P13-T07a-NF3** (S0 se detiene en la primera desviación) se resuelve con el modo S0 de desplazamiento
  (P13-T07d). P13-T08 evalúa S0 en ese modo; el modo de parada no es una estrategia comparada.
- Métricas por ejecución: estado final; makespan (fin del último `D_sink`); retraso: no hay fechas de
  entrega hasta P20, así que se define como el retraso de finalización respecto al plan nominal, por trabajo
  (fin real de su `D_sink` menos fin nominal), con suma y máximo; tiempo de solver (unidades deterministas
  de `work_budget` y, como telemetría, segundos de pared; 0 en S0); número de replanificaciones (disparos
  que cambian el plan vigente; en S1, que no tiene plan vigente, se informan las reconciliaciones de
  `replans` con ese nombre y no se comparan como si fueran replanificaciones).
- Estabilidad (cambios respecto al plan anterior): en cada replanificación se comparan el plan vigente y el
  nuevo sobre las acciones no iniciadas, emparejadas por clave física (trabajo o vehículo, tipo, ordinal),
  no por id. Se cuentan (i) operaciones que cambian de máquina, (ii) misiones que cambian de AMR, (iii)
  acciones cuyo inicio cambia, y (iv) la suma de |Δinicio| en ticks. La estabilidad de una ejecución es la
  suma sobre sus replanificaciones. S0 tiene estabilidad 0 en (i)–(ii) por definición; S1 no tiene plan
  previo explícito y se informa como no aplicable salvo (i)–(ii) frente al plan nominal.
- Ejecuciones no completadas: `SAFE_STOP`, `DEADLOCK`, `UNKNOWN`, `TIMEOUT` e `INVALID` se cuentan por
  estrategia con su estado; no se descartan en silencio. Las comparaciones emparejadas de makespan usan solo
  semillas en que todas las estrategias comparadas completan, y se informa cuántas son.
- Coste de cómputo declarado (cota superior; P13-T08 la congela antes de medir): 4 estrategias × 2
  instancias × 3 perfiles de perturbación × 10 semillas = 240 ejecuciones; presupuesto por ejecución: S0
  sin solver; S1 `max_seconds` 120 de pared; S2 y S3 ≤ 20 disparos × 10 s nominales deterministas = 200 s
  nominales; procesos simultáneos ≤ 6 (CP-SAT con 1 worker; ≤ 8 núcleos de la máquina); memoria ≤ 1,5 GB por
  proceso, ≤ 9 GB en total (≤ 13 GB de la máquina); duración total ≤ 240 × 200 s / 6 ≈ 2,3 h en el peor
  caso, en tramos reanudables que caben en una sesión.
- H1 no se toca ni orienta el diseño: se publica el resultado que salga.

## Tareas de implementación

En orden de ejecución. Ninguna mezcla corrección con benchmark; la medición es P13-T08.

| id | objetivo | tipo | riesgo | ficheros previstos | dependencias | comprobación mecánica (falla hoy, pasa con la tarea) |
|---|---|---|---|---|---|---|
| P13-T07c | Resolver P13-T07a-NF1: caso de validación con trabajos de varias operaciones y retrasos de proceso y manipulación que discrimina un validador que ignora el ordinal | TEST | CRITICAL | 2 | P13-T07a | test nuevo en `tests/unit/test_paired_realizations.py` que falla con la mutación M2 de `History._delay` (ordinal 0) aplicada por el oráculo y pasa sin ella |
| P13-T07d | S0: modo `on_deviation='shift'` de `run_plan` (right-shift con condiciones de arranque, interbloqueo espacial, plan terminal reconstruido, DEADLOCK o UNKNOWN); el modo de parada sigue por defecto | FEATURE | HIGH | 5 | P13-T07c | `run_plan` con retrasos de proceso, manipulación y transporte y `on_deviation='shift'` devuelve `FEASIBLE` aceptado por `verify_execution` (hoy `TypeError`, y sin el argumento `SAFE_STOP`) |
| P13-T07e | Interfaz común `run_strategy(instance, plan, config, strategy)` para S0 y S1 (S1 = `controller.run` sin cambios) y métricas de estabilidad y retraso por clave física | FEATURE | HIGH | 5 | P13-T07d | `run_strategy` con S0 y S1 sobre la misma semilla `job_sequence` devuelve métricas `stability` y `completion_delay` (hoy el módulo no existe) |
| P13-T07f | S2: disparos, conjunto afectado según D-04 y reparación local con presupuesto de trabajo; `REPAIR_NOT_FOUND` registrado | FEATURE | HIGH | 6 | P13-T07e | con una ventana de indisponibilidad de máquina, S2 termina `FEASIBLE` aceptado por `verify_execution` y solo cambian acciones del conjunto afectado (hoy la estrategia no existe) |
| P13-T07g | Modelo residual CP-SAT con prefijo fijado (completadas constantes, en curso fijas, clave física), sin cambiar el esquema, con presupuesto determinista | FEATURE | HIGH | 6 | P13-T07e | dado un checkpoint de una ejecución perturbada, el plan residual conserva exactamente las acciones completadas y en curso y pasa el validador espacial (hoy no hay entrada de prefijo fijado) |
| P13-T07h | S3: bucle de reoptimización con disparos, adopción de planes residuales, estados `INFEASIBLE`/`UNKNOWN` con alcance y registro en `replans` | FEATURE | HIGH | 5 | P13-T07g | S3 con retraso de proceso termina `FEASIBLE` aceptado por `verify_execution` y dos ejecuciones con la misma semilla dan la misma traza (hoy la estrategia no existe) |
| P13-T07i | CLI: `simulate --strategy S0/S1/S2/S3` sobre `run_strategy`, con rechazo explícito de combinaciones no soportadas | FEATURE | HIGH | 4 | P13-T07h | `fms simulate --strategy S3` en un clon limpio sale con 0 y publica un bundle `executable` (hoy el argumento no existe y sale con 2) |

## Alternativas descartadas

- **Extender el esquema con estado inicial (`initial_load`, `initial_jobs`, piezas a medio procesar) para
  S3.** Sería un cambio del esquema científico (riesgo CRITICAL, compatibilidad de `plan_hash`, validadores
  y oráculo por enumeración) y además rompe la verificación de una única traza desde el estado de la
  instancia. El prefijo fijado da lo mismo sin tocar el esquema.
- **Reiniciar trabajos o sustituir la instancia por una residual "limpia".** Duplica piezas y reescribe la
  historia física; ADR 0013 ya lo descartó y viola INV-009/INV-010.
- **S0 como la parada actual en la primera desviación.** No produce resultados completos con perturbaciones
  (P13-T07a-NF3) y dejaría a S0 fuera de la comparación emparejada.
- **S3 como resolución completa desde cero en cada disparo, con `warm_start` del portafolio.** `warm_start`
  exige un plan completo validado desde el tick 0 y no fija el prefijo realizado: el plan resultante podría
  mover acciones ya ejecutadas.
- **Expropiar acciones en curso (interrumpir y reiniciar) en S2 o S3.** Contradice la ejecución no
  expropiativa del controlador y la custodia física; no es representable en el `Engine` sin cambiar su
  semántica.
- **Escalar de S2 a S3 cuando la reparación local falla.** Mezclaría dos estrategias y haría la comparación
  ilegible; S2 registra `REPAIR_NOT_FOUND` y sigue desplazando.

## Enmienda P13-T07d4 — interbloqueo de S0 y parada honesta ante ciclos de docks

Fecha: 2026-12-10. Tareas: P13-T07d2 (interbloqueo), P13-T07d3 (movimiento de duración nominal 0 retrasado)
y P13-T07d4 (cierre con tests e informe `docs/tasks/P13-T07d4_s0_desplazamiento.md`). Solo se añade esta
sección; el texto anterior se conserva como registro.

- **Sustitución del punto «Colisiones» de §S0.** S0 ya no usa `check_prefix_geometry` como condición de
  arranque (P13-T07d mostró que, con relleno estacionario hasta el horizonte o truncado a lo comprometido,
  bloquea incluso el plan sin perturbación). Lo sustituye el interbloqueo `NominalOrderInterlock` de
  `src/fms/simulation/plan_execution.py`:
  - Ocupaciones por AMR: espera inicial W0, acción A1, espera W1, …, An y aparcamiento final Wn hasta el
    horizonte; cada una con su huella barrida nominal y, si la tiene, el dock o aparcamiento que retiene.
  - (a) Orden espacial nominal: para cada par de ocupaciones de AMR distintos cuyas huellas se cortan sin
    tener en cuenta el tiempo (distancias de `fms.validation.spatial`, radio más margen) o que retienen el
    mismo dock o aparcamiento, y que en el plan nominal son disjuntas en el tiempo, la posterior no se entra
    hasta que el AMR de la anterior ha entrado en su ocupación siguiente. Arrancar Ak entra en Ak y, a su fin,
    en Wk: ambas se comprueban.
  - (c) Seguridad bajo incertidumbre: un movimiento solo arranca si, para todo retraso de transporte que
    permite la distribución DECLARADA, su ruta nominal trasladada no se acerca a las rutas ya comprometidas
    (movimientos iniciados, con su ruta realizada; movimientos del mismo lote, con todas sus variantes) ni a
    los AMR parados en su pose actual, hasta que terminan todas esas rutas. No hay apuestas.
  - (b) Causalidad: solo lee el plan nominal, el estado observado del `Engine`, las acciones iniciadas y las
    distribuciones declaradas; nunca una duración realizada no terminada, un retraso sembrado no iniciado, la
    semilla, el caso, la instancia o el plan concretos.
  - (d) Sin ninguna perturbación de duración declarada (ni ventanas ni bloqueos de ruta), el interbloqueo no
    se instancia: el plan nominal validado es su propio certificado y se reproduce exactamente.
  - (f) Si una acción no puede arrancar, su AMR espera parado y se reintenta en el siguiente evento;
    `verify_execution` es el juez final de la geometría (si rechaza, `INVALID`).
  - Movimiento de duración nominal 0 alargado por el retraso de transporte sembrado: el AMR queda parado en
    su pose durante el intervalo real (segmento estacionario del tipo del movimiento), igual que
    `realize_movement` antepone la espera a un movimiento con ruta (semántica 9 de P13-T07d4).
- **Planes con ciclo de precedencias de docks.** Si el orden nominal de ocupación de docks contiene un ciclo
  con arista estricta (como la rotación de 4 AMR por `source_dock`, `dock_M2` y `sink_dock`, t=54..94, del
  plan canónico de `cell.yaml`; hallazgo P13-T07d2-NF1), ninguna política causal que conserve el orden y no
  apueste lo completa con duraciones inciertas. S0 se detiene entonces de forma honesta (`DEADLOCK` o
  `UNKNOWN`, con la retención certificada por `verify_hold`). **Eso es un resultado de S0**, no un fallo:
  P13-T08 lo mide como tal (tasa de compleción) y S0 no se modifica para evitarlo.
- **S2 y S3.** Donde este documento dice «como S0» (ejecución sin disparo de S2, ejecución entre disparos
  de S3), las tareas P13-T07e…h deben decidir de forma explícita cómo tratan ese ciclo (heredar la parada
  honesta de S0, o romperlo con su reparación o reoptimización) y documentarlo en su contrato.

## Enmienda P13-T07e — interfaz común `run_strategy` y definición exacta de las métricas

Fecha: 2026-12-10. Tarea: P13-T07e (informe `docs/tasks/P13-T07e_interfaz_estrategias.md`). Solo se añade
esta sección; el texto anterior se conserva.

- **Interfaz.** `fms.simulation.strategies.run_strategy(instance, plan, config, strategy, *, max_seconds=10.,
  max_events=100000, code_snapshot=None)`. `S0` → `run_plan(instance, plan, config, max_events=…,
  on_deviation='shift')`; `S1` → `fms.simulation.controller.run(instance, config, max_seconds=…,
  max_events=…, code_snapshot=…)` (S1 decide sin el plan; el plan solo es la referencia nominal de las
  métricas). `S2`/`S3` → `NotImplementedError` hasta P13-T07f/h; cualquier otro valor (también en
  minúsculas) → `ValueError`. El recibo devuelto es el de la estrategia sin modificar ninguna clave, más
  `strategy` y `strategy_metrics`. Las métricas las calcula la función pública
  `strategy_metrics(strategy, receipt, plan)`, reutilizable por P13-T07f/h y P13-T08.
- **Fuente.** Solo `receipt['actual_trace']['events']` (eventos `START`/`END` del `Engine`) y el plan
  nominal, igual para todas las estrategias. Sin tiempo de pared ni aleatoriedad.
- **Clave física.** Acciones con `job_id`: `('job/<job_id>', tipo, ordinal)`. En la traza, el ordinal es el
  número de `START` anteriores del mismo trabajo y tipo (como `realization_ordinals`); en el plan nominal, el
  rango por `(start, end, id)` entre las acciones del mismo trabajo y tipo. Las acciones sin trabajo
  (`EMPTY_MOVE`) no se emparejan. Nunca se empareja por id (S1 usa ids `policy/N`).
- **`strategy_metrics`** = `{strategy, status, makespan, completion_delay, stability, reconciliations}`:
  - `status` = `receipt['status']`, sin reinterpretar.
  - `completion_delay.per_job[j]`, para cada `job_id` de un `D_sink` del plan nominal: timestamp del `END` de
    su `D_sink` en la traza menos el `end` nominal de su `D_sink`; `None` si no terminó. `sum` y `max` sobre
    todos; `None` si algún `per_job` es `None`.
  - `makespan`: máximo timestamp de `END` de `D_sink` en la traza si todos los trabajos nominales
    terminaron; si no, `None`. Nunca 0 en lugar de `None`.
  - `stability.vs_nominal`: `machine_changes` = `PROCESS` emparejadas (clave en nominal y en traza) con
    `machine_id` distinta; `vehicle_changes` = `MOVE` emparejadas con `vehicle_id` distinta;
    `unmatched_nominal` = claves nominales sin `START`; `unmatched_actual` = claves con `START` ausentes del
    nominal.
  - `stability.{replanifications, machine_changes, vehicle_changes, start_changes, abs_start_shift}` (suma
    sobre replanificaciones, §Evaluación): S0 no replanifica → 0; S1 no tiene plan vigente explícito →
    `None` (no aplicable). S2/S3 los definirán sus tareas.
  - `reconciliations` = `len(receipt['replans'])`; en S1 son reconciliaciones `RESIDUAL_DISPATCH`, no
    replanificaciones, y se informan con ese nombre.
- **Ciclo de docks (P13-T07d2-NF1).** `run_strategy` no cambia la semántica de ninguna estrategia: S0 hereda
  la parada honesta de la enmienda P13-T07d4 (`DEADLOCK`/`UNKNOWN` con `verify_hold`) y S1 conserva su
  comportamiento actual. Ambas se miden como lo que son: un recibo no `FEASIBLE` conserva su estado y su
  `safe_stop_report`, y sus métricas incompletas son `None`.

## Enmienda P13-T07f1

**División de P13-T07f.** S2 se entrega en tres tareas: **P13-T07f1** (conjunto afectado, reglas 1 y 2,
función pura `fms.simulation.repair.affected_set`), **P13-T07f2** (regla 3 geométrica y disparo
`PATH_BLOCKED`) y **P13-T07f3** (ejecución de S2 con reparación local, `REPAIR_NOT_FOUND` y
`run_strategy('S2')`). Hasta P13-T07f3, `run_strategy('S2')` sigue dando `NotImplementedError`.

**Definición exacta implementada** — `affected_set(plan, trigger, *, started=()) ->
{'seeds', 'affected', 'estimated_start'}` (listas ordenadas de ids; `estimated_start` = id → entero de cada
acción afectada, ordenado por id). No modifica el plan ni el disparo; el resultado no depende del orden de
`started`; sin tiempo de pared ni aleatoriedad.

- Universo: `plan['actions']` (las `EMPTY_MOVE` de `vehicle_timeline` no entran). Orden global
  `(start, end, id)`. Recursos de una acción: `{(r['kind'], r['id'])}`. `started` = ids ya iniciados
  (completados o en curso): nunca son semilla ni afectados ni propagan.
- Regla 1 (semillas, cada una con una cota inferior de arranque `bound`):
  - `MACHINE_UNAVAILABLE` / `AMR_UNAVAILABLE` `{kind, resource_id, start, end}` (ventana realizada como en
    `realize_unavailability`): no iniciadas que usan `('machine'|'vehicle', resource_id)` con `start`
    planificado `< end` (estricto); `bound = end`.
  - `DEVIATION` `{kind, action_id, estimated_end}`: `action_id` debe existir y estar en `started` (si no,
    `ValueError`); semillas = no iniciadas que comparten con ella un recurso `machine` o `vehicle` con
    `start < estimated_end`; `bound = estimated_end`.
  - `JOB_CANCELLED` `{kind, job_id}`: todas las no iniciadas del trabajo; `bound` = su `start` planificado.
  - `NEW_JOB`: ninguna semilla. `PATH_BLOCKED`: `NotImplementedError` (P13-T07f2). Otro tipo: `ValueError`.
- Regla 2 (cierre, una sola pasada por el orden global): una secuencia por recurso `(kind, id)` y una por
  pieza `('job', job_id)`, cada una en el orden global. Para cada no iniciada `y`: `lo = bound(y)` si es
  semilla; para cada secuencia que contiene `y` y cada afectada `p` anterior a `y` en ella con
  `start(y) < est_end(p)` (estricto), `lo = max(lo, est_end(p))`. Si `lo` existe, `y` es afectada con
  `estimated_start(y) = max(start(y), lo)` y `est_end(y) = estimated_start(y) + (end(y) − start(y))`.

**Decisión pendiente: ciclo de docks (P13-T07d2-NF1).** Cómo trata S2 la espera circular de docks (parada
honesta como S0 o reparación que la rompa) la decide P13-T07f3, que es la que ejecuta S2; esta enmienda no
la toma.

## Enmienda P13-T07f2

Segunda parte de S2 (división de la Enmienda P13-T07f1): disparo `PATH_BLOCKED` (regla 1) y regla 3
geométrica, implementados en la misma función pura de `fms.simulation.repair`. No cambia el texto anterior.

**Firma** — `affected_set(plan, trigger, *, started=(), instance=None) -> {'seeds', 'affected',
'estimated_start'}` (mismas claves y orden). Pura: no modifica `plan`, `trigger` ni `instance`; el resultado
no depende del orden de `started`; sin tiempo de pared ni aleatoriedad. Con `instance=None` el resultado es
idéntico al de P13-T07f1 para todos los disparos salvo `PATH_BLOCKED`, que ahora se calcula con las reglas
1-2 (sin regla 3).

**Definiciones.** `MOVES = ('MOVE', 'EMPTY_MOVE')`. Segmentos de una acción `a` = elementos de
`plan['trajectories']` con `action_id == a['id']`, en orden `(start, end)`. Universo, orden global,
recursos, `started` y regla 2 sin cambios.

**Regla 1, `PATH_BLOCKED`** `{kind, center, radius, start, end}` (más `index` opcional, ignorado; como en
`realize_path_blocks`): semillas = acciones no iniciadas de tipo en `MOVES` con `start` planificado `< end`
(estricto) y algún segmento propio cuya distancia euclídea de `center` al segmento recto
`start_position → end_position` es `<= radius + 1e-9` (el criterio de `perturbations.blocking`);
`bound = end`. Después, regla 2 como siempre.

**Regla 3** (solo con `instance`; una sola pasada tras la regla 2). `r(v) = profile.radius +
profile.margin` de cada vehículo de `instance.vehicles`; `tol = max(1e-8, instance.spatial_config.tolerance)`
(si existe y no es `None`). Los segmentos de cada acción afectada `y` con
`d = estimated_start(y) − start(y) > 0` se desplazan `d` ticks. Una acción `x` no iniciada, no afectada, de
tipo en `MOVES`, se añade a `affected` si existe un segmento desplazado `s` y un segmento `u` de `x` con
vehículos distintos, `lo = max(s.start, u.start) <= hi = min(s.end, u.end)` (intervalo cerrado) y distancia
mínima entre las posiciones interpoladas linealmente en `[lo, hi]` `<= r(s.vehicle) + r(u.vehicle) + tol`
(el criterio `VEHICLE_COLLISION` de `validation/spatial.py`; un segmento con `start == end` está en su
`start_position`). `estimated_start(x) = start(x)`. Las añadidas por la regla 3 no son semillas ni propagan
(no se repiten las reglas 2 ni 3). La `instance` solo se lee por `vehicles[].id`,
`vehicles[].profile.radius/.margin` y `spatial_config.tolerance`.

**Nota.** La regla 3 **marca** acciones reparables sin desplazarlas: su `estimated_start` es su arranque
planificado. Cómo se reparan (reordenar, esperar o desviar) lo decide P13-T07f3, que ejecuta S2.

## Enmienda P13-T07f3

Ejecución de S2 (`fms.simulation.local_repair`, expuesta en `run_strategy(..., 'S2')`). No cambia el texto
anterior ni `affected_set` (`fms.simulation.repair`, congelada).

**Semántica.** S2 = ejecución S0 (`ShiftExecution`: condiciones de arranque, interbloqueo
`NominalOrderInterlock`, plan terminal reconstruido, parada DEADLOCK/UNKNOWN con `verify_hold`) sobre un
**plan vigente** que empieza siendo una copia del nominal y solo cambia en reparaciones. La reparación es
solo **retemporización**: no cambia máquina, AMR, recursos, secuencias ni rutas. La condición (i) de S0
(`tick >= tick planificado`) usa el `start` del plan vigente; las demás condiciones de S0 no cambian.

**Disparos** (solo información causal: estado del Engine en el tick, ventanas/bloqueos ya empezados,
duraciones nominales; nunca el fin realizado de una acción en curso ni retrasos sembrados no revelados):

- (a) ventana `MACHINE_UNAVAILABLE`/`AMR_UNAVAILABLE` de `engine.windows()` o bloqueo `PATH_BLOCKED` de
  `Controller.blocks`, en el tick exacto de su `start` (S2 da un paso en ese tick aunque no haya otro
  evento); disparo = copia del dict realizado; una vez por ventana.
- (b) `DEVIATION` de una acción de `plan['actions']` de duración nominal > 0 en curso: fin estimado
  `E = start físico + (end − start)` del plan vigente; si en el tick `t >= E` sigue en curso →
  `{kind:'DEVIATION', action_id, estimated_end: t+1}` y `E := t+1` (S2 da un paso en cada `E`); si termina
  en `t < E` → `{kind:'DEVIATION', action_id, estimated_end: t}`.

Los disparos de un tick se procesan tras el paso del mundo a ese tick y antes de seleccionar sus arranques,
en orden: fines anticipados, ventanas/bloqueos, desbordes (por id).

**Reparación y admisibilidad.** En el tick `t`: `started` = ids con START en la traza del Engine (lista
ordenada); `ref = affected_set(plan vigente, disparo, started=started, instance=instance)`. Conjunto
afectado vacío → no se registra nada. Si no: `changes = {y: {'from': [s, e], 'to': [est, est + (e − s)]}}`
para cada afectada con `est = ref['estimated_start'][y] > s`; las añadidas por la regla 3 (`est == s`) no
cambian (esperan en ejecución como en S0). Admisible si el trabajo acumulado (Σ `len(affected)` de los
disparos de la ejecución) no supera `MAX_REPAIR_WORK = 100000` y todo `to[1] <= horizon` → `REPAIRED` y el
plan vigente toma los `to`; si no → `REPAIR_NOT_FOUND` con `reason` `WORK_BUDGET` o `HORIZON`,
`changes = {}` y el plan vigente no cambia (la ejecución sigue desplazándose como S0).

**Registros.** `{strategy:'S2', status, tick, trigger, started, affected, changes[, reason]}`, en orden, en
`receipt['replans']`. **No** entran en `Controller.replans` ni en `receipt['bundle']['replans']` ni en
`receipt['checkpoint']['replans']`: `verify_execution`/`verify_hold` validan esas listas como
reconciliaciones del controlador. El plan terminal es el de S0 con
`metadata.execution.strategy = 'S2_local_repair'`.

**Métricas de estabilidad de S2** (`strategy_metrics('S2', …)`): `replanifications` = nº de registros
`REPAIRED` con `changes` no vacío; `machine_changes = vehicle_changes = 0`; `start_changes` = Σ
`len(changes)` de los `REPAIRED`; `abs_start_shift` = Σ `|to[0] − from[0]|`; `vs_nominal`, `makespan` y
`completion_delay` como en S0/S1; `reconciliations = len(receipt['replans'])`.

**Decisión: ciclo de docks (P13-T07d2-NF1).** S2 hereda la parada honesta de S0 (DEADLOCK/UNKNOWN con
`verify_hold`); no intenta romper el ciclo. En `cell.yaml` S2 da el mismo estado que S0. Las combinaciones
que `validate_input` rechaza sobre un plan dado (`fail_action_type`, `job_cancelled`, `new_job`) siguen
rechazadas en S2.

**Limitación declarada.** S2 no reasigna recursos (D-04 dice que las afectadas "pueden" cambiar de recurso;
esta versión no lo implementa). Como la ejecución S0 ya desplaza a la derecha, la traza física de S2 puede
coincidir con la de S0; P13-T08 lo mide tal cual.

## Enmienda P13-T07g — modelo residual CP-SAT con prefijo fijado

Modelo residual de S3 como función pura (`src/fms/scheduling/residual.py`). No cambia el texto anterior, ni
ningún fichero existente de `src/`, ni el esquema científico (`Vehicle.initial_load`/`Buffer.initial_jobs`
siguen sin usarse). El bucle de S3 (disparos, adopción, registros) es P13-T07h.

**Interfaz.** `solve_residual(instance, plan, events, tick, *, max_deterministic_time=10.0, seed=0) -> dict`.
`plan`: plan FLEET_SPATIAL vigente; `events`: eventos START/END de una traza del Engine (formato de
`receipt['actual_trace']['events']`) con `timestamp <= tick`; `tick`: entero en `[0, horizon]`. No modifica
sus argumentos y no lee nada más (ni semillas, ni duraciones realizadas no terminadas, ni la traza
posterior): causalidad por construcción. Fuera de alcance → `ValueError` explícito: eventos que no son
START/END (p. ej. `JOB_CANCELLED`, `NEW_JOB`), eventos posteriores a `tick`, END sin START y acciones que no
están en el plan dado (P13-T07h decide qué hace S3 con ellas).

**Prefijo.** Ids físicos: los de `plan['actions']` y los de las filas EMPTY_MOVE de
`plan['vehicle_timeline']`. Completadas = ids con START y END en `events`; en curso = ids con START sin END.
Salida `fixed = {'completed': sorted(...), 'running': sorted(...)}`. Intervalos: completada → `[START, END]`
físicos; en curso → `[START, max(START + (end − start) del plan dado, tick + 1)]` (fin estimado). Conservan
type/job/AMR/máquina/recursos (acciones) u origen/destino/AMR (filas EMPTY_MOVE). Sus segmentos de
trayectoria son los del plan dado desplazados `START − start planificado` (trayectorias comprometidas); si el
intervalo fijado es más largo que el nominal, el último segmento estacionario se alarga (o se añade una
espera estacionaria en la última pose). Una acción de duración 0 que empieza y termina en `tick` es
completada.

**Qué es variable y qué fijo.** Variable: solo el tick de inicio de cada acción no iniciada (y fila
EMPTY_MOVE), con su duración nominal, `start >= tick`, liberación del trabajo, disponibilidad del AMR y fin
`<= horizon`. Fijo (alternativa mínima de D-04 §S3): asignación (máquina, AMR, brazo, docks), orden de
misiones de cada AMR y rutas del plan dado (trasladadas rígidamente). Restricciones: cadena física de cada
pieza y secuencia de cada AMR (precedencias), no solapamiento de brazos, máquinas (`L.start..U.end`), docks
y parkings (servicios y esperas del AMR), capacidad de buffers (`D.start..L.end`, `U.start..C.end`),
calendarios de máquina y separación geométrica exacta (distancia barrida de discos, `swept_distance` y
`_contact_ticks` de `routing/parallel_timing`) entre rutas trasladadas y esperas estacionarias de AMR
distintos, frente a las trayectorias comprometidas y entre sí. Objetivo: makespan (máximo fin de las
acciones) y, a igualdad, la suma de inicios libres. Pista (hint): el plan dado desplazado a la derecha lo
necesario por las cadenas y el orden dado de cada recurso; sin perturbación el residual no empeora el
makespan del plan dado.

**Presupuesto determinista (P12-T03).** `max_deterministic_time`, `num_workers = 1`, `random_seed = seed`;
sin `max_time_in_seconds`, sin reloj de pared y sin aleatoriedad. Salida `budget = {max_deterministic_time,
deterministic_time (consumido), workers: 1, seed}`. Dos llamadas iguales dan el mismo estado, `fixed` y
`plan_digest`.

**Estados y alcance.** Salida `{'status', 'plan', 'scope', 'budget', 'fixed', 'diagnostics', ...}`. `status`
= nombre de CP-SAT sin reinterpretar (`OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `UNKNOWN`, `MODEL_INVALID`);
`plan` solo con `OPTIMAL`/`FEASIBLE`, `None` en otro caso; `UNKNOWN` nunca se lee como `INFEASIBLE`.
`OPTIMAL`/`INFEASIBLE` valen solo para este alcance (asignación y rutas fijas, duraciones nominales del
residuo), nunca para el problema completo. Si la solución de CP-SAT no pasa
`fms.validation.fleet.verify(..., spatial=True)` (salvo `DURATION` en ids del prefijo) y
`fms.validation.spatial.verify`, `status = 'UNKNOWN'`, `plan = None` y el motivo en `diagnostics`. El plan
devuelto es un plan FLEET_SPATIAL completo de la instancia original (mismo `instance_hash`, `horizon` e ids de
acciones), registrado como incumbente heurístico (`status FEASIBLE`, cota trivial, `solver_invoked = False`
como exige el esquema para el método del plan dado) con `metadata.residual = {tick, cp_sat_status,
given_plan_method}`. `scope` nombra el alcance: `'modelo residual en t=<tick>, horizonte de la instancia,
duraciones nominales del residuo; prefijo fijado …; asignación … y rutas fijas del plan dado; CP-SAT decide
solo los ticks de inicio de lo no iniciado'`.

**Limitación declarada.** Esta versión es la alternativa mínima: no reasigna máquina ni AMR, no cambia el
orden de misiones de un AMR ni reencamina; solo retemporiza lo no iniciado. Las rutas se trasladan rígidas,
así que un hueco que exigiera esperar a mitad de ruta no se explora. Un movimiento comprometido con retraso de
transporte se representa con su ruta nominal trasladada más una espera final (no con la espera inicial de
`realize_movement`).

## Enmienda P13-T07h — bucle de reoptimización S3

**Implementación.** `fms.simulation.reoptimization.run_reoptimization` (expuesta como
`run_strategy(..., 'S3')`). `ReoptimizationExecution` es una subclase de `LocalRepairExecution` (S2) que solo
sustituye la respuesta a los disparos; la ejecución (S0: condiciones de arranque, interlock, plan terminal
reconstruido, parada DEADLOCK/UNKNOWN con `verify_hold`) y los disparos son los de S2 (Enmienda P13-T07f3):
ventanas MACHINE_UNAVAILABLE/AMR_UNAVAILABLE y bloqueos PATH_BLOCKED en el tick de su inicio, una vez cada
uno, y DEVIATION de fines anticipados y desbordes, con el mismo orden y los mismos ticks de paso. El plan
vigente empieza siendo una copia del nominal.

**Una llamada por tick.** Todos los disparos de un tick `t` van juntos en UNA llamada. Prefijo causal:
`n = len(engine.trace.events)` tras el paso del mundo a `t` y antes de seleccionar los arranques de `t` (los
START de `t` no entran); `events` = eventos START/END de `trace.events[:n]`; `started` = ids con START entre
ellos (ordenados). Constantes del módulo: `MAX_REOPTIMIZATIONS = 20` (llamadas al solver por ejecución),
`MIN_REOPT_GAP = 1` (como máximo una llamada por tick), `MAX_DETERMINISTIC_TIME = 10.0` (presupuesto
determinista por llamada) y `SEED = 0`. Con el cupo agotado el registro es `SKIPPED` / `MAX_REOPTIMIZATIONS`;
dentro de `MIN_REOPT_GAP` ticks de la última llamada, `SKIPPED` / `MIN_GAP`; en ambos casos sin llamada,
`adopted = False`, `changes = {}`. Si no, `out = solve_residual(instance, plan vigente, events, t,
max_deterministic_time, seed=SEED)`.

**Estados sin reinterpretar.** `status = out['status']` (OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN,
MODEL_INVALID), leído siempre de la salida y nunca del plan embebido (P13-T07g-NF2); se publican `scope`,
`budget` y `plan_digest` (o `None`). `UNKNOWN` nunca se lee como `INFEASIBLE`; `INFEASIBLE` vale solo para el
alcance de `scope`.

**Adopción.** `adopted = status in {OPTIMAL, FEASIBLE}`. Adoptado: `changes = {id: {from: [s, e] del plan
vigente, to: [s', e'] del residual}}` para cada id físico (acciones y filas EMPTY_MOVE) no iniciado cuyo
intervalo cambia; el plan vigente pasa a ser el residual completo y las pendientes toman sus ticks. Como el
residual puede reordenar lo no iniciado de un recurso compartido, tras adoptar las precedencias de arranque
de las pendientes (orden por recurso y cadena de pieza) y el interlock espacial (`NominalOrderInterlock`) se
derivan del plan vigente; las rutas siguen siendo las nominales trasladadas. No adoptado (INFEASIBLE,
UNKNOWN, MODEL_INVALID): `changes = {}` y el plan vigente no cambia; la ejecución sigue con él y, si no puede
completarse, termina en la parada honesta de S0.

**Registros.** Uno por tick con disparos, en orden, en `receipt['replans']`: `{strategy: 'S3', tick, triggers,
started, prefix_events, status, adopted, changes[, scope, budget, plan_digest][, reason]}`. No entran en
`Controller.replans` ni, por tanto, en `bundle['replans']` ni `checkpoint['replans']`. Plan terminal: el de
S0 con `metadata.execution.strategy = 'S3_residual_reoptimization'`. Sin reloj de pared ni aleatoriedad.

**Métricas de S3.** `stability`: `replanifications` = registros adoptados con `changes` no vacío;
`machine_changes = vehicle_changes = 0` (el residual fija la asignación); `start_changes = Σ len(changes)`;
`abs_start_shift = Σ |to[0] − from[0]|`; `vs_nominal`, `makespan` y `completion_delay` como en S0–S2;
`reconciliations = len(receipt['replans'])`.

**Limitaciones declaradas.** El residual solo conoce la instancia: no ve las ventanas de indisponibilidad ni
los bloqueos de la perturbación (la ejecución los respeta igualmente). No reasigna recursos ni reordena
misiones de AMR (P13-T07g). Un desborde largo consume una llamada por tick hasta `MAX_REOPTIMIZATIONS`;
después los disparos se registran como `SKIPPED`. P13-T08 lo mide tal cual.

## Enmienda P13-T07i

**Interfaz CLI.** `fms simulate --instance I --plan P [--perturbations C] --strategy S0|S1|S2|S3 --out D`
ejecuta `run_strategy(instance, plan, config, S, max_seconds=--routing-seconds, max_events=--max-events)` y
publica el recibo con `export_run` (`receipt.json` con `strategy` y `strategy_metrics`, `replans.jsonl` con
`receipt['replans']`, `perturbation_bundle.json` si hay bundle, verificable con `fms verify-perturbation`).
`--strategy` es el único flag nuevo; sin él `simulate` no cambia.

**Combinaciones rechazadas (exit 2, antes de reclamar `--out`).** Sin `--plan` (S0/S2/S3 ejecutan el plan
nominal y S1 lo necesita para las métricas frente al nominal); con `--replan`, `--repair` o `--checkpoint`
(son caminos del controlador, no de las estrategias); con `--mode` distinto de `replay`. Un valor fuera de
S0–S3 lo rechaza argparse con 2. Un `ValueError` de `run_strategy` (plan no FLEET_SPATIAL, perturbación no
soportada) sale con 2 sin publicar: `--out` se reclama solo después de que `run_strategy` devuelva.

**Códigos de salida.** 0 si el resultado es `executable`; 4 si no (UNKNOWN/DEADLOCK no se presentan como
éxito, INV-011); 2 en rechazos y errores. Stdout: JSON con `status`, `executable`, `strategy` y `out`.

**S1** ignora el plan para ejecutar (despacho residual voraz) y lo usa solo para las métricas.

## Enmienda P13-T09 — completitud de S0–S3 en las demos

Fecha: 2026-12-11. Tarea: P13-T09a (informe `docs/tasks/P13-T09a_decision_completitud.md`). Solo se añade
esta sección; el texto anterior se conserva como registro. Origen: la puerta P13-GATE exige resultados
completos y en P13-T08 ninguna de las 160 ejecuciones de `cell` y `expanded` termina (S0/S2/S3 `UNKNOWN`
por el ciclo de docks, P13-T07d2-NF1 y P13-T08-NF2; S1 `TIMEOUT` por los 120 s de pared, P13-T08-V-NF1).
Instrucción del usuario del 11-dic-2026, opción (a). Justificación única: completitud exigida por la puerta.

**Diagnóstico medido en `main` (`f9a9941`)** — `cell`, `delay_low`, semilla 0, `realization_key=job_sequence`,
plan nominal de `run_evaluation.py` (digest `77d733a1…`, el del manifiesto de P13-T08):

- S0 se detiene `UNKNOWN` con 52 de 112 acciones físicas terminadas (48 de las 102 acciones del plan y 4 filas
  EMPTY_MOVE), ninguna en curso, último evento en t=73 y sin evento futuro; retención `verify_hold` válida.
  Posiciones: AMR0 en `dock_M2` con J3, AMR1 vacío en `sink_dock`, AMR2 en `dock_M1` con J0, AMR3 en
  `source_dock` con J2. Ciclo de `NominalOrderInterlock` (regla (a), orden nominal de ocupaciones): `J3 MOVE
  3` de AMR0 (`dock_M2`→`sink_dock`) espera a que AMR1 deje `sink_dock` (`timeline:78`); `timeline:78` de AMR1
  (`sink_dock`→`source_dock`) espera a que termine `J2 MOVE 0` de AMR3; `J2 MOVE 0` (`source_dock`→`dock_M2`)
  espera a que AMR0 deje `dock_M2` (y a `J0 MOVE 2` de AMR2, que también espera a AMR0). Arista estricta: AMR1
  necesita el FIN del movimiento de AMR3, que necesita el INICIO del de AMR0, que necesita el INICIO del de
  AMR1.
- Por qué `UNKNOWN` y no `DEADLOCK`: `ShiftExecution._blocked` solo consulta `classify_dispatch_wait`, que
  certifica esperas de custodia del despachador SERIAL (cualquier AMR compatible, buffers de destino). En este
  estado AMR1 está vacío y libre para J1/J5, así que el conjunto cerrado de custodia es vacío
  (`STALLED_ENGINE`). La espera real es de ORDEN (reglas (i), (ii) y (a) de S0), que ese certificado no
  modela.
- Cierre medido: en las 18 ejecuciones S0 de `cell` (2 perfiles × semillas 0..8) toda acción pendiente (60)
  tiene una condición (i), (ii) o (a) incumplida cuya liberación exige que arranque otra pendiente, y no hay
  acciones en curso: el atasco es un conjunto de espera cerrado, certificable.
- `expanded` (plan nominal digest `fbe29e0f…`, el del manifiesto): S0 se detiene `UNKNOWN` en las 18
  ejecuciones con 69 acciones físicas terminadas, 205 pendientes y ninguna en curso. 204 pendientes tienen
  testigo (i), (ii) o (a); la restante, `J11 MOVE 2` de AMR3 (`dock_M3`→`dock_M0`, con J11 a bordo), la
  bloquea solo la regla (c): su ruta pasa junto a AMR4, parado vacío en `dock_M2`, cuya siguiente acción (`J2
  C`) también está pendiente. Con ese testigo de holgura el conjunto de espera es cerrado en las 18.
- S2 (11 `REPAIRED`) y S3 (18 llamadas `OPTIMAL` adoptadas, 3,817 s deterministas) se detienen en el mismo
  estado. S3 no responde al atasco porque en él no hay disparo (no hay evento), y sus residuales conservan
  asignación y orden de misiones, de modo que la rotación por los tres docks llenos se mantiene.
- S1 (medición): sobre la misma realización con tope de pared de 1800 s (en vez de 120 s): sigue `TIMEOUT`
  («finite wall/event/route budget exhausted»). Contador determinista medido: unidades de trabajo de
  `fms.routing.work_budget` (`used()`, una por expansión de A* o fila de grafo) = 18 600 227 en 1800,4 s (≈ 10
  300 unidades/s en esta máquina), de ellas 18 598 525 expansiones de `reservations.route` en 145 llamadas: 44
  `FOUND` y 101 `BUDGET_EXHAUSTED` (cada una agota `max_states = 200000`). Progreso: 26 acciones terminadas,
  último evento en t=77, 0 de 6 trabajos entregados; el tick simulado avanza cada vez más despacio (t=19 a 244
  s, t=49 a 914 s, t=69 a 1658 s). El coste lo dominan búsquedas de ruta que fracasan contra AMR parados
  retenidos hasta el horizonte; con 120 s de pared S1 se para hacia t≈15-20.

**Decisiones.**

- Resultado completo: termina el lote (`FEASIBLE`, `executable` aceptado por `verify_execution`), o acaba en `INFEASIBLE` o `DEADLOCK` certificado por el comprobador independiente (abajo) con `verify_hold` válido; `UNKNOWN` y `TIMEOUT` NO cuentan como completos.
  Una ejecución es completa si y solo si cumple esa regla, que es la condición 3 del usuario: un estado
  explícito respaldado por una prueba de que no hay continuación. Tampoco cuentan `SAFE_STOP`,
  `SAFE_STOP_FAILED`, `INVALID` ni los errores. El alcance del certificado se publica con el estado y un
  `DEADLOCK` nunca se lee como `INFEASIBLE` de la instancia.
- S0: no cambia su ejecución (enmienda P13-T07d4: mismo interbloqueo, mismas condiciones de arranque). Cambia
  solo el diagnóstico de la parada: cuando no puede arrancar nada y no queda evento, `ShiftExecution`
  construye un certificado de espera de orden (`order_wait`): estado en el tick de parada (acciones
  terminadas, en curso — debe ser vacío —, plan del que se derivó el orden y su digest), y para cada acción
  pendiente un testigo: la condición incumplida (`resource`/`chain` = (i)/(ii) con el id de la predecesora;
  `interlock` = (a) con la ocupación del otro AMR y la acción pendiente cuyo arranque o fin la liberaría;
  `clearance` = (c), solo para movimientos, con el AMR parado cuya pose corta la ruta para algún retraso
  declarado y su siguiente acción pendiente, o `none` si ese AMR no tiene pendientes y no se moverá nunca). Si
  el comprobador lo acepta, el estado es `DEADLOCK` con alcance «política S0: asignación, orden nominal y
  rutas fijos, sin apuestas»; si no, se conserva el camino actual (`classify_dispatch_wait`; si tampoco
  certifica, `UNKNOWN`). No es una prueba de que la instancia no tenga continuación, sino de que S0 no la
  tiene. Consecuencia para la puerta: con la medición de arriba, las 36 paradas S0 de `cell` y `expanded` (dos
  perfiles, semillas 0..8) son conjuntos de espera cerrados y pasarían a `DEADLOCK` certificado (completas en
  el sentido de esta enmienda); P13-T08b lo mide con el comprobador y lo que no se certifique sigue siendo
  `UNKNOWN` (no completo).
- S1: presupuesto determinista en unidades de trabajo de `fms.routing.work_budget` (las que ya cuentan
  `reservations.route` y `build_graph` mediante `now()`), medido como `used()` al final menos al inicio de
  `dispatch`, más una unidad por iteración de decisión del bucle de despacho (para que ningún bucle sin
  búsqueda quede sin contar). Valor: `S1_WORK_BUDGET = 20 000 000` unidades por ejecución, dimensionado con la
  medición (cubre las 18,6 M unidades que S1 consumió en 1800 s de pared en `cell`, así que P13-T08b ve S1 al
  menos tan lejos como este diagnóstico; ≈ 32 min en esta máquina). El límite de cada búsqueda de ruta y de
  grafo pasa a ser lo que queda de ese presupuesto (en segundos nominales de `work_budget`), no lo que queda
  de reloj; `time.monotonic` solo se registra como telemetría (`elapsed`) y no entra en ninguna decisión. Al
  agotarlo S1 publica `TIMEOUT` con `budget = {type: 'deterministic', unit: 'work_units', limit, used}` y
  retención `verify_hold`; `TIMEOUT` no cuenta como completo. Consecuencia declarada con evidencia: con la
  medición de arriba es previsible que S1 siga sin completar `cell` y `expanded` con este presupuesto (no hay
  extrapolación fiable: 0 trabajos entregados y progreso decreciente). Completar S1 exigiría cambiar S1 (su
  despachador o su enrutado frente a AMR parados) o un presupuesto sin cota conocida; ninguna de las dos cosas
  está autorizada por la instrucción del 11-dic-2026 (condición 4: solo el presupuesto) y no se hace aquí. Si
  P13-T08b lo confirma, la puerta no se cumple para S1 y el Decisor pregunta al usuario.
- S2: por su definición (reparación local por retemporización: cambia solo los ticks planificados de acciones
  no iniciadas; no reasigna recursos ni reordena ni reencamina), S2 NO puede romper el ciclo: las condiciones
  (i), (ii) y (a) de su ejecución se derivan del plan nominal (`LocalRepairExecution` no las recalcula) y el
  ciclo está en ese orden, no en los ticks. S2 hereda la parada de S0 y la misma construcción del certificado
  `order_wait`; el estado final lo certifica el comprobador (`DEADLOCK` con alcance «política S2: asignación y
  orden nominales, solo retemporización»; si no lo acepta, `UNKNOWN`). S2 no gana disparo por atasco, ni
  desvío, ni llamada a CP-SAT: no se convierte en S3 con otro nombre.
- S3: gana un disparo `STALL`: cuando, en un tick `t`, no puede arrancar ninguna acción pendiente, no hay
  acciones en curso y no queda evento futuro (la condición exacta de la parada de S0). Respuesta: (1) se
  construye el certificado `order_wait` sobre el plan vigente; (2) se elige de forma determinista un desvío:
  el primer AMR (por id) del conjunto cerrado que está vacío (sin pieza a bordo, INV-010) y parado en un dock,
  y el primer aparcamiento libre (por duración de ruta y luego id) que no retiene ninguna ocupación pendiente;
  su siguiente fila EMPTY_MOVE se sustituye por dos (dock→aparcamiento, aparcamiento→destino original),
  enrutadas con `fms.routing.reservations.route` contra las trayectorias comprometidas y los AMR parados, con
  presupuesto de trabajo determinista; las misiones con pieza (MOVE) conservan AMR, orden y ruta; (3)
  `solve_residual` (P13-T07g, mismo `MAX_DETERMINISTIC_TIME = 10.0`, `SEED = 0`, 1 worker) retemporiza el plan
  con el desvío, con pasado congelado (completadas constantes) y nada en curso; (4) se adopta solo si el
  estado es `OPTIMAL`/`FEASIBLE`, el plan pasa los validadores del residual y, derivando el orden del plan
  adoptado sobre el estado en `t`, el comprobador NO encuentra un conjunto de espera cerrado (alguna pendiente
  queda sin testigo): así el plan adoptado no reproduce el ciclo en `t`. Cupo propio
  `MAX_STALL_REOPTIMIZATIONS = 5` por ejecución (además de los 20 de P13-T07h), como máximo una llamada
  `STALL` por tick. Si no hay AMR vacío en el conjunto cerrado, ni aparcamiento libre con ruta, ni residual
  adoptable, o se agota el cupo: no se adopta, se registra `{strategy:'S3', trigger:'STALL', status,
  adopted:false, reason}` en `receipt['replans']` y la ejecución termina en la parada de S0 con el certificado
  `order_wait` del plan vigente (`DEADLOCK` con alcance «política S3: asignación y orden de misiones fijos;
  desvío a aparcamiento agotado» si el comprobador lo acepta, si no `UNKNOWN`). Esto amplía la limitación de
  P13-T07h solo en el desvío de un AMR vacío; no reasigna misiones ni máquinas. Métricas: el desvío cuenta en
  `start_changes` como cambios del registro.
- Comprobador: función nueva `verify_order_deadlock(instance, certificate, checkpoint)` en `fms.validation`
  (módulo propio), sin importar `fms.simulation.engine`, `fms.simulation.plan_execution` ni el `Engine` que
  produjo la ejecución: (1) autentica el prefijo y repite la traza con `History`
  (`verify_hold`/`replay_prefix`) y exige retención válida; (2) del estado repetido obtiene terminadas y en
  curso y exige en curso = ∅ y ningún evento futuro (fin de ventana, calendario, inicio planificado posterior)
  antes del horizonte; (3) exige que el plan del certificado tenga el `plan_digest` declarado y que las
  pendientes sean exactamente sus acciones y filas físicas no iniciadas; (4) recalcula de forma independiente,
  a partir de ese plan y de la geometría de la instancia (`fms.validation.spatial`), las ocupaciones por AMR y
  las precedencias (i), (ii) y (a) de D-04, y comprueba cada testigo: la arista existe en el orden
  recalculado, está incumplida en el estado repetido y su liberación exige el arranque o el fin de una acción
  del conjunto pendiente; un testigo `clearance` se comprueba recalculando con `fms.validation.spatial` la
  distancia entre la ruta nominal trasladada (para cada retraso que permite la distribución declarada) y la
  pose repetida del otro AMR, que debe quedar por debajo de la suma de radios y márgenes; (5) acepta solo si
  TODA pendiente tiene un testigo válido (conjunto cerrado no vacío). Rechaza (con diagnóstico): checkpoint o
  traza no auténticos, acciones en curso, un evento futuro, un digest o un conjunto pendiente distinto, un
  testigo cuya arista no existe o ya está cumplida, un testigo que apunta a una acción terminada o fuera del
  plan, un testigo `clearance` cuya distancia recalculada supera el umbral, una pendiente sin testigo y una
  retención inválida. Un `INFEASIBLE` final no lo produce hoy ninguna estrategia (S3 publica `INFEASIBLE` solo
  por disparo, con su alcance, y sigue): el comprobador lo rechaza por defecto como estado final (no hay
  certificado que verificar) y el oráculo no lo cuenta como completo mientras no exista una prueba
  verificable.
- Oráculo: `tools/p13_evaluation/completeness.py` lee el manifiesto de P13-T08b y, por ejecución, el recibo
  guardado (estado, `executable`, `bundle` o `checkpoint`, `certificate`). Regla PASS por ejecución: (`status
  == 'FEASIBLE'` y `executable` y `verify_execution` del bundle guardado acepta) o (`status == 'DEADLOCK'` y
  `verify_order_deadlock` acepta el certificado guardado). Un `DEADLOCK` de S1 (certificado de custodia de
  P13-T06) cuenta solo si `classify_dispatch_wait` lo vuelve a dar sobre el estado repetido por `History`
  desde el checkpoint (adaptador de P13-T09b), nunca sobre el `Engine` de la ejecución; sin eso es FAIL. Todo
  lo demás (`UNKNOWN`, `TIMEOUT`, `INFEASIBLE` sin prueba, `SAFE_STOP*`, `INVALID`, error) es FAIL. Salida:
  tabla por instancia × perfil × estrategia y código 0 solo si todas pasan. Mutaciones con las que debe fallar
  (tests de la tarea del oráculo, probadas sobre `main` y contra la mutación antes de emitir cada contrato):
  M1, el oráculo acepta `UNKNOWN` o `TIMEOUT` como completo; M2, el comprobador acepta un testigo (a) cuya
  arista ya está cumplida (el otro AMR ya dejó la ocupación); M3, el comprobador acepta un certificado con una
  acción en curso; M4, el oráculo cuenta un `DEADLOCK` sin volver a ejecutar el comprobador.
- Batería: la congelada de P13-T08 sin cambios (`realization_key=job_sequence`); P13-T08b escribe en `results/p13_evaluation_b/` y no toca `results/p13_evaluation/`.
  Detalle: instancias `cell`, `expanded` y `portable_cell` (mismos sha256), perfiles `delay_low` y
  `delay_high`, semillas 0..8 más la repetición de la semilla 0, las cuatro estrategias (240 ejecuciones),
  realizaciones con `realization_key=job_sequence`, el mismo plan nominal por instancia (`solve --profile
  spatial-portfolio --portfolio-strategy portfolio`, mismos digests). P13-T08b escribe en un directorio nuevo
  `results/p13_evaluation_b/` y NO toca `results/p13_evaluation/`; guarda por ejecución el recibo necesario
  para el oráculo. Coste declarado: 240 ejecuciones; presupuesto por ejecución: S0 y S2 sin solver; S1 el
  presupuesto determinista de arriba; S3 ≤ (20 + 5) llamadas × 10 s deterministas; procesos simultáneos ≤ 6 (≤
  8 núcleos; CP-SAT con 1 worker); memoria ≤ 1,5 GB por proceso y ≤ 9 GB en total (≤ 13 GB de la máquina);
  duración total estimada ≈ 5 h en 6 procesos (S1 40 × ≈ 32 min, S3 `expanded` 20 × ≈ 15 min, el resto
  minutos), en tramos reanudables; tope de pared de seguridad por ejecución 3600 s que, si actúa, se registra
  como error (no completo) y no decide nada más. EXPERIMENTS.md publica P13-T08 y P13-T08b lado a lado y qué
  cambió.
- H1: nada se ajusta para mejorar el makespan de S3 frente a S1 (ni el desvío, ni el cupo, ni el presupuesto
  de S1 se eligieron mirando makespans: se dimensionan con medidas de completitud); H1 se publica con lo que
  salga de P13-T08b, también si es desfavorable o `INCONCLUSIVE`.

**Tareas.** Como mucho tres más en la serie (P13-T09b…d) y la repetición. Ninguna mezcla corrección con
benchmark. La serie P13-T09 queda en cuatro tareas (P13-T09a…d). Pregunta abierta para el usuario, con la
evidencia de S1 de arriba: si P13-T08b confirma que S1 agota su presupuesto determinista sin completar, la
completitud de S1 exige cambiar S1 o un presupuesto mayor sin cota conocida, fuera de esta serie. Si al
implementar hiciera falta una quinta tarea P13-T09, o cambiar el esquema científico, se
para y se pregunta.

| id | objetivo | tipo | riesgo | ficheros previstos | dependencias | comprobación mecánica (falla hoy, pasa con la tarea) |
|---|---|---|---|---|---|---|
| P13-T09b | Comprobador independiente `verify_order_deadlock`, adaptador `History` para el certificado de custodia de S1 y oráculo de completitud `tools/p13_evaluation/completeness.py`, con las mutaciones M1–M4 | FEATURE | CRITICAL | 6 | P13-T09a | `run_suite.sh tests/unit/test_order_deadlock_certificate.py tests/unit/test_p13_completeness_oracle.py` sale con 0 (hoy los ficheros no existen) y cada mutación M1–M4 aplicada por el test hace fallar su caso |
| P13-T09c | S0/S2: certificado `order_wait` en la parada; S1: presupuesto determinista en unidades de trabajo en lugar del reloj de pared | FEATURE | HIGH | 7 | P13-T09b | `run_strategy` S0 y S2 sobre `cell` `delay_low` semilla 0 da `DEADLOCK` aceptado por `verify_order_deadlock` (hoy `UNKNOWN`) y el recibo de S1 publica `budget.type == 'deterministic'` con `used <= limit` y dos ejecuciones dan el mismo digest (hoy no hay presupuesto determinista) |
| P13-T09d | S3: disparo `STALL` con desvío de un AMR vacío a aparcamiento, residual y adopción solo sin conjunto de espera cerrado; parada final certificada | FEATURE | HIGH | 6 | P13-T09c | `run_strategy` S3 sobre `cell` `delay_low` semilla 0 termina `FEASIBLE` aceptado por `verify_execution` o `DEADLOCK` aceptado por `verify_order_deadlock` (hoy `UNKNOWN`) y dos ejecuciones dan el mismo digest |
| P13-T08b | Repetición de la evaluación emparejada con la batería congelada en `results/p13_evaluation_b/` y oráculo de completitud; EXPERIMENTS.md antes y después | SCIENTIFIC | HIGH | 6 | P13-T09d | `results/p13_evaluation_b/manifest.json` tiene 240 ejecuciones y `completeness.py` reproduce el veredicto por ejecución guardado en él (hoy el directorio no existe); `results/p13_evaluation/` idéntico a `main`. La completitud la juzga la puerta, no esta comprobación |

## Enmienda P13-T09b — formato del certificado `order_wait` y códigos del comprobador

Fecha: 2026-12-11. Tarea: P13-T09b (informe `docs/tasks/P13-T09b_comprobador_completitud.md`). Solo se añade
esta sección. Concreta la decisión «Comprobador» de la Enmienda P13-T09; el módulo es
`fms.validation.order_deadlock` y el oráculo `tools/p13_evaluation/completeness.py`.

**Certificado `order_wait`** (lo producirá P13-T09c en la parada de S0/S2/S3):

```text
{kind: 'order_wait', schema_version: 1, strategy: 'S0'|'S2'|'S3', tick: int,
 plan: <plan del que se deriva el orden>, plan_digest: fms.validation.spacetime.plan_digest(plan),
 completed: [ids], active: [ids], pending: [ids],
 witnesses: {<id pendiente>: [testigo, ...]}, scope: str}
```

- Acciones físicas del plan: `plan['actions']` más las filas `EMPTY_MOVE` de `plan['vehicle_timeline']` (id de
  la fila, recurso `vehicle`). `pending` = las no iniciadas en el estado repetido, sin duplicados.
- `{kind: 'resource'|'chain', predecessor: id}` — (i)/(ii): la predecesora inmediata de la pendiente en alguna
  cadena (recurso de `resources` o trabajo `job_id`, acciones físicas ordenadas por `(start, end, id)` del
  plan) y no iniciada. La etiqueta es informativa: vale si es predecesora en cualquiera de las cadenas.
- `{kind: 'interlock', vehicle: v, occupation: i, release: id}` — (a): ocupaciones de cada AMR como en la
  Enmienda P13-T07d2 (W0, A1, W1, …, An, Wn; ruta barrida nominal por `action_id`, `timeline/<id>` para
  `EMPTY_MOVE`; choque por dock/aparcamiento compartido o distancia ≤ suma de radio+margen + tolerancia;
  orden si son disjuntas en el tiempo nominal). La arista `(v, i)` debe preceder a la ocupación `k` o `k+1` del
  AMR de la pendiente (`k` = su ocupación de acción), estar incumplida (`v` no ha dejado `i`), y `release`
  debe ser la ocupación `i+1` si es acción o, si no, la acción `i`, y ser pendiente.
- `{kind: 'clearance', vehicle: v, release: id|null}` — (c), solo `MOVE`/`EMPTY_MOVE` con ruta nominal: para
  algún retraso de transporte de la distribución declarada, la ruta nominal (trasladada al tick y precedida de
  la espera estacionaria) pasa a distancia estrictamente menor que la suma de radios y márgenes de la pose
  repetida de `v` (`checkpoint['positions'][v]`, autenticada), recalculada con `fms.validation.spatial`;
  `release` = siguiente acción pendiente de `v` por `(start, end, id)`, o `null` si no tiene.
- (a) y (c) solo valen si la configuración declara alguna perturbación (retraso con máximo > 0, ventana o
  bloqueo de camino), como el interbloqueo de S0 (sección S0 (d)); sin ella solo cuentan (i)/(ii).

**Comprobación y códigos** (`{'valid': bool, 'diagnostics': [{'code', 'detail'}]}`; nunca lanza):

| Código | Cuándo |
|---|---|
| `CHECKPOINT_INVALID` | `kind`/`schema_version` distintos de `order_wait`/1, `tick` ≠ `checkpoint['timestamp']`, o el checkpoint no se autentica (`verify_checkpoint` dentro de `verify_hold`) |
| `HOLD_INVALID` | checkpoint auténtico pero la retención (`verify_hold`) no es válida |
| `ORDER_WAIT_ACTIVE` | hay acciones en curso en el estado repetido (se incluye siempre, aunque haya otros fallos) |
| `ORDER_WAIT_STATE_MISMATCH` | `completed`/`active` del certificado distintos del estado repetido |
| `ORDER_WAIT_FUTURE_EVENT` | queda antes del horizonte el fin de una ventana de indisponibilidad, de un calendario de máquina o el inicio planificado de una pendiente |
| `ORDER_WAIT_DIGEST` | `plan_digest(plan)` ≠ `plan_digest` declarado (no se sigue comprobando) |
| `ORDER_WAIT_PENDING_MISMATCH` | `pending` distinto (como conjunto o con duplicados) de las acciones físicas no iniciadas |
| `ORDER_WAIT_WITNESS_INVALID` | arista inexistente o cumplida, predecesora terminada/iniciada/fuera del plan, `release` incorrecto, `kind` desconocido, `clearance` por encima del umbral, o testigo de una acción no pendiente |
| `ORDER_WAIT_UNCOVERED` | pendiente sin testigo (lista vacía o clave ausente), o conjunto pendiente vacío |
| `CERTIFICATE_MALFORMED` | entrada con forma imposible (la excepción se convierte en rechazo) |

`valid` solo sin ningún diagnóstico. El adaptador de custodia `verify_custody_deadlock` autentica y retiene
igual, ejecuta `classify_dispatch_wait` sobre la vista del estado repetido por `History` (excluyendo los
trabajos cancelados) y acepta solo si el certificado y el resultado repetido son `DEADLOCK` y los
`closed_jobs` coinciden (`CUSTODY_NOT_DEADLOCK`, `CUSTODY_CLOSED_SET_MISMATCH`). Independencia: el módulo no
importa el `Engine` ni las ejecuciones de estrategias y no construye ninguna; un `DEADLOCK` certificado es de
la política, nunca un `INFEASIBLE` de la instancia.

## Enmienda P13-T09c — producción del certificado `order_wait` (S0/S2) y presupuesto determinista de S1

Concreta, sin cambiar el comprobador ni las decisiones anteriores, cómo produce la ejecución lo decidido en
las Enmiendas P13-T09 y P13-T09b.

**S0/S2 — cuándo y cómo se construye el certificado.** Solo `ShiftExecution` (S0) y `LocalRepairExecution`
(S2), por clase exacta; S3 (`ReoptimizationExecution`) no lo construye hasta P13-T09d. En la parada
(ninguna pendiente arranca, nada en curso, ningún evento futuro) y solo si `classify_dispatch_wait` no
certifica DEADLOCK de custodia, se construye el `order_wait` con: `plan` = el plan NOMINAL recibido (también
en S2, que solo retemporiza; las condiciones (i), (ii) y (a) de S2 se derivan del nominal), `plan_digest`,
`tick`/`completed`/`active` del motor y `pending` = acciones físicas no iniciadas. Testigos de cada pendiente,
en este orden y deterministas:
- (i)/(ii): cada predecesora inmediata no iniciada (`after`); `kind = 'resource'` si comparte algún recurso
  con la pendiente, `'chain'` si solo la une la cadena de la pieza.
- (a): cada arista de `NominalOrderInterlock.preds` de las ocupaciones `k` y `k+1` de la pendiente no
  cumplida y cuyo `release` es pendiente.
- (c) `clearance`: solo para un `MOVE`/`EMPTY_MOVE` con ruta nominal que no tiene ningún testigo (i)/(ii)/(a)
  y solo bajo perturbación declarada: un testigo por cada otro AMR `v` (orden de id) cuya pose parada
  (`Controller.positions`, la que guarda el checkpoint) queda a distancia estrictamente menor que la suma de
  radios y márgenes de algún segmento de la ruta nominal (`fms.validation.spatial._segments_distance`, la
  misma geometría que el comprobador); `release` = siguiente pendiente de `v` por `(start, end, id)` del plan
  nominal, o `null`.

**Publicación.** `execution_receipt` llama a `verify_order_deadlock(instance, certificado, receipt['checkpoint'])`
sobre el checkpoint del propio recibo. Si acepta: `status = DEADLOCK`, `certificate` = el `order_wait`, el
certificado de custodia previo pasa a `custody_certificate` y el diagnóstico declara el alcance de la
política (S0: asignación, orden nominal y rutas fijos, sin apuestas; S2: asignación y orden nominales, solo
retemporización). Si no acepta, el recibo queda exactamente como antes (UNKNOWN con el certificado de
custodia). La ejecución (arranques, ticks, parada, retención `verify_hold`) no cambia.

**S1 — presupuesto determinista.** `S1_WORK_BUDGET = 20 000 000` unidades de trabajo
(`fms.simulation.strategies`); `run_strategy(..., work_budget=None)` lo pasa por `controller.run` a
`dispatch(..., work_budget=...)`. En ese modo el reloj es el contador de `fms.routing.work_budget` (relativo
al inicio de `dispatch`, dentro de `work_budget.session()`), con una unidad por iteración del bucle de
decisión; el límite efectivo de las búsquedas de grafo y de ruta es `limit − 8` unidades (reserva para las
pocas unidades que una búsqueda cuenta tras su plazo), los grafos se construyen sin la caché entre
ejecuciones y `max_seconds` no decide nada (el brazo coordinado, que usa tiempo de pared de CP-SAT, se
rechaza con `work_budget`). El recibo publica `budget = {type: 'deterministic', unit: 'work_units', limit,
used, max_events}` en todos los caminos de retorno, con `used` medido (nunca recortado); si alguna vez
superase `limit`, `dispatch` lanza un error en lugar de publicar. `elapsed` sigue como telemetría. Sin
`work_budget` (p. ej. `simulate --replan`) el comportamiento no cambia.

## Enmienda P13-T09d — disparo `STALL` de S3 y certificado de su parada

Fecha: 2026-12-11. Tarea: P13-T09d (informe `docs/tasks/P13-T09d_s3_stall.md`). Solo se añade esta sección.
Concreta, sin cambiar el comprobador ni la decisión S3 de la Enmienda P13-T09, cómo la produce
`fms.simulation.reoptimization.ReoptimizationExecution`.

**Cuándo.** En el bucle de S2/S3, cuando no arranca nada en `t`, no hay nada en curso y no queda evento
futuro (la parada de S0), S3 llama a `_stall(t)` antes de `_blocked(t)`; S2 no responde (devuelve falso y su
traza no cambia). Cupo `MAX_STALL_REOPTIMIZATIONS = 5`: cuenta **registros** STALL (cada intento escribe uno,
haya o no llamada a CP-SAT), como máximo uno por tick; agotado el cupo o repetido el tick no se escribe ningún
registro más y la ejecución termina en la parada de S0. Es independiente de `MAX_REOPTIMIZATIONS` (los
disparos DEVIATION/ventana) y de `MIN_REOPT_GAP`.

**Elección determinista del desvío.**
1. Se construye el `order_wait` del plan vigente en `t` (mismo constructor que S0/S2, plan = el vigente).
2. Conjunto cerrado = AMR con alguna acción pendiente más los AMR citados por los testigos (`interlock`,
   `clearance`). Se recorre por id y se toma el primero que, en el estado del motor, no lleva pieza
   (`cargo` vacío, INV-010), está en un dock y cuya **siguiente** acción pendiente (orden `(start, end, id)`
   del plan vigente) es una fila `EMPTY_MOVE` que sale de ese dock. Si no hay: `NO_EMPTY_AMR`.
3. Aparcamientos libres: los que no ocupa ningún AMR y que no son origen ni destino de una `EMPTY_MOVE`
   pendiente de **otro** AMR. Concreción: la ocupación pendiente del propio AMR desviado (en `cell` cada AMR
   termina en su aparcamiento propio) no retiene su aparcamiento frente a él, porque las ocupaciones de un mismo
   AMR son secuenciales y nunca chocan entre sí. Si no hay: `NO_FREE_PARKING`.
4. Primer tramo dock→aparcamiento con `fms.routing.reservations.route` desde `t` contra los demás AMR
   parados en su pose hasta el horizonte; se ordenan los aparcamientos con ruta por duración y luego id. Segundo
   tramo aparcamiento→destino original desde el fin del primero, contra las trayectorias comprometidas (ninguna
   está en curso en la parada): el destino original suele estar ocupado por un AMR parado, y el residual impone
   después la separación exacta con las esperas y rutas de todos. Presupuesto de cada búsqueda:
   `STALL_ROUTE_SECONDS = 10.0` segundos nominales del contador de trabajo de `fms.routing.work_budget`
   (relativo al inicio de la búsqueda) y `max_states` por defecto: sin reloj de pared. Sin ruta en ningún
   aparcamiento: `NO_PARKING_ROUTE`.
5. Representación: la fila `<id>` se sustituye por `<id>:stall<t>:park` (dock→aparcamiento) y
   `<id>:stall<t>:return` (aparcamiento→destino), `loaded = false`, `mission_id`/`action_id` nulos, con sus
   trayectorias `timeline/<id nuevo>`; el resto de acciones pendientes (y sus trayectorias) se desplaza la misma
   cantidad `max(0, d1 + d2 − duración original)` para que el plan de entrada a `solve_residual` conserve el
   orden de cada recurso, de cada pieza y de cada AMR. Las acciones con pieza conservan AMR, orden y ruta.

**Adopción.** `solve_residual` (10 s deterministas, semilla 0, 1 worker) con el prefijo causal en `t`. Se
adopta solo si el estado es `OPTIMAL`/`FEASIBLE` (el residual ya aplica sus validadores) y, aplicando el plan
adoptado (orden e interbloqueo derivados de él, pendientes con las filas nuevas), `verify_order_deadlock` sobre
el certificado construido en `t` y el checkpoint del motor en `t` **no** lo acepta y todos sus diagnósticos son
`ORDER_WAIT_UNCOVERED` (alguna pendiente sin testigo) u `ORDER_WAIT_FUTURE_EVENT` (queda un arranque planificado
posterior): es decir, el plan adoptado no reproduce un conjunto de espera cerrado en `t`. Si lo acepta
(`CLOSED_WAIT_REPRODUCED`) o falla por otro código (`CLOSED_WAIT_CHECK_FAILED`), se restaura el plan vigente.
Registro: `{strategy: 'S3', tick, trigger: 'STALL', triggers: ['STALL'], started, prefix_events, detour,
status, adopted, changes, reason[, scope, budget, plan_digest, closed_wait_check]}`; sin llamada a CP-SAT el
estado es `SKIPPED`. `changes` incluye las dos filas nuevas con `from` = intervalo de la fila sustituida (así
el desvío cuenta en `start_changes`).

**Parada final.** `_order_wait_strategy` habilita `ReoptimizationExecution` (clase exacta) con estrategia
`S3` y `_order_wait_plan` devuelve el plan vigente (`self.current`: último residual adoptado, por DEVIATION o
STALL, o el nominal); el alcance es «policy S3 (residual reoptimization): assignment and mission order fixed;
detour to parking exhausted». `execution_receipt` publica `DEADLOCK` solo si `verify_order_deadlock` acepta el
certificado sobre el checkpoint del recibo; si no, `UNKNOWN` con el certificado de custodia. S0 y S2 no cambian
(plan nominal, mismas trazas).

**Testigos (c) `clearance` sobre un residual adoptado (hallazgo P13-T09b2-V-NF7).** El constructor toma la
ruta de cada pendiente de `self.segments` (las trayectorias nominales, o las del residual para las filas nuevas
del desvío) y el comprobador de `plan['trajectories']` del residual certificado; para una acción no iniciada
ambas son la misma ruta trasladada en el tiempo (el residual no reencamina), así que los puntos barridos
coinciden y la distancia a la pose parada del otro AMR es la misma. La solidez del testigo depende de que en la
parada no haya **ninguna acción en curso**: la pose `checkpoint['positions'][v]` es entonces definitiva hasta
que `v` arranque su siguiente pendiente (`release`). Con una acción en curso la pose cambiaría y el testigo no
valdría; por eso el certificado solo se construye con `active` vacío y el comprobador rechaza
`ORDER_WAIT_ACTIVE`.

## Enmienda P13-T10 — atasco de S1 y parada certificada

Fecha: 2026-12-12. Tarea: P13-T10a (informe `docs/tasks/P13-T10a_decision_s1_atasco.md`). Solo se añade esta
sección; el texto anterior se conserva. Origen: P13-T08b deja S1 0/20 completas en `cell` (20 `TIMEOUT` con
19 999 993 de 20 000 000 unidades) y 0/20 en `expanded` (corte de pared del driver, sin estado); hallazgos
P13-T09a-NF1 y P13-T08b-NF1. Autorización del operador del 12-dic-2026 03:30, opción (a): S1 termina con un
estado certificado por un comprobador independiente, sigue siendo S1 y no se sube `S1_WORK_BUDGET`.

**Diagnóstico medido en `main` (`06f3c5d`)** con `run_strategy(..., 'S1', work_budget=…)`, la configuración de
`run_evaluation_b.py` (`realization_key=job_sequence`) y los planes nominales congelados (sha256 de
`FROZEN_PLAN_SHA256`). Instrumentación fuera del repositorio: un envoltorio de `fms.experiments.local.route` que
registra cada búsqueda (tick, AMR, origen, destino, estado, expansiones, unidades) y evalúa el predicado
`goal_held`: el extremo de destino está a distancia ≤ suma de radios+márgenes + tolerancia de la pose de otro AMR
cuya retención estacionaria (las que construye `route_duration`) dura hasta el horizonte.

- `cell`, `delay_low`, semilla 0, 3 000 000 unidades (modo observación, sin cambiar nada): `TIMEOUT` con 2 999 993
  usadas (368,6 s de pared), 7 acciones terminadas, último evento en t=21; 30 búsquedas: 14 `FOUND` (39 unidades)
  y 16 `BUDGET_EXHAUSTED` (2 998 491 unidades, el 99,95 %; entre 13 437 y 199 024 expansiones cada una). Las 16
  fallidas tienen `goal_held` verdadero; ninguna búsqueda con `goal_held` verdadero termina `FOUND`. El recibo
  guardado de P13-T08b (misma realización, 20 M) da lo mismo a escala: 145 búsquedas, 44 `FOUND` y 101
  `BUDGET_EXHAUSTED`, parada en t=77 con 26 reconciliaciones y 0 trabajos entregados.
- Mismo caso con el atajo contrafactual (si `goal_held`, la búsqueda devuelve «no encontrada» sin expandir, 1
  unidad): termina en 2 001 unidades (6–14 s) en t=175, 52 reconciliaciones, 1 de 6 trabajos entregado, sin acción
  en curso, sin evento futuro, retención `verify_hold` válida; 336 búsquedas: 90 `FOUND`, 246 `goal_held`, 0
  fallos de otro tipo. Estado: AMR0 vacío en `sink_dock` necesita `source_dock` (para J2/J5), que ocupa AMR3 con
  J4; J4 necesita `dock_M1`, que ocupa AMR1 con J3; J3 y J1 (AMR2 en `dock_M2`) necesitan `sink_dock`, que ocupa
  AMR0. Es un ciclo de docks ocupados por AMR parados. `classify_dispatch_wait` no lo certifica (AMR0 está vacío y
  libre en custodia), así que hoy acabaría `UNKNOWN`. Las 18 realizaciones de `cell` (2 perfiles × semillas 0..8)
  terminan igual: 2 001 unidades, 246 `goal_held`, 0 fallos de otro tipo, parada entre t=175 y t=231.
- `expanded`, `delay_low`, semilla 0, 2 000 000 unidades en observación: `TIMEOUT` (532 s), 2 acciones
  terminadas, 11 búsquedas `BUDGET_EXHAUSTED` con `goal_held` (1 996 387 unidades, el 99,8 %), 0 fallos de otro
  tipo. Con el atajo, las 18 realizaciones terminan en 13 031 unidades (80–131 s de pared), 127 reconciliaciones, 1
  de 12 trabajos entregado, 1 857 `goal_held`, 0 fallos de otro tipo, parada sin acción en curso entre t=545 y
  t=671 (los 8 AMR en docks o aparcamiento, ninguno puede llegar a un dock libre que le sirva).
- Las trazas en modo observación son prefijo exacto de las del atajo (cell 14 eventos, expanded 4). Frente a los
  18 recibos de `cell` de P13-T08b, los 50 primeros eventos coinciden en los 18; la divergencia está solo en el
  último tick de la ejecución original, donde `route_duration` devolvió `None` sin buscar porque el presupuesto
  global ya se había agotado.
- `portable_cell`: 18 realizaciones con el atajo, 0 búsquedas `goal_held` (4 `FOUND` por ejecución), `FEASIBLE`
  y el mismo `run_digest` que la fila S1 de `results/p13_evaluation_b/manifest.json` en las 18.
- Prototipo del certificado (abajo) sobre los estados repetidos por `History` desde el checkpoint del recibo:
  cierra todas las piezas pendientes en 18/18 de `cell` (5/5) y 18/18 de `expanded` (11/11). Con la mutación
  «mover lejos la pose de un AMR parado» (su dock queda libre) deja de cerrar en todos los casos probados (`cell`
  0/5, `expanded` 3/11).

**Decisiones.**

- Atasco: S1 no está sin continuación cuando agota el presupuesto: gasta el 99,8–99,95 % de las unidades medidas en búsquedas de ruta hacia un dock que otro AMR parado retiene hasta el horizonte (en `cell`, 101 de 145 búsquedas del recibo de P13-T08b; cada una agota `max_states = 200 000` o el plazo), búsquedas que no pueden encontrar ruta, y se repiten en cada tick nuevo porque la caché de rutas se indexa por tick; sin ese gasto llega en 2 001 (`cell`) o 13 031 (`expanded`) unidades a una parada sin acción en curso ni evento futuro, formada por un ciclo de docks ocupados por AMR parados (cifras en el diagnóstico de arriba).
- Detección: regla determinista en dos partes, sin reloj de pared: (1) solo con `work_budget` (modo D-04 de S1), antes de llamar a `reservations.route`, `route_duration` responde «no encontrada» con estado `GOAL_HELD` y cargo de 1 unidad de trabajo si la posición del nodo extremo de destino (la de `endpoint_positions`, la misma que usa el grafo) está a distancia ≤ `r_v + r_w + tolerancia` de un tramo estacionario de otro AMR `w` de la tabla de reservas que empieza en o antes del tick y termina en el horizonte; (2) la parada sigue siendo la actual (no se puede confirmar ninguna intención, `wait` no reanuda, no quedan observaciones pendientes ni trabajos por llegar) y se clasifica así: `TIMEOUT` si el presupuesto está agotado o alguna búsqueda **del tick de parada** acabó `BUDGET_EXHAUSTED` (las de ticks anteriores ya no deciden la clasificación); si no, el certificado de custodia actual; si no lo da, el certificado `dock_wait` de abajo; si el comprobador no lo acepta, `UNKNOWN`.
- Progreso posible: la regla no declara atasco cuando hay progreso posible, y se comprobará con contraejemplos y control de mutación: (1) `GOAL_HELD` es una prueba, no una heurística: cualquier llegada en `T ∈ [t, horizonte]` exige una retención final en el destino que solapa en `T` la del otro AMR a distancia ≤ umbral, así que `route` nunca podría devolver `FOUND` (medido: 0 de 27 búsquedas `goal_held` en modo observación acaban `FOUND`) y la decisión es idéntica, solo cambia su coste; tests de P13-T10b: contraejemplos en los que el atajo NO puede actuar (retención que termina antes del horizonte, AMR a distancia mayor que el umbral, el propio AMR) y la mutación «el atajo ignora el fin de la retención» debe hacer fallar el contraejemplo; además, con presupuesto suficiente para la ejecución sin atajo, la traza con y sin atajo es idéntica en `cell` `delay_low` semilla 0 (medido arriba como prefijo exacto); (2) la parada no cambia y el certificado solo se acepta si el comprobador independiente recalcula que toda pieza pendiente está bloqueada; la mutación «la pose de un AMR parado se mueve y su dock queda libre» debe hacerlo rechazar (medido en el prototipo).
- Certificado: S1 atascado termina `DEADLOCK` solo con un certificado `dock_wait` aceptado por el comprobador nuevo `verify_dock_deadlock` sobre el checkpoint del recibo (parada certificada análoga a la de S3 en P13-T09d), o con el de custodia aceptado por `verify_custody_deadlock`; no se usa `verify_order_deadlock` porque S1 es un despacho voraz sin plan nominal fijo y sus intenciones no son acciones de ningún plan, así que el certificado no lleva plan: lleva `{kind: 'dock_wait', schema_version: 1, strategy: 'S1', tick, completed, active: [], pending_jobs, closed, alternatives, scope}`, donde los testigos son, para cada pieza pendiente y cada AMR, sus elecciones según las reglas de S1 y el nodo que bloquea cada una (la pieza que lleva a bordo un AMR, o el AMR parado cuya pose retiene el dock de destino); si el comprobador no lo acepta se publica `UNKNOWN` (o `TIMEOUT` si se agotó el presupuesto) y ni `UNKNOWN` ni `TIMEOUT` cuentan como completos; un `DEADLOCK` de S1 es de la política, nunca `INFEASIBLE` de la instancia. El recibo de S1 publica el certificado en `receipt['certificate']` (hoy la prueba de custodia solo va en `diagnostics` y `completeness.run_verdict` rechaza un `DEADLOCK` sin `certificate`).
- Comprobador: el actual no basta (`verify_order_deadlock` exige un plan y `verify_custody_deadlock` no modela la ocupación de docks); ampliación mínima, que hace CRITICAL a P13-T10b: `verify_dock_deadlock(instance, certificate, checkpoint)` en `fms.validation.order_deadlock`, sin importar ni construir el `Engine`, `fms.experiments.local` ni `fms.simulation.diagnostics`: (1) autentica y repite con `verify_hold`/`replay_prefix` (`History`), como los otros dos; (2) exige `tick` = checkpoint, nada en curso y ningún evento futuro antes del horizonte (fin de ventana o calendario, `ready` futuro de pieza o AMR, llegada `NEW_JOB` o cancelación pendiente); (3) recalcula desde el estado repetido, `checkpoint['positions']` y la geometría de la instancia las elecciones de cada pieza no terminada ni cancelada (`C_source`/`C`: cada AMR compatible, bloqueada por su pieza a bordo o, si no está ya en el dock, por el AMR parado que retiene el dock; `MOVE`: cada dock de destino, bloqueado por el AMR que lo retiene; `L`/`D`/`U`: custodia de máquina y buffers como `classify_dispatch_wait`; cualquier otra etapa: elección libre) y de cada AMR (cargado: su pieza; vacío: cada recogida `C_source`/`C` compatible, bloqueada por el AMR que retiene ese dock; un AMR vacío sin recogidas no se mueve en S1); (4) calcula el mayor conjunto cerrado y acepta solo si contiene TODAS las piezas pendientes (no vacío) y coincide con el declarado. Códigos: `CHECKPOINT_INVALID`, `HOLD_INVALID`, `DOCK_WAIT_ACTIVE`, `DOCK_WAIT_FUTURE_EVENT`, `DOCK_WAIT_OPEN` (una pieza con una elección libre), `DOCK_WAIT_CLOSED_SET_MISMATCH`, `CERTIFICATE_MALFORMED`; nunca lanza. Alcance publicado: «política S1: despacho voraz serial; un AMR solo se mueve para recoger o con su pieza; destinos retenidos por AMR parados». Rutas bloqueadas a mitad de pasillo no están modeladas: dejan la elección libre y el resultado `UNKNOWN` (en la medición no hubo ninguna).
- S1 sigue siendo S1: mismas intenciones, mismo orden voraz y mismas rutas; S1 no reoptimiza, no usa el modelo residual de S2 ni de S3 (`solve_residual`), no reasigna con CP-SAT, no desvía AMR a aparcamientos (el `STALL` de S3 no se copia) y no cambia `S1_WORK_BUDGET`; el atajo `GOAL_HELD` solo actúa con `work_budget` (sin él, p. ej. `simulate --replan`, nada cambia) y solo cambia el coste de búsquedas que no pueden tener éxito.
- portable_cell: los resultados de S1 en `portable_cell` quedan idénticos: mismo `run_digest` (hash de estado, `executable`, métricas y eventos) que las 20 filas S1 de `results/p13_evaluation_b/manifest.json`, medido 18/18 con el atajo (0 búsquedas `goal_held`); el `receipt_sha256` puede cambiar solo porque el recibo incluye la instantánea del código, y P13-T08e lo declara; cualquier otra diferencia es un fallo de P13-T10b.
- Oráculo: `tools/p13_evaluation/completeness.py` lee el recibo guardado; regla PASS por ejecución de S1: `FEASIBLE` con `verify_execution` del bundle, o `DEADLOCK` con `certificate.kind == 'dock_wait'` aceptado al volver a ejecutar `verify_dock_deadlock`, o con certificado de custodia aceptado por `verify_custody_deadlock`; el despacho por `kind` es explícito (un `kind` desconocido es FAIL); `UNKNOWN`, `TIMEOUT` y lo demás son FAIL. Mutaciones con las que debe fallar (tests de P13-T10b, probadas sobre `main` y contra la mutación antes de emitir P13-T10b): M5, el oráculo cuenta un `DEADLOCK` `dock_wait` sin volver a ejecutar el comprobador; M6, el comprobador acepta un `dock_wait` con la pose de un AMR bloqueante movida (dock libre); M7, el comprobador acepta un `dock_wait` con una acción en curso o un evento futuro; M8, el atajo `GOAL_HELD` actúa con una retención que termina antes del horizonte. M1–M4 de la Enmienda P13-T09 siguen vigentes.
- Campaña P13-T08e: repite solo S1 en `cell` y `expanded` con la misma batería (perfiles `delay_low` y `delay_high`, semillas 0..8 y repetición de la semilla 0: 40 ejecuciones), las mismas realizaciones (`realization_key=job_sequence`, mismas semillas) y los mismos planes nominales congelados, más las 20 de `portable_cell` como control de identidad de hashes, en un directorio nuevo `results/p13_evaluation_c/` sin tocar `results/p13_evaluation/` ni `results/p13_evaluation_b/`; antes de lanzar mide una ejecución piloto en `cell` y otra en `expanded` (`delay_low`, semilla 0) y estima la duración total (referencia de este diagnóstico: `cell` 6–14 s, `expanded` 80–131 s; total ≈ 45 min en serie, ≈ 12 min con 5 procesos); si no cabe holgadamente en una sesión, se pregunta al operador; una ejecución cortada por el tope de pared del driver (3600 s) no es un resultado y se publica como 'no medido'; coste declarado según AGENTS.md §13.3: 60 ejecuciones, `S1_WORK_BUDGET` = 20 000 000 unidades por ejecución, ≤ 5 procesos simultáneos, ≤ 1,5 GB por proceso, duración estimada ≈ 12 min más la puesta en marcha; S0, S2 y S3 se toman de `results/p13_evaluation_b/` sin repetirlos y la puerta se juzga con `completeness.py` sobre ambos manifiestos.
- H1: nada se ajusta para cambiar el resultado de H1 entre S1 y S3 (ni el atajo ni el certificado se eligieron mirando makespans: se dimensionan con medidas de completitud); con la medición de arriba S1 termina `DEADLOCK` sin makespan en `cell` y `expanded`, así que es previsible que H1 siga sin pares comparables (`INCONCLUSIVE`); se publica con lo que salga de P13-T08e.

**Invariantes.** INV-009: la parada no reescribe el pasado (el checkpoint es prefijo autenticado). INV-010: no hay
acción en curso en la parada y cada pieza a bordo sigue en custodia de su AMR (`verify_hold` válido en las 36
paradas medidas). INV-011: `DEADLOCK` solo con certificado aceptado; `UNKNOWN` y `TIMEOUT` no se reinterpretan.

**Tareas.** La serie queda en tres: P13-T10a (esta), P13-T10b y P13-T08e. Si la implementación no cupiera en una
tarea de ≤ 8 ficheros, o S1 siguiera sin completar tras P13-T08e, se pregunta.

| id | objetivo | tipo | riesgo | ficheros previstos | dependencias | comprobación mecánica (falla hoy, pasa con la tarea) |
|---|---|---|---|---|---|---|
| P13-T10b | S1: atajo `GOAL_HELD` con `work_budget`, clasificación de la parada por el tick de parada, certificado `dock_wait` publicado en `receipt['certificate']`, comprobador `verify_dock_deadlock` y oráculo con despacho por `kind`, con las mutaciones M5–M8 (`local.py`, `diagnostics.py`, `order_deadlock.py`, `controller.py`, `completeness.py`, dos ficheros de tests, informe) | FEATURE | CRITICAL | 8 | P13-T10a | `run_strategy` S1 sobre `cell` `delay_low` semilla 0 con `S1_WORK_BUDGET` termina `DEADLOCK` y `completeness.run_verdict` lo acepta (hoy `TIMEOUT` tras agotar las 20 M unidades); `run_suite.sh tests/unit/test_s1_dock_wait.py tests/unit/test_p13_completeness_oracle.py` sale con 0 y cada mutación M5–M8 hace fallar su caso; S1 en `portable_cell` `delay_low` semilla 0 da el `run_digest` de `results/p13_evaluation_b` |
| P13-T08e | Campaña S1 en `cell` y `expanded` (40 ejecuciones) más control `portable_cell` (20) en `results/p13_evaluation_c/` con pilotos previos, oráculo de completitud y EXPERIMENTS.md | SCIENTIFIC | HIGH | 5 | P13-T10b | `results/p13_evaluation_c/manifest.json` tiene 60 ejecuciones S1 y `completeness.py` reproduce su veredicto por ejecución (hoy el directorio no existe); `results/p13_evaluation/` y `results/p13_evaluation_b/` idénticos a `main` |

## Enmienda P17-T09e: trabajo de preparación en el reloj determinista de S1

Con `work_budget`, cada llamada a `Controller.execute` desde el despacho S1 carga antes al reloj de trabajo
`PREP_WORK_UNITS_PER_EVENT * (len(trace.events) + 1)` unidades, con `PREP_WORK_UNITS_PER_EVENT = 20`
(`src/fms/experiments/local.py`), acotado para que `budget.used` no pase del límite. Sin `work_budget` o sin
controlador no se carga nada. La regla se fijó antes de medir la campaña, a partir de la medida de P17-T09b
(871 s para unos 665 eventos; coste por acción proporcional a la longitud de la traza, ≈ 21 unidades a
5500 unidades/s). Así el TIMEOUT de S1 lo decide el reloj determinista y no la pared; la pared del runner
pasa a ser solo red de seguridad cuando P17-T06d la amplíe (no se hace aquí).
