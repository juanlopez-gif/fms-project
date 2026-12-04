# P11 — SANEAMIENTO: SALVAR → CLASIFICAR → REORDENAR → CORREGIR → ARCHIVAR → ELIMINAR → VERIFICAR

> Plan de fase. Se lee junto con `AGENTS.md`; las reglas de `AGENTS.md` y del protocolo del núcleo mandan.
> Los contratos son JSON (plantilla del núcleo); cada tarea declara `task_type` y `risk_level`.
> Hechos de partida: `docs/audit/AUDIT_FMS_PROJECT_2026-12-02.md`.

**Objetivo:** una única verdad del proyecto, recuperable, reproducible por un tercero desde un clon limpio, y un disco limpio (de 45 GB a < 2 GB de árbol de trabajo).

**Orden estricto.** Ninguna etapa empieza sin la `GATE` de la anterior en PASS.

```text
S0 PRECONDICIONES
S1 SALVAR       copiar todo lo valioso fuera de peligro; no se borra ni se mueve nada
S2 CLASIFICAR   inventario con destino para cada cosa; solo lectura
S3 REORDENAR    estructura del repo canónico
S4 CORREGIR     solo lo que bloquea seguridad o reproducibilidad
S5 ARCHIVAR     evidencia histórica congelada, deduplicada, con manifiesto
S6 ELIMINAR     borrar lo regenerable y lo ya archivado (delegado; precondiciones de AGENTS.md §11)
S7 VERIFICAR    clon limpio desde el remoto reproduce todo; Verificador en sesión nueva
```

Variables:

```bash
ROOT=~/fms_project                                   # raíz heredada (NO es repo Git)
M=$ROOT/artifacts/mission_certification/worktree     # repo M: 122 commits
P=$ROOT/artifacts/parallel_planner_upgrade/worktree  # repo P: 22 commits
PROMPTS=~/fms_prompts                                # núcleo fijado (core/) + perfil FMS (fms/); solo lectura
BACKUP="$PROMPTS/start_fms.sh backup"                # respaldo NAS verificado (carpeta juan_fms_project)
SALV=~/fms_salvage_2026-12-02                        # salvaguarda inmediata
CANON=~/fms_canonical                                # repo canónico; pasa a ser ~/fms_project en S6
ARCH=~/fms_archive/2026-12-02                        # archivo histórico
```

---

## Cómo se aplican los roles en P11

El controlador (`start_fms.sh run`) lanza los cuatro roles. Granularidad, tipo y riesgo de cada tarea:

| Etapa | task_id (= un contrato) | Tipo / riesgo | Qué son los `P11-Txx` |
|---|---|---|---|
| S1 SALVAR | `P11-S1` | OPERATIONS / CRITICAL | T01–T08 (y T06b) son **pasos internos obligatorios**, en orden. **NO son tareas del bucle.** |
| S2 CLASIFICAR | `P11-S2` | OPERATIONS / MEDIUM | T09–T10, pasos internos |
| S3 REORDENAR | `P11-T11a` … `P11-T11e` | CLEANUP o DOCUMENTATION u OPERATIONS / MEDIUM | cada uno es una tarea |
| S4 CORREGIR | `P11-T12` … `P11-T16` | T12 CRITICAL (oráculo); T13–T15 BUGFIX HIGH; T16 OPERATIONS MEDIUM | cada uno es una tarea |
| S5 ARCHIVAR | `P11-S5` | OPERATIONS / CRITICAL | T17–T18b, pasos internos |
| S6 ELIMINAR | `P11-S6` | CLEANUP / CRITICAL | T19–T20, pasos internos |
| S7 VERIFICAR | `P11-GATE` | OPERATIONS / CRITICAL | T21, paso interno (entorno limpio) |

En las etapas de operaciones el contrato de `P11-Sx` incluye todos sus pasos con sus comandos y criterios, y
`mechanical_checks` que el **controlador** ejecuta él mismo tras el PASS. Antes de que exista el repo
canónico solo se aceptan tareas OPERATIONS. Hasta T11c el estado vive en `~/fms_agent_runs/` (el
controlador); en T11c se resume en `STATE.md` y `CHANGELOG.md`. La fase P11 se cierra cuando
`P11-GATE` queda DONE (el controlador lo determina; nadie edita un bloque de "fase activa").

## S0 — PRECONDICIONES

