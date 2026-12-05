# P13-T01 — FMSState: estado dinámico explícito, serializable y validado

Tipo FEATURE, riesgo HIGH. Módulo nuevo `src/fms/simulation/fms_state.py`; tests en
`tests/unit/test_fms_state.py`. El motor, el replay, el controlador y la CLI no cambian; FMSState no se
integra todavía en ningún flujo (eso empieza en P13-T02).

## API

Modelos pydantic v2 que heredan de `fms.domain.schemas.StrictModel` (`extra='forbid'`, `strict=True`).

| Campo de `FMSState` | Tipo |
|---|---|
| `schema_version` | `Literal['1']` |
| `instance_hash` | `str` (`Instance.content_hash()`) |
| `time` | `int >= 0` |
| `jobs` | `dict[job_id, JobState]` |
| `operations` | `dict['<job_id>/<operation_id>', OperationState]` |
| `running` | `dict[action_id, RunningAction]` |
| `machines` / `arms` / `amrs` | `dict[id, MachineState / ArmState / AmrState]` |
| `buffers` / `docks` | `dict[id, BufferState / DockState]` |
| `transports` | `dict[mission_id, TransportState]` |
| `completed_actions` | `list[str]` |

- `FMSState.from_engine_snapshot(instance, snapshot)`: construye desde `Engine.state.export()` o un
  elemento de `SimulationTrace.snapshots`. Trabaja sobre una copia (no muta el snapshot). Rechaza con
  `ValueError` claves de snapshot distintas de las del motor, ids de piezas/vehículos/máquinas/brazos/buffers
  distintos de la instancia, snapshots mal formados (KeyError/TypeError se convierten en ValueError) y
  cualquier incoherencia que detecte el validador del modelo.
- `to_json()`: `json.dumps(model_dump(mode='json'), sort_keys=True, separators=(',', ':'))`, determinista.
- `FMSState.from_json(s)`: `model_validate_json`, con la misma validación.

## Semántica

- `JobState.status`: `COMPLETED` si y solo si el stage del motor es `DONE`; `PENDING` si el stage es
  `C_source` y la pieza sigue en `source` (ninguna acción del trabajo ha empezado: `C_source` la mueve a
  `transfer` al empezar); si no, `IN_PROGRESS`. `CANCELLED` está reservado. `next_operation_index`,
  `location` y `ready` son `index`, `location` y `ready` de la pieza.
- `OperationState.status`: `COMPLETED` si su índice < `next_operation_index` o el trabajo está COMPLETED;
  `RUNNING` si es la operación `next_operation_index` y el stage es `L`, `PROCESS` o `U` (`machine_id` =
  máquina de la pieza); si no, `PENDING` (`machine_id` = None).
- `RunningAction`: copia de cada acción activa; `planned_end` = `end` del motor.
- `MachineState`: `BUSY` (con `job_id` = propietario) si y solo si el motor tiene propietario; si está
  libre y una ventana del calendario cumple `start <= time < end`, `UNAVAILABLE`; si no, `IDLE`.
- `ArmState`: `BUSY` con `action_id` si el motor lo tiene ocupado; si no, `IDLE`.
- `AmrState`: `location`, `cargo`, `mission`, `active`, `ready` del motor.
- `BufferState`: capacidad de la instancia; `pieces` y `reservations` en el orden del motor.
- `DockState`: capacidad de la instancia; AMR cuya `location` es ese dock (orden de los vehículos del motor).
- `TransportState`: una por AMR con misión; `job_id` = carga del AMR o, si aún no la lleva (C en curso) o
  ya la soltó (D en curso), el `job_id` de su acción activa.

## Reglas de validación (model_validator, también en from_json)

Se rechaza con `ValueError`:
1. `schema_version` distinta de `'1'`, campos desconocidos, `time` negativo (tipos del modelo).
2. Operación con clave distinta de `job_id/operation_id`, de trabajo desconocido, RUNNING con trabajo no
   IN_PROGRESS o con máquina desconocida; trabajo COMPLETED con operaciones no COMPLETED; trabajo PENDING
   con operaciones no PENDING.
3. Máquina BUSY sin trabajo conocido o IDLE/UNAVAILABLE con `job_id`; brazo con estado y acción
   incoherentes o con acción que no está en `running`.
4. Buffers: piezas o reservas por encima de la capacidad, reserva de trabajo desconocido, pieza listada en
   dos sitios o listada en un buffer sin estar ubicada en él, y pieza ubicada en un buffer sin estar listada
   (INV-005).
5. Pieza en vehículo V sin que `amrs[V].cargo` sea esa pieza, y AMR con carga ubicada en otro sitio
   (INV-005); pieza en máquina/dock desconocidos o en `transfer` de una acción que no está en curso.
6. AMR en dock desconocido, `in_transit` o `active_action` de una acción que no está en `running`; dock
   con vehículos duplicados, por encima de la capacidad o distintos de los AMR ubicados en él.
7. `running`: clave distinta de `action_id`, acción también en `completed_actions`, `time` fuera de
   `[start, planned_end]`, trabajo/vehículo/máquina/operación/recurso desconocidos; acción L/PROCESS/U cuya
   máquina no está BUSY con ese trabajo o cuya operación no está RUNNING. `completed_actions` sin duplicados.
8. Transportes con clave distinta de `mission_id`, trabajo desconocido o vehículo que no lleva esa misión;
   AMR con misión sin transporte.

Límite: sin la instancia, `from_json` no puede comprobar el calendario (UNAVAILABLE) ni los parkings.

## Comandos de aceptación (salida)

```text
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T01/check_fms_state.py "$PWD"
PASS fms_state oracle

$ env PYTHONPATH="$PWD/src" ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/unit/test_fms_state.py
41 passed in 0.39s

$ ~/fms_prompts/fms/tools/run_suite.sh
1449 passed in 501.15s (0:08:21)

$ test -s docs/tasks/P13-T01_fms_state.md; echo $?
0
```
