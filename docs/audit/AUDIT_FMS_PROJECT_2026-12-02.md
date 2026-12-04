# FMS_PROJECT — AUDITORÍA TÉCNICA EXHAUSTIVA

Fecha: 2026-12-02 (≈22:00–22:40 EST). Directorio auditado: `/home/isecapstone/fms_project`.
Auditoría de solo lectura: no se modificó, borró ni confirmó nada dentro del proyecto. Las ejecuciones (tests, CLI) se hicieron sobre copias exportadas con `git archive` en un directorio temporal externo, sin `state/`, para no tocar el libro de presupuesto ni el estado del supervisor.

Convenciones: rutas de código relativas a `src/fms/` salvo indicación. **NO VERIFICADO** marca lo que no pude comprobar. "Ejecutado por mí" marca lo que comprobé corriendo código; el resto procede de lectura de código, Git o artefactos.

Aviso operativo: durante la auditoría había **otra sesión (Codex) ejecutando una campaña de cualificación** sobre la rama candidata (`qualification_runs_v2.py corregida11`, `revalidate.py`, `phase.py`, un pytest). Mis ejecuciones de tests compartieron CPU con ella unos 9 minutos; detuve mis comparativas de planificadores al detectarlo. Si esa campaña registra medidas con cortes de tiempo entre las 22:03 y las 22:17 EST, pueden estar perturbadas.

---

## 1. Resumen ejecutivo

**Qué es.** `fms_project` es un prototipo de investigación en Python (≈15 300 líneas muy densas en `src/fms`, 96 módulos; ≈8 000 líneas de tests) que planifica y verifica, **exclusivamente en simulación**, la operación de una célula de fabricación flexible: máquinas con alternativas, brazos fijos, vehículos AMR de carga unitaria, buffers IN/OUT finitos, docks y parkings. Usa OR-Tools CP-SAT para scheduling, A* espacio-temporal con reservas para rutas, un validador y un simulador de eventos independientes del modelo CP, una búsqueda de layout sobre candidatos finitos, y un arnés de experimentos. Todo se maneja por una CLI por lotes (`fms`, 18 subcomandos).

**Qué no es.** No es un FMS en ejecución. No hay proceso residente, ni entrada de órdenes, ni bus de eventos, ni API, ni base de datos, ni dashboard, ni conexión a ningún robot, PLC, cámara o protocolo industrial. Cada invocación de la CLI lee un fichero de instancia con trabajos fijos, calcula y escribe ficheros. Los "adaptadores de hardware y visión" son dos `Protocol` de Python y dos libros de registro en memoria.

**Los "agentes" no son agentes del FMS.** El bucle de agentes del blueprint (planificador, decisor, ejecutor, verificadores A/B, auditor C) es el *proceso de desarrollo*: sesiones de Codex que escribieron y revisaron el código. Dentro del FMS no existe ningún agente: AMR y brazos son filas de un estado centralizado. Y el "supervisor" (`orchestration/`) es una librería de puertas y recibos, no un orquestador: ningún bucle del código despacha tareas a agentes. El único backend invocable por código (`CodexBackend`) está cableado a un fixture de juguete de 3 ficheros.

**P0–P10 se completó formalmente.** El estado persistido dice `status: completed` con P0–P10 `accepted`, calculado por código el 2026-12-01 03:04:54 EST sobre el snapshot `c9bc1374…`. Reproduje ese hash: es exactamente el primer commit Git `ff8f5dd`. La integridad de la evidencia de P10 es buena (117/117 hashes del manifiesto coinciden en disco). Pero la aceptación es débil en sustancia: las mismas 4 sesiones revisoras aprobaron las 11 fases en ≈18 minutos de ejecución total, con un único informe de ejecución compartido, y el coordinador se amplió a sí mismo el presupuesto 7 veces.

**Lo que P10 aceptó era pobre operativamente.** Las demos aceptadas (4 AMR/6 trabajos y 8 AMR/12 trabajos) movían los vehículos **estrictamente de uno en uno**: makespan 483 y 1163 ticks, `FEASIBLE` con cota 0 y gap 1,0. Lo confirmé ejecutando: en esos planes los intervalos de los trabajos nunca se solapan. Una auditoría posterior del propio proyecto lo declaró así ("las 92 salidas históricas auditadas son seriales", `production_quality_approved: false`).

**Después de P10 hubo mucho trabajo, y es donde está el valor.** En ≈29 horas (1-dic 17:03 → 2-dic 21:36) se hicieron 122 commits en seis etapas: planificador paralelo, motor de misiones y cotas, benchmark Alvik, portfolio operativo, fiabilidad, e implementación de una auditoría integral. El código creció de 9 932 a 18 886 líneas en `src`. Los nuevos planificadores bajan el makespan a ≈150–158 (célula) y ≈270 (ampliada), 3–4× mejor. Verifiqué un punto: `spatial-parallel` en la célula da 158 con trabajos solapados y replay válido.

**Pero la demo por defecto sigue siendo la mala.** `instances/demo/cell.yaml` y `expanded.yaml` siguen declarando `default_solver_profile: spatial-decomposed`. Quien ejecute el comando del contrato obtiene 483/1163. Los planificadores buenos son opt-in.

**Nada es óptimo a escala.** Solo los modelos relajados (sin transporte real) y el modelo conjunto de referencia en instancias diminutas (horizonte 16) devuelven `OPTIMAL`. En las demos las mejores cotas dejan gaps de 38–82 % según qué cota se use. El proyecto es honesto en esto: no encontré ningún camino donde una heurística se etiquete `OPTIMAL`.

**El núcleo de verificación es lo más sólido.** `validation/` no importa nada de `scheduling/` ni `routing/` (comprobado por grafo de imports); el chequeo geométrico es analítico y continuo, no muestreado; todo plan espacial pasa replay independiente antes de marcarse ejecutable. La suite pasa completa: **1155/1155 en el árbol desplegado y 1314/1314 en la rama candidata, 0 skips** (ejecutado por mí).

**La afirmación de "replanificación ante perturbaciones" no se sostiene como está redactada.** `simulate --perturbations --replan` no ejecuta ni repara un plan CP-SAT (`--plan` está prohibido en ese modo): corre un despachador voraz serial, con una sola acción activa en toda la célula, que conoce el retraso antes de empezar la acción. Las observaciones de visión no influyen en ninguna decisión.

**El estado del repositorio es el mayor riesgo.** El directorio raíz no es un repositorio Git. Todo el historial vive en dos repos anidados dentro de `artifacts/`, con 60 worktrees enlazados por rutas absolutas, sin `main`, sin tags, y sin evidencia local de haber hecho push jamás al remoto de GitHub configurado. Los commits más valiosos del proyecto existen en un único disco.

**Hay tres versiones del sistema y ninguna es "la" versión.** (a) `ff8f5dd`: la aceptada por P10. (b) `c56bc8b`: la desplegada en la raíz, 68 ficheros distinta de la aceptada, con 31 hallazgos abiertos de la auditoría integral. (c) `851f0d1`: la candidata que corrige esos 31, sin desplegar, sin aceptar, tras 11 ciclos de corrección en los que cada revisión encontró contraejemplos nuevos, y con su revisión en curso en este momento.

**El estado persistido miente por omisión.** `state/project_state.json` dice `completed` para un código que ya no es el auditado. Ejecutar hoy `fms acceptance` en la raíz devolvería 3 y reescribiría el estado; incluso `fms status` persistiría la invalidación. No lo ejecuté allí.

**El tamaño no es 11 GB sino 45 GB.** 23,4 GB son 62 virtualenvs; 11,1 GB son un único `state/events.jsonl` (bug de diseño: cada evento incrusta el estado completo); el código fuente y los dos almacenes Git suman menos de 25 MB.

**Veredicto corto.** Hay un prototipo de investigación serio y bien verificado de scheduling+routing para una célula simulada, con un historial de proceso inflado y frágil alrededor. No hay FMS operativo, no hay hardware, no hay multiagente en el sistema, y las afirmaciones de calidad de plan anteriores a los planificadores post-P10 no deben usarse.

---

## 2. Veredicto general

| Dimensión | Nota | Explicación |
|---|---|---|
| Arquitectura | 7 | Separación limpia dominio / scheduling / routing / validación / simulación / layout / experimentos. Validación independiente del constructor CP. Penaliza: `simulation/` sí importa de `routing/`, `experiments/` y `scheduling/replan`; `cli.main` es una única función de 402 sentencias. |
| Calidad de código | 5 | Cero TODO/stub/`except:` desnudo; rechazo explícito de lo no soportado. Pero estilo muy denso (1 377 `;`, líneas de >300 caracteres), 121 de 701 funciones con docstring, decenas de constantes mágicas de tiempo sin configurar, ficheros de 50 KB. |
| Integración | 5 | La CLI conecta todo de punta a punta y funciona. Pero los mejores planificadores no son el camino por defecto, la replanificación no usa el scheduler, y el orquestador no orquesta. |
| Tests | 7 | 1155/1314 pasando, sin skips, con mutación de planes, enumeración independiente en instancias diminutas y tests adversariales. Sin medida de cobertura; el oráculo de optimalidad solo cubre 1 trabajo/1–2 vehículos; el test de las demos fija por aserto que el resultado sea serial con cota 0. |
| Simulación | 6 | Motor de eventos transaccional correcto por lectura, geometría continua analítica. Fidelidad baja: disco conservador, brazos solo temporales, sin aceleración ni batería. En modo espacial el motor acepta cualquier duración de movimiento. |
| Optimización | 6 | Variedad real de métodos y cotas, honestidad en las etiquetas. Asignación de máquinas casi sin optimizar en las heurísticas, gaps grandes, mejoras del portfolio de 0,4–3 % a doble coste. |
| Agentes | 2 | En el FMS: no existen. En el desarrollo: sesiones manuales del anfitrión registradas en un libro; identidad e independencia son cadenas autodeclaradas. |
| Hardware | 1 | Dos `Protocol` y dos simuladores en memoria con `simulated: Literal[True]`. Ninguna E/S real. |
| Reproducibilidad | 4 | Clonar→instalar→test funciona. Pero no hay repo canónico, P0–P9 no son recuperables, los hashes de plan cambian en cada ejecución, y los scripts que produjeron las cifras post-P10 están fuera de control de versiones. |
| Documentación | 5 | README extenso y mayormente fiel en el detalle técnico; ADRs y docs matemáticas presentes. Desactualizada en lo estructural: cabecera, backlog, perfiles post-P10, "ausencia de Git". |
| Madurez general | 4 | Prototipo de investigación con verificación fuerte y gobierno de proyecto débil. |

---

## 3. Estado Git

**El directorio raíz no es un repositorio** (`git status` → `fatal: not a git repository`). Su contenido rastreable es idéntico al commit `c56bc8b` (0 diferencias en `src/` y `tests/`; el snapshot que calculé desde la copia, `9a2a0198…`, coincide con el del árbol raíz). Único extra: directorio vacío `docs/requirements/`.

**Dos repositorios anidados dentro de `artifacts/`:**

| Repo | Ruta | Commits | Ramas | Worktrees |
|---|---|---|---|---|
| P | `artifacts/parallel_planner_upgrade/worktree` | 22 | 6 | 5 |
| M | `artifacts/mission_certification/worktree` | 122 | 23 | 55 |

- M se clonó de P; su `origin` es la ruta local de P. Tiene un remoto `github` = `https://github.com/juanlopez-gif/fms-project.git`, pero **no existen `refs/remotes/github/*`, ni `FETCH_HEAD`, ni reflog de push**. Evidencia local: nunca se hizo push ni fetch. Estado del remoto: NO VERIFICADO (no accedí a la red).
- Sin tags. Sin `main`/`master`. El tronco de facto es la última rama "integrada".
- HEAD del worktree principal de M es `mission-certification` (`43d17c7`), una rama lateral antigua que carece de motor de misiones, portfolio, fiabilidad y auditoría. Quien trabaje desde ese directorio tiene un árbol obsoleto.
- Los 60 worktrees están limpios (0 modificados, 0 sin rastrear), en parte porque `.git/info/exclude` oculta `/artifacts/` y `/state/`. 33 están en HEAD separado.
- Todos los punteros `.git` de worktrees usan rutas absolutas `/home/isecapstone/...`: mover o renombrar el proyecto los rompe todos.

**Commits y ramas clave:**

| Commit | Rama | Qué es |
|---|---|---|
| `ff8f5dd` | raíz de ambos repos | Línea base = snapshot aceptado por P10 (`c9bc1374…`, verificado recalculando el hash) |
| `686128f` | `parallel-upgrade` | Fin del planificador paralelo |
| `65d60f2` | `mission-release` | Fin del motor de misiones |
| `7de81a9` | `alvik-bottleneck` | Instancia Alvik |
| `b5b8944` | `optimization-operational`, `fms-software-optimization-integrated-v1` | Fin del portfolio |
| `c56bc8b` | `fms-reliability` | **Lo desplegado en la raíz** |
| `851f0d1` | `auditoria-dic02/candidate` | **Punta más avanzada; no desplegada, no aceptada** |

