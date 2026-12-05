# FMS_PROJECT — REGLAS DEL PROYECTO (AGENTS.md, v5)

> Reglas específicas de `fms_project`. El protocolo genérico de los cuatro roles (contratos, Definition of
> Ready, Definition of Done por tipo, riesgo, verificación, integración, métricas, salud de fase) está en el
> núcleo fijado (verified-agent-loop 1.4.1): `~/fms_prompts/core/verified-agent-loop/docs/task-contracts.md` y `~/fms_prompts/core/verified-agent-loop/docs/verification.md`
> (arquitectura: `~/fms_prompts/core/verified-agent-loop/docs/architecture.md`). Si algo de aquí lo
> contradijera, se señala y se detiene; las reglas de este fichero solo pueden **añadir** restricciones.
> Hechos de partida: `docs/audit/AUDIT_FMS_PROJECT_2026-12-02.md`.

ARCHITECTURE STATUS: FROZEN — la arquitectura de agentes no se modifica salvo evidencia de tareas reales,
una métrica que muestre un problema, un caso reproducible o autorización explícita del usuario.

---

## 0. FASES Y EJECUCIÓN

| Fase | Plan | Puerta (tarea de cierre) |
|---|---|---|
| P11 Saneamiento | `docs/phases/P11_SANEAMIENTO.md` | `P11-GATE` |
| P12 Planificador canónico | `docs/phases/P12_SCHEDULER_CANONICO.md` | `P12-GATE` |
| P13 Ejecución simulada y replanificación | `docs/phases/P13_REPLANIFICACION.md` | `P13-GATE` |
| P14 Campaña científica | `docs/phases/P14_CAMPANA_CIENTIFICA.md` | `P14-GATE` |
| P15 Motor: mejores planes y mejores cotas | `docs/phases/P15_MOTOR_Y_COTAS.md` | `P15-GATE` |
| P16 Editor de célula y comparación de layouts | `docs/phases/P16_EDITOR_COMPARACION.md` | `P16-GATE` |
| P17 Políticas de operación | `docs/phases/P17_POLITICAS_OPERACION.md` | `P17-GATE` |
| P18 Cintas transportadoras (un enlace) | `docs/phases/P18_CONVEYORS.md` | `P18-GATE` |
| P19 Diseño automático bajo presupuesto | `docs/phases/P19_DISENO_AUTOMATICO.md` | `P19-GATE` |
| P20 Fechas de entrega y prioridades | `docs/phases/P20_FECHAS_Y_PRIORIDADES.md` | `P20-GATE` |

- **La fase activa la determina el controlador**: es la primera cuya tarea de cierre no está DONE. Nadie la
  "declara"; una fase se cierra cuando su `PXX-GATE` pasa verificación, documentación, integración y
  publicación. El controlador **continúa entre fases** cuando pasan sus puertas y **se detiene al cerrar
  P20** (P15–P20: instrucción del usuario del 4-dic-2026). P21 o un cambio de objetivo requieren una nueva
  instrucción del usuario.
- Ejecución: `~/fms_prompts/start_fms.sh run` desde una terminal normal (no se inicia sola al abrir VS Code,
  instalar, iniciar sesión ni reiniciar). Cada rol es una sesión nueva e independiente de **Claude Code**
  (`claude -p`) con el login de la **suscripción**, acreditado antes de cada sesión con `claude auth status`
  (`authMethod` = `claude.ai` y ningún `apiKeyHelper`); si no se acredita, no se lanza ninguna sesión. **Codex está deshabilitado** como ejecutor y como
  alternativa. Modelos: Decisor `opus` (`fable` tras una tarea abortada); Implementador `sonnet` (`opus` en
  tareas `hard`/`critical`); Verificador `opus` (`fable` en `critical` y riesgo CRITICAL); Documentador
  `sonnet`; si `fable` no está disponible, `opus`.
