# EXPERIMENTS

Política de experimentos del proyecto (`AGENTS.md` §6–§7). Este documento no contiene cifras.

## Ámbitos del solver

- `development`: sin persistencia (por defecto tras P11-T13).
- `experiment`: ligado a `run_id`, configuración, semilla y commit.
- `governance`: legado (libro persistente de presupuesto de P10).

Los estados del solver se registran sin reinterpretar: `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `UNKNOWN`,
`MODEL_INVALID`, `UNSUPPORTED`. Con cota: `gap = (Cmax − LB) / Cmax`, nombrando la cota usada.

## Registro obligatorio de cada ejecución científica

- commit del código;
- hash de `requirements.lock`;
- versión de OR-Tools;
- hash de la instancia y de la configuración;
- semilla, algoritmo y parámetros;
- presupuesto y su tipo (tiempo de solver, iteraciones, pared…).

Quedan fuera del hash lógico: tiempo de pared, marcas de tiempo y rutas absolutas.

## Estado actual

- `results/` está vacío por ahora: solo contiene su `README.md` (límite < 50 MB; `AGENTS.md` §10).
- Las cifras post-P10 (≈150 / ≈270; OR-Tools 9.14; scripts sin versionar, hoy en
  `tools/campaigns/legacy/`) **no se citan** hasta remedirlas en P12 con este registro.
- La evidencia histórica (campañas y artefactos anteriores a P11) irá a `~/fms_archive/` en P11-S5,
  con manifiesto y copia verificada en el NAS; no se versiona en este repo.
- Las campañas científicas reproducibles se definen en P14 (`docs/phases/P14_CAMPANA_CIENTIFICA.md`).
