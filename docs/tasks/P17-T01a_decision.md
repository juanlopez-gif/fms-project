# P17-T01a — ADR D-10 (resumen de decisiones)

Documento: `docs/decisions/D-10-politicas-operacion.md`. Tarea solo documental; no cambia código ni resultados.

- `pick` y `vehicle` son decisiones de política solo en S1 y en la línea base serial; en S0, S2 y S3 las toma
  el plan. `replan`: S0 nunca, S1 en cada decisión, S2 reparación local, S3 reoptimización.
- Interfaz única en `src/fms/simulation/policy_interface.py` (la crea P17-T01b): solo observaciones,
  determinista, con nombre y versión entera.
- Políticas actuales: `oldest_request` v1 y `nearest_free` v1. Reservadas: `blocking_buffer_first` y
  `earliest_completion`.
- La línea base serial observa el estado del motor con latencia 0.
- P17-T01b exige receipts y `plan_hash` idénticos antes y después.
- Orden: T01a, T01b, T02, T03, T04, T05, T06, T07, T08.

SHA-256 del ADR final (`sha256sum docs/decisions/D-10-politicas-operacion.md`):

3f11ab2f2362605c0f3759f92e940d18782072647ee1f7465b01606a0e08bca0
