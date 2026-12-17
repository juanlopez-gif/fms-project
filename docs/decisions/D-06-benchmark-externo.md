# D-06 — Benchmark externo de la literatura: job shop con transporte de Bilge y Ulusoy (1995)

- **Estado:** decidido (P14-T04a). Fecha: 2026-12-17.
- **Alcance:** decisión documental. No cambia código, tests, instancias, experimentos, resultados, esquema ni
  oráculos. No resuelve ninguna instancia. Fija qué benchmark externo usa P14, de dónde salen sus datos, cómo
  se traducen al modelo de FMS y cómo se valida y compara la conversión (tarea P14-T04b).
- **Origen:** plan de fase `docs/phases/P14_CAMPANA_CIENTIFICA.md` (Diseño/Instancias: «al menos un
  benchmark externo compatible de la literatura (FJSP con transporte)»; tarea P14-T04); auditoría
  `docs/audit/AUDIT_FMS_PROJECT_2026-12-02.md:901`.
- **Entradas:** `main` en `86b56d9b607278ed3466063fcd2b4c835c24b46e`; `src/fms/cli.py:68` y `:203-213`;
  `src/fms/domain/schemas.py`; `src/fms/scheduling/handling_model.py`; `src/fms/scheduling/fleet_model.py`;
  `src/fms/validation/arm_separation.py`; `docs/decisions/D-05-separacion-brazos.md`.
- **Invariantes:** ninguno cambia. Toda instancia convertida deberá cumplir INV-013 (D-05).

## Conjunto elegido

**Las 40 instancias de job shop con transporte por AGV de Bilge y Ulusoy (1995)**, nombradas `EX<j><l>`:
10 conjuntos de trabajos (`j` = 1…10) × 4 layouts (`l` = 1…4), 4 máquinas, 2 vehículos idénticos, una
estación de carga/descarga (L/U), de 5 a 8 trabajos y de 13 a 21 operaciones por instancia. Es el banco de
pruebas de referencia de la planificación simultánea de máquinas y vehículos (problema conocido como JSPT,
o FJSPT en sus extensiones flexibles) y sigue usándose en trabajos recientes.

Datos medidos sobre los ficheros descargados (ver P14-T04a_adr): los 10 conjuntos de trabajos son idénticos
en sus 4 layouts; las 4 matrices de viaje (5×5: L/U y M1…M4) son idénticas en los 10 conjuntos de cada
layout y son **asimétricas** (p. ej. layout 1: L/U→M1 = 6, M1→L/U = 12); cada operación tiene una única
máquina; hay exactamente una operación de transporte por operación de proceso (13 en `EX11`), es decir, el
fichero no incluye el regreso de la pieza a L/U.

**No es flexible.** Cada operación tiene una sola máquina posible. Se acepta como «compatible» con el plan
porque el job shop es el caso particular del FJSP con una alternativa por operación y FMS lo representa sin
cambios (`Operation.alternatives` con un elemento, `src/fms/domain/schemas.py:162-171`); lo que se pone a
prueba es la parte que distingue a FMS de un FJSP puro: el transporte con vehículos, viajes vacíos y
cargados, y la asignación de vehículos. No se afirma generalización a FJSP flexible con este conjunto.

Candidatos descartados (detalle en el informe):

- **Extensiones flexibles de Bilge-Ulusoy (Deroussi y Norre, 2010) y FJSPT de Homayouni y Fontes (2021,
  Brandimarte y otros con estación L/U y 2 vehículos):** no se encontró una URL pública y descargable de
  los datos el 17-dic-2026; no se transcriben de memoria. Pueden añadirse en una tarea posterior si se
  obtienen los ficheros (ver Plan de tareas).
- **JSPT-C (Oussama et al.):** misma base con transporte cooperativo (varios robots por pieza); FMS no
  modela transporte cooperativo (`Vehicle.capacity` = 1 y un vehículo por misión).
- **FJSP sin transporte (Brandimarte, Hurink…):** no ejercitan el transporte; no cumplen el plan.

## Fuente y licencia

- **Artículo original:** Bilge, Ü. y Ulusoy, G. (1995). *A time window approach to simultaneous
  scheduling of machines and material handling system in an FMS*. Operations Research 43(6), 1058–1070.
  https://doi.org/10.1287/opre.43.6.1058
