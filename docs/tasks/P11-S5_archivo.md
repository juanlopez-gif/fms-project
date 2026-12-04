# P11-S5 — Archivo histórico `~/fms_archive/2026-12-02` (T17, T18, T18b)

Informe de operaciones. El archivo y sus copias **no** se versionan en Git (contienen `state.tar.zst`,
bundles y evidencia sensible); aquí solo se documentan cifras y comprobaciones.

## Origen y deduplicación (T17)

| Concepto | Valor |
|---|---|
| Originales del conjunto de origen (artifacts/, docs/requirements/, 3 instancias demo) | 90 628 |
| Contenidos únicos (SHA-256) | 37 880 |
| Contenidos con ≥2 originales (filas de DUPLICATES.tsv) | 3 642 |
| Copias descartadas por duplicadas | 52 748 |
| Tamaño del origen | 8 751 873 331 B |
| Evidencia archivada (evidence/ + audits/) | 7 951 374 589 B |
| Tamaño total de `~/fms_archive/2026-12-02` | 8 409 200 010 B |
| Líneas de MANIFEST.sha256 | 37 897 |
| Tar para el NAS `fms_archive_2026-12-02.tar` | 8 475 760 640 B, 37 898 ficheros |
| SHA-256 del tar | `be8de6c9d5eb07eada837a756322ac28b4942a59c2d5a3e4c7f99b1fc013cb64` |

Construido en `/tmp/p11s5_build.*`; oráculo, MC3 y MC4 en PASS antes del `mv` atómico a
`~/fms_archive/2026-12-02`. Bundles M/P, `git/refs`, `state/state.tar.zst` y `scripts/campaign_scripts.tgz`
copiados byte a byte desde `~/fms_salvage_2026-12-02`.

Oráculo del Decisor (`oracle_archive.py`, sha256 `1db46bc0…6cbe57`): **ORACLE PASS**; manifiesto P10
**117/117** y Alvik **20/20** verificados leyendo solo del archivo.

## Copia en el NAS (T18b)

- Label `archive`: **VERIFIED** en `/volume1/homes/juan_fms_project/20261204-044310_archive`
  (1 fichero, verificado 2026-12-04T04:49:12).
- Label `salvage`: sigue **VERIFIED** (`20261203-182816_salvage`).
- Restauración desde el NAS (MC13): `NAS_RESTORE_OK`; el tar restaurado reproduce el archivo local.

## Comprobaciones MC1–MC14

| MC | Comprobación | Resultado |
|---|---|---|
| MC1 | estructura del archivo | exit 0 |
| MC2 | copias de la salvaguarda idénticas | exit 0 |
| MC3 | MANIFEST.sha256 verifica | exit 0 |
| MC4 | MANIFEST cubre todo; sin enlaces ni especiales | exit 0 |
| MC5 | bundles verifican y se clonan; commits clave; zst/tgz íntegros | exit 0 (BUNDLES_OK) |
| MC6 | oráculo intacto | exit 0 |
| MC7 | oráculo (cobertura, hashes, PATHMAP/DUPLICATES, rutas, 117/117, 20/20) | exit 0 (ORACLE PASS) |
| MC8 | restauración de 20 ficheros al azar | exit 0 (RESTORE20_OK) |
| MC9 | raíz heredada intacta | exit 0 |
| MC10 | README con elementos obligatorios | exit 0 |
| MC11 | README documenta cada etapa | exit 0 |
| MC12 | NAS archive y salvage VERIFIED | exit 0 |
| MC13 | restauración desde el NAS | exit 0 (NAS_RESTORE_OK) |
| MC14 | ops.jsonl con T17, T18, T18b en exit 0 | exit 0 (OPS_OK) |

## Observaciones

- No hay etiquetas `post-p10/*` en los bundles; la procedencia de `evidence/post-p10/*` en README_ARCHIVE.md
  se atribuye por nombre de rama o figura como "desconocido" con motivo.
- `evidence/docs_requirements/` y `evidence/referenced_code/` no existen: todos sus contenidos ya estaban en
  `artifacts/` (primera copia en orden `LC_ALL=C`); PATHMAP.tsv los resuelve.
- Nada se borró en `~/fms_project`, `~/fms_salvage_2026-12-02` ni en el NAS.
