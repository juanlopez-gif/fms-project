# P14-T05b — Lanzamiento desacoplado de la campaña P14

## Lanzamiento
- Etiqueta anotada `p14-campaign` (no publicada) sobre el commit `c099b380c9f11e723fe2d4e8f79173a91ab7b1d3` de main.
- Clon limpio (HEAD desacoplado en la etiqueta, `status --porcelain` vacío): `/home/isecapstone/fms_project_p14_campaign`.
- Salida: `/home/isecapstone/fms_agent_runs/tasks/P14-T05b/campaign`.
- Comando exacto:

```
cd /home/isecapstone/fms_project_p14_campaign && setsid nohup sh /home/isecapstone/fms_agent_runs/tasks/P14-T05b/run_campaign.sh /home/isecapstone/fms_project_p14_campaign /home/isecapstone/fms_agent_runs/tasks/P14-T05b/campaign < /dev/null > /home/isecapstone/fms_agent_runs/tasks/P14-T05b/campaign.nohup.log 2>&1 &
```

- PID: 394677. Hora de inicio: 2026-12-17T15:01:34-05:00. Fin estimado: ≈ 2026-12-18T10:28 (-05:00), 69985 s ≈ 19,4 h.

## Coste declarado (AGENTS.md §13.3, de `experiments/p14_campaign_plan.json`)
- 4 tramos en orden: static, simulation, external_a, external_b.
- 1550 ejecuciones + 2400 simulaciones.
- Presupuesto por ejecución según el diseño: static = effective_budget por instancia (10–170 s, 8 iteraciones); simulation = 40 s, 8 iteraciones, simulate ≤ 600 s; external_a y external_b = 120 s (2 × 60 s CP-SAT).
- 1 proceso simultáneo; 1024 MB por tramo.
- Duración estimada: 4769 + 2202 + 31507 + 31507 = 69985 s ≈ 19,4 h.

## Verificación (ciclo 3, 15:05:49 -05:00, 254 s ≈ 4,2 min tras el lanzamiento a las 15:01:34)
- Proceso 394677 vivo (ELAPSED 254 s); `driver.log` registra commit = etiqueta, `porcelain []`, fms_module bajo el clon y «segment static start».
- Logs `*.solve.log` en static/logs: 51 a las 15:05:51 (la verificación del ciclo 2, hecha ≈50 s tras el lanzamiento, vio 19; no cumplía la espera de 3–10 min del contrato).

## Amenazas
- Carga de CPU concurrente durante la verificación y la documentación de esta tarea (sesiones de verificación y documentación desde las 15:01 -05:00 del 2026-12-17; carga media observada a las 15:05: 1,46): CP-SAT con límite de tiempo es sensible a ella.
- La etiqueta `p14-campaign` no está publicada (solo local): hallazgo para la puerta de fase.

## Salida del oráculo
`ORACLE PASS (campaign launched: pid 394677, tag p14-campaign at c099b380c9f11e723fe2d4e8f79173a91ab7b1d3)`
