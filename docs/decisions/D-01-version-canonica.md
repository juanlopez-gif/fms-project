# D-01 — Versión canónica, preservación de ramas y semilla de hallazgos

- **Estado:** decidido (P11-S2, T10). Fecha: 2026-12-03.
- **Alcance:** decisión documental. No crea refs, no publica, no borra ni mueve nada; la ejecución de §2 es de
  S3 (vía controlador) y la de §4 de S5/S6, que revalidan estas entradas.
- **Entradas:** `~/fms_salvage_2026-12-02/refs/{M,P}.refs` (sha256 en `SHA256SUMS`), bundles
  `M.bundle` (sha256 `701109b5…`) y `P.bundle` (sha256 `8e2d910a…`), `~/fms_canonical` (refs publicadas en
  `origin`), `docs/BACKLOG.md` (P11-S1b-NF1), auditoría `AUDIT_FMS_PROJECT_2026-12-02.md` §15 y
  `artifacts/auditoria_integral_2026-12-02/evidencia.json`, e `docs/inventory/INVENTORY_2026-12-02.csv`.

## 1. Versión canónica

1. `main` de `~/fms_canonical` empieza en **`c56bc8b`** (`c56bc8b5c321f131d4f4c5953047c0685273884e`, la versión
   desplegada en la raíz heredada; tag `deployed-2026-12-02`). Comprobado: el código de `~/fms_project`
   (`src/fms`, `tests`, `docs`, `instances`, `experiments`, `.github`, `prompts`, `fms_agent_blueprint`,
   `pyproject.toml`, `requirements.lock`, `README.md`, `.gitignore`, `orchestration.yaml`) es idéntico fichero a
   fichero (`git hash-object`) al árbol de `c56bc8b`.
2. La candidata **`851f0d1`** (`851f0d112c8ebeea9fdce8a06b01f7aa2cbda5f8`, rama `candidate/audit-2026-12-02`,
   tag `candidate-corregida11`) entra en `main` **solo si P11-T12 da PASS**.
3. Si P11-T12 falla en el oráculo o en la puerta de aceptación, los grupos de la candidata que no dependan de
   esos puntos se fusionan por **tareas separadas**, y el resto se registra en `docs/BACKLOG.md`.
4. **No se repite la campaña de cualificación** de la candidata.
5. `ff8f5dd` (tag `p10-accepted`) sigue siendo solo la referencia histórica de lo aceptado por P10.

## 2. Preservación de ramas (resuelve P11-S1b-NF1)

Regla del usuario: en caso de duda, **preservar (publicar)**; ninguna rama se suprime. Refs publicadas
consideradas: main, candidate/audit-2026-12-02 y los 7 tags (p10-accepted, deployed-2026-12-02, candidate-corregida11, post-p10/{alvik,missions,parallel,portfolio}) (comprobadas con `git ls-remote origin`). `bundle-only` solo cuando la punta es ancestro
de una ref publicada (`git -C ~/fms_canonical merge-base --is-ancestor <sha> <ref>` devuelve 0);
`ya-publicada` cuando el SHA coincide exactamente con una ref publicada; `publicar` en el resto, con destino
`legacy/<rama>`. La creación y el push de `legacy/*` los hace S3 a través del controlador: esta tarea no crea
refs ni hace push. Todos los SHA están presentes como objetos en `~/fms_canonical` y en los bundles.