- **Ficheros usados (transcripción digital y valores de referencia):** Oussama, A., Gayon, J.-P. y
  Lacomme, P. (2025). *Job-Shop Scheduling with Cooperative Transportation Resources*. ROADEF 2025, París.
  Página: https://amine-oussama.github.io/research/JSPT-C — enlace «JSPT instances (Bilge and Ulusoy,
  1995)»: https://amine-oussama.github.io/JSPT.zip (descargado el 2026-12-17).
- **SHA-256 del fichero tal como se descargó:**
  - `JSPT.zip` (43 219 bytes, 121 entradas, 80 ficheros: `JSPT/EX<j><l>/EX<j><l>.txt` y
    `JSPT/EX<j><l>/EX<j><l>_Cplex_Result.txt`):
    `2dadf90179a86f4e500ada7ebb278348250a0529653e1de738cf3cd704b010d0`
  - Manifiesto de los 80 ficheros extraídos (`find JSPT -type f | sort | xargs sha256sum`, rutas
    relativas, desde el directorio de extracción):
    `79113f0e5c0eafaa16000f680e2fdc0859458a53c462480d21f501b0751c335d`. El SHA-256 de cada fichero está en
    `docs/tasks/P14-T04a_adr.md`.
- **Formato:** texto ASCII con fin de línea CRLF. Línea 1: `N M R` (trabajos, máquinas, robots). N líneas:
  número de operaciones y pares `máquina duración` (máquinas 1…M). Matriz (M+1)×(M+1) de tiempos de viaje
  con índice 0 = L/U, igual para todos los robots y sin distinguir viaje vacío y cargado. Una línea por
  operación de transporte, en orden de trabajo y operación: robots requeridos, robots compatibles y sus
  índices (en `JSPT.zip` siempre `1 2 1 2`: un robot, cualquiera de los dos).
- **Licencia y términos de uso:** **no constan.** Ni el zip (no contiene fichero de licencia ni cabecera)
  ni la página de descarga declaran licencia. Los datos son los de un artículo publicado en 1995 que la
  comunidad usa como banco de pruebas citándolo. Uso decidido:
  1. Los ficheros originales **no se redistribuyen**: no entran en el repositorio (ni el zip ni los `.txt`).
  2. El conversor de P14-T04b los descarga de la URL anterior a un directorio temporal y **rechaza** la
     entrada si el SHA-256 no coincide con el registrado aquí.
  3. Las instancias convertidas (formato FMS, datos numéricos transcritos) pueden guardarse en
     `instances/` del repositorio, que es **privado**, con la cita de ambas fuentes en cada fichero.
  4. Si el repositorio se hiciera público, este punto se revisa antes (pedir permiso a los autores o
     publicar solo el conversor y el hash). Queda como pregunta abierta para el usuario.

## Correspondencia con el modelo

Perfil de solver: **`fleet`** (`fms solve --profile fleet`, opción declarada en `src/fms/cli.py:68`;
`default_solver_profile: "fleet"` en la instancia, `src/fms/domain/schemas.py:235`). Es el único perfil con
vehículos, asignación de misiones y tiempos dirigidos por vehículo y modo (vacío/cargado) sin geometría de
rutas (`src/fms/scheduling/fleet_model.py:17-21` exige `fleet_transport`, docks de origen y destino y
ninguna `obstacle`; ADR 0007). Los perfiles `spatial-*` no se usan: necesitarían inventar una geometría que
reprodujera la matriz publicada.

