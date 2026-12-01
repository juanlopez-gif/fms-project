# Semántica física adoptada

Fuente vinculante: ../../fms_agent_blueprint/MATHEMATICAL_SPEC.md, secciones 1–11.
Este documento mapea decisiones; no sustituye ni reduce aquella especificación.

- Ticks enteros: ceil(d/Δ), ceil(release/Δ); originales conservados.
- Intervalos semiabiertos; eventos simultáneos se procesan en lote.
- Operación: D → L → proceso → U → C. Entrada C_source y salida D_sink.
- D/C reservan brazo, AMR y dock simultáneamente; L/U brazo y máquina.
- Ocupación máquina Q=[s(L),e(U)); proceso no ocupa brazo con perfil home.
- IN=[s(D),e(L)), OUT=[s(U),e(C)); capacidades finitas positivas.
- Vehículo cargado desde s(C) hasta e(D), incluyendo espera y servicio.
- Inicio descarga >= fin carga + viaje origen→destino, nunca extremos invertidos.
- Misiones consecutivas requieren viaje vacío desde destino anterior; la primera
  requiere llegada desde posición inicial. Vehículos ociosos conservan huella.
- Cmax=max(fin descarga final); movimiento secundario suma cargado+vacío.
- No incumbente implica objetivo/gap null; UNKNOWN no implica INFEASIBLE.
- TEMPORAL_RELAXATION no es ejecutable certificado. La promoción espacial exige
  checker independiente y replay de ocupaciones completas hasta horizonte común.
- Layout mueve buffers con máquinas, mantiene cantidades/capacidades y separa
  escenarios de diseño/evaluación; resultados de búsqueda no implican óptimo global.
- Toda evidencia es simulada; no se autoriza hardware físico.

La implementación por fases añadirá aquí ecuaciones → símbolos de código → tests.
Los requisitos pendientes permanecen pendientes en docs/requirements.yaml.