**Trabajo sin integrar.** No hay trabajo único varado en ramas laterales: toda rama que no es ancestro de `c56bc8b`/`851f0d1` es un duplicado pre-rebase (comprobado con `git cherry` y `range-diff`; unos 30 commits duplicados con hash distinto). Lo único no integrado en la raíz son los **53 commits `c56bc8b..851f0d1`** (96 ficheros, +6 736/−624).

**Trabajo fuera de Git.** Los scripts que condujeron cada campaña post-P10 y produjeron las cifras publicadas no están versionados: 29 scripts/3 157 líneas (paralelo), 37/2 584 (misiones), 17/1 703 (optimización), 9/664 (fiabilidad), 38/2 077 (auditoría).

**Anomalías.** Cinco identidades de autor (`FMS Workspace`, `FMS`, `FMS mission implementation`, `FMS demonstration` con correos `@local.invalid`, y `juanlopez-gif` en 96 commits). Ráfagas de hasta 8 commits por minuto (36 en la hora 17:00 del 2-dic): son sesiones automáticas firmando con la identidad real. Mensajes descriptivos pero sin cuerpo ni referencia a IDs de hallazgo.

---

## 4. Evolución P0–P10

No existe historial Git de estas fases (se desarrollaron entre el 29-nov 21:36 y el 1-dic 03:05 sin repositorio; ADR 0001 lo sustituye por snapshots SHA-256). La evidencia son `artifacts/p0`…`p10` y `state/`. Los snapshots intermedios existen solo como hashes: **el código de P0–P9 en el momento de su aceptación no es recuperable**. La columna "Implementación" describe lo que hay hoy en `c56bc8b`.

| Fase | Objetivo | Implementación encontrada | Evidencia | Estado |
|---|---|---|---|---|
| P0 | Contrato, repo, supervisor mínimo | `domain/schemas.py` (pydantic estricto), `cli.py`, `orchestration/{supervisor,state,schemas,snapshot}.py`, CI | 26 intentos; `validate-instance` ejecutado por mí OK | ✅ funciona. Supervisor = librería de puertas, no bucle |
| P1 | Job shop CP-SAT | `scheduling/model_builder.py`; `validation/jobshop.py`; `validation/enumeration.py` | `solve` de `p1_alternatives` → `OPTIMAL` 5, cota 5 (ejecutado por mí) | ✅ |
| P2 | Brazos, buffers, cadena física | `scheduling/handling_model.py`; `validation/handling.py` | Tests unitarios e integración pasan | ✅ (transporte abstracto, relajación) |
| P3 | Flota temporal | `scheduling/fleet_model.py` (circuitos por vehículo, lexicográfico); `validation/fleet.py` | Tests pasan; óptimo manual 19 documentado | ✅ (relajación temporal, `executable: false`) |
| P4 | Simulador y validador independientes | `simulation/{engine,replay,policies}.py` | Sin imports de `scheduling/` ni `routing/` en `validation/` ni en `engine.py` (verificado) | ✅ |
| P5 | Geometría y movimiento | `routing/{graph,pathfinding}.py`; `validation/spatial.py`; `visualization/spatial.py` | Chequeo analítico de discos barridos; HTML autocontenido | ✅ modelo de disco; brazos sin cinemática |
| P6 | Scheduling y rutas coordinados | `routing/spacetime_model.py` (referencia conjunta), `routing/decomposed.py`, `routing/reservations.py` | Referencia `OPTIMAL` 12/4 en `p6_joint` (ejecutado por mí). Demos 483/1163 (ejecutado por mí) | 🟡 referencia solo en diminutas; el descompuesto es serial |
| P7 | Layout | `layout/{search,evaluator,candidates,cache,geometry}.py` | Enumeración de 3 posiciones declaradas a mano; ganador centro (12) | 🟡 lista finita explícita; `generate_candidates` sin llamador |
| P8 | Baselines y experimentos | `experiments/{runner,local,baselines,analysis,report,scenarios}.py` | 108 filas: 72 `FEASIBLE`, 36 `UNKNOWN`; B y C completan 6/18 | 🟡 arnés correcto, resultados poco informativos |
| P9 | Perturbaciones y portabilidad simulada | `simulation/{controller,perturbations,portability}.py`; `adapters/` | 18 intentos: 9 `FEASIBLE`, 9 `SAFE_STOP_FAILED` | 🟡 no usa el scheduler; previsión perfecta |
| P10 | Automatización y auditoría final | `orchestration/{acceptance,codex_backend,runtime_cycle,solver_budget}.py` | `acceptance` exit 0 el 1-dic 08:05:37Z, recibo `b4218701…`; 6 invocaciones Codex reales con IDs de hilo y uso de tokens | 🟡 formalmente aceptada; ciclo real solo sobre fixture de juguete |

**Calidad de la aceptación de P10** (de `state/project_state.json` y `events.jsonl`, 4 238 eventos):
- Las 11 tareas llevan el **mismo** informe de ejecución (76 comandos, 966 artefactos, ejecutor `/root`).
- Los revisores de las dos rondas de las 11 fases son las mismas cuatro sesiones (`final_math_a2`, `final_sim_b2`, `final_math_a3`, `final_sim_b3`), con 345, 337, 256 y 127 s de ejecución total. La comprobación de unicidad es solo por tarea (`supervisor.py:462`).
- El registro fue por script: `begin`, informe, cuatro revisiones y `accept` a ≈1 s de distancia por fase.
- El auditor C ejecutó 3 comandos en 33 s.
- El presupuesto se elevó 7 veces por el propio coordinador: llamadas 40→152, reloj 3 600→108 000 s, solver 300→3 600 s. `revise_budget` no autentica al operador.
- Consumo final: 145/152 llamadas, 105 969/108 000 s, 2 615/3 600 s de solver.

---

## 5. TODO LO POSTERIOR A P10

Cronología (horas EST). Entre el cierre de P10 (1-dic 03:05) y el primer commit (17:03) hay 14 horas con una etapa previa a Git.

```text
P0 … P10   (29-nov 21:36 → 1-dic 03:05, sin Git, snapshot final c9bc1374…)
   ↓
Etapa 0   Auditoría de concurrencia y desvíos        (1-dic ≈15:00–16:14, pre-Git)
   ↓
Etapa 1   Planificador paralelo                      (1-dic 17:03–20:28)   ff8f5dd..686128f
   ↓
Etapa 2   Motor de misiones y cotas                  (1-dic 23:37 → 2-dic 00:33) ..65d60f2
   ↓
Etapa 3   Benchmark Alvik de cuello de botella       (2-dic 01:44)         7de81a9
   ↓
Etapa 4   Portfolio operativo, cachés, animación     (2-dic 01:59–02:37)   ..b5b8944
   ↓
Etapa 5   Fiabilidad                                 (2-dic 13:06–13:29)   ..c56bc8b  ← DESPLEGADO EN LA RAÍZ
   ↓
Etapa 6   Auditoría integral (informe)               (2-dic 15:58, sin código)
   ↓
Etapa 7   Implementación de la auditoría             (2-dic 17:33–21:36)   ..851f0d1  ← CANDIDATA, EN REVISIÓN
   ↓
Estado actual: campaña de cualificación de corregida11 en ejecución
```

### Etapa 0 — Auditoría de concurrencia y desvíos (pre-Git)
- **Objetivo:** comprobar si los planes aceptados por P10 aprovechan la flota.
- **Resultado** (`artifacts/concurrency_detour_audit/decision_final.json`): `production_quality_approved: false`. "Originales 4AMR/6jobs y 8AMR/12jobs tienen máximo 1 por categoría activa… Las 92 salidas históricas auditadas son seriales". Causa: "Serialización algorítmica explícita por trabajo y retorno del primer plan factible".
- **Estado:** es el motivo de todo lo que sigue. Verificado por mí en planes recién generados.

### Etapa 1 — Planificador paralelo (17 commits, +5 559/−95)
- **Objetivo:** sustituir el refinamiento serial por retemporización CP-SAT con vecindarios de reparación; cotas de makespan con asignación libre; integridad de la caché de layout.
- **Módulos nuevos:** `routing/parallel_bounds.py` (679 líneas), `parallel_timing.py` (422), `parallel.py` (368), `parallel_events.py` (347), `parallel_routes.py` (151), `validation/yaw.py`.
- **CLI:** perfil `spatial-parallel`, `--retiming-only`, `--bound-seconds`.
- **Tests:** +51 funciones (`test_parallel_planner.py`, `test_parallel_makespan_bounds.py`, `test_parallel_layout_search.py`, `adversarial/test_parallel_terminal_policy.py`).
- **Proceso:** 8 candidatos; los 4 últimos commits son correcciones halladas en revisión (poses terminales, comparación de rumbos, barridos cerrados, sentido de giro en replay).
- **Resultado declarado:** 483→155 (célula) y 1163→271 (ampliada). **Verificado parcialmente por mí:** 158 en la célula bajo carga de CPU, con 5 solapes entre trabajos consecutivos y replay válido.
- **Estado:** en `c56bc8b` y en `851f0d1`. Forma parte del sistema; es la semilla de los perfiles posteriores.
- **Nota:** "parallel" significa movimiento concurrente de vehículos en el plan. No hay hilos, procesos ni pools en ningún planificador.

### Etapa 2 — Motor de misiones y cotas (7 commits, +3 448/−38)
- **Objetivo:** planificar por órdenes de misiones de transporte compatibles y certificar cotas en el ámbito de traslación exacta.
- **Módulos nuevos:** `routing/parallel_missions.py` (488), `mission_bounds.py` (358), `mission_patterns.py` (242), `mission_work.py` (122); 5 instancias `tiny/mission_*.json`; `docs/math/ordered-mission-bounds.md`.
- **CLI:** perfil `spatial-missions`, `--warm-start`, subcomando `certify-missions`.
- **Tests:** +14 funciones.
- **Resultado declarado:** misiones frente a paralelo en 6 casos reservados: 1 victoria, 1 derrota, 4 empates, mediana de diferencia 0. El propio informe dice que el perfil es opt-in y a veces pierde.
- **Estado:** integrado. Mejora marginal sobre la etapa 1.

### Etapa 3 — Benchmark Alvik (1 commit, +66)
- **Objetivo:** demostrar el efecto de un segundo vehículo en un mapa con cuello de botella.
- **En Git:** solo `instances/demo/alvik_bottleneck.yaml`. `study.py`, `plot.py` y `reproduce.sh` están fuera del repo.
- **Resultado declarado:** 199 con un vehículo, 103 con dos, 232 el controlador reactivo. Una instancia, una ejecución cada una, sin semillas.
- **Importante:** "Alvik" es solo el nombre de un perfil simulado. No hay ninguna conexión con robots Arduino Alvik reales. El contrato original advertía contra "cifras… presentadas como medidas de Alvik".
- **Estado:** integrado como instancia de demo.

### Etapa 4 — Portfolio operativo, cachés y animación (16 commits, +1 666/−120)
- **Objetivo:** búsqueda por vecindarios sobre el incumbente (rutas, modos, órdenes, recogidas), caché de colisiones acotada, cota de dock cerrado, mejoras de reproducción en la animación.
- **Módulos nuevos:** `routing/portfolio.py` (315), `portfolio_routes.py` (286), `mission_dock_bounds.py` (142), `parallel_collision_cache.py` (106), `visualization/timeline.py` (47).
- **CLI:** perfil `spatial-portfolio`, `--bound-profile {ordered,closed-docks}`.
- **Tests:** +14 funciones.
- **Resultado declarado** (`fms_optimization/evidence/public_final_v1/comparison.csv`): 24 ejecuciones, todas `FEASIBLE`, ninguna `OPTIMAL`. Portfolio 150/343 (célula) y 270/782 (ampliada). Ganancia sobre el paralelo: 1–5 ticks (0,4–3 %) a 1,3–2× el tiempo. Pierde en un caso reservado (283 frente a 276), conservado en el informe.
- **Estado:** integrado. Documenta un `IndexError` nativo reproducible de OR-Tools 9.14.

### Etapa 5 — Fiabilidad (6 commits, +511/−45)
- **Objetivo:** recuperar incumbentes tras el fallo nativo de OR-Tools; vecindarios conjuntos de conflicto de brazo; preparación de recogidas.
- **Módulo nuevo:** `routing/portfolio_pickups.py` (95). `portfolio.py` +148, `solver_budget.py` +37.
- **CLI:** `--portfolio-strategy {portfolio,arm_repair,missions_first}`.
- **Tests:** +9 funciones. Total 501 funciones / 1 155 casos.
- **Resultado declarado:** `arm_repair` no ayudó; `missions_first` da 272/781 en la ampliada combinada al 89,98 s de un corte de 90 s.
- **Debilidad:** las ejecuciones operativas se midieron en `cacf26f`, no en el `c56bc8b` integrado; solo se rehicieron los replays.
- **Estado:** es lo desplegado en la raíz.

