# D-10 — P17: puntos de decisión de las políticas de operación e interfaz única de política

- **Estado:** decidido (P17-T01a). Fecha: 2026-12-27.
- **Alcance:** decisión documental. No cambia código, tests, instancias, herramientas, experimentos,
  resultados, esquema ni oráculos. No crea `src/fms/simulation/policy_interface.py` (lo crea P17-T01b).
- **Entradas:** `main` en `2712781` (Merge P16-GATE); plan `docs/phases/P17_POLITICAS_OPERACION.md`;
  `AGENTS.md` §4, §12 y §13; `docs/decisions/D-04-estrategias-replanificacion.md`;
  `src/fms/experiments/local.py`; `src/fms/simulation/policies.py`; `src/fms/simulation/controller.py`;
  `src/fms/simulation/strategies.py`.
- **Numeración:** D-01…D-09 están ocupados; este ADR es D-10.
- **Invariantes:** ninguno cambia. INV-009 e INV-010 (pasado inmutable, trabajo en curso) se citan solo para
  dejar escrito que ninguna política ni replanificación de P17 los relaja.

## Contexto

`AGENTS.md` §4 exige un ADR al empezar cada fase P16–P20. P17 estudia políticas de operación: qué pieza
recoger, qué vehículo enviar y cuándo replanificar. Hoy las dos primeras decisiones están incrustadas como
`sorted(...)` en dos módulos, sin nombre ni versión:

- recoger: orden de las piezas pendientes por `(ready, job_id)` en `src/fms/experiments/local.py:311`
  (estrategia S1, sobre `Controller.belief`) y en `src/fms/simulation/policies.py:79` (línea base serial,
  sobre el estado del motor);
- vehículo: orden de las opciones por `(duración del viaje en vacío, vehicle_id)` en
  `src/fms/experiments/local.py:192` y `src/fms/simulation/policies.py:31`.

Las estrategias S0–S3 se definen en D-04 y se ejecutan con `run_strategy`
(`src/fms/simulation/strategies.py`): S2 solo retemporiza y S3 retemporiza con la asignación del plan fija
(P13-T07g). La vista observada con latencia es `Controller.belief` (P13-T03).

## Decisión

1. Se fijan los puntos de decisión de cada estrategia (tabla de la sección siguiente).
2. Se define una interfaz única de política en `src/fms/simulation/policy_interface.py`: una política decide
   solo con observaciones, es determinista y tiene nombre y versión.
3. Las políticas actuales pasan a la interfaz sin cambiar ningún resultado: `oldest_request` v1 (recoger) y
   `nearest_free` v1 (vehículo). Quedan reservadas para P17-T02 y P17-T03 `blocking_buffer_first` y
   `earliest_completion`.
4. P17-T01 se divide en P17-T01a (este ADR, solo documentación) y P17-T01b (refactorización con
   equivalencia), para no mezclar documentación con funcionalidad (`AGENTS.md` §12).

## Puntos de decisión

| Decisión | S0 | S1 | S2 | S3 | Dónde se toma hoy |
|---|---|---|---|---|---|
| Qué recoger (`pick`) | plan | política | plan | plan | `src/fms/experiments/local.py:311`; `src/fms/simulation/policies.py:79` |
| Qué vehículo (`vehicle`) | plan | política | plan | plan | `src/fms/experiments/local.py:192`; `src/fms/simulation/policies.py:31` |
| Cuándo replanificar (`replan`) | nunca | en cada decisión | reparación local | reoptimización | `run_strategy` |

`pick` y `vehicle` son decisiones de política solo en S1 y en la línea base serial
(`fms.simulation.policies.dispatch`). En S0, S2 y S3 las toma el plan: S2 y S3 solo retemporizan con la
asignación del plan. Las líneas citadas se verificaron en `main` (`2712781`) antes de escribirlas.

## Interfaz de política

- Módulo: `src/fms/simulation/policy_interface.py` (lo crea P17-T01b).
- Una política tiene un nombre, una versión entera y un tipo de decisión (`pick`, `vehicle` o `replan`).
- Recibe la vista observada y los candidatos y devuelve un orden (recoger) o una elección (vehículo,
  replanificar). No recibe el `Engine`.
- Hay una sola interfaz para las tres decisiones y para todas las estrategias; no hay una por estrategia.

## Solo observaciones

- En S1 la entrada de la política es `Controller.belief` (con la latencia de P13-T03).
- La línea base serial no tiene latencia: su observación es el estado del motor con latencia 0.
- Queda prohibido leer el estado del motor desde una política en S1.
- P17-T02 lo prueba con latencia 0 y con latencia mayor que 0.

