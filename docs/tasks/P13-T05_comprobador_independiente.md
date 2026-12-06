# P13-T05 — Comprobador independiente de ejecuciones perturbadas (auditoría P-18)

## Problema (P-18)

`verify_execution`, `verify_checkpoint` y `verify_hold` reconstruían la historia física con el mismo
`Engine` que la produjo (`replay_prefix`/`_extend_replay`), y el controlador verificaba sus checkpoints en
vivo con otro `Engine`. Un fallo del motor se reproducía idéntico en la verificación.

## Cambio

- **Módulo nuevo `src/fms/validation/history.py`**: `History`, un repetidor transaccional propio de la capa
  de validación, que no importa ni llama al motor (ver la nota sobre su estructura en «Limitaciones»). Mantiene su propio
  estado físico y lo exporta en el formato de snapshot de una traza (timestamp, pieces, vehicles, machines,
  arms, buffers, active, completed) sin importar el estado del motor. Interfaz: `.state` (`export()`,
  `timestamp`, `active`, `pieces`, `completed`), `.intervals`, `.trace.events`, `.trace.snapshots`,
  `.config` y `.advance(t, starts)` transaccional, que lanza `HistoryViolation` (subclase de `ValueError`,
  con `.diagnostic` {code, detail, action_id, resource_id, timestamp}). `extend(replayer, trace)` repite los
  lotes de una traza y exige que cada snapshot y cada evento coincidan; sirve para cualquier repetidor con
  esa interfaz. `finish(exempt)` comprueba el aparcamiento terminal.
- `validation/perturbations.py`: `replay_prefix` devuelve un `History` (mismas comprobaciones de identidad);
  `_extend_replay` delega en `history.extend`; `_verify_checkpoint` en vivo compara el escenario con
  `replayer.config`; `verify_hold` captura `HistoryViolation` y conserva su informe; `verify_execution`
  añade la obligación de aparcamiento terminal (`finish`). Ninguna importación del motor.
- `simulation/controller.py::_verify_live_checkpoint`: el motor de verificación en vivo es un `History`
  incremental (con `previous`, como antes). El `Engine` del mundo no cambia.
- `scheduling/replan.py::restore`: tras aceptar el checkpoint con la verificación independiente, construye
  él mismo un `Engine` nuevo y le aplica `_extend_replay` (prefijo verificado) para el controlador reanudado.

## Qué comprueba el repetidor

Reloj entero, monótono y dentro del horizonte; END omitido (MISSED_EVENT); ocupación de máquina que cruza
una ventana de calendario o que está dentro de ella; END exactamente en el end declarado; identidad de
acción no repetida; START con `start == t` y `end` dentro del horizonte; servicios de duración positiva;
duración de PROCESS y de servicios de brazo = nominal en ticks (redondeo hacia arriba) + retraso sembrado
(`expected_delay`); ventanas sembradas de indisponibilidad de máquina y AMR (START prohibido dentro);
calendario de máquina para L/PROCESS/U; etapa y orden de la pieza, release/llegada, ubicación de origen,
índice, operación y alternativa de máquina, continuidad de máquina dentro de la operación; propiedad de
máquina; reservas, capacidad y estado de buffers; brazo único conocido, permiso, alcance, obstáculos y
exclusividad; vehículo conocido, libre, disponible, clase de carga, misión, carga, posición en el dock u
origen, portador en MOVE, EMPTY_MOVE solo con su vehículo; conjunto exacto de recursos; capacidad de docks
y parking; conservación (pertenencia a buffer en ambos sentidos, carga a bordo en ambos sentidos, sin
duplicados); aparcamiento terminal al terminar.

**No comprueba**: geometría continua ni colisiones de trayectorias, el plan de producción, el ciclo de vida
del adaptador (lo hacen otros validadores del paquete) ni la realización del escenario.

**Limitación declarada (semántica 4)**: la realización del escenario (ventanas, trabajos nuevos y
cancelados, `PerturbationConfig`) se sigue importando de `fms.simulation.perturbations`, que es la
definición del escenario, no el motor.

## Tests `test_engine_fault_` (`tests/unit/test_independent_history.py`)