### Etapa 6 — Auditoría integral (informe, sin código)
- `artifacts/auditoria_integral_2026-12-02/INFORME.md`, 15:58, sobre `c56bc8b`. **31 hallazgos abiertos**, 13 de prioridad alta, con 1 155 tests pasando.
- Altos destacados: parada segura certificada a través de una violación de calendario (01); evidencia obsoleta compartida en el mismo `--out` (02); checkpoints P9 perdidos con SIGINT (03); rumbo exacto perdido (06); el layout suma ticks de distinta duración (11); el informe científico acepta el manifiesto de otra campaña (12); `status` dice completed con todas las fases en `changes_requested` (17); el paquete instalado firma planes con el hash de directorio vacío (19); tres dependencias fijadas con avisos de seguridad (22); integración protegida por `assert` (23).
- **Lectura:** cada etapa 1–5 se cerró con un "aprobado" emitido por agentes revisores y se integró en horas. La primera auditoría integral encontró 31 defectos en ese árbol aprobado.

### Etapa 7 — Implementación de la auditoría (53 commits, +6 736/−624)
- **Objetivo:** corregir los 31 hallazgos en cinco ámbitos paralelos (runtime/supervisor, simulación, físico, release, ciencia) integrados por rebase en `candidate`.
- **Módulos nuevos (11):** `domain/structured_input.py` (258); `experiments/campaign.py` (131), `portfolio_campaign.py` (281); `orchestration/product_tasks.py` (362), `integration.py` (239), `lease_index.py` (146), `seals.py` (144), `provider_io.py` (59), `publication.py` (47); `validation/controller_history.py` (149), `trajectory_history.py` (86). Además `setup.py`, `tools/` y ADR 0015.
- **Cambios mayores:** `validation/perturbations.py` +332, `supervisor.py` +304, `state.py` +284.
- **CLI:** sin subcomandos ni perfiles nuevos.
- **Tests:** +95 funciones, 0 eliminadas, 0 `skip`/`xfail`. **1314/1314 pasan (ejecutado por mí, 315 s).**
- **Dependencias:** ortools 9.14.6206→9.15.6755, pytest 8.3.5→9.2.0, setuptools 70.2.0→84.2.1, lock con hashes. Cambia el comportamiento del solver: todas las cifras de las etapas 1–5 se midieron con 9.14.
- **Ciclos de revisión:** `round1`, `gamma`, `correction-preview`, `corregida1`…`corregida11`. **Todos los anteriores terminaron en `changes_requested` o `withdrawn`**; en cada ciclo los revisores hallaron contraejemplos nuevos (desplazamiento de 22 cm aceptado, checkpoint con carga alterada aceptado, ejecución certificada hasta el tick 13 de un horizonte de 200, contador avanzado en 1 000 aceptado al reanudar…).
- **Estado de `corregida11` = `851f0d1`:** `checkpoint.json` dice `status: running`, `phase_status: review`; las 31 filas de `matriz.json` están en `estado: review, decision: null`; no existe aún veredicto A11/B11; la reevaluación global muestra P0–P10 en `changes_requested`; integración y auditor C pendientes. Libro: 75 de 100 llamadas de agente, plazo 4-dic.
- **Puntos a escrutar en la candidata:**
  1. `tests/unit/test_spacetime_enumeration.py` (commit `8daad86`): un óptimo esperado pasó de `(12,4)` a `(13,5)`. Es un cambio de oráculo; que `(13,5)` sea correcto está **NO VERIFICADO**.
  2. `orchestration/acceptance.py` (commit `3ca5854`): ≈30 líneas de revalidación independiente de portabilidad dentro de la puerta se sustituyeron por una llamada a `fms.experiments.report._portability`. La puerta de aceptación pasa a confiar en el mismo módulo que genera el informe. Equivalencia **NO VERIFICADA**.

---

## 6. Arquitectura actual

```text
                         fichero de instancia (YAML/JSON, trabajos fijos)
                                          │
                                 domain/schemas.py  (pydantic estricto, hash de contenido)
                                          │
        ┌─────────────────────────────── cli.py ───────────────────────────────┐
        │  (18 subcomandos, proceso por lotes, sin estado entre invocaciones)   │
        └──┬───────────────┬──────────────────┬────────────────┬────────────────┘
           │               │                  │                │
   scheduling/         routing/           layout/         experiments/
   CP-SAT relajado     espacial           búsqueda        campañas A/B/C
   ├ model_builder     ├ graph, pathfinding  exterior     ├ runner, scenarios
   ├ handling_model    ├ reservations (A*)   ├ search     ├ baselines
   └ fleet_model       ├ spacetime_model     ├ evaluator  ├ local (despacho voraz)
                       │   (referencia)      ├ candidates ├ analysis (bootstrap)
                       ├ decomposed (serial) ├ cache      └ report
                       ├ parallel*  ─┐       └ geometry
                       ├ parallel_missions, mission_*  post-P10
                       ├ portfolio*  ─┘
                       └ parallel_bounds, mission_bounds (cotas)
           │               │                  │                │
           └───────────────┴────────┬─────────┴────────────────┘
                                    │ plan exportado (JSON)
                    ┌───────────────┴────────────────┐
                    │                                │
              validation/                      simulation/
              (independiente del CP)           ├ engine  (eventos, transaccional)
              ├ jobshop, handling, fleet       ├ replay, spacetime_replay
              ├ spatial (discos, continuo)     ├ policies (despacho temporal)
              ├ spacetime, yaw                 ├ controller ──► adapters/ (SIMULADOS,
              ├ perturbations                  │                 libros en memoria)
              └ *_enumeration (solo tests)     ├ perturbations, portability
                    │                                │
                    └───────────────┬────────────────┘
                                    │
                            visualization/
                            animation.html autocontenido, snapshot.png, gantt.svg

   ────────────────────────── lateral, proceso de desarrollo ──────────────────────────
   orchestration/  supervisor (puertas + recibos), acceptance, snapshot, state (JSON+flock),
                   solver_budget (libro persistente que MIDE TODA llamada CP-SAT bajo <root>/state/),
                   codex_backend + runtime_cycle (subprocess a `codex`, solo fixture de 3 ficheros)
```

No existen: servidor, API REST/WebSocket, frontend, base de datos de aplicación, broker, bus de eventos, workers, hilos, asyncio, ROS 2, MQTT, OPC UA, Modbus, serie, sockets, ML/RL, LLM en el camino de planificación, memoria o base de conocimiento. Dependencias de ejecución: pydantic, PyYAML, ortools, matplotlib.

---

## 7. Componentes

| Componente | Ubicación | Responsabilidad | Entradas → Salidas | Llamado por | Persistencia | Tests | Estado | ¿Integrado? |
|---|---|---|---|---|---|---|---|---|
| Esquema de dominio | `domain/schemas.py`, `units.py` | Validar instancia, ticks, hash | YAML/JSON → `Instance` | todo | no | `test_domain.py` | ✅ | sí |
| Job shop CP-SAT | `scheduling/model_builder.py` | FJSP sin transporte | `Instance` → plan `PROCESSING_ONLY` | `cli solve --profile processing` | `plan.json` | `test_jobshop.py` | ✅ | sí |
| Manipulación CP-SAT | `scheduling/handling_model.py` | Brazos, buffers, portador abstracto | → plan `HANDLING_ABSTRACT_TRANSPORT` | cli; núcleo reutilizado por flota, referencia y cotas | `plan.json` | `test_handling.py` | ✅ | sí |
| Flota temporal CP-SAT | `scheduling/fleet_model.py` | Asignación y circuitos de vehículos | → plan `FLEET_TEMPORAL` | cli | `plan.json` | `test_fleet.py` | ✅ | sí |
| Restauración | `scheduling/replan.py` | Restaurar checkpoint (no replanifica) | checkpoint → controlador | `simulation/controller.py:218` | — | `test_perturbations.py` | 🟢 | `restore` sí; `replan()` sin llamador ⚫ |
| Grafo y rutas | `routing/graph.py`, `pathfinding.py`, `reservations.py` | Retícula de espacio libre, Dijkstra, A* con reservas | geometría → rutas | planificadores, `route`, `spatial_replay` | caché en memoria | `test_geometry.py`, `test_reservation_decomposition.py` | ✅ | sí |
| Referencia conjunta | `routing/spacetime_model.py` | CP-SAT indexado en tiempo, producción+rutas | → plan `FLEET_SPATIAL`, puede ser `OPTIMAL` | `--profile spatial-reference`; layout | `plan.json` | `test_spacetime_model.py` | ✅ en diminutas | sí; no escala |
| Descomposición serial | `routing/decomposed.py` | Semilla CP + rutas reservadas, un trabajo cada vez | → `FEASIBLE`, cota 0 | **perfil por defecto de las demos**; semilla de todos los demás | `plan.json` | `test_decomposed_pipeline.py` | 🟢 | sí; es la línea base débil |
| Planificador paralelo | `routing/parallel*.py` | Retemporización CP y reparación local | → `FEASIBLE` | `--profile spatial-parallel` | `plan.json` | `test_parallel_planner.py` | 🟢 | sí, opt-in |
| Misiones | `routing/parallel_missions.py`, `mission_patterns.py` | Órdenes de misiones | → `FEASIBLE` | `--profile spatial-missions`; defecto en Alvik | `plan.json` | `test_spatial_missions.py` | 🟠 | sí, opt-in |
| Portfolio | `routing/portfolio*.py` | Vecindarios sobre el incumbente | → `FEASIBLE` | `--profile spatial-portfolio` | `plan.json` | `test_spatial_portfolio.py` | 🟠 | sí, opt-in |
| Cotas | `routing/parallel_bounds.py`, `mission_bounds.py`, `mission_dock_bounds.py`, `mission_work.py` | Cotas inferiores analíticas y CP | → `makespan_certificate.json` | cli, `certify-missions`, layout | fichero | `test_parallel_makespan_bounds.py`, `test_ordered_mission_bounds.py` | 🟢 | sí |
| Validadores | `validation/*.py` | Comprobar planes sin el modelo | instancia+plan → informe | cli `verify`, planificadores, replay | no | adversariales y unitarios | ✅ | sí |
| Enumeradores | `validation/*enumeration.py` | Oráculo exhaustivo | — | **solo tests** | no | sí | 🟢 | solo como oráculo |
| Motor de eventos | `simulation/engine.py` | Estado lógico, avance transaccional | plan → traza | replay, políticas, controlador | traza JSON | `test_simulation.py` + adversariales | ✅ | sí |
| Controlador perturbado | `simulation/controller.py`, `perturbations.py` | Bucle síncrono simulado con retrasos y fallos | config → traza, checkpoints, libros | `simulate --replan`, `portability` | JSON/JSONL | `test_perturbations.py` | 🔵 | sí, pero no ejecuta planes CP |
| Despacho voraz | `experiments/local.py`, `simulation/policies.py` | Mayor espera + vehículo más cercano | estado → acciones | línea base A, controlador | no | `test_experiments.py` | 🟢 | sí |
| Adaptadores | `adapters/interfaces.py`, `simulated.py` | Contrato de órdenes y observaciones | — | solo `controller.py:31`, cableado | memoria | `test_adapters.py` | ⚪/🔵 | solo simulados; sin punto de inyección |
| Layout | `layout/*.py` | Enumeración o descenso local sobre lista explícita | config → selección congelada | `optimize-layout`, benchmark | directorio de salida + caché | `test_layout*.py` | 🟡 | sí |
| Experimentos | `experiments/runner.py`, `analysis.py`, `report.py` | Campañas emparejadas, bootstrap | config → `raw_runs.jsonl`, tablas, gráficas | `benchmark`, `analyze-benchmark` | ficheros | `test_benchmark_runner.py` | 🟢 | sí |
| Visualización | `visualization/*.py` | HTML/PNG/SVG desde la traza | traza → ficheros | cli | ficheros | `test_spatial_artifacts.py` | ✅ | sí |
| Supervisor | `orchestration/supervisor.py`, `state.py` | Máquina de estados de tareas, recibos, puertas | llamadas API → estado | `status`, `orchestrate`, `acceptance`; scripts externos | `state/*.json`, `events.jsonl` | `tests/orchestration/` | 🟡 | librería pasiva; no hay bucle |
| Backend Codex | `orchestration/codex_backend.py`, `runtime_cycle.py` | Invocar `codex exec` | fixture → informe | `orchestrate --runtime-cycle` | `artifacts/runtime/` | `test_real_backend.py` | ⚪ para el proyecto | solo fixture de 3 ficheros |
| Backends host/command/replay | `orchestration/backend.py` | — | — | nadie | — | `test_backend.py` | ⚫ | `HostBackend.run` siempre lanza excepción |
| Libro de solver | `orchestration/solver_budget.py` | Limitar segundos de CP-SAT | — | **toda** llamada CP | `state/solver_budget.json` | `test_solver_budget.py` | 🟢 con riesgo | sí; compartido con los tests |
| Prompts de roles | `prompts/*.md` | Instrucciones de los 6 roles | — | **ningún código los carga** | — | — | ⚫ | no |

---

## 8. Flujo end-to-end

No hay un flujo de planta "orden → planificación → ejecución → evento → replanificación". Hay dos flujos por lotes independientes.