| repo | rama | SHA | decisión | justificación |
|---|---|---|---|---|
| M | `alvik-bottleneck` | 7de81a9b1b30b13608d1827889a56be294e396ee | ya-publicada | SHA idéntico a la ref publicada `post-p10/alvik` |
| M | `auditoria-dic02/candidate` | 851f0d112c8ebeea9fdce8a06b01f7aa2cbda5f8 | ya-publicada | SHA idéntico a la ref publicada `candidate/audit-2026-12-02 (y tag candidate-corregida11)` |
| M | `auditoria-dic02/physical` | 735ba8bcee51b20b8726189639fa83157c8a7090 | publicar | destino `legacy/auditoria-dic02/physical`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `auditoria-dic02/release` | aeef2db0fe465a7fccb47fdd2edbe61f561e8381 | publicar | destino `legacy/auditoria-dic02/release`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `auditoria-dic02/runtime` | e91cb8eca026d8a5fa4d6429f7486f7ce7df4e3b | publicar | destino `legacy/auditoria-dic02/runtime`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `auditoria-dic02/science` | 082a2a5946f011435cd7fa97997642dbc31f1ea3 | publicar | destino `legacy/auditoria-dic02/science`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `auditoria-dic02/sim` | d9c36d039bf78fc87e42ed05eb95248cb9b1e28a | publicar | destino `legacy/auditoria-dic02/sim`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `auditoria-dic02/super` | 041587830d60901749b82096352b126be1d6c977 | publicar | destino `legacy/auditoria-dic02/super`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `fms-reliability` | c56bc8b5c321f131d4f4c5953047c0685273884e | ya-publicada | SHA idéntico a la ref publicada `deployed-2026-12-02` |
| M | `fms-software-optimization-integrated-v1` | b5b89442a6e5d293bab030c6e7bb13e1f0b4928c | ya-publicada | SHA idéntico a la ref publicada `post-p10/portfolio` |
| M | `mission-bounds` | 4a62a71bfbfba8a0dbf8f2ae4b3448ea99f88e04 | publicar | destino `legacy/mission-bounds`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `mission-certification` | 43d17c789f57a70ffec29dc53422f95ae42da6db | publicar | destino `legacy/mission-certification`; solo ref local en ~/fms_canonical, sin publicar (NF1) |
| M | `mission-engine` | bfdfeeb287c9fb655059abc250e540ad715b9585 | publicar | destino `legacy/mission-engine`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `mission-next` | 40205cef8edec5e434c7bd3dc7f37210b4805e68 | publicar | destino `legacy/mission-next`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `mission-release` | 65d60f2af1a70e2130a975cde7bd83f83641e3c8 | ya-publicada | SHA idéntico a la ref publicada `post-p10/missions` |
| M | `mission-scale` | 79f33d24d12e3e0d1d0b18c436ba5c8f34b620e0 | publicar | destino `legacy/mission-scale`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `mission-tiny` | 25591bf1863031960768dd28617a0da6dcb9211b | publicar | destino `legacy/mission-tiny`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `optimization-animation` | 64fcb42c29762f6797a36ef365c67c16b958ac87 | bundle-only | punta alcanzable: `git -C ~/fms_canonical merge-base --is-ancestor 64fcb42c2976 <ref>` = 0 para main, deployed-2026-12-02, post-p10/portfolio; nombre conservado en M.bundle y M.refs |
| M | `optimization-bounds` | 203e81fe48ab1eb2ca5d24530db4c4859349f34a | publicar | destino `legacy/optimization-bounds`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `optimization-collision-cache` | 85796e8dff7490d508ac666837a1deb102315506 | publicar | destino `legacy/optimization-collision-cache`; no alcanzable desde ninguna ref publicada (is-ancestor ≠ 0 frente a las 9 refs); solo objetos sin ref en el canónico (NF1) |
| M | `optimization-operational` | b5b89442a6e5d293bab030c6e7bb13e1f0b4928c | ya-publicada | SHA idéntico a la ref publicada `post-p10/portfolio` |
| M | `optimization-portfolio` | 45f713c0489e82c4018dc915fe897a587406a6f1 | bundle-only | punta alcanzable: `git -C ~/fms_canonical merge-base --is-ancestor 45f713c0489e <ref>` = 0 para main, deployed-2026-12-02, post-p10/portfolio; nombre conservado en M.bundle y M.refs |
| M | `parallel-upgrade` | 686128f9cce66dd838dd325e27df712b0175d3d6 | ya-publicada | SHA idéntico a la ref publicada `post-p10/parallel` |
| P | `parallel-bounds` | 5c179dafbf0ec8b975e97c4dd0c5855756ec8abb | publicar | destino `legacy/parallel-bounds`; solo ref remota local p/parallel-bounds, sin publicar (NF1) |
| P | `parallel-layout` | 826e4d18ecdd3c45f3bdf36e69eb40025e8edf2f | publicar | destino `legacy/parallel-layout`; solo ref remota local p/parallel-layout, sin publicar (NF1) |
| P | `parallel-layout-cache-provenance` | 68f42cbaa84d2dd1a414bc9666205585eeac8121 | bundle-only | punta alcanzable: `git -C ~/fms_canonical merge-base --is-ancestor 68f42cbaa84d <ref>` = 0 para main, deployed-2026-12-02, post-p10/parallel; nombre conservado en P.bundle y P.refs |
| P | `parallel-layout-canonical` | 8beb17733912af9b4c35b648e92b92244be01681 | bundle-only | punta alcanzable: `git -C ~/fms_canonical merge-base --is-ancestor 8beb17733912 <ref>` = 0 para main, deployed-2026-12-02, post-p10/parallel; nombre conservado en P.bundle y P.refs |
| P | `parallel-perf` | ceeb9acca88651f314f69f3b9286710bdc027251 | publicar | destino `legacy/parallel-perf`; solo ref remota local p/parallel-perf, sin publicar (NF1) |
| P | `parallel-upgrade` | 686128f9cce66dd838dd325e27df712b0175d3d6 | ya-publicada | SHA idéntico a la ref publicada `post-p10/parallel` |