| Elemento de Bilge-Ulusoy | Instancia FMS (`schema_version: "1"`) | Dónde lo admite el código |
|---|---|---|
| Unidad de tiempo | 1 unidad publicada = 1 s; `time_unit.seconds_per_tick = 0.01` (rounding `ceil`); los enteros publicados se convierten exactos (×100 ticks) | `schemas.py:20-22`; `domain/units.py:8-18` |
| Máquinas M1…M4 | 4 `machines` (`capacity` 1, sin calendario) con `in_buffer`, `out_buffer` y un `dock` propio cada una | `schemas.py:63-74` |
| Buffers de máquina | 2 `buffers` por máquina (IN/OUT) con `capacity` = número de trabajos de la instancia (nunca limitante) | `schemas.py:130-142` |
| Trabajo j y su orden de operaciones | `jobs[j]` con `release: 0` y `operations` en el orden del fichero | `schemas.py:174-178` |
| Operación (máquina, duración) | `Operation` con **una** `Alternative(machine_id, duration)` | `schemas.py:157-171` |
| Estación L/U | un `dock` `LU`; `layout.source_dock_id = layout.sink_dock_id = "LU"`; `policies.initial_state = all_jobs_at_source`, `delivery = final_sink_unload` | `schemas.py:31-37`, `:181-186`; `handling_model.py:106-108`, `:146` |
| 2 AGV idénticos | 2 `vehicles` con `capacity` 1, `availability` 0 y la misma clase de carga | `schemas.py:109-127` |
| Posición inicial de los AGV (en L/U) | dos `parking_slots` `P1`, `P2` junto a L/U, `initial_location_ref` a su plaza (el dock `LU` tiene capacidad 1 y no admite los dos vehículos a la vez en t = 0) | `schemas.py:151-155`, `:279-322` |
| Viaje cargado a→b (matriz) | `fleet_transport.travel_times` `mode: loaded`, dock→dock, por vehículo, duración = matriz[a][b] | `schemas.py:211-221`, `:295-305`; `fleet_model.py:84` |
| Viaje vacío a→b | `mode: empty` dock→dock con la **misma** matriz (el fichero no distingue); desde `P1`/`P2` a cada dock = matriz[L/U][b] + 1 tick (posiciones distintas exigen duración > 0, `schemas.py:305`) | `fleet_model.py:61-63`, `:92-94` |
| Carga/descarga del AGV | incluida en los tiempos de viaje publicados; en FMS cada paso de brazo (`C_source`, `D`, `L`, `U`, `C`, `D_sink`) dura `service_duration` = 0,01 s = 1 tick, el mínimo positivo | `schemas.py:77-93`; `handling_model.py:93-103` |
| Brazos (no existen en el original) | un brazo por máquina (`compatible_machines` = [esa máquina]) y uno en L/U (`serves_source` y `serves_sink`), con alcance que cubre su dock, buffers y máquina | `handling_model.py:93-96` |
| Robots requeridos/compatibles por transporte | siempre «1 de {1,2}» → cualquier vehículo; no se traduce (si un fichero no fuera `1 2 1 2`, el conversor falla) | — |
| Objetivo | FMS minimiza la descarga final en el sumidero (`sink_makespan`) | `handling_model.py:159` |

**D-05 / INV-013.** El original no tiene brazos; los introduce el conversor y por eso debe colocarlos
cumpliendo la regla. Geometría propuesta (la matriz de viaje, no la geometría, fija los tiempos del perfil
`fleet`): máquina k en x = 20·k (k = 1…4) y L/U en x = 0; para cada estación, dock en (x, 0), buffer IN en
(x − 1, 2), máquina en (x, 3), buffer OUT en (x + 1, 2), brazo en (x, 1,5) con `reach` = 2 (todos los puntos
a ≤ 1,5 del brazo); en L/U, `layout.source` en (−1, 2) y `layout.sink` en (1, 2) en lugar de buffers y
máquina; `layout` de 100 × 10. Distancia mínima entre brazos = 20 ≥ 2 + 2 + `spatial_config.tolerance`. Cada instancia
convertida debe dar en `fms validate-instance` `"arm_separation": "PASS"` (`src/fms/cli.py:203-213`,
`src/fms/validation/arm_separation.py:18-32`); una violación es error del conversor, sin excepción.

## Lo que no se representa

1. **Definición de makespan.** El valor publicado es el fin de la última operación de proceso (en `EX11`
   la solución publicada termina en 96 con el último proceso; no hay transporte final en el fichero). FMS
   minimiza la entrega final en L/U (`sink_makespan`), que añade un viaje cargado máquina→L/U y dos pasos
   de brazo. Por eso se miden dos cifras (ver Validación) y la de FMS no es comparable directamente.
2. **Pasos de brazo.** FMS exige servicios de brazo de duración positiva (`Positive`) en cada carga y
   descarga; el original los incluye en el viaje. Con 1 tick (0,01 unidades) cada operación añade al menos
   4 ticks (D, L, U, C) en serie en su brazo: un sesgo al alza pequeño pero sistemático.
3. **Capacidad de los docks.** En FMS un vehículo ocupa el dock de la máquina mientras carga o descarga
   (capacidad 1) y el dock `LU` lo comparten origen y sumidero; el original no modela congestión en las
   estaciones. Puede retrasar llegadas simultáneas: sesgo al alza.
4. **Posición inicial.** Los AGV empiezan en plazas junto a L/U con 1 tick de viaje adicional, no en L/U.
5. **Buffers.** El original supone buffers no limitantes; FMS los modela con capacidad finita igual al
   número de trabajos, que no debe limitar. Las reservas de buffer siguen la política
   `deposit_start_to_withdrawal_end`.
