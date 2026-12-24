# P15-T09b — Lanzamiento de la campaña congelada de spatial-reference

## Lanzamiento

- Clon: `/home/iselenovo/fms_project_p15_reference`, HEAD desacoplado en `11d6f5a3111cf040d38be212b34091b50f505847` (main; contiene P15-T09a `a5d7b95`), árbol limpio, sin `state/`.
- Comando exacto (cwd en el clon):

```
cd /home/iselenovo/fms_project_p15_reference && mkdir -p /home/iselenovo/fms_agent_runs/tasks/P15-T09b/p15_reference && setsid nohup /home/iselenovo/fms_venv/bin/python tools/p15_baseline/run.py --protocol experiments/p15_reference.yaml --out /home/iselenovo/fms_agent_runs/tasks/P15-T09b/p15_reference --pid-file /home/iselenovo/fms_agent_runs/tasks/P15-T09b/campaign.pid > /home/iselenovo/fms_agent_runs/tasks/P15-T09b/p15_reference.log 2>&1 < /dev/null &
```

- PID: 380484 (`/home/iselenovo/fms_agent_runs/tasks/P15-T09b/campaign.pid`).
- Inicio: 2026-12-24T22:52:04Z aprox. (primera lectura del PID a las 22:52:09Z).
- Log: «72 selected runs, 0 already complete, 72 to run with 2 processes».
- Recursos al lanzar: 142 GB libres; 11 505 MB de memoria disponible; 4 CPU.

## Coste declarado (AGENTS.md §13.3, de `experiments/p15_reference.yaml`)

- 72 ejecuciones = 8 instancias × semillas 0, 1, 2 × W 30/300/1800 s.
- routing_seconds 15/150/900; solver_seconds 7,5/75/450; wall_cap_seconds 120/660/3660.
- 2 procesos × 1 worker; tope 5120 MB por ejecución, ≤ 10 240 MB simultáneos.
- Estimado 25 560 s ≈ 7,1 h → fin estimado ≈ 2026-12-25T06:00Z.
- Peor caso 53 280 s ≈ 14,8 h → fin en el peor caso ≈ 2026-12-25T13:40Z.

## Verificación (≈4 min tras el lanzamiento, 22:56:11Z)

- Proceso vivo; `/proc/380484/cwd` = el clon.
- 28 filas `*.json` completas en `runs/` (estado tal cual, sin analizarlas; el log ya muestra varias `MEMOUT` en W=300 y varias `FEASIBLE` en W=30).

## Detener y reanudar

Detener: `P=$(cat .../campaign.pid); C=$(pgrep -P "$P"); kill -KILL "$P"; for c in $C; do kill -KILL -- "-$c"; done`.
Relanzar el mismo comando reanuda (no repite filas completas); copiar antes el log a `p15_reference.log.<n>`.

## Amenazas a la validez

(a) La máquina tiene 4 CPU (nproc = 4), no 8 como dice AGENTS.md §13.3.
(b) La verificación, la documentación y la suite del controlador corren en paralelo con la campaña y cargan CPU y memoria. La búsqueda de spatial-reference es de pared y no determinista, así que estado, makespan y cota lo acusan; la memoria libre puede bajar del tope sumado (MEMOUT es del runner por ejecución y no protege del resto de la máquina). Ventana horaria de la campaña: desde 2026-12-24T22:52Z hasta su fin. En la verificación la memoria disponible ya había bajado a 7559 MB.
(c) La campaña no publica nada hasta P15-T09c.

## Salida del oráculo

ORACLE PASS (campaign launched: pid 380484, commit 11d6f5a3111cf040d38be212b34091b50f505847)