Resumen: 17 `publicar`, 4 `bundle-only`, 8 `ya-publicada` (29 ramas: 23 de M y 6 de P;
`parallel-upgrade` existe en ambos repos con el mismo SHA). Todas las puntas enumeradas en NF1 quedan en
`publicar`: las 13 sin ref que NF1 nombra (el texto de NF1 dice «14» pero enumera 13; las otras dos ramas de M
sin ref en el canónico, `optimization-animation` y `optimization-portfolio`, son ancestros de `main` y quedan
`bundle-only`) y las 4 con ref local sin publicar. Los HEAD separados de los worktrees (`M.detached`,
`P.detached`) están contenidos en alguna de estas ramas y en los bundles.

## 3. Semilla de hallazgos

El Implementador no edita `docs/BACKLOG.md`; el Documentador vuelca esta tabla. Estados: `FIXED_IN_CANDIDATE`
solo para lo que la auditoría da por corregido en `851f0d1` (pendiente de P11-T12): P-24 y P-29 (marcados
«corregido en la candidata» en §15) y AI-01…AI-31 («la candidata que corrige esos 31», §2 y §5 etapa 7; en
`matriz.json` siguen en `review`, sin cierre por revisión). `WONTFIX` solo P-08 (journal de `orchestration/`,
congelado por P11-T11d). El resto, `DISCOVERED`. P-09 queda `DISCOVERED` porque describe la falta de
aceptación de la candidata, no un defecto corregido por ella.

