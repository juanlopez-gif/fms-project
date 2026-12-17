# Instancias externas: job shop con transporte de Bilge y Ulusoy (1995)

Benchmark externo de P14 decidido en `docs/decisions/D-06-benchmark-externo.md` (ADR D-06). Contiene las
40 instancias `EX<j><l>` (10 conjuntos de trabajos × 4 layouts; 4 máquinas, 2 AGV, una estación L/U)
convertidas al formato de instancia de FMS (`schema_version: "1"`, perfil `fleet`), y `MANIFEST.json` con la
procedencia, el SHA-256 de cada fichero de origen y de cada instancia, y el valor de referencia publicado.

## Fuentes

- Bilge, Ü. y Ulusoy, G. (1995). *A time window approach to simultaneous scheduling of machines and
  material handling system in an FMS*. Operations Research 43(6), 1058–1070.
  https://doi.org/10.1287/opre.43.6.1058
- Oussama, A., Gayon, J.-P. y Lacomme, P. (2025). *Job-Shop Scheduling with Cooperative Transportation
  Resources*. ROADEF 2025, París. Transcripción digital y resultados CPLEX:
  https://amine-oussama.github.io/JSPT.zip (página https://amine-oussama.github.io/research/JSPT-C).
  SHA-256 del zip usado: `2dadf90179a86f4e500ada7ebb278348250a0529653e1de738cf3cd704b010d0`.

## Licencia y uso

La fuente **no declara licencia**. Según D-06: los ficheros originales (el zip y sus `.txt`) **no se
redistribuyen** y no están en este repositorio; aquí solo están los datos numéricos convertidos, en un
repositorio privado y con la cita de ambas fuentes. Si el repositorio se hiciera público, este uso debe
revisarse antes (D-06, «Fuente y licencia»).

## Regeneración

Con una copia de `JSPT.zip` fuera del repositorio (el conversor rechaza cualquier copia cuyo SHA-256 no
sea el registrado, sin escribir nada):

```sh
PYTHONPATH=src python -m fms.experiments.bilge_ulusoy --source /ruta/a/JSPT.zip --out instances/external/bilge_ulusoy
```

La salida (40 `EX*.json` y `MANIFEST.json`) es determinista y debe coincidir byte a byte con estos ficheros
(lo comprueba `tests/integration/test_bilge_ulusoy_instances.py` cuando `FMS_JSPT_ZIP` apunta al zip).
Este `README.md` está escrito a mano y el conversor no lo genera.

## Aviso sobre `reference_makespan`

`reference_makespan` es el `Makespan` del fichero de resultado CPLEX de Oussama et al.: el fin de la última
operación de proceso en **su** modelo (matriz única, sin pasos de brazo ni capacidad de docks, sin entrega
final). **No es una cota** de FMS ni es comparable directamente con el objetivo de FMS (`sink_makespan`,
entrega final en L/U). Se compara solo como «diferencia con el valor publicado» del fin del último
`PROCESS` (D-06, Validación, punto 6). `EX71` y `EX74` tienen estado publicado `FEASIBLE` (no probadas
óptimas).

## Correspondencia (resumen; detalle en D-06)

- 1 unidad publicada = 1 s; `seconds_per_tick` = 0,01; todas las duraciones del JSON son los enteros
  publicados (segundos).
- Máquina k del fichero = `Mk`, con dock propio `Dk`; L/U = dock único `LU` (origen y sumidero).
- Viajes `loaded` y `empty` por vehículo, dock→dock, = matriz[a][b] (fila = origen; matriz asimétrica).
- AGV `V1`/`V2` en plazas `P1`/`P2` junto a L/U; viaje plaza→dock = matriz[L/U][b] + 0,01 y dock→plaza =
  matriz[a][L/U] + 0,01 (vuelta a la plaza tras la última misión).
- Brazos de 1 tick por paso, uno por estación (reach 2), separados 20 m: `arm_separation` PASS (D-05).