### 8.1 Flujo nominal: `fms solve --instance instances/demo/cell.yaml --out DIR`
1. `cli.main` construye `Supervisor(args.root)` (solo fija rutas) y despacha (`cli.py:119`, `267-388`).
2. `load_instance` valida el YAML con pydantic estricto (`schemas.py:359-384`).
3. `--profile auto` lee `default_solver_profile` de la instancia → `spatial-decomposed` (`cell.yaml:421`, `cli.py:272`).
4. `routing.decomposed.solve`:
   - `production_seed`: **una** llamada CP-SAT al modelo de manipulación con `stop_after_first_solution=True` (`decomposed.py:40`). **Aquí se deciden máquinas y brazos**, con la primera solución factible.
   - Sonda de ruta diagnóstica que no se usa como plan (`:226-238`).
   - `_serial_refinement`: trabajos ordenados por inicio de la semilla, vehículos por turno rotatorio (`:146-150`), cada trabajo completo antes del siguiente mediante un reloj global (`:155`). **Aquí se deciden vehículo y ruta** (A* contra los demás vehículos tratados como obstáculos estáticos).
5. `plan.json` se escribe **antes** de verificar (`cli.py:331`).
6. `verify_bundle`: `validation.fleet.verify(spatial=True)` + `Engine.run` + `validation.spacetime.verify` (geometría continua, permanencias, objetivo de movimiento).
7. Se escriben `spatial_bundle.json`, `trace.json`, `trajectories.json`, `spatial_report.json`, `metrics.json`, `animation.html`, `snapshot.png`, `gantt.svg`.
8. Código de salida 0 solo si el informe es `executable`.

Ejecutado por mí: célula 483/358 en 2,8 s; ampliada 1163/798 en 5,0 s; ambas `verify` válidas.

Con `--profile spatial-parallel|spatial-missions|spatial-portfolio` el paso 4 cambia a una cadena: semilla serial → retemporización CP de excursiones → reparación local de eventos → rotaciones de vehículo → re-enrutado por ventanas → (misiones) → (vecindarios de portfolio). Cada candidato que mejora (makespan, movimiento) se repite en replay completo antes de retenerse (`parallel.py:49-101`).

### 8.2 Flujo perturbado: `fms simulate --perturbations cfg.json --replan`
1. `--plan` se rechaza explícitamente (`cli.py:229`).
2. `Controller` crea `Engine(spatial=True, mode='policy')` con `SimulatedHardware()` y `SimulatedVision()` cableados (`controller.py:31`).
3. `experiments.local.dispatch(controller=c)` itera: enumera intenciones candidatas desde el **estado real del motor** (no desde las observaciones), enruta, y `Controller.execute` hace avance de prueba, enclavamiento geométrico, envío de orden, avance real, checkpoint a mitad de acción y reconciliación.
4. El retraso se suma a la acción **antes de empezar** (`controller.py:38-39`) y el motor exige `fin == nominal + retraso`.
5. El plan se ensambla a posteriori con lo ejecutado (`local.py:279-286`).
6. `verify_execution` y exportación.

**Dónde se decide:** en la regla voraz de `local.py:213-239`. Ningún solver interviene. "Replan" es un registro de auditoría más volver a enumerar candidatos.

### 8.3 Mecanismos transversales
- **Máquinas de estado:** etapa de pieza (`engine.py:178`); ciclo de vida de orden simulada (aceptada → iniciada → completada/fallida/cancelada); estados de tarea del supervisor.
- **Eventos:** solo `START`/`END` y un snapshot por lote. Sin colas ni callbacks.
- **Estado persistido:** ficheros JSON/JSONL con escritura atómica y `flock`.
- **Recuperación:** checkpoints del controlador autenticados por replay del prefijo; `Supervisor.resume()` para comandos con propietario muerto.

---

## 9. Agentes

**En el FMS: ninguno.** No hay ninguna clase `*Agent`. La palabra "agent" aparece solo en `orchestration/`. Vehículos, brazos y máquinas son filas de un diccionario de estado centralizado; no hay lógica de decisión por recurso, negociación ni mensajería. El sistema es un planificador centralizado. Esto no es una "decisión centralizada disfrazada de multiagente": el proyecto nunca afirmó lo contrario, y el blueprint dice expresamente "No confundir este bucle de ingeniería con el controlador de robots".

**En el desarrollo: roles, no agentes autónomos.**

| Rol | Qué es realmente | Evidencia |
|---|---|---|
| Planificador, decisor | Sesiones del anfitrión Codex; decisor y ejecutor son ambos `/root` en P0, P1, P2 y P10 | `state/project_state.json` |
| Ejecutor | Sesión `/root`, la misma que opera el supervisor y registra las revisiones de las demás | ídem |
| Verificadores A/B | Sesiones del anfitrión con ID de texto libre (`/root/final_math_a2`…) | 344 eventos `review`, todos `backend_kind: host` |
| Auditor C | Sesión `/root/final_auditor_c`, 3 comandos, 33 s | recibos |
| Supervisor | Librería Python de puertas | `supervisor.py` |

- **Observaciones y herramientas:** las de la sesión Codex anfitriona. El supervisor no les da nada.
- **Memoria y comunicación:** ninguna entre agentes. Informes JSON escritos en ficheros y registrados por el coordinador.
- **Autonomía bajo el supervisor:** nula. No hay bucle observar→planificar→decidir→ejecutar→revisar en el código; `fms orchestrate` solo hace `resume()`, `status()` o el ciclo de juguete (`cli.py:422-433`). El bucle real vivió en scripts ad hoc dentro de `artifacts/` (`run_correction_checks.py`, `begin_after_p9.py`, `accept_frozen.py`).
- **Mensajes definidos pero no producidos por agentes despachados:** `TaskSpec`, `Decision`, `ExecutionReport`, `ReviewReport` solo se usan como validación de lo que el coordinador introduce.
- **Código muerto de agentes:** `HostBackend.run` siempre lanza excepción; `CommandBackend` y `ReplayBackend` sin referencias; `prompts/*.md` nunca se cargan; el campo `backend: host` de `orchestration.yaml` no selecciona nada y su tipo ni siquiera admite `codex`.
- **Lo único real:** 16 invocaciones de `codex exec` desde código, con IDs de hilo distintos y 54k–130k tokens de entrada cada una. Su objeto es un fixture de 3 ficheros con un fallo inyectado por el propio supervisor; `cycle.scope` dice "no project approval". La "recuperación tras interrupción" es un SIGKILL autoinfligido en un punto en reposo, con todo ya escrito.
- **Independencia:** identidad de sesión, `backend_kind`, autoridad de presupuesto y recuento de llamadas son autodeclarados. Que las sesiones fueran contextos realmente separados: **NO VERIFICADO**.

---

## 10. Scheduling y optimización

### 10.1 Qué existe

| # | Método | Problema | Variables y restricciones | Objetivo | Solver | Afirmación |
|---|---|---|---|---|---|---|
| A1 | Procesamiento (`model_builder.py:37-131`) | Job shop flexible | Inicio/fin por operación, booleano de máquina, intervalos opcionales; liberación, precedencia, `NoOverlap` con calendario | Makespan | CP-SAT | Estado literal; relajación |
| A2 | Manipulación (`handling_model.py:65-188`) | A1 + cadena física | Acciones C/D/L/PROCESS/U/C y MOVE; elección de brazo; `NoOverlap` de brazo/dock/máquina; `Cumulative` de buffer | Makespan en salida | CP-SAT | Estado literal; sin vehículos reales |
| A3 | Flota (`fleet_model.py:40-187`) | A2 + vehículos | Booleanos misión→vehículo, `add_circuit` por vehículo, compatibilidad de carga, tabla de viajes | Lexicográfico: makespan, luego movimiento | CP-SAT, 2 pasadas | `lexicographic_optimal` solo con dos `OPTIMAL` |
| A4 | Referencia conjunta (`spacetime_model.py:91-271`) | A2 + autómata (nodo, rumbo) por tick y vehículo | Tabla por tick; pares de transiciones prohibidos por disco barrido | Lexicográfico | CP-SAT | Exacto solo para el grafo, rumbos y horizonte dados |
| A5–A7 | Cotas CP (`parallel_bounds.py`, `mission_bounds.py`, `mission_dock_bounds.py`) | Relajaciones con pools de vehículos, misiones ordenadas, docks cerrados | — | Solo la cota probada | CP-SAT | `floor(best_objective_bound)` |
| B | Cotas analíticas (`parallel_bounds.py:164-274`, `mission_work.py`) | Programación dinámica por trabajo, carga de máquinas y brazos, emparejamiento húngaro | — | Cota | Python puro | `BOUND`/`INFEASIBLE`/`UNSUPPORTED` |
| C1 | Descomposición serial (`decomposed.py`) | Semilla A2 de primera solución + rutas reservadas en serie | — | Ninguno real | CP-SAT + A* | `FEASIBLE`, cota 0, gap 1,0 |
| C2–C4 | A* espacio-temporal, Dijkstra, retícula | Rutas | Estados (nodo, rumbo, tiempo); `max_states=200000` | Llegada más temprana | Python | Fallo = presupuesto o discretización, no infactibilidad |
| C5 | Paralelo (`parallel.py`) | Mejora del incumbente | — | (makespan, movimiento) | CP-SAT de offsets + A* | `FEASIBLE` |
| C6–C8 | Offsets de excursión, reparación de eventos, re-enrutado por ventana | Sub-problemas de C5 | Un offset por excursión o evento; rutas fijas | Makespan en ámbito fijo | CP-SAT / A* | — |
| C9 | Misiones (`parallel_missions.py`) | Órdenes de misiones | Enumeración completa solo con ≤4 misiones y ≤2 vehículos; si no, 3 reglas voraces + inserciones | — | Mixto | `FEASIBLE` |
| C10 | Portfolio (`portfolio.py`) | Bucle de vecindarios | Giros de recogida, compactación, atajos fuera de grafo, avance de sufijos, cambios de modo de uno en uno | — | Mixto | `FEASIBLE` |
| D | Layout (`layout/search.py`) | Elegir entre candidatos explícitos | Enumeración o descenso al vecino más cercano | Media de (makespan, movimiento) | Evaluador = planificador espacial | `FINITE_SET_OPTIMAL` solo con referencia certificada |

No hay MILP, metaheurísticas clásicas (GA, SA, tabú), RL ni ML.

### 10.2 Cuál se usa realmente

| `--profile` | Método | Certificado |
|---|---|---|
| `auto` (por defecto) | el de `default_solver_profile`; por defecto del esquema `processing` | — |
| demos `cell.yaml`, `expanded.yaml` | **C1 serial** | ninguno; `--bound-seconds` se rechaza |
| `alvik_bottleneck.yaml` | C9 misiones | cota analítica |
| `spatial-parallel/missions/portfolio` | C5 / C9 / C10 | cota analítica, o A5 con `--bound-seconds` |
| `spatial-reference` | A4 | cota CP |

### 10.3 Hallazgos
- **La asignación de máquinas apenas se optimiza en los perfiles espaciales heurísticos.** Sale de una llamada con parada en la primera solución sobre una relajación sin transporte. Solo el portfolio la revisa, un cambio de operación cada vez.
- **Las cadenas de respaldo ocultan qué algoritmo produjo el plan.** `_Search.finish` sobrescribe `method` con el nombre de la búsqueda exterior (`parallel.py:114,134`); un resultado "portfolio" puede ser la semilla sin cambios.
- **Etiquetas contradictorias en la misma ejecución.** `plan.json` dice `execution_profile: TEMPORAL_RELAXATION`, `executable: false`, `valid: null`; `spatial_report.json` dice `SPATIOTEMPORAL_VALIDATED`, `executable: true`; `metrics.json` dice `geometry_validated: false`; `verify` dice `valid: true, executable: false`. Observado por mí en la célula. Es por diseño (solo el bundle promociona), pero quien lea solo `plan.json` concluye mal.
- **La cota impresa no es la cota calculada.** La CLI imprime `best_bound: 0.0` aunque `makespan_certificate.json` tenga una positiva (`cli.py:367`).
- **`solver_invoked=false`** está escrito a mano en los planes heurísticos aunque CP-SAT sí se ejecutó (`decomposed.py:259`, `parallel.py:116,144`).
- **Topes de tiempo ocultos.** `--bound-seconds` y `--solver-seconds` se recortan en silencio a `solver_config.max_time_seconds`. `--max-iterations` vale 3 por defecto en la CLI, y con 3 el paralelo nunca re-enruta (`parallel.py:356`).
- **Presupuestos de reloj de pared.** Todos los límites son cooperativos y dependen de `time.monotonic`: el resultado depende de la carga de la máquina.
- **Decenas de constantes mágicas** (repartos 0,25/0,55/0,60/0,82, topes de 4/8/12 s, umbrales de 12 y 32 misiones) sin configuración.
- **Sin lógica por nombre de fichero o ID de instancia** (comprobado).
- **Solidez de las cotas:** revisadas por lectura sin encontrar error; dependen de que los validadores impongan la misma semántica. **NO VERIFICADO** formalmente.

### 10.4 Qué muestran los resultados guardados
- Benchmark P10 en diminutas: A (voraz) completa 18/18; B y C (CP) completan 6/18 y devuelven `UNKNOWN` en cuanto hay 2 trabajos o 2 vehículos, con 1 s de solver. La media "condicionada" A 23,67 / B 13,5 / C 12,5 compara subconjuntos distintos.
- Benchmark P10 en demos: A agota el tiempo 6/6; B y C dan idéntico 483/1163 en las tres semillas. No informa de nada.
- Post-P10: gaps de 72 % (célula) y 81,5 % (ampliada) con la cota nominal; 38–55 % con la cota de misiones ordenadas.

