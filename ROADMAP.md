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
| P15 | Motor: mejores planes y mejores cotas | Mejorar el motor por dos vías que se miden por separado: encontrar mejores planes y demostrar su calidad. | `P15-GATE` | `docs/phases/P15_MOTOR_Y_COTAS.md` |
| P16 | Editor de célula y comparación de layouts | Abrir la célula, arrastrar una máquina y comparar el layout A con el B: cuánto se gana, qué espera cambió y si esa ventaja está demostrada. | `P16-GATE` | `docs/phases/P16_EDITOR_COMPARACION.md` |
| P17 | Políticas de operación | Saber, con cifras, si basta con operar mejor la célula actual antes de recomendar una inversión física. | `P17-GATE` | `docs/phases/P17_POLITICAS_OPERACION.md` |
| P18 | Cintas transportadoras (un enlace) | Que el planificador elija qué piezas van por cinta y cuáles por vehículo, con una cinta unidireccional entre dos estaciones, y medir qué aporta. | `P18-GATE` | `docs/phases/P18_CONVEYORS.md` |
| P19 | Diseño automático bajo presupuesto | Pasar de mover equipos a mano a elegir la mejor inversión dentro de un presupuesto y unas zonas admisibles fijadas por el usuario. | `P19-GATE` | `docs/phases/P19_DISENO_AUTOMATICO.md` |
| P20 | Fechas de entrega y prioridades de pedido | Que el FMS distinga entre dos soluciones con el mismo fin de lote cuando una entrega a tiempo todos los pedidos urgentes. | `P20-GATE` | `docs/phases/P20_FECHAS_Y_PRIORIDADES.md` |

Al cerrar `P20-GATE` el controlador se detiene. P21 o un cambio de objetivo requieren una nueva
instrucción del usuario.

## P11 por etapas

S1 SALVAR → S2 CLASIFICAR → S3 REORDENAR (`P11-T11a`…`P11-T11e`) → S4 CORREGIR (`P11-T12`…`P11-T16`)
→ S5 ARCHIVAR (`P11-S5`) → S6 ELIMINAR (`P11-S6`) → S7 VERIFICAR (`P11-GATE`). Estado actual en `STATE.md`.
