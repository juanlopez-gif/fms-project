# P16-T00a — TRAVEL_DISTANCE en el validador espacial

Tarea BUGFIX, riesgo CRITICAL. Corrige el hallazgo **P16-T00-NF1**. Ese hallazgo es el motivo del
CONTRACT_DEFECT de P16-T00.

## Defecto

`fms.validation.spatial.verify` aplicaba la tolerancia `TOL` (1e-8) por segmento (SPEED) y por unión
(CONTINUITY), y no limitaba el número de segmentos. Una acción MOVE o EMPTY_MOVE de `T` ticks podía
cubrir `speed*T*unit + 2*N*TOL` metros con `N` segmentos. Ejemplo: 2 m en 2 ticks a 0,9999 m/s partidos
en 12000 segmentos daban `valid=True`. Por eso ninguna cota inferior de transporte era válida frente
al validador.

## Arreglo

En `_links` (`src/fms/validation/spatial.py`), cada acción MOVE o EMPTY_MOVE con `end > start` se
comprueba antes de ACTION_COVERAGE. Entran las de `plan.actions`, las EMPTY_MOVE de
`plan.vehicle_timeline` (`timeline/…`) y, sin plan, las acciones START de la traza. El validador emite
el diagnóstico `TRAVEL_DISTANCE` si y solo si

    dist(origen, destino) > speed * (end - start) * seconds_per_tick + TOL

- **Origen y destino:** las posiciones exactas que declara la instancia. Para un MOVE son los muelles
  `origin_dock_id` y `destination_dock_id`. Para un EMPTY_MOVE, la pose de `origin` y `destination`
  (muelle, `parking` o `initial`), resuelta con la misma función `pose`.
- **Velocidad:** `speed` es `vehicle.profile.speed` del vehículo de la acción.
- **Comparación exacta:** con `fractions.Fraction` sobre los valores exactos de los floats y con
  cuadrados, sin raíz y sin productos en float.
- **Holgura:** una sola `TOL` por acción, sea cual sea el número de segmentos.

Si la acción no nombra un vehículo conocido, sus referencias no se resuelven o `start`/`end` no son
números `int`/`float` finitos (p. ej. cadenas como `'1/0'`, NaN o infinito), la comprobación no se
evalúa y no lanza ninguna excepción nueva (ciclo 2: corrige la regresión R1 del Verificador, una
cadena `'1/0'` llegaba a `Fraction` y lanzaba `ZeroDivisionError`). Siguen actuando los diagnósticos y excepciones de antes:
ACTION_LINK, ACTION_COVERAGE, y LINK_FORMAT desde `pose`/MOVE_ENDPOINT. Las acciones de duración cero
siguen solo bajo ZERO_TRAVEL. Las comprobaciones SPEED, CONTINUITY, ZERO_TRAVEL, MOVE_ENDPOINT,
ACTION_COVERAGE y el valor de TOL no cambian. El módulo sigue sin importar routing, scheduling ni
ortools.

## Propiedad garantizada

Todo plan con `spatial.verify` `valid=True` y plan enlazado (`plan=` o `trace=`) cumple exactamente,
para cada MOVE/EMPTY_MOVE de duración positiva:

    d <= speed * T * unit + TOL

Aquí `d` es la distancia euclídea entre las posiciones declaradas de origen y destino, `T = end - start`
en ticks y `unit = seconds_per_tick`. La desigualdad es exacta, sin error de redondeo.

## Lo que NO garantiza

- Trayectorias validadas sin plan ni traza: `_links` no se ejecuta y la comprobación no se aplica.
  Solo quedan SPEED y CONTINUITY por segmento, con su holgura por segmento.
- La longitud del camino real recorrido. La comprobación usa solo la distancia recta entre los extremos
  declarados. Un rodeo sigue limitado únicamente por SPEED por segmento.
- Acciones que no se pueden evaluar (vehículo desconocido, referencia sin resolver, tiempos no
  numéricos o no finitos). Quedan a cargo de los diagnósticos de enlace que ya existían. Con tiempos
  NaN, `spatial.verify` a solas puede dar `valid=True` (hallazgo preexistente P16-T00a-V-NF1);
  `spacetime.verify` y `verify_bundle` lo rechazan con SOLUTION_SCHEMA.

## Resultados

- Oráculo `check_t00a.py`: `ORACLE PASS P16-T00a` (falla en la base con 5 casos).
- Test de regresión `tests/adversarial/test_travel_distance.py`: 22 tests. En la base fallan 10; con el
  arreglo pasan los 22. Los 3 añadidos en el ciclo 2 (tiempos `'1/0'`, `'1e2000000'`, infinito) fallan
  con el commit del ciclo 1 (`ZeroDivisionError` en `'1/0'`) y pasan con el arreglo.
- Suite completa (`run_suite.sh -q`): 2194 pasan, 1 omitido, 0 fallos (2172 de la base más los 22
  nuevos). Ningún test existente cambia.
- `ci_local.sh`: `CI LOCAL OK`. Pasan ruff y el wheel limpio, y las demos `cell_d05` y `expanded_d05`
  son ejecutables.
