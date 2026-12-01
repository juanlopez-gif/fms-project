# ADR 0002 — Puerta P0 y automatización final

P0 demuestra desarrollo real mediante sesiones del anfitrión y registros
estructurados del supervisor. Los comandos de prueba los ejecuta el supervisor
con argv explícito, recibo, sesión y hash del log. Los informes no se interpretan
como shell. A/B deben trabajar en sesiones nuevas y sobre el mismo snapshot.

La función de aceptación global falla de forma explícita mientras falten las
fases posteriores. Este fallo deliberado no equivale a implementar el auditor
final ni el backend invocable; ambos permanecen requisitos P10 pendientes.
El HostBackend debe informar que requiere intervención del runtime anfitrión,
no emitir una aprobación. CommandBackend es infraestructura, no prueba de una
conexión operativa. La interfaz de orchestrate en P0 inicializa/reconcilia estado;
la automatización completa se exige en P10.

Los recibos de tests sintéticos en directorios temporales prueban la máquina de
estados; no son revisiones del proyecto. Solo se incorporan al estado real los
informes recibidos de sesiones independientes efectivamente lanzadas.

Se fija presupuesto conservador de ejecución local en orchestration.yaml;
monetary_limit=0 prohíbe gasto adicional de API. Las sesiones actuales usan el
runtime ya autorizado por el usuario. La concurrencia de integración es uno;
las lecturas y revisiones pueden ejecutarse en paralelo sin editar fuentes.