---

## 11. Simulación / digital twin

**No es un gemelo digital.** No hay nada físico con lo que esté sincronizado. Es un simulador de eventos discretos usado como comprobador de planes y como entorno para un despachador voraz.

- **Qué se simula:** piezas (ubicación, etapa, operación), vehículos (referencia simbólica de ubicación, carga), máquinas (propietario), brazos (acción activa), buffers (piezas y reservas). Nueve tipos de acción.
- **Fidelidad:**
  - El motor es lógico-temporal: no tiene coordenadas.
  - La geometría vive en `validation/spatial.py`: disco de radio + margen sobre segmentos lineales, tope de velocidad, tope angular por cuarto de vuelta, regla diferencial de avance según rumbo. Sin aceleración, deslizamiento, batería ni error de localización.
  - Brazos: solo tiempo, capacidad 1, alcance circular. Sin cinemática ni interferencia brazo-brazo.
  - Fuente y sumidero ilimitados.
- **Bucle principal:** no es una lista de eventos futuros. `Engine.run` construye el conjunto ordenado de ticks de inicio/fin y llama a `advance(t)`, un lote transaccional con retroceso ante violación (`engine.py:180-241`).
- **Tiempo:** ticks enteros, redondeo al alza con aritmética racional.
- **Estocasticidad:** ninguna en el motor. Las perturbaciones son `SHA-256(semilla:categoría:id) mod rango`: deterministas e independientes del orden.
- **Reproducibilidad:** el replay es determinista. El despacho y los planificadores **no**: dependen de plazos de reloj de pared, y `plan.runtime` (tiempo de pared) está dentro del contenido hasheado, así que `plan_hash` y `trace_hash` cambian en cada ejecución.
- **¿Fuente de verdad?** Para planes nominales sí, junto con el validador geométrico. Con matices:
  - En modo espacial el motor **no comprueba la duración de los movimientos** ni el destino de `EMPTY_MOVE` (`engine.py:72,103`); el despachador parchea `e.duration` en caliente (`local.py:102`). Una traza `COMPLETED` del motor sola no prueba factibilidad física.
  - El comprobador de ejecuciones perturbadas reutiliza el mismo `Engine` que las produjo (`validation/perturbations.py:21-25`), y el enclavamiento de seguridad del controlador es la propia función geométrica del validador. Un error ahí es de modo común.
- **Lógica duplicada:** la conversión a ticks está implementada cinco veces (`engine.py:14`, `validation/jobshop.py:9`, `validation/handling.py:13`, `validation/spacetime_enumeration.py:14`, `domain/units.py:8`). Es redundancia deliberada para independencia, con la misma semántica.
- **Comprobaciones vacuas en las demos:** las tres demos tienen 0 obstáculos y calendarios vacíos, así que todas las comprobaciones de obstáculo y calendario no se ejercitan en ellas.
- **Detección de interbloqueo inexistente:** el estado `DEADLOCK` es inalcanzable; nunca se construye un grafo de esperas (`diagnostics.py:12`, `policies.py:99`).
- **Perturbaciones modeladas:** retraso entero ≥0 en proceso y manipulación, latencia de observación, acuse perdido, envío duplicado, un fallo inyectado. **No modeladas:** tiempo de viaje, averías de máquina, órdenes nuevas, vehículo que se detiene, duraciones más cortas.

---

## 12. Integración hardware

Búsqueda en todo `src/fms` de `socket`, `serial`, `mqtt`/`paho`, `rclpy`/`rospy`, `opcua`/`asyncua`, `modbus`, `requests`/`urllib`/`http`, `websocket`, `flask`/`fastapi`, `sqlite`/`sqlalchemy`, `redis`/`kafka`/`zmq`/`grpc`, `asyncio`: **cero coincidencias reales**. `subprocess` y `threading` solo en `orchestration/` para lanzar la CLI de Codex.

| Dispositivo / protocolo | Clasificación | Evidencia |
|---|---|---|
| Canal de órdenes a AMR / brazo / PLC | **STUB** | `HardwareAdapter` es un `Protocol` (`interfaces.py:139-148`) sin más implementación que la simulada; nunca se usa en anotaciones ni `isinstance` |
| `SimulatedHardware` | **SIMULACIÓN** | Libro idempotente en memoria (`simulated.py:26-103`); no mueve nada |
| Visión / percepción | **STUB + SIMULACIÓN** | `VisionAdapter` es un `Protocol`; `SimulatedVision` recibe copias del estado del motor; no hay cámara, imagen ni detección |
| Robots Arduino Alvik | **SOLO NOMBRE** | `alvik_bottleneck.yaml` es una instancia simulada |
| ROS 2, MQTT, OPC UA, Modbus, serie, sockets, REST, WebSocket | **NO EXISTE** | búsqueda anterior |
| CNC, cintas, sensores, Raspberry Pi | **NO EXISTE** | — |

- Los registros de adaptador imponen `simulated: Literal[True]` y rechazan cualquier otro valor (`interfaces.py:34-41`).
- `Controller` instancia los simulados directamente (`controller.py:31`): **no hay punto de inyección** para un adaptador real.
- En el mismo equipo existen un testbed ROS 2 (`~/shipyard_core_final_testbed`), workspaces ROS y un `MES_dashboard.py` en ejecución. **No hay ninguna referencia cruzada** entre ellos y `fms_project` en ninguno de los dos sentidos (comprobado por búsqueda).

---

## 13. Datos y experimentos

### 13.1 Tamaño real: 45 GB, no 11 GB

| Clase | Tamaño | % | Nota |
|---|---|---|---|
| 62 virtualenvs (21 en la raíz, 41 en `artifacts/`) | 23,4 GB | 52 | Regenerables; ninguno reubicable |
| Registros de orquestación (`events.jsonl` ×16+, libros, SQLite) | ≈13,3 GB | 30 | `state/events.jsonl` solo: 11,08 GB |
| Evidencia de resultados (bundles, planes, recibos, HTML, CSV) | ≈8 GB | 18 | ≥2,0 GB son copias idénticas |
| Wheels, kits, `.pyc`, `pytest_tmp`, builds | ≈2,3 GB | 5 | Regenerables |
| **Código, tests, docs, instancias y los dos `.git`** | **<25 MB** | **0,05** | |

- **No hay** modelos ML, checkpoints, pickles, parquet, npy, ROS bags, vídeo, PDF ni notebooks.
- Sí hay: 199 `.pb` (25 MB, aparentemente modelos CP-SAT; contenido NO VERIFICADO) y 327 SQLite (150 MB, bases de sesión de la CLI de agente y libros de presupuesto).
- 90 copias de `src/fms/cli.py` fuera de `site-packages`.
- `gantt.svg` de la demo ampliada: 27 copias con el mismo hash desde P6 hasta P10. El plan de la demo ampliada no cambió entre P6 y P10.

### 13.2 Por grupo

| Grupo | Tamaño | Origen | Trazabilidad | ¿Generador en `src`? |
|---|---|---|---|---|
| `p0`–`p5` | 11–66 MB | Puertas de fase | Solo hash de snapshot; árbol no recuperable | CLI sí; scripts `run_checks.py` en artefactos |
| `p6`–`p9` | 236–711 MB | Demos, layout, benchmarks, perturbaciones | Manifiestos con snapshot, config, semilla, hashes | CLI sí |
| `p10` | 436 MB | Aceptación final (`final`, `final2`, `final3`) | **La mejor:** recibo por comando con argv, snapshot, hashes de entrada y salida | sí |
| `concurrency_detour_audit` | 206 MB | Etapa 0 | Decisión con snapshot | scripts en el directorio |
| `parallel_planner_upgrade` | 5,3 GB | Etapa 1 | Commits + manifiestos | perfil sí; scripts fuera |
| `mission_certification` | 890 MB | Etapa 2 | Decisión con commit `65d60f2` | `certify-missions` sí |
| `alvik_bottleneck` | 92 MB | Etapa 3 | Manifiesto 20/20 verificado; sin snapshot de código | `study.py` fuera |
| `fms_optimization` | 1,3 GB | Etapa 4 | Commit `b5b8944`, 1 523 hashes | conductores de campaña **fuera** de `src` |
| `fms_reliability` | 628 MB | Etapa 5 | Commit `c56bc8b` | conductores fuera |
| `auditoria_integral_2026-12-02` | <400 KB | Etapa 6 | Referencia `9a2a0198…` = `c56bc8b` | — |
| `implementacion_auditoria_2026-12-02` | 17 GB | Etapa 7, **en curso** | Commits por build | 28 venvs, 14 builds, 12 copias completas del árbol |

### 13.3 Integridad y reproducibilidad
- Comprobaciones de hash recalculadas: manifiesto P10 117/117; recibos de solve de célula y ampliada 9/9 cada uno; recibo de benchmark 523/523; manifiesto Alvik 20/20.
- **Reproducible hoy:** las cifras de las demos por defecto (483/1163, ejecutado por mí, idénticas a las de P10).
- **Reproducible en principio:** todo lo posterior a `ff8f5dd`, porque el commit existe. Pero los conductores no están versionados y los resultados dependen de tiempo de pared y de OR-Tools 9.14.
- **No reproducible:** el código de P0–P9 en sus snapshots de aceptación.
- **Frágil:** 306 de 1 230 ficheros de `p10/final3` incrustan `/home/isecapstone/fms_project`; la caché de layout valida rutas absolutas.
- Sin instancias de literatura ni benchmark externo: todo son instancias construidas a mano.

### 13.4 Lo que no debería estar
- `/home/isecapstone/fms_project_audit_2_12_2026.zip` (332 MB): **archivo truncado e inservible**. Sin directorio central; sus 1 993 entradas son todas de `.venv-browser/`. No contiene código, artefactos ni estado. Es un intento abortado de comprimir el proyecto.
- `build/lib/fms`: obsoleto (48 diferencias con `src`, faltan 14 módulos de routing). Puede sombrear imports.
- `src/fms_research.egg-info`: obsoleto.
- 8 `state/.checkpoint-*`: temporales huérfanos de escrituras atómicas del libro de solver interrumpidas por SIGKILL.
- `state/checkpoint.json`: nota manual congelada en P9 (`project_completed: false`); ningún código la lee.

### 13.5 Secretos
- Escaneo por patrones de claves (AWS, OpenAI, GitHub, Slack, Google, PEM) en `src`, `tests`, `docs`, `prompts`, `experiments`, `instances`, `.github`, blueprint, README y los JSON de `state/`: **0 coincidencias**.
- `artifacts/p8/a2/auth.json` es un recibo de comando, no una credencial.
- **NO VERIFICADO:** el `events.jsonl` de 11 GB, sus copias y las bases SQLite de sesión de agente. Son el lugar más probable para prompts, identificadores de sesión o volcados de entorno. Tratar como sensibles antes de compartir.
- Rutas absolutas en `src`, `tests`, `instances`, `experiments`, `docs`: 0 coincidencias. El código está limpio.

---

## 14. Tests

Sistema: pytest (`pyproject.toml`: `testpaths=["tests"]`, `pythonpath=["src"]`). Sin `conftest.py`. Sin hardware posible. Ejecutados por mí sobre copias aisladas.

| Árbol | Encontrados | Ejecutados | Pass | Fail | Skip | Errores | Tiempo |
|---|---|---|---|---|---|---|---|
| `c56bc8b` (raíz) | 57 ficheros, 501 funciones, 1 155 casos | 1 155 | **1 155** | 0 | 0 | 0 | 220 s |
| `851f0d1` (candidata) | 65 ficheros, 596 funciones, 1 314 casos | 1 314 | **1 314** | 0 | 0 | 0 | 315 s |

Desglose de `c56bc8b`: unit 428, integration 321, adversarial 315, orchestration 91.

**Cobertura:** no medida. No hay `coverage` ni `pytest-cov` en ninguno de los 62 entornos y no añadí herramientas. **NO VERIFICADO.**

**Qué cubren bien:**
- Mutación de planes: corrupción de duración, máquina, brazo, buffer, dock, trayectoria, y detección con violación identificable.
- Enumeración independiente como oráculo de óptimo en instancias diminutas.
- Geometría: puerta estrecha, choque frontal, barridos cerrados, tolerancia de rumbo.
- Supervisor: reanudación, revisión obsoleta, presupuesto, barrera de lanzamiento.
- Integración por CLI real con subprocesos.