| ID | Estado | Severidad/prioridad | Título | Fuente |
|---|---|---|---|---|
| P-01 | DISCOVERED | CRÍTICO | Historial en dos repos anidados dentro de artifacts/, sin remoto ni tags | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-02 | DISCOVERED | CRÍTICO | state/project_state.json dice completed para un snapshot distinto del árbol actual | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-03 | DISCOVERED | CRÍTICO | Libro global de solver consumido por tests y solves desde la raíz | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-04 | DISCOVERED | CRÍTICO | Identidad de sesión, backend y autoridad de presupuesto autodeclaradas | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-05 | DISCOVERED | ALTO | Perfil por defecto de las demos = heurística serial, 3–4× peor | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-06 | DISCOVERED | ALTO | «Replanificación» = despachador voraz serial con previsión perfecta | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-07 | DISCOVERED | ALTO | No existe orquestador; backend solo invocable sobre un fixture | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-08 | WONTFIX | ALTO | Journal events.jsonl incrusta el estado completo: crecimiento cuadrático (11 GB) — journal de orchestration/ congelado por P11-T11d | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-09 | DISCOVERED | ALTO | 31 hallazgos de la auditoría integral abiertos en el árbol desplegado; candidata sin aceptar | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-10 | DISCOVERED | ALTO | Invocación de agente en running irrecuperable; concesiones colgadas | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-11 | DISCOVERED | ALTO | Scripts conductores de campañas post-P10 fuera de control de versiones | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-12 | DISCOVERED | MEDIO | Comprobaciones de vehículo anidadas bajo fleet_transport | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-13 | DISCOVERED | MEDIO | No reproducibilidad: tiempos de pared dentro del contenido hasheado | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-14 | DISCOVERED | MEDIO | En modo espacial el motor acepta cualquier duración de movimiento | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-15 | DISCOVERED | MEDIO | Etiquetas engañosas en method/best_bound/solver_invoked/plan.json | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-16 | DISCOVERED | MEDIO | except Exception convierte errores de programación en filas ERROR | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-17 | DISCOVERED | MEDIO | budget_comparability compara un campo idéntico por construcción | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-18 | DISCOVERED | MEDIO | Comprobador «independiente» de ejecuciones perturbadas reutiliza el motor | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-19 | DISCOVERED | MEDIO | Refinamiento de layout prioriza candidatos sin cota | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-20 | DISCOVERED | MEDIO | Semilla INFEASIBLE/MODEL_INVALID informada como UNKNOWN | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-21 | DISCOVERED | MEDIO | Snapshot excluye por nombre base a cualquier profundidad e incluye docs | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-22 | DISCOVERED | MEDIO | Proceso del agente sobrevive a la muerte del padre | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-23 | DISCOVERED | MEDIO | next(...) sin defecto y excepciones no capturadas (NO VERIFICADO) | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-24 | FIXED_IN_CANDIDATE | MEDIO | Tres dependencias fijadas con avisos de seguridad; lock sin hashes — auditoría §15: corregido en la candidata 851f0d1, pendiente de P11-T12 | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-25 | DISCOVERED | MEDIO | Topes silenciosos en --bound-seconds y --max-iterations | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-26 | DISCOVERED | BAJO | Estado DEADLOCK inalcanzable | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-27 | DISCOVERED | BAJO | plan.json escrito antes de verificar y dejado si es inválido | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-28 | DISCOVERED | BAJO | simulate --replan sin perturbaciones ejecuta el despacho dos veces | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-29 | FIXED_IN_CANDIDATE | BAJO | Claves YAML duplicadas resueltas en silencio — auditoría §15: corregido en la candidata 851f0d1, pendiente de P11-T12 | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-30 | DISCOVERED | BAJO | Cola rota del journal se pega al siguiente registro | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-31 | DISCOVERED | BAJO | state/.checkpoint-* temporales huérfanos nunca barridos | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-32 | DISCOVERED | BAJO | Fila de parada segura añadida tras calcular el checkpoint | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-33 | DISCOVERED | BAJO | Prioridad de A* omite el giro final | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-34 | DISCOVERED | BAJO | Posible nodo duplicado a ≈1e-16 con resoluciones 0,1 (NO VERIFICADO) | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-35 | DISCOVERED | BAJO | Pyflakes: imports/variables sin usar y redefiniciones en cli.py | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-36 | DISCOVERED | BAJO | Funciones gigantes: cli.main 402 sentencias, local.dispatch 308, fleet.verify 267 | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| P-37 | DISCOVERED | BAJO | Las semillas réplica no varían el método A | AUDIT_FMS_PROJECT_2026-12-02.md §15 |
| AI-01 | FIXED_IN_CANDIDATE | Alta | Parada que incumple un calendario. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 01 |
| AI-02 | FIXED_IN_CANDIDATE | Alta | Dos corridas comparten evidencia incompatible. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 02 |
| AI-03 | FIXED_IN_CANDIDATE | Alta | Los checkpoints P9 se pierden en una interrupción real. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 03 |
| AI-04 | FIXED_IN_CANDIDATE | Media | Reanudar un plan terminado genera otra orden. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 04 |
| AI-05 | FIXED_IN_CANDIDATE | Alta | La validación permite referencias espaciales contradictorias. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 05 |
| AI-06 | FIXED_IN_CANDIDATE | Alta | El planificador de referencia pierde una orientación exacta admitida. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 06 |
| AI-07 | FIXED_IN_CANDIDATE | Media | La orden `route` omite la orientación del destino. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 07 |
| AI-08 | FIXED_IN_CANDIDATE | Media | Agotar un presupuesto cambia la clasificación del problema. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 08 |
| AI-09 | FIXED_IN_CANDIDATE | Media | `--max-events` no delimita la traza de forma consistente. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 09 |
| AI-10 | FIXED_IN_CANDIDATE | Media | Dos modos publican tasas incompatibles con idéntica producción. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 10 |
| AI-11 | FIXED_IN_CANDIDATE | Alta | La selección y la poda suman ticks de distinta duración. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 11 |
| AI-12 | FIXED_IN_CANDIDATE | Alta | Un informe científico admite el manifiesto de otra campaña. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 12 |
| AI-13 | FIXED_IN_CANDIDATE | Alta | La puerta de portabilidad ignora resultados negativos esperados. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 13 |
| AI-14 | FIXED_IN_CANDIDATE | Media | La comparación de aparcamiento no cambió el aparcamiento. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 14 |
| AI-15 | FIXED_IN_CANDIDATE | Media | Una misma realización puede contarse como dos escenarios independientes. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 15 |
| AI-16 | FIXED_IN_CANDIDATE | Mejora | La evidencia de rendimiento aún es estrecha para cambiar el planificador por defecto. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 16 |
| AI-17 | FIXED_IN_CANDIDATE | Alta | `status` puede informar proyecto completado con las once fases invalidadas. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 17 |
| AI-18 | FIXED_IN_CANDIDATE | Alta | Una tarea ausente consume una llamada y bloquea el supervisor recién iniciado. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 18 |
| AI-19 | FIXED_IN_CANDIDATE | Alta | Un paquete instalado puede firmar su plan con la huella de un directorio vacío. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 19 |
| AI-20 | FIXED_IN_CANDIDATE | Media | Después de una escritura parcial, el journal puede perder el siguiente evento recuperable. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 20 |
| AI-21 | FIXED_IN_CANDIDATE | Media | El historial encarece cada operación posterior. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 21 |
| AI-22 | FIXED_IN_CANDIDATE | Alta | Tres versiones fijadas tienen avisos de seguridad abiertos en PyPI. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 22 |
| AI-23 | FIXED_IN_CANDIDATE | Alta | La integración usa aserciones de depuración para proteger la escritura de la versión. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 23 |
| AI-24 | FIXED_IN_CANDIDATE | Media | El informe narrativo citado por la decisión cambió después de su sellado. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 24 |
| AI-25 | FIXED_IN_CANDIDATE | Media | La CI habitual puede probar fuentes distintas de las instaladas. La reproducción integral depende además de archivos externos al commit. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 25 |
| AI-26 | FIXED_IN_CANDIDATE | Media | YAML acepta valores ambiguos que JSON rechaza. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 26 |
| AI-27 | FIXED_IN_CANDIDATE | Media | La construcción del grafo puede gastar tiempo en arcos imposibles dentro del horizonte. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 27 |
| AI-28 | FIXED_IN_CANDIDATE | Mejora | La validación repetida de prefijos limita la escala de P9. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 28 |
| AI-29 | FIXED_IN_CANDIDATE | Mejora | La guía de entrada describe hitos históricos y el CLI concentra decisiones de muchos subsistemas. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 29 |
| AI-30 | FIXED_IN_CANDIDATE | Media | La política temporal carece de un camino operativo para diagnosticar un bloqueo circular demostrado. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 30 |
| AI-31 | FIXED_IN_CANDIDATE | Media | El backend hereda variables del entorno y archiva la salida íntegra del proveedor. — corregido en 851f0d1, pendiente de P11-T12 | auditoria_integral_2026-12-02/evidencia.json ref 31 |

