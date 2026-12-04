# P12-T00 — Retirar la raíz heredada `~/fms_project_legacy_2026-12-02`

- Tipo: CLEANUP · Riesgo: CRITICAL · Irreversible
- Contrato: `~/fms_agent_runs/tasks/P12-T00/contract.v1.json` (sha256 `312c192d…2be4`)
- Registro de operaciones: `~/fms_agent_runs/tasks/P12-T00/ops.jsonl` (T00-pre `2026-12-04T13:37:57-05:00` exit 0;
  T00-rm `2026-12-04T13:37:58-05:00` exit 0)
- Ejecutado con cwd `/tmp`; T00-pre y T00-rm en la misma llamada de shell. No se ejecutó `fms` ni `pytest`;
  no se mató ni señaló ningún proceso; nada fuera de la ruta borrada se tocó.

## Precondiciones (T00-pre, salida literal)

(a) Hash de los tres oráculos del Decisor:

```text
/home/isecapstone/fms_agent_runs/tasks/P12-T00/oracle_legacy.py: OK
/home/isecapstone/fms_agent_runs/tasks/P12-T00/check_noproc.py: OK
/home/isecapstone/fms_agent_runs/tasks/P12-T00/check_post.py: OK
rc=0
```

(b) Preservación (`python3 -I oracle_legacy.py`):

```text
files=267 problems=0
ORACLE PASS
rc=0
```

(c) Ningún proceso dentro (`python3 -I check_noproc.py ~/fms_project_legacy_2026-12-02`):

```text
SKIP 10239 (sd-pam)
SKIP 2086594 ssh-agent
LEG=/home/isecapstone/fms_project_legacy_2026-12-02 problems=0
NOPROC PASS
rc=0
```

Los dos SKIP son demonios de sesión no volcables de la lista fija del oráculo.

(d) Respaldos NAS (`start_fms.sh backup status --label salvage` y `--label archive`):

```text
VERIFIED salvage /volume1/homes/juan_fms_project/20261203-182816_salvage at 2026-12-04T06:07:46
VERIFIED archive /volume1/homes/juan_fms_project/20261204-044310_archive at 2026-12-04T06:10:27
rc=0
```

(e) `test ! -L LEG && test -d LEG && ! mountpoint -q LEG && realpath LEG = LEG` → `rc=0`.

(f) `du -sb` = **2276066 B**, **267** ficheros regulares.

## Borrado (T00-rm)

Repetición inmediata antes del rm: `files=267 problems=0` / `ORACLE PASS` y
`LEG=/home/isecapstone/fms_project_legacy_2026-12-02 problems=0` / `NOPROC PASS` (mismos dos SKIP).

```text
rm -r --one-file-system -- /home/isecapstone/fms_project_legacy_2026-12-02
rm rc=0
test ! -e LEG -> 0
```

Liberados: 2276066 bytes, 267 ficheros.

## Verificación posterior

| Check | Resultado |
|---|---|
| AC1 hashes de oráculos | rc=0 |
| AC2 `check_post.py ops.jsonl` | `POST PASS`, rc=0 |
| AC3 LEG no existe ni como enlace | rc=0 |
| AC4 NAS | `VERIFIED salvage …20261203-182816_salvage at 2026-12-04T06:07:46` / `VERIFIED archive …20261204-044310_archive at 2026-12-04T06:10:27`, rc=0 |
| AC5 bundles M y P | `M.bundle is okay`, `P.bundle is okay`, rc=0 |
| AC6 remoto (main, candidata, 7 etiquetas, 17 `legacy/*`) | rc=0 |
| AC7 `~/fms_venv` (fms en site-packages, OR-Tools 9.15) | rc=0 |

Recuperación: el contenido borrado está preservado como blobs del repo canónico/remoto y por SHA-256 en
`~/fms_archive/2026-12-02`, `~/fms_archive/2026-12-02-supplement` y `~/fms_salvage_2026-12-02`, con copias
VERIFIED en el NAS.