**Qué falta o engaña:**
- **`test_required_demo_pipeline` fija por aserto la debilidad:** exige `best_bound == 0`, `bound_kind == 'trivial_nonnegative'` y `stage == 'seed_fixed_window_probe'`. Pasa porque el resultado es serial y sin cota. No prueba calidad.
- El oráculo exhaustivo conjunto solo admite 1 trabajo, 1 operación, 1–2 vehículos. Entre eso y las demos no hay verificación de optimalidad.
- Sin tests basados en propiedades (no hay `hypothesis`).
- Sin tests de rendimiento ni de regresión de calidad de plan (ningún test afirma "makespan ≤ X" para los perfiles post-P10 en las demos).
- Sin test de reproducibilidad de hashes entre dos ejecuciones idénticas.
- Sin test de que las observaciones de visión afecten a las decisiones (no lo hacen).
- `test_real_backend.py` no invoca Codex real (no hay `codex` en el `PATH` y aun así pasa); prueba el transporte.
- Los tests se ejecutan contra el código fuente (`pythonpath=src`), no contra el paquete instalado; la candidata añade un trabajo de CI para el wheel.
- **Efecto lateral peligroso:** ejecutar `pytest` desde la raíz del proyecto gasta el presupuesto global de solver (ver P-03). Por eso lo ejecuté desde una copia sin `state/`.
- CI (`.github/workflows/ci.yml`): coherente sobre el papel, **sin evidencia de haberse ejecutado nunca**.

---

## 15. Problemas encontrados

### CRÍTICO

```text
ID: P-01
Severidad: CRÍTICO
Archivo: (repositorio) artifacts/mission_certification/worktree/.git, artifacts/parallel_planner_upgrade/worktree/.git
Descripción: Todo el historial del proyecto vive en dos repos anidados dentro de un directorio llamado
  artifacts/, en un solo disco, sin push al remoto, sin main ni tags, con 60 worktrees enlazados por
  rutas absolutas. La raíz no es un repositorio.
Evidencia: `git status` en la raíz falla; no existen refs/remotes/github/*; `git worktree list` da 55+5.
Impacto: Una limpieza de artifacts/ (27 GB, tentadora) o un fallo de disco destruye 122 commits y la
  única versión recuperable del código aceptado por P10.
Cómo verificarlo: git -C artifacts/mission_certification/worktree for-each-ref refs/remotes
Solución: Crear un repo canónico fuera de artifacts/, con main, tags en ff8f5dd, c56bc8b y 851f0d1,
  y hacer push. Antes de cualquier limpieza.
```

```text
ID: P-02
Severidad: CRÍTICO
Archivo: state/project_state.json; orchestration/supervisor.py:120-126, 181-208, 671-682
Descripción: El estado dice status=completed con P0–P10 accepted para el snapshot c9bc1374…, pero el
  árbol raíz es 9a2a0198… (68 ficheros distintos). El estado en caché no se invalida al cambiar el código.
Evidencia: Hash recalculado de ff8f5dd = c9bc1374…; hash del árbol actual = 9a2a0198….
Impacto: Cualquier afirmación "el proyecto está aceptado" referida al código actual es falsa. Además
  `fms status` y `fms orchestrate` ESCRIBEN: persistirían la invalidación dejando status=completed con
  todas las fases en changes_requested. `fms acceptance` devolvería 3 y añadiría ≈16 MB al journal.
Cómo verificarlo: Leer _reconcile_acceptance; NO ejecutar en la raíz sin copia de state/.
Solución: status de solo lectura; derivar el estado del proyecto en cada guardado; congelar el reloj al
  completar. Archivar state/ como evidencia histórica de ff8f5dd y no reutilizarlo.
```

```text
ID: P-03
Severidad: CRÍTICO
Archivo: orchestration/solver_budget.py:116-123, 133-159, 196-215
Descripción: Toda llamada CP-SAT hecha con cwd o --root en un directorio que contenga
  state/project_state.json se carga al libro global del proyecto. Los tests también. Al agotarse,
  todo solve devuelve UNKNOWN sin buscar.
Evidencia: Libro: límite 3600 s, cargado 2614,77, restante 985,23; 21 021 concesiones con mediana de
  4,6 ms (perfil de tests unitarios); 447 llamadas denegadas; 183 concesiones colgadas en running.
Impacto: Unas pocas ejecuciones más de pytest o de solve desde la raíz dejan la CLI incapaz de resolver
  nada desde ese directorio, de forma silenciosa. Además, cada solve reescribe 7 MB con fsync dos veces.
Cómo verificarlo: Comparar un solve en la raíz con uno en una copia sin state/.
Solución: Aislar tests y uso de investigación del libro de orquestación; fallo ruidoso con código de
  salida propio al agotarse; recuperar concesiones de procesos muertos.
```

```text
ID: P-04
Severidad: CRÍTICO (integridad del proceso)
Archivo: orchestration/supervisor.py:415-424, 456-463, 601-625, 644-662, 80-97
Descripción: Identidad de sesión, backend_kind, autoridad para ampliar presupuesto y recuento de
  llamadas del anfitrión son autodeclaraciones sin autenticar. La unicidad de revisores es solo por tarea.
Evidencia: Mismas 4 sesiones revisoras y mismo informe de ejecución en las 11 fases; decisor = ejecutor =
  /root en P0, P1, P2, P10; 7 ampliaciones de presupuesto por el propio coordinador; host_session_usage.json
  editado a mano; 3 tipos de evento en el journal que no existen en src.
Impacto: La "aceptación independiente en dos rondas" no es demostrable. No invalida el código, sí invalida
  usar la aceptación como argumento de calidad.
Cómo verificarlo: Agrupar revisiones por reviewer_session_id en project_state.json.
Solución: Ligar recibos e informes a sesiones lanzadas por el supervisor; reglas entre tareas; token de
  operador para revise_budget.
```

### ALTO

```text
ID: P-05
Severidad: ALTO
Archivo: instances/demo/cell.yaml:421, expanded.yaml:783; routing/decomposed.py:40, 146-187
Descripción: El perfil por defecto de las demos es la heurística estrictamente serial con primera
  solución factible, 3–4× peor que los planificadores post-P10 que ya están en el mismo árbol.
Evidencia: Ejecutado: 483 y 1163, cero solapes entre trabajos; spatial-parallel da 158 con 5 solapes.
Impacto: El comando del contrato y el test de demos exhiben el peor resultado del sistema.
Cómo verificarlo: fms solve --instance instances/demo/cell.yaml frente a --profile spatial-parallel.
Solución: Cambiar el perfil por defecto de las demos; reescribir test_required_demo_pipeline para exigir
  concurrencia y una cota positiva.
```

```text
ID: P-06
Severidad: ALTO (validez de la afirmación)
Archivo: cli.py:227-229; simulation/controller.py:38-39, 64-87, 216-230; experiments/local.py:111-185; scheduling/replan.py
Descripción: La "replanificación ante perturbaciones" no ejecuta ni repara un plan CP-SAT. Es un
  despachador voraz serial con previsión perfecta del retraso; las observaciones no influyen en decisiones;
  el viaje nunca se perturba; lost_ack y duplicate_submit solo añaden filas de registro.
Evidencia: --plan rechazado en ese modo; candidatos leídos de e.state; perturbations.py:43 devuelve 0
  para movimientos.
Impacto: No se puede concluir nada sobre la robustez del scheduler a partir de P9.
Cómo verificarlo: plan.method == 'local_dispatch' en cualquier perturbation_bundle.json.
Solución: Ejecutar un plan espacial nominal con re-resolución dirigida por eventos, o renombrar y acotar
  la funcionalidad.
```

```text
ID: P-07
Severidad: ALTO
Archivo: orchestration/codex_backend.py:45, 53-57; runtime_cycle.py; backend.py:25-28; cli.py:422-433
Descripción: No existe orquestador. El único backend invocable exige que el workspace sea exactamente
  {SPEC.txt, check.py, helper.py} y usa un prompt fijo. Los prompts de roles nunca se cargan.
Evidencia: ValueError("unexpected fixture files") con cualquier otro workspace; grep de prompts/ en src = 0.
Impacto: El requisito 6 del contrato ("backend operativo invocable… coordinación manual no satisface")
  se cumple solo para un juguete.
Solución: Generalizar el backend (worktree por tarea, prompts desde prompts/) y escribir el bucle real,
  o declarar el requisito como no cumplido.
```

```text
ID: P-08
Severidad: ALTO
Archivo: orchestration/supervisor.py:99-107; state/events.jsonl
Descripción: Cada evento incrusta el estado completo ("checkpoint": state). Crecimiento cuadrático.
Evidencia: 4 238 eventos, 11 080 994 796 bytes; la línea crece de 735 B a 7,96 MB.
Impacto: 11 GB de disco, ≈50 MB de escritura con fsync por comprobación, lecturas de 17 MB por operación.
Solución: Journal de deltas, compactación periódica, deduplicar manifiestos e historial por tarea.
```

```text
ID: P-09
Severidad: ALTO
Archivo: rama auditoria-dic02/candidate (851f0d1); artifacts/implementacion_auditoria_2026-12-02/checkpoint.json
Descripción: Los 31 hallazgos de la auditoría integral siguen abiertos en el árbol desplegado. Su
  corrección existe, pasa 1314 tests, pero no está aceptada ni desplegada tras 11 ciclos en los que cada
  revisión encontró contraejemplos nuevos.
Evidencia: matriz.json con 31 filas estado=review, decision=null; builds anteriores changes_requested o withdrawn.
Impacto: El árbol raíz tiene 13 defectos de prioridad alta conocidos. La no convergencia sugiere que la
  superficie de "evidencia autenticada" es demasiado grande para cerrarse por contraejemplos.
Solución: Ver sección 22, acción crítica 3.
```

```text
ID: P-10
Severidad: ALTO
Archivo: orchestration/supervisor.py:538-599, 516-536, 283-320
Descripción: Una invocación de agente que queda en running es irrecuperable (resume() la ignora, no hay
  abandono) y bloquea comprobaciones, invocaciones y aceptación. run_check deja concesiones running si
  escapa una excepción no prevista.
Cómo verificarlo: Matar el proceso durante backend.run y llamar a run_check.
Solución: Registrar PID y hora de arranque; marcar como incierta en resume; añadir abandono explícito.
```

```text
ID: P-11
Severidad: ALTO (reproducibilidad científica)
Archivo: artifacts/{parallel_planner_upgrade,mission_certification,fms_optimization,fms_reliability,implementacion_auditoria_2026-12-02}/*.py
Descripción: Los scripts que condujeron las campañas post-P10 y generaron las cifras publicadas (≈130
  scripts, ≈10 000 líneas) están fuera de control de versiones. Fiabilidad midió en cacf26f, no en el
  c56bc8b integrado. La candidata cambia OR-Tools 9.14→9.15.
Impacto: Las cifras 483→150 y 1163→270 no son reproducibles por un tercero con un clon.
Solución: Mover los conductores a src/ o tools/ versionados; repetir la campaña sobre el commit final.
```

### MEDIO

| ID | Archivo | Descripción | Verificación | Solución |
|---|---|---|---|---|
| P-12 | `domain/schemas.py:276-313` | Las comprobaciones de vehículo (referencia inicial, `terminal_parking_id` inexistente, sobrecapacidad inicial) están anidadas bajo `if self.fleet_transport is not None`. Las demos no tienen `fleet_transport`. **Ejecutado por mí:** un `terminal_parking_id: 'NOPE'` en `cell.yaml` se acepta. | `Instance.model_validate` de una demo mutada | Sacar el bloque de la rama |
| P-13 | `experiments/local.py:56,90,98,215,244,286`; plazos en `routing/` | No reproducibilidad: decisiones dependientes de `time.monotonic()` y `plan.runtime` dentro del contenido hasheado | Ejecutar dos veces y comparar `plan_hash` | Excluir tiempos del hash; presupuestos por recuento de nodos |
| P-14 | `simulation/engine.py:72-73,103`; `local.py:102` | En modo espacial el motor acepta cualquier duración de movimiento | `MOVE` con `end == start` entre docks distintos | Cota inferior distancia/velocidad, o documentar que el motor no es autónomo |
| P-15 | `routing/parallel.py:114,134`; `cli.py:367`; `decomposed.py:259` | Etiquetas engañosas: `method` sobrescrito, `best_bound: 0.0` impreso con certificado positivo, `solver_invoked=false` falso, `plan.json` como `TEMPORAL_RELAXATION` de un plan validado | Comparar `plan.json`, `spatial_report.json`, `metrics.json`, certificado | Campo `winning_stage`; imprimir la cota del certificado; promocionar el plan tras validar |
| P-16 | `experiments/runner.py:88-89` | `except Exception` convierte errores de programación en filas `ERROR` y la campaña termina `FINISHED` | Inyectar un `TypeError` | Capturar solo errores de dominio; guardar traza |
| P-17 | `experiments/analysis.py:169-171`; `runner.py:82-105` | `budget_comparability='verified_presets'` compara un campo idéntico por construcción; los presupuestos reales difieren entre A y B/C | Leer `effective_budget` en `raw_runs.jsonl` | Comparar presupuesto efectivo o renombrar |
| P-18 | `validation/perturbations.py:20-38`; `controller.py:97-102` | El comprobador "independiente" de ejecuciones perturbadas reutiliza el motor que las produjo | Grafo de imports | Reconstrucción sin motor, como en el caso nominal |
| P-19 | `layout/search.py:201-204` | El refinamiento prioriza candidatos sin cota; los de geometría inválida nunca se dominan y consumen plazas de `max_finalists` | Config con un candidato inválido y `max_finalists: 1` | Restringir a candidatos elegibles |
| P-20 | `routing/decomposed.py:222` | Semilla `INFEASIBLE` o `MODEL_INVALID` se informa como `UNKNOWN`: se descarta una prueba real de infactibilidad | Instancia con horizonte insuficiente | Propagar el estado con texto de alcance |
| P-21 | `orchestration/snapshot.py:6-27` | El snapshot excluye por nombre base a cualquier profundidad (`build`, `state`, `artifacts`…): `src/fms/build/x.py` sería importable y no hasheado. Además incluye docs: cualquier edición de documentación invalida checkpoints y caché | Crear el fichero en una copia y comparar hashes | Excluir solo rutas de nivel superior; identidad de ejecución solo con `src/` y el lock |
| P-22 | `orchestration/codex_backend.py:62-66`; `backend.py:49-51` | El proceso del agente sobrevive a la muerte del padre, con `workspace-write` y `approval_policy="never"` | Matar el runner y `pgrep codex` | Señal de muerte del padre |
| P-23 | `cli.py:445`; `validation/spatial.py:231,278`; `routing/spacetime_model.py:229-232` | `next(...)` sin valor por defecto y tipos de excepción no capturados producen trazas en vez de códigos documentados. **NO VERIFICADO** por ejecución | Lectura | Capturar y devolver diagnóstico |
| P-24 | `requirements.lock` (raíz) | Tres dependencias fijadas con avisos de seguridad (protobuf, pytest, setuptools), según la auditoría integral; lock sin hashes. Corregido en la candidata | Hallazgo 22 de `auditoria_integral` | Desplegar la candidata |
| P-25 | `routing/parallel_bounds.py:367`; `mission_bounds.py:173-176`; `cli.py:45` | Topes silenciosos: `--bound-seconds` recortado; `--max-iterations 3` desactiva el re-enrutado | Comparar `requested_seconds` con el flag | Respetar o rechazar |