Cada test parte de las acciones físicas de una ejecución real sin perturbar (`mission_interleaving`,
horizonte 300), inyecta un fallo en una subclase del `Engine` (engine.py intacto) y afirma: (i) el `Engine`
real rechaza las mismas acciones, (ii) el `Engine` con el fallo produce una traza COMPLETED coherente,
(iii) `History`, con `fms.simulation.engine` y `fms.simulation.state` bloqueados, la rechaza con
`HistoryViolation`.

| Test | Fallo inyectado | Rechazo del Engine real | Rechazo del repetidor |
|---|---|---|---|
| `test_engine_fault_seeded_delay_ignored` | `actual_duration` ignora el retraso sembrado (PROCESS +2) | DURATION | DURATION |
| `test_engine_fault_unavailability_window_ignored` | `windows()` vacío; ventana de M0 en el START del PROCESS | UNAVAILABLE | UNAVAILABLE |
| `test_engine_fault_machine_calendar_ignored` | máquinas sin calendario; ventana a mitad del PROCESS | CALENDAR | CALENDAR |
| `test_engine_fault_vehicle_mission_unchecked` | no comprueba misión ni carga; misión de J1 renombrada | MISSION | MISSION |
| `test_engine_fault_piece_release_ignored` | no comprueba release; release de J1 posterior a su C_source | RELEASE | RELEASE |
| `test_engine_fault_end_before_declared_end` | emite el END de un PROCESS un tick antes de su end declarado; U adelantado | PRECONDITION | PRECONDITION (en el U) |

Además: `test_validation_does_not_import_engine` (AST, equivalente a la parte A del oráculo),
`test_valid_traces_match_snapshots_with_engine_blocked` (tres ejecuciones reales perturbadas: retrasos de
proceso y brazo; indisponibilidad de M0 y AMR0; trabajo nuevo — repetidas con el motor bloqueado: snapshots,
eventos e intervalos idénticos, `verify_execution` executable y checkpoints válidos) y
`test_history_rejects_tampered_snapshot_and_restores_state` (snapshot manipulado rechazado; lote fallido
transaccional).

### Ciclo 2: un test por comprobación (control crítico `independent_evidence`)

El Verificador del ciclo 1 quitó comprobaciones de `history.py` y 15 de ellas sobrevivían a la vez a los
tests. Se añadieron tests dirigidos; cada `test_engine_fault_` afirma además el **código y la acción** del
rechazo, de modo que si se quita la comprobación el rechazo desaparece o llega por otra con distinto
código, acción o tick.

