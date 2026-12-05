# P13-T03a — Información realista (1/2): decisiones desde observaciones con latencia

Ámbito: solo el modo residual con controlador (`fms simulate --instance I --perturbations C --replan --out O`,
sin `--plan`). El despachador sin controlador (`controller=None`), el replay nominal y la ejecución de un
plan (`--plan` con `--perturbations`, P13-T02c) no cambian.

## Semántica

**Creencia del controlador** (`Controller.belief()`, `src/fms/simulation/controller.py`). El despachador
(`src/fms/experiments/local.py::dispatch`, rama `controller is not None`) enumera candidatos (pieza, etapa,
ubicación, vehículo libre, carga, brazo, máquina, buffer, dock) sobre un estado observado, no sobre
`e.state`:

- base: el estado físico de la última observación entregada (`SimulatedVision.latest()`, con
  `received_at <= ahora`), o el estado inicial de la instancia si todavía no hay ninguna;
- más lo que el controlador sabe sin observar: sus propias órdenes (registro de `SimulatedHardware`) y el
  efecto inmediato de las acciones de duración 0 que él mismo ha ejecutado después de esa captura (se
  reaplican sobre la base con las reglas de transición del motor);
- si alguna orden propia de duración positiva que llegó a arrancar no figura como terminada en la base, la
  terminación aún no se conoce: la creencia es `None` y no se puede decidir;
- el reloj de la creencia es el instante actual.

El motor (`Engine`) sigue siendo el mundo físico y valida cada paso: una orden que rechaza no es una
decisión aceptada.

**Captura.** Además de la captura del punto medio de cada acción, el controlador captura una observación en
el instante de fin de cada acción de duración positiva, después de procesar sus terminaciones y antes de
emitir órdenes nuevas (en `Controller.execute` tras `_settle_command`, y en `finish_active` al drenar una
acción reanudada). Como mucho una captura por tick (`capture()` ignora un segundo intento en el mismo
tick). Cada observación es un snapshot histórico del motor (`captured_at` = su timestamp) y
`received_at = captured_at + draw(config,'observation',observation_id)`, como exigen `check_observations` y
`check_observed_poses`; el validador no cambia.

**Espera.** Si la creencia no permite ninguna decisión, el despachador avanza el reloj del motor sin
acciones nuevas hasta el siguiente instante relevante (entrega de una observación pendiente, pieza o
vehículo disponible, fin de una ventana de calendario), entrega las observaciones que tocan y vuelve a
decidir. Esperar no es un fallo. El estacionamiento terminal (`EMPTY_MOVE` final) también espera a observar
la última descarga. Si ninguna observación puede llegar antes del horizonte, la ejecución termina
`UNKNOWN` (nunca se lee como infactible).

## Impacto en portable_cell (`instances/perturbations/portable_cell.json`)

| Escenario | Antes (main 75a83d9) | Después |
|---|---|---|
| latencia constante 0, seed 1 | makespan 12; órdenes en t=0,1,3,4,5,7,8,9,11 | makespan 12; órdenes idénticas |
| latencia constante 8, seed 1 | makespan 12; órdenes idénticas a latencia 0 | makespan 76; órdenes en t=0,9,19,28,37,47,56,65,75 |
| `delays.json` (seed 17, latencia uniforme 0..8, retrasos, lost_ack, duplicate_submit) | makespan 21 | makespan 51 |

Con latencia 8 cada orden espera los 8 ticks que tarda en llegar la observación de la terminación de su
predecesora; la secuencia de órdenes (tipo, trabajo, vehículo) es la misma, cambian los instantes.

Valor esperado cambiado: `tests/adversarial/test_perturbation_contract.py` (p6_joint con horizonte 80,
latencia uniforme 0..2): makespan 20 → 26, por la espera a las observaciones. No se ha eliminado ni relajado
ninguna aserción de seguridad o validez.

## Qué queda para P13-T03b

Duraciones reveladas solo al completar: admitir con la duración nominal y eliminar el ensayo con la
duración real (`Controller.prepare` y el `trial` de `Controller.execute` siguen usando la duración real
sembrada). Tampoco cambia aquí la ejecución de un plan: la detección de desviaciones desde observaciones
llega con las estrategias (P13-T07).

## Comandos de aceptación (salida)

```text
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T03a/check_observation_basis.py "$PWD"
ORACLE PASS

$ env PYTHONPATH="$PWD/src" ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_observation_basis.py
10 passed

$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T02c/check_plan_execution.py "$PWD"
ORACLE PASS

$ env PYTHONPATH="$PWD/src" ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_perturbations.py tests/integration/test_audit_simulation.py tests/adversarial/test_perturbation_contract.py tests/integration/test_plan_execution.py
247 passed
```

La suite completa (`~/fms_prompts/fms/tools/run_suite.sh`) no había terminado al cerrar la sesión del
Implementador; su resultado lo registra el Verificador.