- §3 de `AGENTS.md` devuelve `LIBRE`. La campaña `corregida11` (otra sesión Codex) ha terminado y su veredicto está registrado tal cual. **No se abre `corregida12`.** Si sigue en marcha: esperar, no matarla.
- `df -h ~` ≥ 20 GB libres. Si no: parar y preguntar al usuario dónde guardar `$SALV` y `$ARCH`.
- `start_fms.sh preflight` sin fallos: en particular **respaldo NAS** — SSH no interactivo (`BatchMode=yes`)
  hacia el NAS con clave en `ssh-agent`, destino resuelto sin ambigüedad y `start_fms.sh backup init` hecho.
  Si el NAS no está disponible, el controlador pregunta: sin copia verificada en el NAS no se borra nada.

---

## S1 — SALVAR (solo operaciones aditivas)

**P11-T01 — Registro de referencias.**
```bash
mkdir -p $SALV/refs
for R in M P; do D=${!R}
  git -C $D for-each-ref --format='%(objectname) %(refname)' > $SALV/refs/$R.refs
  git -C $D worktree list --porcelain > $SALV/refs/$R.worktrees
  git -C $D stash list > $SALV/refs/$R.stash
done
```
AC: ficheros creados; `.refs` y `.worktrees` no vacíos.

**P11-T02 — HEADs separados alcanzables.** Para cada worktree `detached`, `git -C $D branch -a --contains <sha>`. Si ninguna rama lo contiene, crear `refs/salvage/wt-<n>` (aditivo). AC: todo HEAD de worktree es alcanzable desde una ref.

**P11-T03 — Bundles.**
```bash
git -C $M bundle create $SALV/M.bundle --all
git -C $P bundle create $SALV/P.bundle --all
git bundle verify $SALV/M.bundle && git bundle verify $SALV/P.bundle
```
AC: verifican; un clon de `M.bundle` en `/tmp` contiene `ff8f5dd`, `c56bc8b`, `851f0d1`.

**P11-T04 — Scripts fuera de Git.**
```bash
cd $ROOT && find artifacts -type f \( -name '*.py' -o -name '*.sh' -o -name '*.yaml' -o \( -name '*.json' -size -1M \) \) \
  -not -path '*/.venv*' -not -path '*/site-packages/*' -not -path '*/worktree/*' -not -path '*/__pycache__/*' \
  -print0 | tar --null -czf $SALV/campaign_scripts.tgz -T -
```
AC: contiene los conductores de `parallel_planner_upgrade`, `mission_certification`, `fms_optimization`, `fms_reliability`, `implementacion_auditoria_2026-12-02`, `alvik_bottleneck`, `concurrency_detour_audit`.

**P11-T05 — `state/` congelado** (con §3 en LIBRE).
```bash
tar -C $ROOT -cf - state | zstd -T0 -10 -o $SALV/state.tar.zst && zstd -t $SALV/state.tar.zst
```
**SENSIBLE**: nunca a un remoto.

**P11-T06 — Manifiesto.**
```bash
cd $SALV && sha256sum *.bundle *.tgz *.zst refs/* > SHA256SUMS && sha256sum -c SHA256SUMS
```

**P11-T06b — Copia verificada en el NAS** (no borra nada; no sustituye a `$SALV`).
```bash
$BACKUP check && $BACKUP push --label salvage $SALV && $BACKUP status --label salvage
```
AC: `status` = VERIFIED (cada fichero se ha releído desde el NAS y su SHA-256 coincide; los bundles se han
restaurado y clonado en un temporal). Estados `INCOMPLETE`, `HASH_MISMATCH` o `RESTORE_FAILED` bloquean S6.
Si la red falla, reintentar `push` (crea una carpeta nueva con fecha); nunca borrar copias parciales.

**P11-T07 — Repo canónico.**
```bash
git clone $SALV/M.bundle $CANON && cd $CANON && git remote remove origin
git fetch $SALV/P.bundle '+refs/heads/*:refs/remotes/p/*'
git switch -c main c56bc8b
git branch candidate/audit-2026-12-02 851f0d1
git tag -a p10-accepted          ff8f5dd -m "Snapshot aceptado por P10 (c9bc1374…)"
git tag -a post-p10/parallel     686128f -m "Fin planificador paralelo"
git tag -a post-p10/missions     65d60f2 -m "Fin motor de misiones"
git tag -a post-p10/alvik        7de81a9 -m "Instancia Alvik (simulada)"
git tag -a post-p10/portfolio    b5b8944 -m "Fin portfolio"
git tag -a deployed-2026-12-02   c56bc8b -m "Desplegado en la raíz el 2-dic-2026"
git tag -a candidate-corregida11 851f0d1 -m "Candidata auditoría, no aceptada"
git fsck --full
```
AC: `main` = `c56bc8b`; 7 tags; `fsck` limpio; `diff -r` de `src/` y `tests/` entre `$CANON` y `$ROOT` vacío.