| Test | Fallo inyectado (fallo del Engine) | Rechazo del Engine real | Rechazo del repetidor |
|---|---|---|---|
| `test_engine_fault_machine_shared_by_two_pieces` | J1 en M0; L de J1 antes del U de J0 (`MACHINE_CAPACITY` ignorado) | MACHINE_CAPACITY | MACHINE_CAPACITY (L de J1) |
| `test_engine_fault_arm_double_booked` | U de J0 y D de J1 a la vez con R0 (`ARM_BUSY` ignorado) | ARM_BUSY | ARM_BUSY |
| `test_engine_fault_arm_out_of_reach` | D de J0 con R1 (`ARM_COMPATIBILITY` ignorado); R1 tampoco tiene permiso sobre M0, así que no aísla el alcance (lo hace `test_engine_fault_arm_reach`, ciclo 3) | ARM_COMPATIBILITY | ARM_COMPATIBILITY |
| `test_engine_fault_arm_not_permitted` | R0 sin permiso sobre M0 pero al alcance | ARM_COMPATIBILITY | ARM_COMPATIBILITY |
| `test_engine_fault_two_arms_on_one_service` | dos brazos en un servicio (`ARM`, `RESOURCES` ignorados) | ARM | ARM |
| `test_engine_fault_arm_workspace_obstacle` | obstáculo en el área de R_source (`ARM_OBSTACLE` ignorado) | ARM_OBSTACLE | ARM_OBSTACLE |
| `test_engine_fault_handling_delay_ignored` | retraso sembrado de manipulación ignorado (handling +1) | DURATION | DURATION (primer C_source) |
| `test_engine_fault_service_resource_missing` | D sin su dock (`RESOURCES` ignorado) | RESOURCES | RESOURCES |
| `test_engine_fault_service_resource_duplicated` | recurso repetido en D | RESOURCES | RESOURCES |
| `test_engine_fault_empty_move_extra_resource` | EMPTY_MOVE con un dock además del vehículo | RESOURCES | RESOURCES |
| `test_engine_fault_empty_move_of_loaded_vehicle` | EMPTY_MOVE instantáneo con J1 a bordo (`VEHICLE_BUSY` ignorado) | VEHICLE_BUSY | VEHICLE_BUSY |
| `test_engine_fault_empty_move_wrong_origin` | EMPTY_MOVE desde otro dock (`POSITION` ignorado) | POSITION | POSITION |
| `test_engine_fault_loaded_move_wrong_dock` | MOVE con `origin_dock_id` distinto de la posición | POSITION | POSITION |
| `test_engine_fault_service_vehicle_off_dock` | C_source con el vehículo en otro dock | POSITION | POSITION (C_source, no el MOVE) |
| `test_engine_fault_vehicle_still_moving` | C_source mientras el EMPTY_MOVE sigue activo | VEHICLE_BUSY | VEHICLE_BUSY |
| `test_engine_fault_piece_origin_mismatch` | C_source con origen falso (`PIECE_LOCATION` ignorado) | PIECE_LOCATION | PIECE_LOCATION |
| `test_engine_fault_service_destination_mismatch` | D_sink con destino falso | PIECE_LOCATION | PIECE_LOCATION |
| `test_engine_fault_loaded_move_destination` | MOVE que deja la pieza en el dock (`PIECE_LOCATION`, `CONSERVATION` ignorados) | PIECE_LOCATION | PIECE_LOCATION |
| `test_engine_fault_process_destination` | PROCESS con destino M1 | PIECE_LOCATION | PIECE_LOCATION |
| `test_engine_fault_operation_id_mismatch` | D de J0 con la operación de J1 (`OPERATION` ignorado) | OPERATION | OPERATION |
| `test_engine_fault_machine_on_transport_step` | MOVE con `machine_id` (`ACTION_LINK` ignorado) | ACTION_LINK | ACTION_LINK |
| `test_engine_fault_mission_on_machine_step` | L con `mission_id` | ACTION_LINK | ACTION_LINK |
| `test_engine_fault_load_class_not_carried` | clase de carga de J0 no admitida por AMR0 | LOAD_COMPATIBILITY | LOAD_COMPATIBILITY |
| `test_engine_fault_buffer_over_capacity` | J1 en M0; D de J1 en IN_M0 con J0 aún dentro (`BUFFER_CAPACITY` ignorado) | BUFFER_CAPACITY | BUFFER_CAPACITY (D de J1) |
| `test_engine_fault_calendar_window_at_a_batch` | máquinas sin calendario; ventana en un lote con M0 ocupada sin acción | CALENDAR | CALENDAR (en ese lote) |
| `test_engine_fault_terminal_parking_missed` | sin el último EMPTY_MOVE (`TERMINAL_PARKING` ignorado) | TERMINAL_PARKING | TERMINAL_PARKING (`finish`) |
| `test_engine_fault_parking_capacity` | segundo AMR aparca en park0 ocupado (`LOCATION_CAPACITY` ignorado) | LOCATION_CAPACITY | LOCATION_CAPACITY |

`test_engine_fault_machine_calendar_ignored` afirma ahora también la acción (el PROCESS), para que dependa
de la comprobación de calendario en el START. Tests directos de `History` (lotes que un `Engine` no emite):
`test_history_rejects_malformed_batches` (ACTION_TYPE, TIME, CLOCK, MISSED_EVENT, ACTION_ID,
VEHICLE_CAPACITY y transaccionalidad con un START válido y otro inválido en el mismo lote),
`test_history_rejects_move_of_another_vehicle` (CARGO), `test_history_rejects_tampered_trace_records`
(START duplicado, ticks no enteros, eventos reescritos, prefijo reescrito),
`test_history_rejects_machine_not_an_alternative` (OPERATION; el Engine no puede producir esa traza),
`test_history_rejects_calendar_window_crossed_between_batches` (ventana sin lote dentro) y
`test_history_rejects_machine_changed_within_operation` (MACHINE_LINK).

