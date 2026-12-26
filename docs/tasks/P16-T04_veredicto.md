# P16-T04 — Veredicto de comparación A/B e invariante COMPARISON HONESTY

## Qué se añade
- `src/fms/layout/verdict.py`: función pura `verdict(comparison) -> dict` (sin E/S, no modifica su entrada,
  determinista; ignora `timing` y `verdict`). Devuelve `verdict, sentence, ub_a, lb_a, ub_b, lb_b, delta_ticks, missing`.
- `src/fms/editor/strings.py`: `VERDICT_SENTENCES` (6 veredictos) y `MISSING_TEXT` (8 códigos), textos en inglés.
- `fms compare`: `comparison.json` pasa a schema `'2'` con `order_hash`/`model_hash` por lado (None sin
  instancia), `scope` en cada cota de un lado resuelto y la clave `verdict`; stdout añade `verdict`.
  Códigos de salida sin cambios.
- `INVARIANTS.md`: INV-014 COMPARISON HONESTY.

## Reglas
- UB de un lado: `validated is True`, `status == 'VALIDATED'`, `plan.validation_status == 'SPATIOTEMPORAL_VALIDATED'`
  y `last_delivery_ticks` entero (no bool) ≥ 0.
- LB de un lado: máximo de las cotas con `certified is True`, `status == 'BOUND'`, `lower_bound_ticks` entero ≥ 0 y
  `scope == {instance_hash: <el del lado>, objective: 'last_delivery_ticks'}`. La relajación analítica
  (`certified=False`) y cualquier cota de otro alcance se ignoran.
- `missing` (ordenada): `X_NO_VALIDATED_PLAN`, `X_NO_CERTIFIED_BOUND`, `X_BOUND_ABOVE_PLAN`, `ORDER_NOT_SAME`,
  `MODEL_NOT_SAME` (hash ausente, no str o distinto).

## Orden de decisión
1. `missing` no vacía → `NOT_COMPARABLE` (la frase dice qué falta).
2. `UB_B < LB_A` → `PROVEN_BETTER`.
3. `LB_B ≥ UB_A` → `PROVEN_NOT_BETTER` (también con `UB_B == UB_A`).
4. `UB_B < UB_A` → `BEST_KNOWN_BETTER`.
5. `UB_B == UB_A` → `BEST_KNOWN_EQUAL`.
6. En otro caso → `BEST_KNOWN_WORSE`.

`delta_ticks = UB_A − UB_B` cuando ambos UB existen. Ejemplo del plan: A = [830, 960]; B = 920 →
BEST_KNOWN_BETTER (40 ticks); B = 820 → PROVEN_BETTER.

## Resultado del oráculo
`check_t04.py`: `cases=6450 real_run_verdict=BEST_KNOWN_BETTER`, `ORACLE PASS` (corrida real de `fms compare`
en `cell_d05` moviendo M0 a (3.5, 10.0), presupuesto 1 s).