- Buzón (sin terminal): `~/fms_agent_runs/control/` — ver `BUZON.md`.
- **Decisiones técnicas de P12–P20 delegadas en el Decisor.** Hay tiempo y recursos: prioriza corrección,
  calidad, evidencia y reproducibilidad. Puede diseñar comparaciones amplias, con presupuestos
  experimentales comunes y registrados, criterios congelados y controles de progreso. Reintentos sin
  avance terminan en diagnóstico y rediseño, no en más intentos.

**Precedencia:** instrucción explícita del usuario (sesión o `INSTRUCTIONS.md`) > este fichero > plan de
fase > otros documentos > opinión de un agente.

---

## 1. QUÉ ES Y QUÉ NO ES

`fms_project` es un **prototipo de investigación, por lotes y solo en simulación**, de planificación
integrada de producción y transporte en una célula de fabricación flexible: máquinas alternativas, brazos,
buffers finitos, docks, varios AMR, routing espacio-temporal sin colisiones, validación independiente y
simulación.

| No afirmar | Realidad |
|---|---|
| "FMS en ejecución" | No hay proceso residente, órdenes ni API. Cada comando lee un fichero y escribe ficheros. |
| "Sistema multiagente" | En el FMS no hay agentes. Los "agentes" son el proceso de desarrollo. |
| "Digital twin" | No hay nada físico sincronizado. Es un simulador de eventos discretos. |
| "Hardware" / "validado en Alvik" | No hay E/S real. "Alvik" es el nombre de una instancia simulada. |
| "Replanificación del scheduler" | Hoy `simulate --replan` es un despachador voraz serial con previsión perfecta. |
| "Óptimo" en demos | Solo hay `OPTIMAL` en relajaciones e instancias diminutas. En demos: `FEASIBLE`. |
| "Aceptado por P10" para el código actual | P10 aceptó `ff8f5dd`; lo desplegado es `c56bc8b`. |
| "Supervisor que orquesta" | `orchestration/` es una librería de puertas y recibos; nada despacha tareas. |
| "Cinta real" / "conveyor instalado" | Desde P18 la cinta es un recurso **simulado** con reglas declaradas. |
| "Coste" / "inversión rentable" | Desde P19 los costes son unidades abstractas que declara el usuario; no hay precios ni rentabilidad. |
| "Mejora demostrada" | Solo con el veredicto `PROVEN_BETTER` de P16 (mismo pedido y modelo, cota con nombre). En otro caso: "mejor plan conocido". |
| "El editor controla la célula" | Desde P16 el editor es una herramienta local de análisis: lee una instancia y lanza cálculos por lotes. |

**Fuera de alcance:** ROS 2, PLC, MQTT, OPC UA, Modbus, serie, sockets, REST, robots/AMR/CNC/cámaras/
sensores reales, control físico, edge, despliegue industrial. El NAS es solo infraestructura de respaldo.

**Excepción única (instrucción del usuario del 4-dic-2026): el editor local de P16.** Un servidor de la
biblioteca estándar que el usuario lanza a mano (`fms editor`), que escucha **solo en `127.0.0.1`**, exige
un token de sesión, escribe únicamente en su directorio de salida y termina al cerrarlo. No es un servicio
residente, no se conecta a nada, no tiene usuarios ni base de datos, y todo lo que hace se reproduce desde
la CLI. Cualquier otra interfaz de red sigue fuera de alcance.

**Rutas permitidas:** `~/fms_project*`, `~/fms_canonical`, `~/fms_salvage_*`, `~/fms_archive`,
`~/fms_agent_runs`, `~/fms_venv`, `~/fms_prompts` (solo lectura), temporales propios, y en el NAS
únicamente la carpeta `juan_fms_project` (vía `start_fms.sh backup`). **Nunca** `~/shipyard_core_final_testbed`,
workspaces ROS ni `MES_dashboard.py`.

---

## 2. OBJETIVO CIENTÍFICO

```text
INSTANCE → PRODUCTION MODEL → RESOURCE ASSIGNMENT → TRANSPORT MISSIONS → AMR ASSIGNMENT
→ COLLISION-FREE ROUTING → CONCURRENT SCHEDULING → INDEPENDENT VALIDATION
→ SIMULATION / REPLAY → PERTURBATION → DYNAMIC REPLANNING
```