**P11-T08 — Push** (delegado; precondiciones de AGENTS.md §11).
```bash
gh repo view juanlopez-gif/fms-project --json visibility,isEmpty     # debe ser PRIVATE; si no: PARAR Y PREGUNTAR
gitleaks git --no-banner --exit-code 3 --log-opts=--all $CANON   # 0 = limpio; 3 = secretos; otro = la herramienta falló
# Falta gitleaks, error o timeout = BLOQUEO (no se sustituye por un grep).
git -C $CANON rev-list --objects --all | git -C $CANON cat-file --batch-check='%(objectsize) %(rest)' | sort -n | tail -5
git -C $CANON remote add origin https://github.com/juanlopez-gif/fms-project.git
git -C $CANON push origin main candidate/audit-2026-12-02 --tags
git -C $CANON ls-remote origin
```
AC: `ls-remote` muestra `main`, la candidata y los 7 tags con los SHA esperados.

**GATE S1:** T01–T08 PASS y `$BACKUP status --label salvage` = VERIFIED. En `$ROOT` no se ha borrado ni movido nada.

---

## S2 — CLASIFICAR (solo lectura)

**P11-T09 — Inventario** → `$CANON/docs/inventory/INVENTORY_2026-12-02.csv`, una fila por elemento de primer y segundo nivel de `$ROOT` y de cada subdirectorio de `artifacts/`:
`path, bytes, class, destination, justification, sensitive`

| Clase | Ejemplos | Destino |
|---|---|---|
| CODE | `src/ tests/ docs/ instances/ experiments/ pyproject.toml requirements.lock .github/` | ya en `$CANON` |
| SCRIPT | conductores de campaña | `$CANON/tools/campaigns/legacy/` (S3) |
| EVIDENCE | `artifacts/p0…p10`, manifiestos, recibos, CSV, decisiones | `$ARCH` (S5) |
| RESULT | tablas que sustentan una cifra citada | `$CANON/results/legacy/` si < 50 MB en total; si no `$ARCH` |
| STATE | `state/` | `$ARCH` |
| REGENERABLE | 62 venvs, `build/`, `*.egg-info`, wheels, kits, `pytest_tmp`, `.pyc` | borrar (S6) |
| DUPLICATE | copias idénticas por hash (27 `gantt.svg`, 90 `cli.py`, 12 árboles completos) | borrar tras archivar una (S6) |
| GARBAGE | `~/fms_project_audit_2_12_2026.zip` (truncado), `state/.checkpoint-*` | borrar (S6) |
| SENSITIVE | `events.jsonl` y copias, 327 SQLite de sesión | `$ARCH`, nunca a un remoto |

AC: suma ≈ 45 GB (±5 %); ninguna fila sin destino; todo `events.jsonl` y `*.sqlite` con `sensitive=y`.

**P11-T10 — Decisión D-01: versión canónica** → `$CANON/docs/decisions/D-01-version-canonica.md`:
- `main` empieza en `c56bc8b`.
- La candidata `851f0d1` entra en `main` solo si P11-T12 da PASS.
- Si P11-T12 falla en el oráculo o en la puerta de aceptación: se fusionan por tareas separadas los grupos de la candidata que no dependan de esos puntos; el resto va a `docs/BACKLOG.md`. No se repite la campaña de cualificación.
- Los 31 hallazgos de la auditoría integral y P-01…P-37 de la auditoría técnica se vuelcan a `docs/BACKLOG.md` con su estado.

---

## S3 — REORDENAR (en `$CANON`, una tarea por bloque)

**P11-T11a — Layout.** `.gitignore` (`artifacts/ state/ .venv*/ build/ *.egg-info/ pytest_tmp/ __pycache__/`); crear `results/`, `tools/`; mover `prompts/*.md` a `docs/legacy/prompts/` (ningún código los carga).

**P11-T11b — Conductores de campaña.** Extraer `.py`/`.sh` de `campaign_scripts.tgz` a `tools/campaigns/legacy/<etapa>/` **sin modificarlos**, con un `README.md` por etapa: commit sobre el que se ejecutaron, OR-Tools usado, "no mantenido".

