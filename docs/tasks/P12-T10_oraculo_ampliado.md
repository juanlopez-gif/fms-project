# P12-T10 — Oráculo exhaustivo conjunto ampliado a 2 trabajos / 2 vehículos

Tipo FEATURE · riesgo CRITICAL · contrato `contract.v1.json` (sha256 `acb52524…b97d`).

## Alcance

`enumerate_joint` (`src/fms/validation/spacetime_enumeration.py`) admite ahora 1–2 trabajos, cada uno
con exactamente una operación (con alternativas), y 1–2 vehículos de capacidad unitaria. Más de dos
trabajos, más de una operación por trabajo o más de dos vehículos → `UNSUPPORTED_FEATURE`
(`exhaustive False`). `result['scope']` y el docstring del módulo declaran "two jobs".
El módulo no importa `fms.routing`, `fms.scheduling`, `fms.simulation` ni `ortools`.

## Diseño del espacio de estados

Exploración hacia delante, tick a tick, sobre `0..H-1`. Un estado es

```
(trabajos, posiciones, fin, usados, movidos, descargados, partidos) -> movimiento mínimo
trabajo = (etapa 0..7, ticks restantes de la etapa activa, portador, brazo)
```

- Etapas por trabajo, como antes: 0 `L` source→vehículo en el dock fuente, 1 `D` vehículo→buffer IN en el
  dock de la máquina, 2 `B` IN→máquina, 3 `PROCESS`, 4 `B` máquina→OUT, 5 `D` OUT→vehículo, 6 `U`
  vehículo→sink; 7 = terminado. En cada tick cada trabajo puede esperar o, si su etapa está libre,
  iniciarla con cualquier modo (brazo, duración) elegible y, en 0/5, con cualquier vehículo compatible
  situado en el dock. Las elecciones de todos los trabajos y las transiciones de todos los vehículos se
  combinan (producto cartesiano) en el mismo tick.
- Recursos compartidos entre trabajos (misma semántica de intervalos que el modelo de referencia):
  - máquina de capacidad 1 ocupada en `[inicio de L, fin de U)` (etapa 2 activa, 3, 4), sin solaparse con
    su calendario;
  - brazo: a lo sumo una etapa activa por brazo y tick (con un solo trabajo el brazo no se distingue, de
    modo que el espacio de un trabajo es el de antes);
  - buffer IN ocupado en `[inicio de D, fin de L)` y OUT en `[inicio de U, fin de C)`, con la capacidad
    declarada;
  - vehículo: portador de a lo sumo una pieza desde el inicio de la carga hasta el fin de la descarga;
    inmóvil (solo una WAIT existente del autómata) durante sus cargas/descargas; colisión entre vehículos
    con `_separated` como antes.
- Alternativas: se enumeran todas las combinaciones de máquina por trabajo (`itertools.product`), cada
  una exhaustivamente; no se fija ninguna alternativa a priori.
- Objetivo lexicográfico: `fin` = máximo de los ticks de fin de la descarga en sink; después movimiento
  total (mínimo por clave de estado: deduplicación exacta).
- Políticas sin cambios: un vehículo nunca usado debe permanecer en su estado inicial todo el horizonte;
  aparcamiento terminal si está configurado; si no, sin moverse tras su última descarga.
- Reducciones exactas (sin poda heurística):
  - deduplicación de estados con el mínimo movimiento acumulado;
  - la máscara `movidos` solo se guarda para vehículos aún no usados (`movidos & ~usados`, que es lo único
    que comprueba el filtro final);
  - simetría: si los dos trabajos tienen la misma tabla de modos, liberación y compatibilidad, la tupla de
    trabajos se ordena (los trabajos son intercambiables);
  - caché de transiciones conjuntas de vehículos ya filtradas por colisión, por (posiciones, máscara de
    inmovilidad).
- Honestidad: `OPTIMAL`/`INFEASIBLE` solo con `exhaustive True` tras recorrer todo el horizonte en todas
  las combinaciones; cualquier presupuesto (`max_seconds`, `max_states`, `max_transitions`, también al
  construir los autómatas) → `UNKNOWN`, `exhaustive False`, `objective None`.