## 4. Inventario

Fichero: `docs/inventory/INVENTORY_2026-12-02.csv` (cabecera `path,bytes,class,destination,justification,sensitive`).
Medición: 2026-12-03, `du -s -l --block-size=1` por fila con cwd `~/fms_project`.

- Filas: **3672** (partición del árbol; granularidad mínima de 2 720 elementos, refinada donde el
  contenido es mixto: worktrees con salidas no versionadas y directorios que contienen virtualenvs).
- Suma de filas: **47814840320 B** (44.531 GiB); `du -s --block-size=1 ~/fms_project` = **47815385088 B**
  (ratio 1.0000).
- Filas `sensitive=y`: 108 (todo `state/`, toda fila STATE/SENSITIVE y toda fila que contiene alguno de los
  2 301 `events.jsonl`/`*.sqlite`; su contenido no se ha leído).

Por clase y destino:

| clase | destino | filas | bytes | GiB |
|---|---|---|---|---|
| CODE | `canon` | 44 | 6119424 | 0.006 |
| EVIDENCE | `archive` | 2901 | 10234126336 | 9.531 |
| GARBAGE | `delete` | 8 | 9875456 | 0.009 |
| REGENERABLE | `delete` | 486 | 24485289984 | 22.804 |
| SCRIPT | `canon:tools/campaigns/legacy` | 199 | 1191936 | 0.001 |
| SENSITIVE | `archive` | 1 | 0 | 0.000 |
| STATE | `archive` | 33 | 13078237184 | 12.180 |

