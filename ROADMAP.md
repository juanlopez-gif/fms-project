# ROADMAP

Fases del proyecto tras la auditoría del 2-dic-2026. Cada fase se cierra cuando su tarea de cierre
(`PXX-GATE`) pasa verificación, documentación, integración y publicación; la fase activa la determina
el controlador (`AGENTS.md` §0). Sin fechas comprometidas. El detalle de tareas está en `docs/phases/`.

| Fase | Nombre | Objetivo | Cierre | Plan |
|---|---|---|---|---|
| P11 | Saneamiento | Una única verdad del proyecto, recuperable y reproducible por un tercero desde un clon limpio, y un disco limpio. | `P11-GATE` | `docs/phases/P11_SANEAMIENTO.md` |
| P12 | Planificador canónico | Que el comando de demo ejecute el mejor método, con calidad acotada y resultado reproducible. | `P12-GATE` | `docs/phases/P12_SCHEDULER_CANONICO.md` |
| P13 | Ejecución simulada y replanificación | Ejecutar planes del método canónico en simulación y replanificar de verdad (congelar el pasado, preservar lo en curso, optimizar el futuro, validar). | `P13-GATE` | `docs/phases/P13_REPLANIFICACION.md` |
| P14 | Campaña científica | Resultados que resistan revisión externa y que un tercero regenere con un comando. | `P14-GATE` | `docs/phases/P14_CAMPANA_CIENTIFICA.md` |

Al cerrar `P14-GATE` el controlador se detiene. P15 o un cambio de objetivo requieren una nueva
instrucción del usuario.

## P11 por etapas

S1 SALVAR → S2 CLASIFICAR → S3 REORDENAR (`P11-T11a`…`P11-T11e`) → S4 CORREGIR (`P11-T12`…`P11-T16`)
→ S5 ARCHIVAR (`P11-S5`) → S6 ELIMINAR (`P11-S6`) → S7 VERIFICAR (`P11-GATE`). Estado actual en `STATE.md`.
