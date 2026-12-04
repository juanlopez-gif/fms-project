# Buzón — hablar con el controlador sin terminal (p. ej. desde el chat de Claude Code en VS Code)

El controlador trabaja solo. Este chat **no** forma parte del ciclo: sirve para consultar y dar
indicaciones. Todo pasa por ficheros en `~/fms_agent_runs/control/` (detalle genérico en
`~/fms_prompts/core/verified-agent-loop/docs/operations.md`, sección del buzón).

## Reglas para el chat
- **Solo lectura** del repositorio, `~/fms_salvage_*`, `~/fms_archive` y el NAS mientras el controlador esté
  en marcha (`~/fms_agent_runs/controller.lock` muestra su PID). No ejecutar `fms`, `pytest`, escrituras de
  Git ni borrados. El controlador ignora un `claude` interactivo (pestaña de consulta), pero no a un
  `claude -p`, `pytest`, `codex` o `fms` trabajando en el proyecto.
- Solo puede **escribir** estos ficheros:

| Fichero | Efecto |
|---|---|
| `ANSWER.md` | responde a `QUESTION.md`; se recoge en ≤20 s y se añade a `INSTRUCTIONS.md`; `STOP` detiene |
| `INSTRUCTIONS.md` | indicaciones (añadir al final, con fecha); el Decisor las lee antes de cada tarea; mandan sobre el plan de fase, no sobre los "Nunca" de AGENTS.md §11. `OVERRIDE-DEPENDENCY: <tarea>` autoriza una excepción de dependencia |
| `PAUSE` | pausa en el siguiente punto de control hasta que se borre |
| `STOP` | parada ordenada en el siguiente punto de control (la sesión en curso termina antes) |
| `KILL_SESSION` | termina ya la sesión en curso; la tarea se reanuda en el siguiente `run` |

## Dónde mirar
`~/fms_agent_runs/LAST_STATUS.txt`, `PROGRESS.md`, `control/QUESTION.md`, `tasks/<id>/` (contratos
versionados, informes, `state.json`, `ops.jsonl`), `runs/<fecha>/`, `process_metrics.csv`,
`backup_status/`; en el repo: `STATE.md`, `CHANGELOG.md`, `docs/BACKLOG.md`, `docs/phase_reports/`.

## Cómo responder a una pregunta
Explica al usuario la pregunta con el contexto de los informes de la tarea y, cuando el usuario decida,
escribe su decisión, con sus palabras, en `ANSWER.md`. No decidas por él.