**P11-T11c — Documentos.** Copiar desde `$PROMPTS/fms`: `AGENTS.md` e `INVARIANTS.md` a la raíz;
`docs/phases/*.md`; `docs/audit/*`; `BUZON.md` a `docs/BUZON.md`. El núcleo **no** se copia al repo: queda
fijado en `$PROMPTS/core` (dependencia FMS → framework); `ARCHITECTURE.md` registra su versión y huella del
`manifest.json`. Crear `CLAUDE.md` en la raíz con una sola línea que remita a `AGENTS.md` y `docs/BUZON.md`. Crear `STATE.md`, `CHANGELOG.md`, `ROADMAP.md`, `ARCHITECTURE.md` (de la §6 de la auditoría), `EXPERIMENTS.md`, `docs/BACKLOG.md` (de T10). Corregir en `README.md` lo desactualizado (§17 de la auditoría) y añadir la tabla "qué no es". Borrar `docs/backlog.yaml` (falso); marcar `docs/requirements.yaml` como legado.

**P11-T11e — Entorno único `~/fms_venv`.** `python3 -m venv ~/fms_venv` e instalación desde `requirements.lock`
(con `--require-hashes` si el lock tiene hashes). Es el entorno con el que el controlador ejecuta la suite
completa en worktrees temporales (tareas HIGH/CRITICAL y comprobación de integración). AC:
`~/fms_venv/bin/python -m pytest -q` PASS en un worktree temporal de `main` (sin `state/`).

**P11-T11d — `orchestration/` congelado.** Declarar `orchestration/`, `fms status|orchestrate|acceptance` como **LEGACY-FROZEN** en `ARCHITECTURE.md` y en su `--help`. El desarrollo se gobierna con `AGENTS.md` + Git. P-08 (journal) → `wontfix` mientras siga congelado.

AC común: `pytest` completo PASS en un clon de `$CANON`; `git status` limpio; ningún fichero > 5 MB; push hecho.

---

## S4 — CORREGIR (una tarea, un contrato, ciclo completo de cuatro roles)

**P11-T12 — Verificar y fusionar la candidata `851f0d1`.** Verificador en sesión nueva:
1. Suite completa en clon limpio: 1314/1314.
2. **Oráculo** `(12,4)→(13,5)` (commit `8daad86`, `tests/unit/test_spacetime_enumeration.py`): ejecutar enumerador independiente y `spatial-reference` sobre la misma instancia en `ff8f5dd` y en la candidata; identificar el cambio semántico. Sin justificación según AGENTS.md §15 → FAIL de este punto.
3. **Puerta de aceptación** (commit `3ca5854`): test adversarial con un bundle de portabilidad manipulado; debe rechazarse igual que con el código anterior.
4. Medir demos por defecto con OR-Tools 9.15 y registrar los valores como línea base.
PASS → `merge --no-ff` a `main`. FAIL → aplicar D-01.

**P11-T13 — Presupuesto de solver desacoplado (P-03).** Por defecto sin persistencia; libro solo con opción/variable explícita; agotamiento → código de salida propio. AC: `pytest` en un directorio con `state/project_state.json` deja el hash de `state/` intacto; libro agotado → código nuevo, no `UNKNOWN` silencioso.

**P11-T14 — `fms status` de solo lectura (P-02).** AC: hash de `state/` idéntico antes y después.

**P11-T15 — Esquema de vehículos (P-12).** Sacar las comprobaciones de vehículo de la rama `fleet_transport is not None`. AC: `terminal_parking_id: 'NOPE'` en `cell.yaml` se rechaza; las tres demos validan.

**P11-T16 — CI.** `.github/workflows/ci.yml`: instalación desde el lock, `pytest` completo, `ruff check --select F`, instalación del wheel, `solve`+`verify` de las dos demos. AC: verde en GitHub sobre `main`.

Todo lo demás (P-05, P-06, P-13, P-14, P-15…) queda en `docs/BACKLOG.md` con `suggested_phase`. **No se corrige en P11.**

**GATE S4:** T12–T16 en `main` con PASS; CI verde; push hecho.

---

## S5 — ARCHIVAR

**P11-T17 — Construir `$ARCH`.**
```text
$ARCH/
  README_ARCHIVE.md     qué hay, de qué commit procede cada evidencia, cómo restaurar
  MANIFEST.sha256
  DUPLICATES.tsv        hash, ruta_conservada, rutas_descartadas
  git/       M.bundle, P.bundle, refs/
  state/     state.tar.zst                      (SENSIBLE)
  evidence/  p0 … p10/, post-p10/<etapa>/
  audits/    auditoria_integral_2026-12-02/, implementacion_auditoria (checkpoint, matriz, veredictos)
  scripts/   campaign_scripts.tgz
```
Deduplicar por SHA-256. Excluir siempre `.venv*`, `site-packages`, `worktree/`, `build/`, `*.whl`, `pytest_tmp`.

