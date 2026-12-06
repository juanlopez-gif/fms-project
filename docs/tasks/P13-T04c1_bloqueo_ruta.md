# P13-T04c1 — Perturbación PATH_BLOCKED (bloqueo sembrado de una región)

Tipo FEATURE, riesgo CRITICAL (toca `verify_execution`). Invariantes afectados: INV-006, INV-007, INV-008.

## Semántica

1. **Configuración.** `PerturbationConfig.path_blocked`: lista de
   `{center: [x, y], radius: r > 0, start: Delay, duration: Delay (mínimo >= 1)}`; claves extra rechazadas.
   Sin bloqueos (lista vacía o ausente) la clave se omite del volcado: el volcado y el hash de configuración
   son los históricos.
2. **Realización.** `fms.simulation.perturbations.realize_path_blocks(config)` devuelve, en orden de
   configuración, `{kind: "PATH_BLOCKED", index, center, radius, start, end = start + duración}`. Las claves de
   sorteo `seed:PATH_BLOCKED:index:{start,duration}` son disjuntas de las demás categorías: ningún sorteo
   existente cambia.
3. **Mundo.** Un bloqueo realizado `[start, end)` prohíbe **arrancar** en un tick `t` con `start <= t < end`
   un movimiento (MOVE o EMPTY_MOVE) cuya trayectoria realizada (todos sus segmentos, incluida la retención en
   el origen de TRANSPORT_DELAY, como rectas de `start_position` a `end_position`) pase a distancia
   `<= radius` (+1e-9) del centro (`blocking`). El rechazo lo hace `Controller.execute` con
   `Violation('PATH_BLOCKED', …)` antes de cualquier efecto físico o de adaptador. **No expropiativo**: un
   movimiento arrancado antes de `start` continúa. El despachador no lee los bloqueos: recibe el rechazo,
   espera, y `Controller.resume_world` avanza el mundo al fin del bloqueo activo y captura allí una
   observación (igual que las ventanas de P13-T04a2). Con latencia 0 el movimiento arranca exactamente en `end`.
4. **Geometría.** Un centro fuera de `[0, width] x [0, height]` de la instancia es un error de configuración
   en la construcción del `Controller`: `fms simulate` sale con 2 y no escribe `report.json`.
5. **Validador.** `fms.validation.perturbations.verify_execution` declara no executable un bundle en el que un
   evento START de MOVE/EMPTY_MOVE viola (3) respecto a los bloqueos realizados de `bundle["config"]`,
   usando los segmentos de `plan["trajectories"]` enlazados con esa acción (`action_id` igual al de la acción;
   para EMPTY_MOVE también `timeline/<id>`, el enlace que usa el despachador). Un bloqueo que no corta ningún
   arranque no cambia el veredicto; sin `path_blocked` la comprobación no se ejecuta.

## Decisiones

- La prueba geométrica (`blocking`) es una única función de `simulation/perturbations.py`, compartida por el
  mundo y el validador; el oráculo independiente del Decisor la recalcula por su cuenta.
- `experiments/local.py` no se ha tocado: el bucle de espera ya llama a `resume_world`, que ahora incluye
  los fines de bloqueo activos.
- Tras un rechazo el despachador re-enumera intenciones, de modo que los identificadores `policy/N` de las
  acciones posteriores cambian respecto de la ejecución sin bloqueo (los tests comparan por orden y tiempo).

## Limitaciones

- No expropiativo: no se interrumpe un movimiento en curso ni se modelan bloqueos que aparecen a mitad de ruta.
- Sin reencaminar ni replanificar: el movimiento espera al fin del bloqueo con la misma ruta (P13-T07).
- El bloqueo se evalúa solo en el tick de arranque; no se comprueba la posición del vehículo durante el bloqueo.
- **Con `--plan`** (`plan_execution.py`, fuera del alcance) el mundo no aplica los bloqueos al arrancar; un
  plan cuyo movimiento arranca a través de un bloqueo activo termina con `verify_execution` no executable
  (diagnóstico `PATH_BLOCKED`) en lugar de esperar.
- El movimiento final a aparcamiento terminal del despachador residual no espera ante un rechazo (igual que
  con las ventanas): si un bloqueo lo corta, la ejecución termina `UNKNOWN`.
- Mutante "ignorar la retención de TRANSPORT_DELAY": es equivalente, porque la retención está en el punto de
  origen, que ya es el extremo inicial del primer segmento de la ruta.

## Evidencias

- `tests/integration/test_path_blocked.py`: esquema y rechazos, realización determinista, volcado histórico,
  bloqueo respetado con reanudación exacta (latencia 0) y prefijo idéntico, no expropiativo, bloqueos
  inocuos con traza idéntica, latencia 8, combinación con TRANSPORT_DELAY, rechazo de EMPTY_MOVE sin efecto de
  adaptador, determinismo, reanudación desde checkpoints, validador (rechaza bundles reconstruidos con
  resúmenes de checkpoint recalculados, acepta el control y bloqueos inocuos/no expropiativos), CLI con
  centro fuera -> salida 2 sin `report.json`.
- Con `--plan` sobre `instances/demo/cell.yaml`, un bloqueo en el origen del primer EMPTY_MOVE al arrancar da
  `executable: false` con `PATH_BLOCKED: timeline:0` (test `test_plan_execution_through_a_block_is_not_executable`).
- Oráculo del Decisor `check_path_blocked.py`: ORACLE PASS sobre la rama.
