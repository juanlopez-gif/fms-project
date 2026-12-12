# P13-T08b — Evaluación emparejada S0–S3 con planes congelados y recibos (publicada por P13-T08d)

Tipo SCIENTIFIC, riesgo HIGH. No se modificó `src/`, `tests/`, `instances/`, `requirements.lock`, el driver ni
`results/p13_evaluation/`.

## Procedencia

La medición (240 ejecuciones) la hizo **P13-T08b** en el commit `9b9ca7495ca59cd31fa12270f80821d66e3840e8`
con `tools/p13_evaluation/run_evaluation_b.py`; sus dos sesiones acabaron antes que la campaña. **P13-T08d**
publica lo medido **sin repetir ninguna ejecución**: manifiesto copiado tal cual (sha256
`bd4252a77b4dc2c093b873132d435faada1a63456d51ce0acfab89bdb1f45d04`), README de resultados, sección de
`EXPERIMENTS.md` y este informe. **P13-T08c**, del mismo contenido, se abortó sin empezar por una precondición
defectuosa del contrato (`! pgrep -f` con el nombre del driver sin corchete se encontraba a sí misma).

Recibos: `~/fms_project/artifacts/p13_evaluation_b/9b9ca7495ca59cd31fa12270f80821d66e3840e8/receipts/`
(220 ficheros, 1,1 GB, ignorados por Git; sha256 en cada fila).

## Coste real frente al declarado

| | Declarado | Real |
|---|---|---|
| Ejecuciones | 240 | 240 |
| Procesos | 6 | 6 |
| Duración | ≈ 5 h | ≈ 7 h 10 min (11-dic 17:52 EST → 12-dic 01:02 EST) |

`wall_seconds` por instancia × estrategia (20 ejecuciones; mín / mediana / máx, s):

| Instancia | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| cell | 4,6 / 6,7 / 7,4 | 2336,3 / 3131,0 / 3449,8 | 5,4 / 7,4 / 8,3 | 48,1 / 68,2 / 89,1 |
| expanded | 13,4 / 16,4 / 20,7 | 3600,1 / 3600,2 / 3600,2 (corte del driver) | 15,2 / 19,8 / 22,8 | 476,7 / 742,3 / 865,0 |
| portable_cell | 0,6 / 0,7 / 1,0 | 1,5 / 2,2 / 2,3 | 0,7 / 0,9 / 1,0 | 1,3 / 1,8 / 2,3 |

## Completitud (completos / 20) y estados

| Instancia | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| cell | DEADLOCK 20 · 20/20 | TIMEOUT 20 · 0/20 | DEADLOCK 20 · 20/20 | DEADLOCK 20 · 20/20 |
| expanded | DEADLOCK 20 · 20/20 | sin estado 20 (corte del driver) · 0/20 | DEADLOCK 20 · 20/20 | DEADLOCK 20 · 20/20 |
| portable_cell | FEASIBLE 20 · 20/20 | FEASIBLE 20 · 20/20 | FEASIBLE 20 · 20/20 | FEASIBLE 20 · 20/20 |

Con S1 incompleta en `cell` y `expanded`, el criterio de completitud de la puerta P13 **no queda cumplido**
por esta evaluación. Esto no es un fallo de esta tarea: se publica lo medido.

## Ejecuciones no completas (`complete_reason`)

- `cell` S1: 20 × `status TIMEOUT is not complete` (TIMEOUT de la estrategia, con recibo).
- `expanded` S1: 20 × `error: per-run timeout` — **corte del driver**: el tope de pared de seguridad del
  driver (3600 s) las cortó; `status` null, sin recibo, no reproducible, no medido. No son un TIMEOUT
  determinista de S1.
- Las demás 200 ejecuciones son completas (`DEADLOCK: verify_order_deadlock accepts the saved certificate` en
  S0/S2/S3 de las demos; `FEASIBLE: verify_execution accepts the saved bundle` en `portable_cell`).

## H1

Realizaciones 36; comparables 0 (`paired` = 0); S3 mejor 0; S1 mejor 0; empates 0. **INCONCLUSIVE** (regla
congelada: < 18 comparables). Igual que P13-T08.

## Hallazgo P13-T08b-NF1 — coste de S1 infravalorado

El presupuesto determinista `S1_WORK_BUDGET` (20 000 000 unidades) cuesta mucho más pared de lo previsto: en
`cell` S1 lo agota (19 999 993 usadas) en 2336–3450 s de pared (≈ 39–57 min; mediana 3131 s), y en `expanded`
no lo agota en 3600 s con 6 procesos: **corte del driver**. La campaña duró ≈ 7 h 10 min frente a ≈ 5 h
declaradas. Consecuencia: S1 0/20 completas en las dos demos y H1 sin comparables. Sin proponer arreglos: la
decisión es del usuario.

## S1: datos para la decisión (solo datos guardados)

- `cell`, 20 recibos S1 (todos `TIMEOUT`, `method` `local_dispatch`, diagnóstico «finite wall/event/route
  budget exhausted»): presupuesto determinista `used` = 19 999 993 de `limit` = 20 000 000 en las 20;
  `reconciliations` = 26 en las 20; eventos en la traza real = 52 en las 20; `elapsed` 2334,9 / 3128,7 / 3447,5 s
  (mín / mediana / máx); `wall_seconds` 2336,3 / 3131,0 / 3449,8 s. Mediana de pared `delay_low` 3112 s,
  `delay_high` 3131 s.
- `expanded`: solo que el corte llegó a 3600 s de pared (3600,12–3600,17 s) en las 20; no hay recibo ni
  trabajo consumido registrado.
- `portable_cell`: S1 completa en 1,5–2,3 s de pared (`FEASIBLE`).

## Oráculo (`check_t08b.py`)

Salida literal de los tres modos sobre el árbol de la tarea:

```text
$ check_t08b.py <árbol> main
ok   B2..B5: 240 filas atadas a su recibo, a su instancia/perfil/semilla y al plan congelado
ok   B5: completos {"cell": {"S0": "20/20", "S1": "0/20", "S2": "20/20", "S3": "20/20"}, "expanded": {"S0": "20/20", "S1": "0/20", "S2": "20/20", "S3": "20/20"}, "portable_cell": {"S0": "20/20", "S1": "20/20", "S2": "20/20", "S3": "20/20"}}
ORACLE PASS [main]
$ check_t08b.py <árbol> repro ~/fms_venv/bin/python
ORACLE PASS [repro]
$ check_t08b.py <árbol> selftest
(las líneas FAIL son los mutantes rechazados por el juez, esperado)
ORACLE PASS [selftest]
```
