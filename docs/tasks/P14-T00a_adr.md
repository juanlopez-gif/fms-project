# P14-T00a — ADR D-05: separación entre brazos (ARM SEPARATION)

- **Tipo / riesgo:** DOCUMENTATION / CRITICAL. Fecha: 2026-12-12. Base: `main` `9c66c41`.
- **Ficheros:** `docs/decisions/D-05-separacion-brazos.md` (nuevo), `INVARIANTS.md` (fila INV-013),
  este informe. No se toca `src/`, `tests/` ni `instances/`.

## Qué se decidió

- **Regla** (fijada por el contrato, registrada sin cambios): para toda pareja de brazos, incluidos
  `R_source`/`R_sink`, `math.dist(base_a, base_b) >= reach_a + reach_b + spatial_config.tolerance`, sin
  épsilon añadido; código `ARM_SEPARATION`; invariante INV-013 en estado `target (P14)`.
- **Medición:** 40 instancias cargables, 15 cumplen y 25 incumplen. La afirmación del plan de fase de que
  `instances/tiny/` cumple es falsa para 18 ficheros (R0 frente a R_source/R_sink, d = 1,53–2,52 < 3,0).
  10 ficheros de `instances/` no son instancias (planes, esperados, manifiesto, `delays.json` y una
  instancia inválida a propósito).
- **Instancias existentes:** ninguna se modifica ni se borra. Las 25 que incumplen quedan registradas
  como anteriores a la regla (registro externo por `content_hash`, sin campo nuevo de esquema), y esa marca
  no exime. La batería de P14 solo contiene instancias que cumplen. Habrá versiones nuevas `*_d05` de las
  demos, las perturbaciones y `p6_joint`. Los grupos `layout_*` y `benchmarks/` quedan fuera de la batería.
- **Oráculos:** ninguno cambia. `p6_joint` y su oráculo `(12,4)` se conservan intactos. La versión nueva
  tendrá un oráculo propio, obtenido por enumeración independiente en una tarea CRITICAL. No queda
  ninguna decisión pendiente del usuario.
- **Dónde se comprueba:** `load_instance` no rechaza las instancias que incumplen, para que las 25
  anteriores a la regla sigan cargando y los 57 ficheros de tests que las usan sigan pasando. Sí las
  rechazan `fms validate-instance` (código 2, `ARM_SEPARATION`) y el validador independiente de planes. El
  validador de planes empieza solo informando (P14-T00b) y pasa a bloquear en P14-T00j, cuando ningún test
  que exige `executable` use una instancia anterior a la regla. El módulo nuevo no importa scheduling,
  routing ni layout.
- **Líneas base:** las demos nuevas se miden con D-02 (`spatial-portfolio`). Las cifras 144/277 y las de
  P13 quedan como historia y no se mezclan con las nuevas. Los guardrails 165/285 no se tocan; las demos
  nuevas tendrán guardrails propios fijados a partir de su medición.
- **Plan:** P14-T00b (validador) → T00c (demos nuevas) → T00d (líneas base) → T00e (perturbaciones) →
  T00f (`p6_joint_d05` y su oráculo) → T00g1…n (migración de tests) → T00h (inventario) → T00j (validador
  bloqueante, INV-013 implementado) → T00k (batería comprobada).

## Salida del oráculo

```text
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P14-T00a/check_adr.py
measured: 15 compliant, 25 non-compliant instances
ORACLE PASS
```

## Lo que queda abierto

- Que las versiones `*_d05` puedan cumplir la regla manteniendo el mismo lote y el alcance a máquinas,
  buffers y muelles no está demostrado. Se comprobará en P14-T00c, T00e y T00f. Si una no es posible, esa
  instancia queda fuera de la batería y no se relaja la regla.
- Los umbrales 165/285 están en documentos (D-02, STATE, README, ARCHITECTURE). No aparecen como
  literales en `tests/`, así que P14-T00d tendrá que localizar dónde se comprueban.
- El número de tests que exigen `executable` sobre instancias anteriores a la regla está por medir
  (P14-T00h). La cifra de 57 ficheros cuenta los ficheros que citan esas instancias, no los tests que
  fallarían.
- AGENTS.md §4 dice "INV-001…INV-012". Ahora existe INV-013, pero AGENTS.md queda fuera de esta tarea.
