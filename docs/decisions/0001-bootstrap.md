# ADR 0001 — Bootstrap reproducible y semántica base

Decisor: sesión coordinadora /root. Planificador: /root/planner, independiente.
Estado: decisión adoptada; implementación y aceptación pendientes de verificadores.

Se ejecuta P0-bootstrap antes de P1. Se conserva íntegra la especificación en
fms_agent_blueprint. No hay repositorio Git utilizable: .git es un directorio
protegido sin metadatos. Se usa SHA-256 de inventario completo de fuentes,
configuración, documentación y tests. state, artifacts, entornos y caches son
salidas excluidas explícitamente para evitar referencias circulares; evidencias
se enlazan al snapshot y sus archivos deben existir. No se altera .git.

Python 3.12 con entorno virtual, dependencias transitivas fijadas en
requirements.lock y backend setuptools. PYTHONPATH del anfitrión contiene ROS;
los comandos reproducibles lo eliminan para evitar dependencias externas.

Tiempo en ticks enteros y duración/release convertidas con ceil usando Decimal;
intervalos [s,e). IN reserva [s(D),e(L)), OUT [s(U),e(C)), máquina [s(L),e(U)).
Brazos usan retorno a home incluido. Fin de lote es final de descarga en salida.
Capacidad cero, multicarga y estado inicial arbitrario se rechazan explícitamente.
El perfil temporal nunca certifica ausencia de colisiones.

P0 puede usar sesiones independientes reales del anfitrión con importación de
informes verificables. Esto NO satisface automatización final: P10 exige backend
invocable por supervisor y ciclo real con corrección y recuperación. El ejecutable
Codex existe y login status informa sesión activa; todavía no prueba invocación
operativa. Ningún replay se etiquetará como revisión real.

Alternativas: modificar .git (innecesario, protegido); usar Python global
(contamina reproducibilidad); implementar todas las fases antes de revisar
(viola puertas secuenciales). Se descartan.