**Mutación** (guion `mut.py` del Verificador del ciclo 1, 57 mutantes de una comprobación cada uno, más su
mutante múltiple de 15 comprobaciones): con `tests/unit/test_independent_history.py` mueren **55 de 58**,
incluido el múltiple. Sobreviven tres comprobaciones defensivas que ningún estado alcanzable del repetidor
puede disparar:
- `BUFFER_STATE` (pieza o reserva ausente en L/C): la etapa L/C solo se alcanza tras el D/U al buffer de la
  misma máquina (destino y continuidad comprobados), que añade pieza y reserva;
- `BUFFER_CAPACITY` en la conservación: las reservas solo crecen en el START de D/U, que ya comprueba la
  capacidad;
- servicio de duración cero: `service_duration` es positivo en el esquema, así que la comprobación de
  duración del servicio o del PROCESS rechaza lo mismo con el mismo código y la misma acción.

### Ciclo 3: comprobaciones que el ciclo 2 dejaba sin proteger

El Verificador del ciclo 2 quitó de `history.py` cinco comprobaciones de la semántica 1 con el oráculo y la
suite en verde (ninguna instancia de los tests tenía un segundo AMR en un dock, un brazo con permiso pero
fuera de alcance, `availability` > 0 ni duraciones no enteras). Cinco tests nuevos, mismo esquema
(Engine real rechaza, Engine con la regla ignorada da traza completa y coherente, repetidor la rechaza con el
mismo código):

| Test | Fallo inyectado en el Engine | Rechazo del Engine real | Rechazo del repetidor |
|---|---|---|---|
| `test_engine_fault_dock_capacity` | AMRX espera en dock_M1 cuando llega AMR0 con J1 (`LOCATION_CAPACITY` ignorado) | LOCATION_CAPACITY | LOCATION_CAPACITY |
| `test_engine_fault_arm_reach` | R0 con permiso sobre M0 y `reach` 0,9 (docks fuera de alcance) | ARM_COMPATIBILITY | ARM_COMPATIBILITY (D de J0) |
| `test_engine_fault_vehicle_not_yet_available` | AMR0 con `availability` 5 y C_source en t=0 (`VEHICLE_BUSY`, `POSITION` ignorados) | VEHICLE_BUSY | VEHICLE_BUSY (primer C_source) |
| `test_engine_fault_empty_move_before_availability` | AMRX con `availability` 50 se mueve en t=1 (`POSITION` ignorado) | POSITION | POSITION (ese EMPTY_MOVE) |
| `test_engine_fault_duration_rounded_down` | duraciones x,5 y cada PROCESS un tick más corto (`DURATION` ignorado) | DURATION | DURATION (primer PROCESS) |

Mutación comprobada en un worktree temporal, sustituyendo `history.py` y devolviéndolo después: el mutante
cuádruple del Verificador (`quad_mutant.diff`: capacidad solo de parking, sin alcance, sin `ready` en
VEHICLE_BUSY ni en POSITION) hace fallar los cuatro primeros tests; cada una de sus cuatro mutaciones por
separado hace fallar exactamente su test; `to_ticks` con suelo en lugar de techo hace fallar
`test_engine_fault_duration_rounded_down`. `history.py` no cambia en este ciclo.

## Limitaciones

- La realización del escenario se importa de `fms.simulation.perturbations` (semántica 4, arriba).
- Estructura: el repetidor sigue de cerca el orden de comprobaciones del `Engine` (hallazgo V-NF2 del
  Verificador del ciclo 1). Protege de errores de implementación del motor (los tests de fallo inyectado lo
  demuestran), no de una omisión de diseño común a ambos: por ejemplo, ninguno comprueba la duración de
  MOVE/EMPTY_MOVE (P-14).

## Resultados

- Oráculo del Decisor `check_independent_checker.py`: **ORACLE PASS**.
- `tests/unit/test_independent_history.py`: 47 passed (ciclo 3).
- Diez oráculos de no regresión de P13 (T02c, T03a, T03b, T04a2, T04b, T04b2, T04v, T04c1, T04c2b,
  T04c3b): ORACLE PASS los diez, sobre el árbol confirmado.
- Suite completa (`run_suite.sh -q -p no:cacheprovider`) sobre el commit de los tests del ciclo 3 (d355021): 1663 tests, 0 fallos, rc 0.
- Oráculo del Decisor y diez oráculos de P13 repetidos sobre d355021 confirmado: ORACLE PASS los once.