Por destino:

| destino | filas | bytes | GiB |
|---|---|---|---|
| `archive` | 2935 | 23312363520 | 21.711 |
| `canon` | 44 | 6119424 | 0.006 |
| `canon:tools/campaigns/legacy` | 199 | 1191936 | 0.001 |
| `delete` | 494 | 24495165440 | 22.813 |

Criterios aplicados:

- **CODE → canon:** filas de código de la raíz presentes en `main` e idénticas a `c56bc8b`; los `__pycache__`
  que contienen (no versionados, regenerables) se indican en la justificación y no se trasladan.
- **REGENERABLE → delete:** los 62 virtualenvs (con `pyvenv.cfg`), `build/`, `*.egg-info`, `.pytest_cache`,
  `__pycache__`/`*.pyc` sueltos y los directorios `artifacts/<etapa>/wheels` de dependencias. Los kits de
  reproducción (con sus `wheels/`) y los `pytest_tmp*` quedan dentro de filas EVIDENCE/archive (estos con
  `sensitive=y` por contener `events.jsonl`): en la duda, archivar. Worktrees de M y P limpios (`git status
  --porcelain` vacío, comprobado con `--no-optional-locks`, sin escribir en ellos): el contenido versionado y
  el puntero `.git` se marcan REGENERABLE citando el bundle y el commit; sus salidas ignoradas no
  regenerables (`artifacts/`, `state/`) se refinan y se archivan como EVIDENCE/STATE.
- **EVIDENCE → archive:** todo `artifacts/` restante (p0…p10, etapas 0–7, `checks/`, manifiestos, recibos,
  CSV, decisiones, kits empaquetados `*.tar.gz`, `dist/`), y los dos directorios `.git` de los repos M y P
  (11 MB y 3,5 MB) por prudencia aunque su historial esté en los bundles.
- **SCRIPT → canon:tools/campaigns/legacy:** los `*.py`/`*.sh` sueltos en `artifacts/<etapa>/` (conductores y
  comprobadores de campaña sin versionar, P-11); copia también en `campaign_scripts.tgz`.
- **STATE → archive:** `state/` de la raíz (salvo `.checkpoint-*`) y las copias de `state/` de worktrees y
  evaluaciones globales; **GARBAGE → delete:** los 8 `state/.checkpoint-*` (P-31).
- **SENSITIVE → archive:** `events.jsonl`/`*.sqlite` sueltos a granularidad mínima.
- No se ha usado RESULT ni DUPLICATE: no se ha establecido aquí qué tablas sustentan cifras citadas ni se
  han calculado copias idénticas por SHA-256; quedan dentro de EVIDENCE/archive (en la duda, archivar).
- El fichero `~/fms_project_audit_2_12_2026.zip` (citado por el plan como GARBAGE) **no existe** a 2026-12-03 (comprobado con `test -e`); no se inventaría porque está fuera de la raíz.