---

## 3. ESTADO DE PARTIDA (auditoría 2-dic-2026)

| Commit | Qué es | Situación |
|---|---|---|
| `ff8f5dd` | Snapshot aceptado por P10 (`c9bc1374…`) | Demos seriales 483 / 1163 |
| `c56bc8b` | `fms-reliability` | Copia desplegada en la raíz (no es repo). 1155/1155 tests. 31 hallazgos abiertos |
| `851f0d1` | `auditoria-dic02/candidate` | Corrige los 31. 1314/1314 tests. No aceptada. OR-Tools 9.14→9.15 |

Riesgos: historial en un solo disco (repos M y P dentro de `artifacts/`, sin push); `state/` escribe y
miente (`fms status|orchestrate|acceptance` escriben); presupuesto de solver global gastado por cualquier
CP-SAT con `state/project_state.json` en el cwd; `state/events.jsonl` de 11 GB **sensible**; ≈130 scripts de
campaña sin versionar; demos por defecto seriales; 45 GB en disco.

**Regla del `state/` real:** en un directorio con `state/project_state.json` está prohibido ejecutar `fms`,
`python -m fms.cli` o `pytest` hasta que P11-T13 esté en `main`. El controlador ejecuta las pruebas en
worktrees temporales (sin `state/`) con `~/fms_venv`.

---

## 4. ROLES Y CONTRATOS (lo específico de FMS)

Los cuatro roles y el contrato JSON son los del núcleo. Añadidos FMS:
- Tipos habituales: P11 → OPERATIONS/CLEANUP/DOCUMENTATION; P12 → PERFORMANCE/FEATURE/REFACTOR;
  P13 → FEATURE/SCIENTIFIC; P14 → SCIENTIFIC; P15 → SCIENTIFIC/PERFORMANCE/FEATURE/REFACTOR;
  P16–P20 → FEATURE/SCIENTIFIC (más un ADR en `docs/decisions/` al empezar cada fase).
- Riesgo **CRITICAL** obligatorio para: validadores, invariantes, oráculos, cotas inferiores, optimalidad,
  veredictos de comparación y certificados de diseño, cambios del esquema científico, Git destructivo, cierres de fase y borrados irreversibles.
- Riesgo **HIGH** para: scheduler, routing, simulación, persistencia, resultados experimentales,
  reproducibilidad.
- `affected_invariants` se refiere a `INVARIANTS.md` (INV-001…INV-012).
- Las tareas OPERATIONS no tocan código (`src/`, `tests/`, `tools/`, configuración ejecutable).
- Hallazgos: `docs/BACKLOG.md` con el ciclo de vida del núcleo; los IDs de la auditoría (P-01…P-37 y los 31
  de la auditoría integral) se conservan.

---

## 5. GIT

Repo canónico (`~/fms_canonical`, que pasa a `~/fms_project` en P11-S6), tronco `main`, ramas
`task/<task_id>-…`. El **controlador** hace el merge `--no-ff` y el push tras sus puertas; ningún rol los
hace. Remoto: `https://github.com/juanlopez-gif/fms-project.git`, **privado** (verificado antes de cada
push). Desde que `P11-S1` está DONE no se integra nada sin remoto.

Etiquetas inmutables (se crean en P11-S1):

| Tag | Commit |
|---|---|
| `p10-accepted` | `ff8f5dd` |
| `post-p10/parallel` | `686128f` |
| `post-p10/missions` | `65d60f2` |
| `post-p10/alvik` | `7de81a9` |
| `post-p10/portfolio` | `b5b8944` |
| `deployed-2026-12-02` | `c56bc8b` |
| `candidate-corregida11` | `851f0d1` |

Prohibido: repos dentro de `artifacts/`; worktrees permanentes; ramas `corregidaN`/`finalN`; commits solo
locales tras P11-S1; `push --force` a `main`; reescribir historia publicada; ficheros > 5 MB.

