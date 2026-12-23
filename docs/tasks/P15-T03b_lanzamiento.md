# P15-T03b — Lanzamiento desacoplado de la línea base P15

## 1. Clon y commit

- Clon: `/home/iselenovo/fms_project_p15_baseline` (desacoplado de `~/fms_project`), `HEAD` desacoplado en
  `2f1ebb8bed9e5365c4bd5aec188803db020fd08a` (`main`; contiene P15-T03a2, `246b537`, ancestro de `main`).
- `git status --porcelain` vacío; sin `state/`.
- Salida: `/home/iselenovo/fms_agent_runs/tasks/P15-T03b/p15_baseline` (log: `…/p15_baseline.log`).

## 2. Comando exacto de lanzamiento

```sh
cd /home/iselenovo/fms_project_p15_baseline && mkdir -p /home/iselenovo/fms_agent_runs/tasks/P15-T03b/p15_baseline && setsid nohup /home/iselenovo/fms_venv/bin/python tools/p15_baseline/run.py --protocol experiments/p15_baseline.yaml --out /home/iselenovo/fms_agent_runs/tasks/P15-T03b/p15_baseline --pid-file /home/iselenovo/fms_agent_runs/tasks/P15-T03b/campaign.pid > /home/iselenovo/fms_agent_runs/tasks/P15-T03b/p15_baseline.log 2>&1 < /dev/null &
```

- PID (`campaign.pid`, escrito por `run.py`): **246538**.
- Inicio: 2026-12-23 ≈ 21:43:32 UTC.
- Log: «72 selected runs, 0 already complete, 72 to run with 4 processes».
- Verificación (≈ 21:48 UTC): proceso vivo, `/proc/246538/cwd` = el clon, 28–29 filas completas en `runs/`
  (las de presupuesto 30 s y 300 s de las primeras instancias).

## 3. Coste declarado (AGENTS.md §13.3, de `experiments/p15_baseline.yaml`)

- 72 ejecuciones = 8 instancias × semillas 0, 1, 2 × presupuestos 30/300/1800 s.
- `routing_seconds` 21/210/1260; `wall_cap_seconds` 120/660/3660.
- 4 procesos × 1 worker; 940 MB por proceso.
- Estimado 11 747 s ≈ 3,3 h (fin estimado ≈ 01:00 UTC del 2026-12-24); peor caso 26 640 s ≈ 7,4 h
  (≈ 05:10 UTC).

## 4. Detener y reanudar (copia de `docs/tasks/P15-T03a_protocolo.md` §4)

- Detener: cada `fms solve` corre en su propio grupo de procesos, así que primero se anotan los hijos:
  `P=$(cat /home/iselenovo/fms_agent_runs/tasks/P15-T03b/campaign.pid); C=$(pgrep -P "$P"); kill -KILL "$P"; for c in $C; do kill -KILL -- "-$c"; done`.
- Terminada: `! kill -0 "$(cat …/campaign.pid)"`.
- Reanudar: relanzar el mismo comando con el mismo `--out`; las filas completas no se repiten (antes, copiar el
  log a `p15_baseline.log.<n>`).
- Resultado para P15-T03c: `p15_baseline/runs.jsonl` y `manifest.json`.

## 5. Amenazas a la validez

- (a) La máquina tiene 4 CPU (`nproc` = 4; Intel Celeron N5100), no 8 como dicen AGENTS.md §13.3 y el
  protocolo: 4 procesos ocupan todos los núcleos.
- (b) La verificación, la documentación y la suite del controlador corren en paralelo y cargan la CPU: la curva
  y el primer plan son de PARED y lo acusan; el límite determinista (`budget_limit_units`) no, pero una
  ejecución puede llegar a TIMEOUT (tope de pared). Ventana de inicio: 2026-12-23 desde 21:43 UTC.
- (c) La campaña no publica nada hasta P15-T03c.

## 6. Salida del oráculo

ORACLE PASS (campaign launched: pid 246538, commit 2f1ebb8bed9e5365c4bd5aec188803db020fd08a)