**P11-T18 — Comprobar el archivo.** `sha256sum -c MANIFEST.sha256`; restaurar 20 ficheros al azar en `/tmp` y comparar hash; `git clone` de cada bundle; los manifiestos de P10 (117/117) y Alvik (20/20) siguen verificando desde `$ARCH`.

**P11-T18b — Copia verificada del archivo en el NAS.**
```bash
$BACKUP push --label archive $ARCH && $BACKUP status --label archive
```
AC: VERIFIED. El archivo local `$ARCH` se conserva.

**GATE S5:** T18 y T18b PASS.

---

## S6 — ELIMINAR (delegado al agente; precondiciones de AGENTS.md §11, comprobadas por comando)

Precondición global de S6, comprobada al inicio y antes de cada lote:
`$BACKUP status --label salvage` y `$BACKUP status --label archive` = VERIFIED (exit 0). Si falla: no se borra.
**La aplica el controlador**, no solo el contrato: `fms/project.json` → `required_preconditions` ejecuta ambas
comprobaciones antes de **cada** lanzamiento del Implementador de `P11-S6` (y de `P12-T00`); si una falla no se
inicia ninguna sesión y se pregunta al usuario. El Decisor no puede omitirlas. Además, el contrato CRITICAL de
S6 declara sus propias `preconditions` ejecutables.

**P11-T19 — Plan en seco.** `$CANON/docs/inventory/DELETE_PLAN.tsv` (ruta, bytes, clase, lote) desde el inventario. Registrar el total. Se ejecuta sin pedir confirmación si las precondiciones se cumplen.

**P11-T20 — Borrado por lotes, en orden, midiendo `du` tras cada lote y registrándolo:**
1. Venvs (raíz y `artifacts/`), wheels, kits, `pytest_tmp`, `__pycache__`.
2. `build/`, `src/fms_research.egg-info`, `state/.checkpoint-*`, `~/fms_project_audit_2_12_2026.zip`.
3. Worktrees: `git -C $M worktree remove <ruta>` uno a uno (si alguno no está limpio: parar e informar), luego `git worktree prune`; igual en P.
4. Evidencia y `state/` ya en `$ARCH` (precondición: T18 PASS).
5. Repos M y P (precondición: bundles verificados + `ls-remote` correcto).
6. `mv $ROOT ~/fms_project_legacy_2026-12-02 && mv $CANON ~/fms_project`.

Nunca en S6: tocar `$SALV`, `$ARCH`, `$PROMPTS`, `~/fms_agent_runs`, nada en el NAS, o rutas fuera de AGENTS.md §1.

AC: espacio liberado ≈ total del plan; `~/fms_project` es el repo canónico.

---

## S7 — VERIFICAR (Verificador en sesión nueva, sin contexto previo)

**P11-T21 — Clon limpio desde el remoto.**
```bash
D=$(mktemp -d) && git clone https://github.com/juanlopez-gif/fms-project.git $D/fms && cd $D/fms
python -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements.lock && pip install -e . --no-deps
pytest -q
fms validate-instance --instance instances/demo/cell.yaml
fms solve --instance instances/demo/cell.yaml     --out out/cell
fms solve --instance instances/demo/expanded.yaml --out out/expanded
fms verify --help    # usar la firma real para verificar out/cell y out/expanded
```
AC:
- AC1 suite completa PASS, 0 skips.
- AC2 ambas demos salen con 0 y `spatial_report.json` tiene `executable: true`.
- AC3 makespan de las demos = línea base registrada en T12.
- AC4 no se crea `state/` ni libro de presupuesto en `$D`.
- AC5 `~/fms_project` tiene un solo worktree y ningún `.git` bajo `artifacts/`.
- AC6 `du -sh ~/fms_project` < 2 GB (venv incluido).
- AC7 CI verde en el último commit de `main`.
- AC8 `STATE.md` correcto.
- AC9 `$BACKUP status --label salvage` y `--label archive` = VERIFIED.
- AC10 entorno limpio: el clon instala desde el lock en un venv nuevo (no `~/fms_venv`).

**GATE P11 = T21 PASS (tarea `P11-GATE`).** Con el PASS, el Documentador de `P11-GATE` escribe
`docs/phase_reports/P11_HEALTH.md` (métricas que le pasa el controlador) y actualiza `STATE.md`,
`CHANGELOG.md` y `ROADMAP.md`; el controlador integra, publica y continúa con P12. Desde ese momento los
documentos del repo son la fuente de verdad del proyecto; `$PROMPTS` sigue aportando el núcleo fijado y el
lanzador. El borrado de la raíz heredada es la primera tarea de P12 (`P12-T00`).
