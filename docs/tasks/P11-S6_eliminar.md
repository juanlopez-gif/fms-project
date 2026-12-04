# P11-S6 — ELIMINAR (T19 plan en seco + T20 borrado por lotes)

Fecha: 2026-12-04. Registro de operaciones: `~/fms_agent_runs/tasks/P11-S6/ops.jsonl` (S6-pre, S6-plan,
S6-B1…S6-B6, todos con exit 0). Resultado: la raíz heredada quedó reducida a un residuo de 2 276 066 B en
`~/fms_project_legacy_2026-12-02` y `~/fms_project` es ahora el repo canónico (antes `~/fms_canonical`).

## S6-pre (antes de borrar nada) — PASS

- `oracle_supplement.py` (P11-S5b): `barrido=100424 enlaces=2248 linea_base=6507 suplemento=5003` → ORACLE PASS.
- `start_fms.sh backup verify` (relee el NAS): salvage, archive y archive_supplement → VERIFIED.
- `sha256sum -c --strict` de `SHA256SUMS` (salvage) y `MANIFEST.sha256` (archivo y suplemento): OK.
- Bundles M y P verifican en un repo temporal vacío; `ls-remote`: main, candidata, 7 etiquetas y 17 `legacy/*`.
- `find state -newer state.tar.zst`: vacío.

## Plan en seco (T19)

- Fichero: `docs/inventory/DELETE_PLAN.tsv` (cabecera `path\tbytes\tclass\tbatch`, 839 filas, rutas absolutas).
- Origen: `docs/inventory/INVENTORY_2026-12-02.csv` contrastado con el disco real el 2026-12-04
  (worktrees reales de M y P con `git worktree list`, venvs por nombre `.venv*` o `pyvenv.cfg`).
- Método de `bytes`: cada entrada de `~/fms_project` se asigna a UNA fila (la del lote más bajo que la
  cubre; a igual lote, la unidad más profunda) y se suma su tamaño aparente como `du -sb` (coreutils 9:
  directorios 0 B, enlaces duros una vez). Las filas no se solapan: la suma de las filas de la raíz
  coincide con `du -sb ~/fms_project` = 45 725 086 793 B.
- Cachés dispersas (`__pycache__`, `.pytest_cache`, …) agregadas en filas `<dir>/**/<caché>` por directorio
  de primer nivel (se borraron en todo el árbol, también dentro de los worktrees, donde están ignoradas).
- `~/fms_project_audit_2_12_2026.zip`: no existe (comprobado el 2026-12-04 en el plan y en B2); no figura en el plan.

| Lote | Contenido | Filas | Bytes (plan) |
|---|---|---:|---:|
| 1 | venvs (raíz y `artifacts/`, fuera de worktrees), wheels, `pytest_tmp*`, cachés | 547 | 23 361 274 508 |
| 2 | `build/`, `*.egg-info`, `state/.checkpoint-*` | 22 | 10 565 094 |
| 3 | worktrees de M (54) y P (4) | 58 | 815 213 126 |
| 4 | evidencia de `artifacts/` (salvo M y P) y `state/` | 207 | 19 347 653 648 |
| 5 | repos M y P y `artifacts/` | 3 | 2 188 104 351 |
| **1–5** | **total del plan (a borrar)** | **837** | **45 722 810 727** |
| 6 | renombrado: residuo `~/fms_project` → `~/fms_project_legacy_2026-12-02` (2 276 066 B) y `~/fms_canonical` → `~/fms_project` (14 013 923 B) | 2 | 16 289 989 |

## Borrado por lotes (T20): `du -sb` de la raíz heredada tras cada lote

| Paso | du_bytes_after | Liberado en el lote | Plan del lote |
|---|---:|---:|---:|
| inicial | 45 725 086 793 | — | — |
| S6-B1 | 22 363 812 285 | 23 361 274 508 | 23 361 274 508 |
| S6-B2 | 22 353 247 191 | 10 565 094 | 10 565 094 |
| S6-B3 | 21 536 354 884 | 816 892 307 | 815 213 126 |
| S6-B4 | 2 188 701 236 | 19 347 653 648 | 19 347 653 648 |
| S6-B5 | 2 276 066 | 2 186 425 170 | 2 188 104 351 |
| S6-B6 | 2 276 066 (ya como `~/fms_project_legacy_2026-12-02`) | — | — |

- **Espacio liberado** (du inicial − du final) = 45 725 086 793 − 2 276 066 = **45 722 810 727 B** (42,58 GiB),
  idéntico al total del plan de los lotes 1–5. B3 liberó 1 679 181 B más y B5 los mismos menos que el plan, porque
  `git worktree remove` borra también `.git/worktrees/<nombre>` dentro de los repos M y P (contados en B5).
- `df` (bytes del sistema de ficheros `/`): antes 161 138 089 984 usados / 75 890 724 864 libres; después
  113 326 841 856 usados / 123 701 972 992 libres → 47 811 248 128 B menos ocupados (bloques de disco).
- Worktrees retirados: 58 (54 de M y 4 de P), todos con `status --porcelain` vacío, con
  `git worktree remove` sin `--force`; `worktree prune` y `worktree list` = 1 en M y en P antes de B5.
- B5: justo antes, bundles verificados de nuevo en repo temporal, las 23 refs locales de M y las 6 de P
  contenidas en su bundle, y `ls-remote` correcto. Tras `rm -r` de M y P, `artifacts/` quedó vacío y se
  retiró; ningún `.git` queda bajo la raíz heredada.
- B6: `~/fms_project_legacy_2026-12-02` no existía; `~/fms_canonical` tenía un worktree, en `main` y limpio.
  `mv` doble, `worktree prune` y `status --porcelain` vacío.

## Estado final

- `~/fms_project`: repo canónico (14 026 907 B), sin `state/` ni `artifacts/`, un worktree.
- `~/fms_project_legacy_2026-12-02`: 2 276 066 B (código y documentos heredados ya presentes en el canónico,
  `.claude/`, `fms_agent_blueprint/`, `prompts/`); sin `state/`, `.git`, venvs, `__pycache__`, wheels,
  `*.egg-info` ni `build/`. Lo retira P12-T00.
- `~/fms_canonical` ya no existe. `check_post.py` → POST PASS; `check_ops.py` → OPS PASS.

## Incidencias

1. Primer intento de B4 detenido sin borrar nada: la comprobación `find ~/fms_project/state -newer
   state.tar.zst` devolvió el propio directorio `state/`, cuya mtime cambió (06:18:12) al borrar los
   `.checkpoint-*` en B2. Ningún fichero de `state/` era más nuevo (`-mindepth 1` vacío); se repitió con esa
   comprobación y se completó B4. La precondición del contrato (sin `-mindepth 1`) fallaría en una
   reanudación entre B2 y B4.
2. La fila del plan `artifacts/parallel_planner_upgrade/__pycache__` (lote 4, 0 B) ya había sido borrada en
   B1 por la regla de cachés: B4 la contó como ya ausente.