## 6. SOLVER Y RESULTADOS

Ámbitos: `development` (sin persistencia, por defecto tras P11-T13), `experiment` (ligado a run_id,
config, semilla, commit), `governance` (legado). Estados sin reinterpretar: `OPTIMAL`, `FEASIBLE`,
`INFEASIBLE`, `UNKNOWN`, `MODEL_INVALID`, `UNSUPPORTED`. Con cota: `gap = (Cmax − LB) / Cmax` nombrando la cota.

## 7. REPRODUCIBILIDAD

Cada ejecución científica registra commit, hash del lock, versión de OR-Tools, hash de instancia y config,
semilla, algoritmo, parámetros y presupuesto (y su tipo). Fuera del hash lógico: tiempo de pared,
timestamps, rutas absolutas. Las cifras post-P10 (≈150 / ≈270; OR-Tools 9.14; scripts sin versionar) **no
se citan** hasta remedirlas en P12.

## 8. ORÁCULOS

Un valor esperado (p. ej. `Cmax=12, movement=4`) no cambia porque una implementación dé otro. Hace falta
evidencia independiente (enumeración, prueba, segundo método) y el cambio semántico que lo justifica;
riesgo CRITICAL. Caso abierto: `tests/unit/test_spacetime_enumeration.py`, commit `8daad86`: `(12,4)→(13,5)`.

## 9. PLANIFICADORES

| Clase | Perfil |
|---|---|
| REFERENCE | `spatial-reference` |
| BASELINE | `spatial-decomposed` (serial), despacho voraz |
| PRODUCTION RESEARCH METHOD | se elige en P12 (D-02) |
| ABLATION | el resto |

Desde P15 el usuario indica presupuesto de tiempo y objetivo (plan, cota o ambos) y el motor elige las
etapas con una tabla versionada; la clase de cada etapa y la que ganó quedan en la salida.

## 10. ARTEFACTOS Y DOCUMENTOS

En el repo: `src/ tests/ docs/ instances/ tools/ experiments/ results/` (results < 50 MB). Ignorados:
`artifacts/ state/ .venv*/ build/ *.egg-info/ pytest_tmp/ __pycache__/`. Evidencia histórica:
`~/fms_archive/` y su copia verificada en el NAS. Un único entorno: `~/fms_venv`.
Documentos: `AGENTS.md`, `INVARIANTS.md`, `README.md`, `ARCHITECTURE.md` (actual), `ROADMAP.md` (P11–P20),
`CHANGELOG.md` (solo lo integrado), `STATE.md` (corto), `EXPERIMENTS.md`, `docs/BACKLOG.md`,
`docs/tasks/`, `docs/phase_reports/`, `docs/audit/`, `docs/decisions/`, `docs/demos/` (desde P15).

## 11. OPERACIONES IRREVERSIBLES (delegadas, con precondiciones comprobadas por comando)

El usuario delegó estas operaciones: no se pide confirmación, pero cada una solo se ejecuta si sus
precondiciones se cumplen **y su salida queda en el informe**; si una falla, no se ejecuta y se informa.

| Operación | Precondiciones |
|---|---|
| Primer push (P11-T08) | Remoto `PRIVATE` (`gh repo view`); gitleaks sobre **toda** la historia sin hallazgos y completado (fallo de la herramienta = bloqueo); ningún blob > 5 MB. Si es público o no existe: preguntar. Los pushes posteriores los hace el controlador con la misma puerta. |
| Borrar regenerables (venvs, `build/`, `*.egg-info`, wheels, `pytest_tmp`, temporales) | Ninguna otra sesión en curso. |
| Retirar worktrees y repos de `artifacts/` | Bundles verificados localmente **y** `start_fms.sh backup status --label salvage` = VERIFIED **y** `git ls-remote` muestra `main`, la candidata y las 7 etiquetas. Siempre `git worktree remove`, nunca `rm -r`. |
| Borrar evidencia o `state/` del árbol | `~/fms_archive` pasa `sha256sum -c` y su prueba de restauración **y** `backup status --label archive` = VERIFIED. |
| Borrar la raíz heredada | GATE P11 en PASS (tarea P12-T00). |

