# P11-S5b — Suplemento del archivo histórico `~/fms_archive/2026-12-02-supplement`

Informe de operaciones. El suplemento y su copia NAS **no** se versionan en Git (contienen
`state/events.jsonl` de los worktrees antiguos: evidencia **sensible**); aquí solo se documentan cifras y
comprobaciones.

## Causa

P11-S5 construyó `~/fms_archive/2026-12-02` excluyendo las rutas `worktree/` de `artifacts/`; sus ficheros
ignorados por Git tampoco están en los bundles M/P. P11-S6 borrará esos worktrees, así que 6 507 ficheros
no regenerables de `~/fms_project` se habrían perdido. Este suplemento los guarda por contenido (SHA-256)
sin tocar el archivo principal.

## Cifras

| Concepto | Valor |
|---|---|
| Ficheros regulares barridos en `~/fms_project` (regla fija del oráculo) | 100 424 |
| Ficheros no cubiertos por el archivo principal (filas de PATHMAP.tsv) | 6 507 |
| Bytes de esos ficheros | 1 934 725 645 B |
| Contenidos únicos en `files/` | 5 000 |
| Bytes de `files/` | 1 653 837 420 B |
| Enlaces simbólicos del barrido (SYMLINKS.tsv) | 2 248 |
| Líneas de MANIFEST.sha256 | 5 003 |
| Tar para el NAS `fms_archive_2026-12-02-supplement.tar` | 1 660 385 280 B |
| SHA-256 del tar | `9343cf1fc8b9e453353f605358d7648b72a35fc961aa355719103c95e314eaac` |

Desglose de no cubiertos (coincide con la línea base del Decisor): 5 941 en
`artifacts/parallel_planner_upgrade/worktree/`, 498 en `artifacts/mission_certification/worktree/`, 64 en
`artifacts/p10/b2/tmp_p10/`, 3 en `artifacts/fms_optimization/worktree/` y 1 `.claude/scheduled_tasks.lock`.

Construido en `/tmp/p11s5b_build.*`; el oráculo del Decisor (`oracle_supplement.py`, sha256
`94386d44…ec07`) dio **ORACLE PASS** sobre el directorio temporal antes del `test ! -e $S && mv` a
`~/fms_archive/2026-12-02-supplement`.

## Copia en el NAS

- Label `archive_supplement`: **VERIFIED** en `/volume1/homes/juan_fms_project/20261204-053635_archive_supplement`
  (1 fichero, verificado 2026-12-04T05:37:33).
- Restauración desde el NAS a un `mktemp -d` nuevo: el SHA-256 del tar restaurado coincide con el local y
  `sha256sum -c --strict` del MANIFEST extraído da exit 0.
- Labels `archive` (`20261204-044310_archive`) y `salvage` (`20261203-182816_salvage`) siguen **VERIFIED**.

## Comprobaciones MC1–MC10

| MC | Comprobación | Resultado |
|---|---|---|
| MC1 | estructura del suplemento | exit 0 |
| MC2 | MANIFEST del suplemento verifica | exit 0 |
| MC3 | oráculo, línea base y check_ops intactos | exit 0 |
| MC4 | oráculo (`barrido=100424 enlaces=2248 linea_base=6507 suplemento=5003`) | exit 0 (ORACLE PASS) |
| MC5 | archivo principal sigue verificando su MANIFEST | exit 0 |
| MC6 | sin enlaces ni ficheros especiales en el suplemento | exit 0 |
| MC7 | NAS `archive_supplement`, `archive` y `salvage` VERIFIED | exit 0 |
| MC8 | `state/` de la raíz heredada sin cambios desde la salvaguarda | exit 0 |
| MC9 | ops.jsonl con S5b-build, S5b-check y S5b-nas en exit 0 | exit 0 (OPS_OK) |
| MC10 | README_SUPPLEMENT con elementos obligatorios | exit 0 |

## Observaciones

- Nada se borró ni modificó en `~/fms_project`, `~/fms_archive/2026-12-02`, `~/fms_salvage_2026-12-02` ni en
  el NAS. Solo se eliminaron los temporales propios `/tmp/p11s5b_build.*`, `/tmp/p11s5b_tar.*` y los de la
  prueba de restauración.
- `.claude/scheduled_tasks.lock` está en el suplemento con su contenido del 2026-12-04; si cambia antes de
  S6, el oráculo dará O3/O4 por esa ruta (condición de parada prevista en el contrato).
