# P13-T08e — Repetición de S1 tras P13-T10d y vista combinada para la puerta

Tipo SCIENTIFIC, riesgo HIGH. No se modificó `src/`, `tests/`, `instances/`, el lock, los drivers previos,
`completeness.py` ni `results/p13_evaluation*/`.

## Procedencia y comando

Commit medido `709f6ccf39c8974c3f4e5af22059dcb47950e607` (driver commiteado antes de medir; OR-Tools 9.15.6755, Python 3.12.3). Manifiesto
`results/p13_evaluation_c/manifest.json`, sha256 `03e4a7cdb90df6f2544256ac513ba76e585c63e0ce33ec81c5b1bd4d7eafdbba`, sin editar.

```sh
~/fms_venv/bin/python tools/p13_evaluation/run_evaluation_c.py --python ~/fms_venv/bin/python --out results/p13_evaluation_c --work artifacts/p13_evaluation_c --nominal-dir $HOME/fms_agent_runs/tasks/P13-T08e/nominal --jobs 6
```

**Duración real:** ≈ 6 min de pared (recibos 09:29:58 → 09:35:59 del 12-dic) con 6 procesos, frente a ≈ 8 min
estimados (prototipo del Decisor 7 min 39 s). 60 ejecuciones, 0 errores, 0 cortes del driver, cada unidad medida
una sola vez. Recibos en `~/fms_project/artifacts/p13_evaluation_c/709f6ccf39c8974c3f4e5af22059dcb47950e607/receipts/` (60 ficheros, ignorados por Git).

## Estado de S1 por instancia × perfil

| Instancia | Perfil | Estado S1 (10 ejecuciones) | Certificado | Unidades usadas (de 20 000 000) | Completas |
|---|---|---|---|---|---|
| cell | delay_low | DEADLOCK 10 | `dock_wait` (aceptado por `verify_dock_deadlock`) | 2 001 | 10/10 |
| cell | delay_high | DEADLOCK 10 | `dock_wait` | 2 001 | 10/10 |
| expanded | delay_low | DEADLOCK 10 | `dock_wait` | 13 031 | 10/10 |
| expanded | delay_high | DEADLOCK 10 | `dock_wait` | 13 031 | 10/10 |
| portable_cell | delay_low | FEASIBLE 10 | — (`verify_execution` acepta el paquete) | 110 | 10/10 |
| portable_cell | delay_high | FEASIBLE 10 | — (`verify_execution` acepta el paquete) | 110 | 10/10 |

Comparación con P13-T08b: S1 pasa de **0/20 a 20/20** completas en `cell` (antes TIMEOUT por presupuesto) y en
`expanded` (antes corte del driver a 3600 s). `portable_cell` sigue en 20/20 FEASIBLE.
Tiempo de pared S1 (mín / mediana / máx por ejecución): cell 11,1 / 15,4 / 17,8 s; expanded 90,0 / 121,0 / 147,2 s;
portable_cell 1,4 / 2,0 / 2,2 s (antes 2336–3450 s en cell y corte de 3600 s en expanded).

## completeness_combined (completos / 20)

S0/S2/S3 de P13-T08b tal cual (sha256 `bd4252a7…1f45d04`) + S1 de P13-T08e:

| Instancia | S0 | S1 | S2 | S3 |
|---|---|---|---|---|
| cell | 20/20 | 20/20 | 20/20 | 20/20 |
| expanded | 20/20 | 20/20 | 20/20 | 20/20 |
| portable_cell | 20/20 | 20/20 | 20/20 | 20/20 |

## Reproducibilidad de la semilla 0 y portable_cell

- Semilla 0, `repeat=1` frente a `repeat=2`: mismo `run_digest` en las 6 (instancia, perfil) de S1 (`reproducible.S1` = true).
- `portable_cell`: las 20 filas S1 tienen el mismo estado y `run_digest` que P13-T08b (oráculo C6, sin diferencias);
  makespan medio / mediana (repeat 1): delay_low 17,444 / 17; delay_high 24,111 / 23, idénticos a P13-T08b.

## H1

| | verdict | realizaciones | paired (comparables) | s3_better | s1_better | ties |
|---|---|---|---|---|---|---|
| P13-T08b | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |
| P13-T08e | INCONCLUSIVE | 36 | 0 | 0 | 0 | 0 |

Realizaciones 36; comparables 0; S3 mejor 0; S1 mejor 0; empates 0. **INCONCLUSIVE**: un DEADLOCK no es
ejecutable, por lo que `paired` = 0 (regla congelada: < 18). Se publica tal cual; no bloquea el cierre.

## Oráculo (`check_t08e.py`)

Salida final de las tres partes:

```
selftest: ORACLE PASS [selftest] (≈ 14 s; los FAIL impresos son los mutantes rechazados)
repro: ORACLE PASS [repro] (≈ 2 min 10 s)
main: ORACLE PASS [main]
(main también verifica C1–C9: 60 filas atadas, C6 portable_cell idéntica, C7 reproducibilidad, C8 vista combinada y H1, C9 documentos)
```

## Notas

- La vista combinada es válida porque el `repro` del oráculo reproduce el `run_digest` de P13-T08b de 4 unidades
  S0/S2/S3 con el código actual.
- Una fila con error se publicaría como «no medido»; aquí no hay ninguna (0 de 60).