6. **Viajes vacíos y cargados iguales.** El fichero usa una sola matriz; FMS la repite en los dos modos.
7. **Horizonte.** FMS necesita `horizon` finito; un horizonte demasiado corto vuelve INFEASIBLE una
   instancia factible (ver Validación).
8. **Otras variantes del artículo** (si el artículo original publica otros parámetros de tiempos) no están
   en `JSPT.zip` y quedan fuera.

Efecto esperado: el modelo de FMS es más restrictivo que el publicado (más pasos y más recursos), así que,
con las mismas decisiones, el fin del último proceso en FMS no debería ser menor que el óptimo publicado.
Esa propiedad se comprueba, pero el valor publicado **no** se usa como cota de FMS.

## Validación

Protocolo obligatorio para P14-T04b:

1. **Entrada verificada.** El conversor lee `JSPT.zip` (o los `.txt` extraídos) y rechaza la entrada si el
   SHA-256 no es el de «Fuente y licencia». No descarga nada en el repositorio.
2. **Conversor determinista.** Misma entrada → mismo fichero byte a byte (dos ejecuciones, mismo hash;
   claves y listas en orden fijo, sin fechas ni rutas absolutas en el contenido).
3. **Fidelidad a la fuente.** Un test lee de nuevo el `.txt` y la instancia convertida y comprueba para las
   40: número de trabajos, operaciones por trabajo, máquina y duración de cada operación (×100 ticks), las
   25 entradas de la matriz por vehículo y modo, 2 vehículos, release 0. Recuentos globales esperados:
   40 instancias, 4 máquinas, 2 vehículos en todas.
4. **Esquema y D-05.** `fms validate-instance --instance <fichero>` sin errores y con
   `"arm_separation": "PASS"` (INV-013) para las 40.
5. **Factibilidad.** `horizon` ≥ una cota superior serial calculable (suma de procesos + (operaciones + 1) ×
   (2 × viaje máximo) + pasos de brazo); comprobado en el test.
6. **Comparación** (en P14-T04b para una muestra pequeña y en P14-T05 para todas), con `fms solve
   --profile fleet` y presupuesto declarado:
   - estado del solver tal cual: `OPTIMAL`, `FEASIBLE`, `UNKNOWN` (o `INFEASIBLE`/`MODEL_INVALID`, que son
     error de conversión salvo prueba en contra);
   - `Cmax_FMS` (descarga final, objetivo del solver) y su cota del propio solver:
     `gap = (Cmax − LB) / Cmax` nombrando la cota (AGENTS.md §6);
   - `C_proc` = fin del último `PROCESS` del plan verificado, en unidades publicadas (ticks / 100), y la
     diferencia relativa `(C_proc − publicado) / publicado`, que se informa como **diferencia con el valor
     publicado**, nunca como gap ni como cota, porque el modelo difiere;
   - si `C_proc` < valor publicado con estado publicado `OPTIMAL`, se trata como posible error de
     conversión: se registra como hallazgo y el resultado no se publica hasta explicarlo.
7. Cada ejecución registra lo que exige AGENTS.md §7 (commit, hash de instancia y config, semilla,
   presupuesto, versión de OR-Tools).

## Instancias

Las 40 de `JSPT.zip`. Valor de referencia = `Makespan` del fichero de resultado CPLEX de cada instancia
(fin del último proceso, modelo de Oussama et al.); estado y gap MIP tal como los publica el fichero. No hay
valores escritos de memoria: todos se extrajeron de los ficheros con el hash registrado arriba.

