# BACKLOG de hallazgos

Ciclo de vida: DISCOVERED → ... → VERIFIED_FIXED → CLOSED. Origen: verificación de P11-S1b (ciclo 1, PASS).

| ID | Estado | Severidad | Hallazgo | Acción propuesta |
|---|---|---|---|---|
| P11-S1b-NF1 | DISCOVERED | HIGH | El canónico y el remoto solo publican `main`, la candidata y 7 tags. 14 puntas de rama de M no tienen ref en `~/fms_canonical` (solo objetos colgantes, que `git gc --prune` eliminaría): `auditoria-dic02/{physical,release,runtime,science,sim,super}`, `mission-bounds`, `mission-engine`, `mission-next`, `mission-scale`, `mission-tiny`, `optimization-bounds`, `optimization-collision-cache`. Otras 4 (`mission-certification`, `parallel-bounds`, `parallel-layout`, `parallel-perf`) solo tienen ref local sin publicar. Íntegras en M/P, bundles y copia NAS verificada. | Decidir expresamente en S2/S3 qué ramas se preservan antes de S6; tras retirar `artifacts/` su única copia serán los bundles. |
| P11-S1b-NF2 | DISCOVERED | LOW | `impl_c1.md` dice 53 worktrees en M; son 55. Sin efecto en resultados. | Ninguna (errata del informe). |
| P11-S1b-NF3 | DISCOVERED | LOW | `git bundle verify` da «is okay» con un bundle truncado. | En oráculos futuros acreditar integridad con clon + `cat-file` + `SHA256SUMS`. |
| P11-S1b-NF4 | DISCOVERED | MEDIUM | `backup status` no relee el NAS (compara marcador con registro local). | Para precondiciones de borrado de S6, usar además `backup verify`/`restore` + `sha256sum -c`. |
