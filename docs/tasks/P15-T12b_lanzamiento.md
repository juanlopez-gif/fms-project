# P15-T12b — Lanzamiento de la campaña congelada del motor final

## Lanzamiento
- Clon: `/home/iselenovo/fms_project_p15_final`, HEAD desacoplado en `5367faf68d0f119c01760149087587529f729839` (main; contiene P15-T12a, c76e96a). Árbol limpio.
- Comando exacto (cwd en el clon):
  `setsid nohup /home/iselenovo/fms_venv/bin/python tools/p15_baseline/run.py --protocol experiments/p15_final.yaml --out /home/iselenovo/fms_agent_runs/tasks/P15-T12b/p15_final --pid-file /home/iselenovo/fms_agent_runs/tasks/P15-T12b/campaign.pid > /home/iselenovo/fms_agent_runs/tasks/P15-T12b/p15_final.log 2>&1 < /dev/null &`
- PID: 443804 (`campaign.pid`). Inicio: 2026-12-25T12:46:44Z.
- Log: «72 selected runs, 0 already complete, 72 to run with 4 processes».
- Un solo lanzamiento; no hubo relanzamientos.

## Coste declarado (AGENTS.md §13.3, de `experiments/p15_final.yaml`)
- 72 ejecuciones = 8 instancias × semillas 0,1,2 × W 30/300/1800 s; `fms solve --budget-seconds W --decision both`; `wall_cap_seconds` 120/660/3660.
- 4 procesos × 1 worker; 940 MB por proceso, 3760 MB simultáneos.
- Estimado 6580 s ≈ 1,8 h → fin estimado ≈ 2026-12-25T14:36Z. Peor caso 26 640 s ≈ 7,4 h → ≈ 2026-12-25T20:10Z.

## Verificación
A las 12:50:52Z el proceso vivía con `/proc/443804/cwd` = el clon; había 44 filas `*.json` en `runs/` (estado tal cual, sin analizar).

## Detener y reanudar
Detener: matar `run.py` por su PID y los grupos de sus hijos (`P=$(cat campaign.pid); C=$(pgrep -P "$P"); kill -KILL "$P"; for c in $C; do kill -KILL -- "-$c"; done`). Relanzar el mismo comando reanuda (no repite filas completas); antes copiar el log a `p15_final.log.<n>`.

## Amenazas a la validez
a. La máquina tiene 4 CPU (nproc = 4), no 8 como dice AGENTS.md §13.3, y el protocolo usa 4 procesos: la CPU queda saturada.
b. Verificación, documentación y suite del controlador corren en paralelo y cargan CPU y memoria; la pared (`first_valid_wall_seconds`, `wall_seconds`, `within_wall_tolerance`) y las iteraciones del portafolio dentro de un presupuesto de pared pueden acusarlo. Ventana horaria: desde 2026-12-25T12:46:44Z. P15-T03b se midió en condiciones análogas (4 procesos, con otras sesiones); se discutirá en P15-T12c.
c. La campaña no publica nada hasta P15-T12c.

## Oráculo
ORACLE PASS (campaign launched: pid 443804, commit 5367faf68d0f119c01760149087587529f729839)