| Instancia | Valor de referencia publicado | Fuente del valor | Estado publicado | Conjunto | Layout | Trabajos | Operaciones |
|---|---|---|---|---|---|---|---|
| `EX11` | 96 | Oussama, Gayon y Lacomme (2025), `JSPT/EX11/EX11_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 1 | 1 | 5 | 13 |
| `EX12` | 82 | Oussama, Gayon y Lacomme (2025), `JSPT/EX12/EX12_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 1 | 2 | 5 | 13 |
| `EX13` | 84 | Oussama, Gayon y Lacomme (2025), `JSPT/EX13/EX13_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 1 | 3 | 5 | 13 |
| `EX14` | 103 | Oussama, Gayon y Lacomme (2025), `JSPT/EX14/EX14_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 1 | 4 | 5 | 13 |
| `EX21` | 100 | Oussama, Gayon y Lacomme (2025), `JSPT/EX21/EX21_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 2 | 1 | 6 | 15 |
| `EX22` | 76 | Oussama, Gayon y Lacomme (2025), `JSPT/EX22/EX22_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 2 | 2 | 6 | 15 |
| `EX23` | 86 | Oussama, Gayon y Lacomme (2025), `JSPT/EX23/EX23_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 2 | 3 | 6 | 15 |
| `EX24` | 108 | Oussama, Gayon y Lacomme (2025), `JSPT/EX24/EX24_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 2 | 4 | 6 | 15 |
| `EX31` | 99 | Oussama, Gayon y Lacomme (2025), `JSPT/EX31/EX31_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 3 | 1 | 6 | 16 |
| `EX32` | 85 | Oussama, Gayon y Lacomme (2025), `JSPT/EX32/EX32_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 3 | 2 | 6 | 16 |
| `EX33` | 86 | Oussama, Gayon y Lacomme (2025), `JSPT/EX33/EX33_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 3 | 3 | 6 | 16 |
| `EX34` | 111 | Oussama, Gayon y Lacomme (2025), `JSPT/EX34/EX34_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 3 | 4 | 6 | 16 |
| `EX41` | 112 | Oussama, Gayon y Lacomme (2025), `JSPT/EX41/EX41_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 4 | 1 | 5 | 19 |
| `EX42` | 87 | Oussama, Gayon y Lacomme (2025), `JSPT/EX42/EX42_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 4 | 2 | 5 | 19 |
| `EX43` | 89 | Oussama, Gayon y Lacomme (2025), `JSPT/EX43/EX43_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 4 | 3 | 5 | 19 |
| `EX44` | 121 | Oussama, Gayon y Lacomme (2025), `JSPT/EX44/EX44_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 4 | 4 | 5 | 19 |
| `EX51` | 87 | Oussama, Gayon y Lacomme (2025), `JSPT/EX51/EX51_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 5 | 1 | 5 | 13 |
| `EX52` | 69 | Oussama, Gayon y Lacomme (2025), `JSPT/EX52/EX52_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 5 | 2 | 5 | 13 |
| `EX53` | 74 | Oussama, Gayon y Lacomme (2025), `JSPT/EX53/EX53_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 5 | 3 | 5 | 13 |
| `EX54` | 96 | Oussama, Gayon y Lacomme (2025), `JSPT/EX54/EX54_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 5 | 4 | 5 | 13 |
| `EX61` | 118 | Oussama, Gayon y Lacomme (2025), `JSPT/EX61/EX61_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 6 | 1 | 6 | 18 |
| `EX62` | 98 | Oussama, Gayon y Lacomme (2025), `JSPT/EX62/EX62_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 6 | 2 | 6 | 18 |
| `EX63` | 103 | Oussama, Gayon y Lacomme (2025), `JSPT/EX63/EX63_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 6 | 3 | 6 | 18 |
| `EX64` | 120 | Oussama, Gayon y Lacomme (2025), `JSPT/EX64/EX64_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 6 | 4 | 6 | 18 |
| `EX71` | 112 | Oussama, Gayon y Lacomme (2025), `JSPT/EX71/EX71_Cplex_Result.txt` | FEASIBLE (gap MIP 0.23%) | 7 | 1 | 8 | 19 |
| `EX72` | 79 | Oussama, Gayon y Lacomme (2025), `JSPT/EX72/EX72_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 7 | 2 | 8 | 19 |
| `EX73` | 83 | Oussama, Gayon y Lacomme (2025), `JSPT/EX73/EX73_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 7 | 3 | 8 | 19 |
| `EX74` | 127 | Oussama, Gayon y Lacomme (2025), `JSPT/EX74/EX74_Cplex_Result.txt` | FEASIBLE (gap MIP 0.39%) | 7 | 4 | 8 | 19 |
| `EX81` | 161 | Oussama, Gayon y Lacomme (2025), `JSPT/EX81/EX81_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 8 | 1 | 6 | 20 |
| `EX82` | 151 | Oussama, Gayon y Lacomme (2025), `JSPT/EX82/EX82_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 8 | 2 | 6 | 20 |
| `EX83` | 153 | Oussama, Gayon y Lacomme (2025), `JSPT/EX83/EX83_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 8 | 3 | 6 | 20 |
| `EX84` | 163 | Oussama, Gayon y Lacomme (2025), `JSPT/EX84/EX84_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 8 | 4 | 6 | 20 |
| `EX91` | 116 | Oussama, Gayon y Lacomme (2025), `JSPT/EX91/EX91_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 9 | 1 | 5 | 17 |
| `EX92` | 102 | Oussama, Gayon y Lacomme (2025), `JSPT/EX92/EX92_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 9 | 2 | 5 | 17 |
| `EX93` | 105 | Oussama, Gayon y Lacomme (2025), `JSPT/EX93/EX93_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 9 | 3 | 5 | 17 |
| `EX94` | 120 | Oussama, Gayon y Lacomme (2025), `JSPT/EX94/EX94_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 9 | 4 | 5 | 17 |
| `EX101` | 146 | Oussama, Gayon y Lacomme (2025), `JSPT/EX101/EX101_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 10 | 1 | 6 | 21 |
| `EX102` | 135 | Oussama, Gayon y Lacomme (2025), `JSPT/EX102/EX102_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 10 | 2 | 6 | 21 |
| `EX103` | 137 | Oussama, Gayon y Lacomme (2025), `JSPT/EX103/EX103_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 10 | 3 | 6 | 21 |
| `EX104` | 157 | Oussama, Gayon y Lacomme (2025), `JSPT/EX104/EX104_Cplex_Result.txt` | OPTIMAL (gap MIP 0.00%) | 10 | 4 | 6 | 21 |

`EX71` y `EX74` no están probadas óptimas en la fuente (CPLEX `FEASIBLE`): su valor es solo una solución
conocida.

## Plan de tareas

1. **P14-T04b — Conversor, instancias y validación** (FEATURE, HIGH): conversor determinista
   (`tools/` o `src/fms/experiments/`, según su contrato) que aplica la correspondencia de este ADR,
   las 40 instancias convertidas en `instances/external/bilge_ulusoy/` con cita y hash de origen, y los
   tests del protocolo de Validación (puntos 1–5). Resolución de una muestra pequeña (p. ej. `EX11`,
   `EX12`, `EX13`, `EX14`) con el perfil `fleet` para comprobar el punto 6 de extremo a extremo.
   Si el modelo rechaza `source_dock_id == sink_dock_id`, el conversor usa dos docks L/U con viaje de
   1 tick entre ellos y lo declara (nueva diferencia en «Lo que no se representa»).
2. **P14-T05 — Campaña:** incluye las 40 instancias externas como conjunto separado de las propias, con
   las columnas del punto 6 y las tablas OPTIMAL/FEASIBLE/UNKNOWN de la puerta de P14. Ninguna conclusión
   de generalización usa solo las instancias propias.
3. **Opcional, posterior:** un conjunto FJSPT flexible (Deroussi y Norre, Homayouni y Fontes) si se
   obtienen sus ficheros con uso permitido; nuevo ADR o revisión de este.

## Amenazas a la validez

- **Transcripción de terceros.** Los datos usados no son los del artículo de 1995 sino una transcripción
  digital de 2025. Un error de transcripción cambiaría las instancias sin aviso. P14-T04b debe contrastar
  al menos los conjuntos de trabajos y las 4 matrices con las tablas del artículo original si se consigue
  acceso; si no, la amenaza se declara en los resultados.
- **Valores de referencia de un modelo distinto.** Los valores son de un MILP de Oussama et al. con su
  propia interpretación (fin del último proceso, matriz única, sin pasos de brazo ni capacidad de docks);
  la comparación con FMS mide la distancia entre modelos y soluciones a la vez, no solo la calidad del
  solver. Por eso no se usan como cota y se informan aparte.
- **Instancias pequeñas y no flexibles.** 4 máquinas, ≤ 8 trabajos, una máquina por operación: no prueban
  la flexibilidad de máquina ni la escala; no autorizan afirmar generalización a FJSP flexible grande.
- **Parámetros añadidos por el conversor** (tick de 0,01, pasos de brazo de 1 tick, plazas iniciales,
  capacidad de buffers, geometría de brazos) son elecciones de este ADR; otras elecciones razonables
  cambiarían los valores en algunos ticks.
- **Licencia no declarada.** El uso se limita a lo descrito en «Fuente y licencia»; un cambio de
  visibilidad del repositorio obliga a revisarlo.
- **Disponibilidad de la URL.** La página puede desaparecer; el hash permite comprobar cualquier copia
  posterior, pero no la sustituye. Copia local de trabajo solo fuera del repositorio.