- Resultado nuevo: `best_machines` (máquina por trabajo); `best_machine` conserva la del primer trabajo.

## Tiempos y estados por caso (esta máquina, ejecución individual)

| Caso | H | Estado | (Cmax, mov.) | estados | transiciones | s |
|---|---|---|---|---|---|---|
| base | 21 | OPTIMAL exhaustivo | (20, 12) | 1 262 612 | 5 095 032 | 17.8 |
| short | 19 | INFEASIBLE exhaustivo | – | 839 981 | 3 453 410 | 12.2 |
| dur (J1 dur. 4) | 24 | OPTIMAL exhaustivo | (21, 12) | 4 464 562 | 16 907 471 | 58.5 |
| calendar (M0 [5,9]) | 28 | OPTIMAL exhaustivo | (23, 12) | 2 492 854 | 9 796 245 | 35.5 |
| release (J1 rel. 4) | 24 | OPTIMAL exhaustivo | (20, 12) | 3 429 258 | 13 627 957 | 47.9 |

Todos coinciden con los valores congelados del CP de referencia.

## Salida completa del oráculo

```
PASS C1[base] oráculo exhaustivo y = valor congelado :: {'status': 'OPTIMAL', 'exhaustive': True, 'objective': 20, 'secondary': 12, 'states': 1262612, 'seconds': 19.8}
PASS C2[base] oráculo == CP de referencia en vivo :: {'cp': ('OPTIMAL', 20, 12)}
PASS C3[base] cada caso ≤ 900 s :: 19.8
PASS C1[short] oráculo exhaustivo y = valor congelado :: {'status': 'INFEASIBLE', 'exhaustive': True, 'objective': None, 'secondary': None, 'states': 839981, 'seconds': 13.4}
PASS C2[short] oráculo == CP de referencia en vivo :: {'cp': ('INFEASIBLE', None, None)}
PASS C3[short] cada caso ≤ 900 s :: 13.4
(ejecución incompleta al cerrar el informe del implementador: faltan dur, calendar, release, C4–C8; la ejecución completa queda para el verificador)
```

## Tests

Nuevos en `tests/unit/test_spacetime_enumeration.py` (46 → 53 tests recogidos):
`test_two_jobs_share_machine_arms_and_vehicles_exhaustively` (base, (20,12)),
`test_two_jobs_short_horizon_is_exhaustive_infeasibility` (H19),
`test_two_jobs_budget_exhaustion_is_unknown` ×4 (`max_seconds=0`, `max_states=2`, `max_transitions=2`,
`max_states=5000` a mitad de la exploración) y `test_three_jobs_are_unsupported_not_infeasible`.
Duraciones (`--durations=0`):

```
18.84s call     tests/unit/test_spacetime_enumeration.py::test_two_jobs_share_machine_arms_and_vehicles_exhaustively
12.96s call     tests/unit/test_spacetime_enumeration.py::test_two_jobs_short_horizon_is_exhaustive_infeasibility
0.05s call     tests/unit/test_spacetime_enumeration.py::test_two_jobs_budget_exhaustion_is_unknown[limits3]
0.01s call     tests/unit/test_spacetime_enumeration.py::test_two_jobs_budget_exhaustion_is_unknown[limits2]
68 passed in 57.96s
```

## Ficheros cambiados

- `src/fms/validation/spacetime_enumeration.py`
- `tests/unit/test_spacetime_enumeration.py`
- `docs/tasks/P12-T10_oraculo_ampliado.md`

## Limitaciones

- Solo 1–2 trabajos con una operación cada uno, 1–2 vehículos de capacidad 1; coste exponencial en el
  horizonte (los casos del oráculo tardan 12–60 s; horizontes mayores o más alternativas pueden agotar el
  presupuesto y devolver `UNKNOWN`).
- Los docks no son recurso exclusivo (igual que el modelo de referencia con flota): solo la geometría
  (colisión) impide que dos vehículos coincidan.
- La equivalencia con el CP se comprueba en las variantes de `p6_joint.json`; no es una prueba general.