### BAJO

- **P-26** `simulation/diagnostics.py:12`: estado `DEADLOCK` inalcanzable.
- **P-27** `cli.py:331`: `plan.json` escrito antes de verificar y dejado en disco si es inválido.
- **P-28** `cli.py:237-239`: `simulate --replan` sin perturbaciones ejecuta el despacho nominal dos veces.
- **P-29** `domain/schemas.py:380-381`: claves YAML duplicadas se resuelven en silencio (corregido en la candidata).
- **P-30** `orchestration/state.py:44-48`: una cola rota del journal se pega al siguiente registro.
- **P-31** `state/.checkpoint-*`: temporales huérfanos nunca barridos.
- **P-32** `simulation/controller.py:233-237`: fila de parada segura añadida después de calcular el checkpoint.
- **P-33** `routing/reservations.py:157-166`: la prioridad de A* omite el giro final; la llegada no es mínima garantizada con rumbo final requerido.
- **P-34** `routing/graph.py:97-101`: posible nodo duplicado a ≈1e-16 con resoluciones como 0,1. **NO VERIFICADO**; las demos usan 1,0 y 2,0.
- **P-35** Pyflakes: 5 imports sin usar, 3 variables locales sin usar, 2 redefiniciones en `cli.py:161,199`.
- **P-36** `cli.main`: 402 sentencias en una función; `local.dispatch` 308; `fleet.verify` 267.
- **P-37** `experiments/runner.py:70-71`: las semillas réplica no varían el método A.

Descartado: división por cero en `parallel_bounds.py:254-262` con instancia sin operaciones. El esquema exige `operations` con `min_length=1` (`schemas.py:178`).

---

## 16. Código muerto / legado / desconectado

| Elemento | Ubicación | Situación |
|---|---|---|
| `HostBackend`, `CommandBackend`, `ReplayBackend` | `orchestration/backend.py` | ⚫ Sin referencias en `src`; `HostBackend.run` siempre lanza excepción |
| Prompts de roles | `prompts/*.md` (6 ficheros) | ⚫ Ningún código los carga |
| Campo `backend` | `orchestration.yaml`, `schemas.Budget.backend` | ⚫ Configuración muerta |
| `global_runtime_verified` | `supervisor.py:116` | ⚫ Solo se escribe |
| `replan()` | `scheduling/replan.py:30` | ⚫ Sin llamador; el módulo no replanifica |
| `generate_candidates` | `layout/candidates.py:104` | ⚫ Sin llamador; la CLI solo lee listas explícitas |
| `gap_against_validated_exact_plan` | `routing/parallel_bounds.py:650` | ⚫ Único productor de `lexicographic_optimum_proven`, sin llamador |
| Políticas `fixed_timing`, `no_routes`, `no_modes`, `no_cache`, `no_anchor` y parámetros `cold_seed_share`, `legacy_reserve_seconds`, `baseline_seconds`, `progress` | `routing/portfolio.py:19-20` | ⚫ Ningún llamador en `src` (solo scripts de ablación fuera del repo) |
| `overlaps()` | `domain/units.py:64` | ⚫ Sin llamador |
| `SimulatedHardware.cancel` | `adapters/simulated.py:85` | ⚫ Sin llamador en `src` |
| Protocolos `HardwareAdapter`, `VisionAdapter` | `adapters/interfaces.py:139-155` | ⚪ Exportados, nunca usados |
| `classify_block` (rama `DEADLOCK`) | `simulation/diagnostics.py` | ⚫ Parámetros nunca pasados |
| `Controller.final_bundle` | escrito en `local.py:293` | ⚫ Nunca leído |
| Enumeradores | `validation/enumeration.py`, `fleet_enumeration.py`, `spacetime_enumeration.py` | Solo tests; intencionado |
| Sonda de ruta diagnóstica | `routing/decomposed.py:226-238` | Gasta hasta 10 s en una ruta que no se usa |
| `build/lib/fms`, `src/fms_research.egg-info` | raíz | ⚫ Obsoletos |
| `state/checkpoint.json` | raíz | ⚫ Nota manual de P9 |
| `docs/backlog.yaml` | raíz | ⚫ Todas las fases `pending` |
| Rama `mission-certification` y 14 ramas duplicadas | repos M y P | ⚫ Duplicados pre-rebase |
| 33 worktrees en HEAD separado, 62 venvs | `artifacts/`, raíz | Residuo de proceso |

No hay módulos huérfanos en `scheduling/`, `routing/` ni `layout/`: todos tienen importador.

---

## 17. Documentación desactualizada

| Afirmación documental | Evidencia | Estado |
|---|---|---|
| README: "Implementación en desarrollo… no hay aceptación global mientras P0–P10 no superen sus puertas" | `state/project_state.json`: `completed` desde el 1-dic | Desactualizado |
| README: "La ausencia de Git se resuelve con snapshots SHA-256" | Hay dos repos Git con 122 commits | Desactualizado |
| README: "La integración inicial usa sesiones reales del anfitrión; no constituye aún la automatización invocable requerida para P10" | Sigue siendo cierto en sustancia; P10 se aceptó con el fixture | Cierto, y contradice la aceptación |
| README P6: describe solo `spatial-reference` y `spatial-decomposed` | La CLI tiene además `spatial-parallel`, `spatial-missions`, `spatial-portfolio` | Incompleto; `docs/parallel-planner.md` cubre el primero; el portfolio no tiene documento propio |
| README: "`solve --instance instances/demo/cell.yaml` performs the full coordinated pipeline" | Ejecuta la heurística serial sin concurrencia | Engañoso |
| README P9: "repairs the residual work with the same serial spatial dispatcher" | Código | Confirmado, y es honesto: dice "serial dispatcher" |
| README P9: "delayed vision frames preserve capture/receive times" | Cierto, pero no afectan a decisiones | Confirmado con matiz |
| README P10: "`CodexBackend` invokes the installed Codex CLI… fresh isolated sessions" | 16 invocaciones reales | Confirmado, solo sobre el fixture |
| README: códigos de salida 0/2/3/4/5 | `cli.py` | Confirmado por lectura |
| README P1: `OPTIMAL` en `p1_alternatives` | Ejecutado: 5, cota 5 | Confirmado |
| README P6: referencia diminuta "Cmax12 and movement4" | Ejecutado: 12/4 `OPTIMAL` | Confirmado |
| `docs/backlog.yaml`: 11 fases `pending` | Estado: 11 `accepted` | Incorrecto |
| `docs/requirements.yaml`: 237 requisitos `implemented` | Una fila por línea no vacía del blueprint; 50 apuntan a un solo fichero de tests | Mecánico; no verifica nada |
| `orchestration.yaml`: `backend: host` | Ningún código lo lee | Configuración muerta |
| Contrato: "Supervisor real… tareas a agentes en sesiones independientes… coordinación manual no satisface" | Coordinación por scripts manuales | No cumplido en sustancia |
| Contrato: `python -m fms.cli orchestrate --config orchestration.yaml --resume` orquesta | Solo reconcilia | Incorrecto |
| Informes post-P10: 483→155, 1163→271 | Ejecutado: 158 en la célula bajo carga; resto no remedido | Plausible; parcialmente verificado |
| Informes post-P10: "integración aprobada" de cada etapa | Auditoría integral posterior: 31 defectos | Las aprobaciones no eran garantía |
| "Alvik" en nombres | Instancia simulada | Sin relación con hardware |
| Funcionalidad existente no documentada en el README | `--portfolio-strategy`, `--warm-start`, `--retiming-only`, `--bound-seconds`, `analyze-benchmark` parcialmente, `python -m fms.experiments.report` | Existe sin documentar |

---

## 18. Qué funciona HOY

Verificado por ejecución sobre `c56bc8b`:
- ✅ Instalación y suite completa: 1 155 tests en 220 s.
- ✅ `validate-instance` de las demos.
- ✅ Job shop CP-SAT con óptimo probado (`p1_alternatives`: 5).
- ✅ Modelo conjunto de referencia con óptimo probado en instancia diminuta (12/4) y exportación completa de plan, traza, trayectorias, animación, PNG y Gantt.
- ✅ Demo de 4 AMR / 3 máquinas / 6 trabajos y demo de 8 AMR / 6 máquinas / 12 trabajos: plan factible, `verify` válido, geometría validada, en 3–5 s.
- ✅ Planificador paralelo en la célula: 158 con trabajos solapados.
- ✅ Suite de la candidata `851f0d1`: 1 314 tests en 315 s.

Verificado por lectura de código y tests que pasan:
- ✅ Validadores independientes del constructor CP (sin imports cruzados).
- ✅ Comprobación geométrica continua y analítica de discos barridos.
- ✅ Detección de planes corrompidos por mutación.
- ✅ Motor de eventos transaccional con retroceso.
- 🟢 Cotas inferiores analíticas y CP con certificado.
- 🟢 Búsqueda de layout por enumeración con selección congelada antes de la evaluación reservada.
- 🟢 Arnés de experimentos con filas crudas, recibos y análisis recomputable.
- 🟢 Libros simulados de órdenes idempotentes.
- 🟢 Checkpoint y restauración del controlador simulado.
- ✅ Animación HTML autocontenida sin dependencias de red.
- ✅ Integridad de la evidencia de P10 (hashes).

---

## 19. Qué NO funciona todavía

- 🔴/⚪ **Un FMS en ejecución:** no hay proceso residente, entrada de órdenes, despacho en línea ni replanificación dirigida por eventos reales.
- ⚪ **Cualquier hardware:** ningún adaptador real, ningún protocolo.
- ⚪ **Visión:** sin cámara ni percepción; las observaciones simuladas no gobiernan nada.
- ⚪ **Orquestación automática de agentes:** `fms orchestrate` no orquesta.
- 🔴 **`fms acceptance` sobre el árbol actual:** fallaría (snapshot distinto, evidencia obsoleta, reloj de pared excedido 260 908 s frente a 108 000).
- 🔴 **Optimalidad en las demos:** ningún método la prueba; gaps de 38–82 %.
- 🔴 **Métodos exactos más allá de lo diminuto:** B y C devuelven `UNKNOWN` con 2 trabajos o 2 vehículos y 1 s.
- 🔴 **Replanificación con el scheduler CP-SAT** ante perturbaciones.
- 🔴 **Detección de interbloqueo.**
- 🔴 **Reproducibilidad bit a bit** de planes y trazas.
- ⚪ **Generación automática de candidatos de layout** desde la CLI.
- 🔴 **CI:** nunca ejecutado.
- No representable en el esquema: fechas de entrega, prioridades, multicarga, ensamblajes, tiempos de preparación, baterías, varias fuentes o sumideros, obstáculos no rectangulares, estado inicial con trabajo en curso, capacidad >1 en docks, máquinas, brazos o vehículos.

---

## 20. Qué parece funcionar pero no está realmente verificado