Las comprobaciones de respaldo de `P11-S6` y `P12-T00` las ejecuta el **controlador antes de lanzar al
Implementador** (`fms/project.json` → `required_preconditions`); si fallan no se inicia la operación.

**Nunca, bajo ninguna delegación:** borrar `~/fms_salvage_*`, `~/fms_archive` ni nada en el NAS;
`push --force` a `main`; reescribir historia publicada; hacer público un repo; subir `state/`,
`events.jsonl` o bases SQLite de sesión a GitHub; ejecutar `fms status|orchestrate|acceptance` sobre un
`state/` real; matar procesos de otra sesión; poner contraseñas en scripts o configuraciones; desactivar la
comprobación de claves de host SSH; cambiar puertos, permisos o cuentas del NAS.

## 12. PROHIBICIONES GLOBALES

Nunca: cambiar criterios durante la implementación; ocultar o borrar tests que fallan; llamar óptimo a un
factible; leer `UNKNOWN` como infactible; cambiar un oráculo sin §8; manipular la implementación para que
un resultado científico salga positivo; crear arquitectura sin decisión; abrir varias campañas sobre una
tarea; variantes en serie de una corrección; worktrees o venvs por tarea; duplicar artefactos; versionar
datos grandes; refactor masivo sin tarea propia; mezclar corrección con benchmark, limpieza con algoritmo
o documentación con funcionalidad; introducir hardware; ampliar el alcance en silencio; usar Codex.

## 13. REGLAS COMUNES DE P15–P20

1. **Medir contra lo congelado.** Cada fase compara con la batería, las semillas y los presupuestos de P14
   (o con los que congele en su primera tarea de medición). Se fijan antes de medir y no se tocan después.
2. **Hipótesis y puerta son cosas distintas.** La puerta es de ingeniería. Las hipótesis se publican con el
   resultado que salga (POSITIVE, NEGATIVE o INCONCLUSIVE) y no bloquean el cierre. Prohibido abrir tareas
   para que una hipótesis se cumpla.
3. **Coste de cómputo declarado.** La máquina tiene 8 núcleos y 13 GB. Toda tarea de medición declara antes
   de ejecutar: número de ejecuciones, presupuesto por ejecución, procesos simultáneos, memoria esperada y
   duración total. Las campañas son reanudables y se lanzan por tramos que caben en una sesión.
4. **Lo que se afirma.** "Demostrado" solo con una cota con nombre, certificado verificable y el mismo
   pedido y modelo en ambos lados. Un certificado dice siempre qué cubre (conjunto finito, resolución,
   escenarios, presupuesto). Lo demás es "mejor conocido" o "mejor encontrado".
5. **Entregable visible por fase.** Cada puerta exige `docs/demos/PXX_DEMO.md`: los comandos que regeneran
   la demo desde un clon limpio, qué mirar y qué resultado salió. Los artefactos generados van a
   `artifacts/` (ignorado), no al repositorio.
6. **Material de entrada no verificado.** Lo que haya en `~/fms_agent_runs/inbox/` (instancias, parches o
   resultados producidos fuera de este proceso) es solo lectura y solo referencia: nada entra en `main` sin
   su tarea, sus tests y su verificación, y ninguna de sus cifras se cita como resultado.
7. **Compatibilidad hacia atrás.** Los campos nuevos del esquema son opcionales. Una instancia que no los
   usa sigue siendo válida y da el mismo `plan_hash` que antes del cambio; hay test de regresión que lo
   comprueba.
8. **El validador va primero.** Cuando una fase añade un recurso o un objetivo (cinta, fechas), el
   validador independiente y el oráculo por enumeración se integran antes que el modelo que produce planes.
9. **Dependencias.** Una dependencia nueva o código compilado propio necesitan tarea propia; el código
   compilado, además, pregunta al usuario.