## Determinismo, nombre y versión

- Sin reloj de pared y sin azar; los empates se resuelven por identificador.
- El nombre y la versión de cada política quedan en la salida de la ejecución (lo implementa P17-T01b).
- Cambiar el comportamiento de una política exige una versión nueva; la versión anterior no se modifica.

## Cuándo replanificar

- S0 nunca replanifica; S1 decide en cada decisión; S2 hace reparación local; S3 reoptimiza.
- Disparadores: `event` (retraso por encima de un umbral) y `periodic`. Los implementa P17-T04, con el coste
  del tiempo de cálculo.
- Las realizaciones se emparejan con `realization_key=job_sequence` (D-04).
- INV-009 e INV-010 no se relajan. Un resultado es FEASIBLE solo con `verify_execution`.

## Equivalencia de la refactorización (P17-T01b)

Método: las políticas actuales (`oldest_request` v1, `nearest_free` v1) pasan a la interfaz, y `run_strategy`
(S0–S3) y `dispatch` dan receipts y `plan_hash` idénticos antes y después sobre un conjunto de casos fijado
de antemano. El conjunto incluye al menos S1 con latencia 0, S1 con latencia mayor que 0 y la línea base
serial. Solo pueden diferir los campos nuevos de nombre y versión de política. Ningún resultado cambia.

## Orden de las tareas de P17

P17-T01a, P17-T01b, P17-T02, P17-T03, P17-T04, P17-T05, P17-T06, P17-T07, P17-T08. Cualquier otro orden
vale si respeta: T01a primero; T01b antes que todas las demás; T02, T03, T04 y T05 antes de T06; T05 antes de
T07; T02 y T05 antes de T08.

## Alternativas descartadas

- Políticas que leen el estado del motor: rompen la regla de solo observaciones y hacen que la latencia de
  P13-T03 no tenga efecto en S1.
- Una interfaz por estrategia: duplica contratos y dificulta comparar la misma política bajo S0–S3.
- Políticas sin versión: un cambio de comportamiento no se vería en la salida y los resultados dejarían de
  ser reproducibles.
- Aplicar `pick` y `vehicle` dentro de S2 y S3 cambiando la asignación del plan: cambiaría S3, algo que el
  plan de P17 prohíbe para hacer cumplir una hipótesis (`AGENTS.md` §13, regla 2).

## Consecuencias

- P17-T01b puede refactorizar con una prueba de equivalencia concreta.
- P17-T02 y P17-T03 añaden las políticas reservadas sin tocar la interfaz; P17-T04 añade los disparadores.
- Ningún resultado existente cambia con este ADR.

<!-- D10-DECISIONS-BEGIN -->
```json
{
  "decision_id": "D-10",
  "plan_task": "P17-T01",
  "interface_module": "src/fms/simulation/policy_interface.py",
  "decision_kinds": ["pick", "vehicle", "replan"],
  "policy_input": "observation",
  "engine_state_access": false,
  "deterministic": true,
  "wall_clock": false,
  "randomness": false,
  "tie_break": "identifier",
  "current_policies": {
    "pick": {"name": "oldest_request", "version": 1},
    "vehicle": {"name": "nearest_free", "version": 1}
  },
  "reserved_policies": {"pick": "blocking_buffer_first", "vehicle": "earliest_completion"},
  "decision_points": {
    "pick": {"S0": "plan", "S1": "policy", "S2": "plan", "S3": "plan"},
    "vehicle": {"S0": "plan", "S1": "policy", "S2": "plan", "S3": "plan"},
    "replan": {"S0": "never", "S1": "every_decision", "S2": "local_repair", "S3": "reoptimization"}
  },
  "replan_triggers": ["event", "periodic"],
  "serial_baseline_observation": "engine_state_zero_latency",
  "equivalence_refactor_task": "P17-T01b",
  "results_change_in_refactor": false,
  "code_locations": {
    "pick": ["src/fms/experiments/local.py:311", "src/fms/simulation/policies.py:79"],
    "vehicle": ["src/fms/experiments/local.py:192", "src/fms/simulation/policies.py:31"]
  },
  "equivalence_method": "run_strategy (S0-S3) y dispatch dan receipts y plan_hash identicos antes y despues de pasar oldest_request v1 y nearest_free v1 a la interfaz, sobre casos fijados de antemano (S1 con latencia 0 y mayor que 0, y la linea base serial), salvo los campos nuevos de nombre y version.",
  "task_order": ["P17-T01a", "P17-T01b", "P17-T02", "P17-T03", "P17-T04", "P17-T05", "P17-T06", "P17-T07", "P17-T08"]
}
```
<!-- D10-DECISIONS-END -->
