# P13-T05 — Comprobador independiente de ejecuciones perturbadas (auditoría P-18)

## Problema (P-18)

`verify_execution`, `verify_checkpoint` y `verify_hold` reconstruían la historia física con el mismo
`Engine` que la produjo (`replay_prefix`/`_extend_replay`), y el controlador verificaba sus checkpoints en
vivo con otro `Engine`. Un fallo del motor se reproducía idéntico en la verificación.

## Cambio

- **Módulo nuevo `src/fms/validation/history.py`**: `History`, un repetidor transaccional propio de la capa
  de validación, escrito desde las reglas de la instancia y el protocolo START/END. Mantiene su propio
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

Mutaciones comprobadas a mano sobre una copia de `history.py` (cada una hace fallar al menos un test):
quitar el retraso sembrado, las ventanas, la misión, el release y la etapa de la pieza. Quitar solo la
comprobación de calendario en el START sobrevive porque el cruce de ventana en `advance` también la caza.

## Resultados

- Oráculo del Decisor `check_independent_checker.py`: **ORACLE PASS**.
- `tests/unit/test_independent_history.py`: 9 passed.
- Diez oráculos de no regresión de P13 (T02c, T03a, T03b, T04a2, T04b, T04b2, T04v, T04c1, T04c2b,
  T04c3b): ORACLE PASS los diez, sobre el árbol confirmado.
- Suite completa (`run_suite.sh -q`): 1625 tests, 0 fallos, 12 min 55 s.