- **"P0–P10 aceptado con dos rondas independientes":** formalmente registrado; independencia real de las sesiones **NO VERIFICADA** y, por la evidencia, improbable.
- **Mejoras 483→150 y 1163→270:** verifiqué un punto (158). El resto proviene de scripts no versionados, con OR-Tools 9.14, una sola semilla o dos, un worker. La candidata usa 9.15.
- **Ventaja del portfolio sobre el paralelo:** 0,4–3 % con dos semillas. Puede ser ruido de límite de tiempo.
- **Robustez ante perturbaciones:** medida sobre un ejecutor distinto del optimizador.
- **Portabilidad a dos perfiles de robot:** 9 de 18 intentos son `SAFE_STOP_FAILED`; perfiles hipotéticos.
- **Comparación A/B/C:** en diminutas compara subconjuntos distintos; en demos B = C y A no termina.
- **Solidez de las cotas inferiores:** sin error por lectura; sin prueba formal ni oráculo a escala.
- **Corrección de los 31 hallazgos en la candidata:** código y tests existen y pasan; ninguna fila está cerrada por revisión.
- **Cambio de oráculo `(12,4)`→`(13,5)`** en la candidata.
- **Equivalencia de la puerta de aceptación** tras delegar la revalidación de portabilidad al módulo de informes.
- **Recuperación tras interrupción del supervisor:** probada solo en un punto en reposo.
- **CI de GitHub:** el flujo es coherente; que pase en un runner limpio no está comprobado.
- **Cobertura de tests:** desconocida.
- **Ausencia de secretos** en `events.jsonl` y en las SQLite de sesión.
- **Estado del remoto de GitHub.**
- **Contenido de los `.pb`.**

**Pregunta de control.** ¿Podría defenderse cada capacidad ante un profesor o un ingeniero senior mirando código y tests?
- **Sí:** modelos CP-SAT de P1–P3, referencia conjunta en diminutas, validación independiente, geometría continua, demos factibles validadas, planificador paralelo concurrente, honestidad de las etiquetas `FEASIBLE`/`OPTIMAL`.
- **No, y debe decirse así:** "FMS multiagente" (no hay agentes), "digital twin" (no hay gemelo), "integración hardware" (no existe), "replanificación del scheduler" (es un voraz), "supervisor que orquesta agentes" (es un libro de registros), "aceptación independiente" (no demostrable), "óptimo" a escala de demo (no probado), "validado en Alvik" (es una instancia simulada).

---

## 21. Nivel de madurez

**`research prototype`**, con un componente de `functional simulator` en el núcleo.

Justificación:
- Por encima de *proof of concept* y *prototype*: resuelve de punta a punta instancias no triviales con verificación independiente, 1 155 tests, instalación fijada, y una CLI coherente.
- No es *functional simulator* pleno: el simulador no es autónomo como fuente de verdad en modo espacial, la fidelidad física es baja, y el bucle cerrado con perturbaciones no ejecuta los planes del optimizador.
- Lejos de *pre-production*: sin runtime, sin hardware, sin repositorio canónico, sin CI ejecutado, con 31 hallazgos abiertos en el árbol desplegado y tres versiones divergentes.
- El proceso que lo rodea (supervisor, recibos, sellos, journals autenticados) tiene apariencia de *production-like* y consume la mayor parte del esfuerzo reciente, pero protege la evidencia de un prototipo, no un sistema.

---

## 22. Próximos pasos

### Críticas (en este orden)
1. **Salvar el historial.** Crear un repositorio canónico fuera de `artifacts/` a partir del repo M; rama `main`; tags en `ff8f5dd` (aceptado P10), `c56bc8b` (desplegado) y `851f0d1` (candidata); push a un remoto. No limpiar nada antes. Copiar aparte los ≈130 scripts conductores de campaña.
2. **Congelar `state/` como evidencia histórica** de `ff8f5dd` y dejar de ejecutar `fms` y `pytest` desde la raíz. Marcar el estado como no aplicable al código actual. No ejecutar `status`, `orchestrate` ni `acceptance` allí.
3. **Cerrar la etapa 7 con un criterio de parada.** Dejar terminar la revisión de `corregida11`. Si vuelve `changes_requested`, no abrir `corregida12`: desplegar la candidata como tronco con una lista explícita de hallazgos residuales. Once ciclos sin converger indican que se persigue una propiedad (evidencia inalterable frente a un adversario) que un prototipo de investigación no necesita.
4. **Desacoplar el libro de solver** de los tests y del uso de investigación (P-03), y hacer que el agotamiento falle de forma ruidosa.
5. **Cambiar el perfil por defecto de las demos** a un planificador concurrente y reescribir el test de demos para exigir concurrencia, una cota positiva y un makespan máximo.

### Importantes
1. **Decidir qué es el producto.** Si es investigación en scheduling: congelar la maquinaria de orquestación y dejar de ampliarla. Si es un FMS: empezar por un runtime.
2. **Repetir la campaña post-P10** sobre el commit final, con OR-Tools fijado, conductores versionados, ≥10 semillas y presupuestos deterministas (recuento de nodos en vez de reloj de pared). Sacar los tiempos del contenido hasheado.
3. **Ejecución en bucle cerrado de planes del optimizador:** ejecutar un plan espacial nominal en el controlador, revelar duraciones al completar, decidir desde las observaciones, y re-resolver con CP-SAT ante desviación.
4. **Corregir las etiquetas** (P-15): `winning_stage`, cota del certificado en la salida, promoción de `plan.json` tras validar, `solver_invoked` real.
5. **Corregir el esquema** (P-12) y endurecer el motor en modo espacial (P-14).

### Posteriores
1. **Limpieza de disco** (después de 1 y 2): borrar los 62 venvs, wheels y kits duplicados, `build/`, `egg-info`, el zip truncado, los temporales de `state/`, las ramas duplicadas y los worktrees en HEAD separado. De 45 GB a ≈1–2 GB.
2. **Rediseñar el journal** a deltas con compactación (P-08).
3. **Refactorizar** `cli.main`, las funciones de >250 sentencias y las constantes mágicas a configuración; añadir `ruff` y `coverage`.
4. **Benchmark externo:** instancias de literatura (FJSP con transporte) para situar el método.
5. **Puente a hardware,** solo tras lo anterior: punto de inyección de adaptadores en el controlador y un primer adaptador real hacia el testbed ROS 2 existente, con autorización expresa.

---

## 23. Roadmap recomendado

Tiene sentido continuar la nomenclatura, pero con una regla nueva: una fase se cierra con un criterio medible ejecutado desde un clon limpio, no con rondas de revisión de agentes.

```text
P11 — Consolidación del repositorio y de la verdad
Objetivo: Una sola versión del sistema, recuperable y reproducible por un tercero.
Cambios: Repo canónico con main, tags y remoto; desplegar la candidata (o c56bc8b + parches) como tronco;
  versionar los conductores de campaña; archivar state/ y artifacts/ históricos fuera del árbol de trabajo;
  aislar el libro de solver; actualizar README, backlog y requirements; activar CI.
Tests: CI verde en GitHub sobre un clon limpio, incluido el trabajo de wheel instalado.
Criterio de aceptación: `git clone` + 4 comandos del README reproducen la suite completa y las dos demos
  en una máquina distinta; el árbol de trabajo pesa menos de 2 GB; no queda ningún worktree en artifacts/.
```

```text
P12 — Planificador por defecto y calidad de plan defendible
Objetivo: Que el comando de demostración muestre el mejor método y que su calidad esté acotada.
Cambios: Perfil por defecto concurrente en las demos; cota analítica para todos los perfiles espaciales;
  etiquetas coherentes entre plan, informe y métricas; optimizar la asignación de máquinas en la semilla
  (resolver hasta límite, no primera solución); presupuestos deterministas.
Tests: Test de demos con concurrencia mínima, cota > 0 y makespan máximo; test de igualdad de hashes
  entre dos ejecuciones; oráculo exhaustivo ampliado a 2 trabajos / 2 vehículos.
Criterio de aceptación: Célula ≤ 160 y ampliada ≤ 280 de forma determinista; gap publicado con una sola
  definición de cota; dos ejecuciones idénticas dan el mismo plan_hash.
```

```text
P13 — Ejecución en bucle cerrado del plan optimizado
Objetivo: Que la replanificación sea del scheduler, no de un voraz.
Cambios: El controlador ejecuta un plan espacial nominal; duraciones reveladas al completar; decisiones
  desde las observaciones con latencia; re-resolución CP-SAT del trabajo residual ante desviación;
  perturbación de tiempos de viaje y bloqueo; detección real de interbloqueo; comprobador de ejecuciones
  perturbadas sin reutilizar el motor.
Tests: Con latencia 0 frente a latencia 8 las decisiones difieren; tras un retraso se conserva el pasado
  y la pieza a bordo; comparación voraz frente a replanificado en las mismas realizaciones.
Criterio de aceptación: En las demos, con retrasos sembrados, el makespan replanificado es ≤ el del voraz
  en la mayoría de las realizaciones, con replay válido en todas.
```

```text
P14 — Campaña científica reproducible
Objetivo: Resultados que resistan revisión externa.
Cambios: Instancias de literatura además de las propias; ≥10 semillas; presupuestos iguales y medidos
  entre métodos; análisis con tamaño de efecto; informe con resultados negativos y amenazas a la validez.
Tests: Regeneración de tablas y figuras desde filas crudas sin solver; comprobación de comparabilidad de
  presupuesto efectivo.
Criterio de aceptación: Un tercero regenera todas las tablas con un comando; ninguna comparación mezcla
  subconjuntos de instancias distintos sin declararlo.
```

```text
P15 — Runtime mínimo y primer puente físico (solo con autorización)
Objetivo: Pasar de planificador por lotes a servicio, y validar un caso en un robot real.
Cambios: Proceso residente con entrada de órdenes y estado; punto de inyección de adaptadores en el
  controlador; adaptador real hacia un único AMR del testbed ROS 2 en modo sombra primero (solo lectura),
  luego con órdenes.
Tests: Modo sombra comparando trayectoria planificada y observada; parada segura probada en simulación
  antes de cualquier orden física.
Criterio de aceptación: Un trabajo de una operación ejecutado por un AMR real siguiendo el plan, con
  desviación temporal medida e informada. Hasta entonces, toda afirmación sigue etiquetada como simulada.
```

P13 y P14 pueden intercambiarse según se priorice ingeniería o publicación. P15 no debe empezar antes de P11 y P13.

---

## 24. Conclusión

**¿Qué tenemos realmente construido?**
Un prototipo de investigación, por lotes y solo en simulación, que planifica producción y transporte en una célula flexible con CP-SAT y A* con reservas, y que comprueba cada plan con un validador y un simulador independientes del modelo. Resuelve con óptimo probado instancias diminutas, y produce planes factibles, concurrentes y geométricamente validados para 4 y 8 AMR, sin prueba de optimalidad. Lo rodea un aparato de proceso muy grande (supervisor, recibos, journals, 62 entornos, 60 worktrees) que documenta cómo lo construyeron agentes LLM, pero que no forma parte del sistema y cuya garantía de independencia no es demostrable. No hay agentes en el FMS, no hay gemelo digital, no hay hardware, no hay runtime.

**¿Qué falta para tener un FMS completo y defendible técnicamente?**
- *Para que sea defendible como investigación:* un repositorio canónico con una sola versión; el planificador bueno como camino por defecto; resultados reproducibles y deterministas con conductores versionados; una campaña con más semillas e instancias externas; y un lenguaje exacto sobre lo que no se afirma (óptimo, multiagente, gemelo, hardware, robustez del scheduler).
- *Para que sea un FMS:* un proceso que reciba órdenes y mantenga estado; ejecución en bucle cerrado de los planes del optimizador con replanificación real; adaptadores inyectables y al menos un dispositivo físico; un modelo de dominio con fechas de entrega, prioridades y estado inicial arbitrario. Nada de esto existe hoy.

**¿Cuál debería ser el siguiente paso inmediato?**
Poner el historial a salvo: crear el repositorio canónico con `main` y tags en `ff8f5dd`, `c56bc8b` y `851f0d1`, y hacer push a un remoto. Hoy los 122 commits que contienen todo el valor del proyecto viven en un solo disco, dentro de un directorio llamado `artifacts/`, junto a 27 GB de material desechable. Mientras tanto, no ejecutar `fms` ni `pytest` desde la raíz del proyecto.

---

## Anexo: cómo se obtuvo la evidencia

- Git: `git log/diff/cherry/range-diff/ls-tree/worktree list/for-each-ref` sobre los dos repos anidados, sin red y sin modificar refs.
- Código: lectura completa de los módulos de `scheduling/`, `routing/`, `layout/`, `simulation/`, `validation/`, `adapters/`, `experiments/`, `domain/`, `orchestration/` y `cli.py`; grafo de imports por `ast`; `pyflakes` del sistema.
- Estado: `project_state.json` y libros analizados con resúmenes; `events.jsonl` recorrido en una sola pasada en flujo, sin cargarlo.
- Ejecución (copias aisladas de `c56bc8b` y `851f0d1`, sin `state/`): suites completas; `validate-instance`; `solve` de `p1_alternatives`, `p6_joint`, `cell`, `expanded`; `verify`; `solve --profile spatial-parallel` de `cell`; validación en memoria de una instancia mutada.
- No ejecutado: nada en la raíz del proyecto; `orchestrate`, `acceptance` y `status` sobre el estado real; la CLI de Codex; campañas de benchmark; los perfiles `spatial-missions` y `spatial-portfolio` (detenidos para no interferir con la campaña en curso); acceso al remoto de GitHub.
