# P14-T04a — ADR D-06: benchmark externo de la literatura

- **Fecha:** 2026-12-17.
- **Tipo / riesgo:** DOCUMENTATION / HIGH.
- **SHA de `main` de partida:** `86b56d9b607278ed3466063fcd2b4c835c24b46e`.
- **Rama:** `task/P14-T04a-adr-benchmark-externo`.
- **Entregables:** `docs/decisions/D-06-benchmark-externo.md` (ADR) y este informe. Sin cambios en código,
  tests, instancias, experimentos ni resultados. No se ha ejecutado `fms` ni resuelto ninguna instancia.

## Decisión

Benchmark externo: las 40 instancias `EX<j><l>` de job shop con transporte por AGV de Bilge y Ulusoy (1995),
en la transcripción digital publicada por Oussama, Gayon y Lacomme (2025) junto con su resultado CPLEX.
Perfil de FMS: `fleet`. El conjunto no es flexible (una máquina por operación); el ADR lo declara y justifica.

## Descarga de los datos (fuera del repositorio)

```sh
D=$(mktemp -d)            # /tmp/tmp.jePEueodoB
cd "$D"
curl -sSL -o JSPT.zip https://amine-oussama.github.io/JSPT.zip
file JSPT.zip             # Zip archive data, at least v2.0 to extract, compression method=store
sha256sum JSPT.zip
unzip -o -q JSPT.zip -d x
cd x && find JSPT -type f | sort | xargs sha256sum > "$D/manifest.sha256"
sha256sum "$D/manifest.sha256"
```

La URL se obtuvo de la página https://amine-oussama.github.io/research/JSPT-C (enlace «JSPT instances (Bilge
and Ulusoy, 1995)»), leída con `curl` el mismo día.

### SHA-256 (los mismos que en el ADR)

- `JSPT.zip` (43 219 bytes): `2dadf90179a86f4e500ada7ebb278348250a0529653e1de738cf3cd704b010d0`
- Manifiesto de los 80 ficheros extraídos: `79113f0e5c0eafaa16000f680e2fdc0859458a53c462480d21f501b0751c335d`

Contenido del manifiesto (SHA-256 de cada fichero usado, rutas relativas al directorio de extracción):

```text
f56e2fff265ff527c129cbdef938fe54750ffa996efb2cad04c6154521987436  JSPT/EX101/EX101_Cplex_Result.txt
2e9a96601c4b35dfa667bb872cb5cb8d7d3c862ff5784bd8496d6bf3a3711b40  JSPT/EX101/EX101.txt
718dbaafc79193b36f4efffe72da4e97e4b11a158c7b8e85abd54419a2de8add  JSPT/EX102/EX102_Cplex_Result.txt
29b49db1441a68cebb95ecf93d20cdcff1ca395f0939c64c1383475e8ee662c0  JSPT/EX102/EX102.txt
4b635f3b6845d530c022821e1225289bd036902e1c51cba39388d5541a9d84f9  JSPT/EX103/EX103_Cplex_Result.txt
aafc476e440bc865a069c2c74936dfbe2f1b3dc8e26c8e80b8c77efc15bdf55a  JSPT/EX103/EX103.txt
1bbbb8d94d8c75b494e249e0fb1e5c12c3d1c4dc37637675db24f84616a7374d  JSPT/EX104/EX104_Cplex_Result.txt
6e66548573123af45db8d6b6eb666aaec090be9cdc32f2c481fabd5c9b44ddb3  JSPT/EX104/EX104.txt
c34c7339ca6262493a1fa0ec929d8eb7bf0ef5c392f274b5432d32dfaceaa30c  JSPT/EX11/EX11_Cplex_Result.txt
30398c66954ae253079db3bc36df05f45fb97f11072786a4aeb18105bf49e4bf  JSPT/EX11/EX11.txt
c9bdd4c96f136ba08e28acab35dddcbf903b3be5f6839c499639cfed79a51a3c  JSPT/EX12/EX12_Cplex_Result.txt
58ac11a4b148fc8d8ebaced52d678b32b93f796bd9038f3e1deaea996dd72712  JSPT/EX12/EX12.txt
88b6469c44c1a53379c0d2bea92255ba8db5bc21b71a248e3e488f108b70546d  JSPT/EX13/EX13_Cplex_Result.txt
777ce46b8fd0fbd6b33460393d5308970e9ce6019b551b3c0b7f8285e650ef12  JSPT/EX13/EX13.txt
2c5c0248147465a45beb0f3785db3c69dd59ef2582087fc7014b374429c5c2f8  JSPT/EX14/EX14_Cplex_Result.txt
5719e82fa4907e54e62f82cf4ac021dd899ffa42294f144ece24f9db06e5da5a  JSPT/EX14/EX14.txt
fedf37059a05013fdcddfa61e451d05649e8e6b778028c47498cf2350250e74c  JSPT/EX21/EX21_Cplex_Result.txt
fee4f1046293820ea7143e6e777e76f8557e31a3f022745c4f2b479c9c535070  JSPT/EX21/EX21.txt
3a41d5ab14658375996cb03425afe9191056d56439e2cf3a352bd701a419c374  JSPT/EX22/EX22_Cplex_Result.txt
f8fcda9d92e35ca1e9b6a10480a6fc683e1c4371a7836a10783ed0bd75802597  JSPT/EX22/EX22.txt
6fc3eb574819ba92aa2f0fc91b99de7e3239e1ca355eeb558f154c147c9e1a27  JSPT/EX23/EX23_Cplex_Result.txt
7360adc8c043c9200f516a8faaad6c3a1ae24a240b2d2f6adc1c68f540d86029  JSPT/EX23/EX23.txt
0a0b24d9bf6f6d270eaecf61c659763ba1e931a0f23120ecaa3df96673673dd8  JSPT/EX24/EX24_Cplex_Result.txt
8ee07bdd8e001dcc946a99ab2dde1385b024af774c95447f18dc5f961cddb0f2  JSPT/EX24/EX24.txt
57e645c37e60eff4bb735b63f24e3e3dd72da8d7d37c575368afee2b4c54c42b  JSPT/EX31/EX31_Cplex_Result.txt
b317dec166509ce3f20c283b791c4ea2650e67d33461eaea67f65cfb176002c6  JSPT/EX31/EX31.txt
2cebfa44a40757d0c500c7a321d4923402c9109917af17cc681b1c8a638f8968  JSPT/EX32/EX32_Cplex_Result.txt
c8ec73dfb14b7a84303f39178fe59b4f99e9e6eeec46f4550ee1d603a5ea1e98  JSPT/EX32/EX32.txt
8dde19e0313632bf5986ad80036db1e6f6ec69dee684323f7ba0b3c00910e857  JSPT/EX33/EX33_Cplex_Result.txt
8805ab26365cd7a65680bb2fbd06975cacf64d21e552ea078439735f48df0618  JSPT/EX33/EX33.txt
e640b6e945b2ab719d378b37dc530c81cdfa60381f40bea81826c6ed2122634e  JSPT/EX34/EX34_Cplex_Result.txt
db9788aa2a198a5d514ac37e80e930cbcdd6ddd6545db36e63261beab66b964c  JSPT/EX34/EX34.txt
2f87057c5d8cc7c1d657bebfca4c1f991d0121f7f683ae8b6b057401c01ccd30  JSPT/EX41/EX41_Cplex_Result.txt
fd41d731c002139450d12a6f32fc3fe0e370a6adc0c2e1870ab491db76ec1f58  JSPT/EX41/EX41.txt
09796442a7648c349492dcf7bb4219db219ea09a7f0de12fd8100eb5c1a4f10c  JSPT/EX42/EX42_Cplex_Result.txt
a5adf5a937067376f4e505e8797e33b379864ed9b3bfc7ebaac84d159137b57b  JSPT/EX42/EX42.txt
2d9601a5caae98397182f40e45f17c345aabadb4ab9608c4acddf4884abfdf75  JSPT/EX43/EX43_Cplex_Result.txt
0829809b690d4adde72cd9546cd95bfabcf3f117a1229775db9af9c4e36646bc  JSPT/EX43/EX43.txt
87ceecc0e11239d51c33bdc43443d3b61731219b99d2c43f2a98dd454ebc8fcd  JSPT/EX44/EX44_Cplex_Result.txt
c4130d0e3df14d2fb7b65b213bbeaed889dfd043ec1a78945e0838b8427073ee  JSPT/EX44/EX44.txt
dbe16d0c4e57f78f909a59ccc0f5d85d1d721a8b70d34e291ed69a1133b44f74  JSPT/EX51/EX51_Cplex_Result.txt
ccb4a2607cfc1a411f9e33a06b12d96da8f96607de7e0a2da955c3a3c04ebfb7  JSPT/EX51/EX51.txt
eba18ade385156635303f29565814a88625fa8b4df903299582f30a80162404a  JSPT/EX52/EX52_Cplex_Result.txt
b67f9d51d090919229bcdca5337429d478767c1d3a93156954f0887bec9960d0  JSPT/EX52/EX52.txt
2f733ab525845e37fcb1633d1002f3b735095c1168f94cf94b884de2c7704508  JSPT/EX53/EX53_Cplex_Result.txt
692c109124b164e893a6a27e896d8e3fa0dd6f1a11847ed4cc38f98151583354  JSPT/EX53/EX53.txt
494e2522036219d540b026e984a5bb4e77de75dea088d19e3c6ea1a7e326700c  JSPT/EX54/EX54_Cplex_Result.txt
3ee8fc140fb4add63b49a113f7b4637a0b53e900a87596ee9865eedcd177282b  JSPT/EX54/EX54.txt
8fb5980e60aca773a7a732579eb6969af785e01190911f1d20db20c66114d7ae  JSPT/EX61/EX61_Cplex_Result.txt
17e96da098cba571fd7bea52dc6635960279af832703d2f58ec02b2f646a1edb  JSPT/EX61/EX61.txt
8a7cf699894f88e9bb01782965a941e8702a607044005337abe92ddae640cedf  JSPT/EX62/EX62_Cplex_Result.txt
76af3c793e9887b5e18d156f9fe69bf2a26b998b69ce3adb00f8bf220a5e77ad  JSPT/EX62/EX62.txt
2228f1322c508f7efdf8b59e2da2bb522a0d75d4254c0c98dc897861fc1c0820  JSPT/EX63/EX63_Cplex_Result.txt
b502b76f15ba4a6fd4f4378f0cf68b747c1449cd08f6c7104749b7688b751f56  JSPT/EX63/EX63.txt
250b62a53f82828b339020d73ddb58484eb13e5b7563156fef373fea26995d4b  JSPT/EX64/EX64_Cplex_Result.txt
b91cd4eb3df0e5cd5b2039661921cbdca623969154d309e2c7b9dee043f368c0  JSPT/EX64/EX64.txt
5f165564c7f9610cc4a85d74b255cb08ef14924f3afe3ced6b6f26416708237a  JSPT/EX71/EX71_Cplex_Result.txt
f803dc5135f554779965c2a5fe266b09055d8ca309050d725bc3e6d3e78e532b  JSPT/EX71/EX71.txt
c741b16300839385e04b086da6d96905587ee08835f8f7359549b733b6783a12  JSPT/EX72/EX72_Cplex_Result.txt
f4c0eded5947eb835273998e466459cfed47358901c05e6e0015476ef85003fc  JSPT/EX72/EX72.txt
e756d162fd8bf578738a7ae265200fc8184a6d94049ae8e12f9b59a3d25e2751  JSPT/EX73/EX73_Cplex_Result.txt
1c7a8f0bc4db38d65c85625f46608136a86f7ff206cab36b59c117b89c3ac8de  JSPT/EX73/EX73.txt
27a840981c5849d02e982b4f00c42678e1cba034ac18f889cc6164cef9e3c847  JSPT/EX74/EX74_Cplex_Result.txt
ee781bff30f1fd4f64a9f3323c551bc87c376025c6ed1ffa7b02404c96038885  JSPT/EX74/EX74.txt
bdcc789c5af91b8d86d3a1c4a5e0b1f263f48c56684964466f391385ad8846d1  JSPT/EX81/EX81_Cplex_Result.txt
9ef6d3fb84f61c3e3134ff96597636758d26eb93e67060165a071c787c400f5d  JSPT/EX81/EX81.txt
7728dbf320286bc4cb831f6fcb525d046364ba31583eb58ee6e534f6c38681fc  JSPT/EX82/EX82_Cplex_Result.txt
fe24594da3a18ae727048149af0e94250ef461a4b324e6fd51fada47fd643e1f  JSPT/EX82/EX82.txt
1f34b2d9070b93b56e2d995e63fe5b8a33decc02e642ad53ae0f04c8ac7a12f7  JSPT/EX83/EX83_Cplex_Result.txt
f44cd506dfa04de71d2e956f9fe17017d2775f98ad9d9cb1b0a0b258f6c532b9  JSPT/EX83/EX83.txt
2acfd117b6c137f025f1b27bcf1413587465c5f9be213c8985e67c0ece6ee50d  JSPT/EX84/EX84_Cplex_Result.txt
26a4a34c0931c6a7fd361a16bcf065c5d6b66034a718db05cf99efdc05e6c68d  JSPT/EX84/EX84.txt
0447bc5d0e1271745f97b399d8e78235a5b30f7574cbad7257e54b90867202a6  JSPT/EX91/EX91_Cplex_Result.txt
3c1a2c8f0a6fbbeffa5415887e2d69429151b44bd3f6a86418163fbeaa8771ca  JSPT/EX91/EX91.txt
19c4415ab8afbd6d3ec2d37196269128968af1971af67336f267f920c27e1df7  JSPT/EX92/EX92_Cplex_Result.txt
2987f0f3a00190115266bc0cb11531049936ae20defebf1a17490edfbf59b369  JSPT/EX92/EX92.txt
5e672ac5cc391865e620f806153bf5bf8609b6792814a2e16e5dfc08d93eee3c  JSPT/EX93/EX93_Cplex_Result.txt
438a52e808d08829f1eb650cc49917dfff13c94b6523974bf15819eeae797e3b  JSPT/EX93/EX93.txt
77edbe813601f330b8175266fdadfde99142f1c03e7e141253e1d99089529130  JSPT/EX94/EX94_Cplex_Result.txt
45d5b65d1d96bfee78491d5d28862ac23f929f0367bb804cb48b244db939f463  JSPT/EX94/EX94.txt
```

### Comprobaciones hechas sobre los ficheros

- 40 directorios `EX11`…`EX104`, cada uno con la instancia y su `_Cplex_Result.txt`; texto ASCII con CRLF.
  El zip no contiene licencia ni cabecera de términos de uso; la página tampoco los declara.
- Línea 1 `N M R`: N = 5…8 trabajos, M = 4, R = 2 en las 40. Operaciones por instancia: 13…21.
- Los conjuntos de trabajos son idénticos en los 4 layouts de cada conjunto (10 de 10, comparando las
  primeras N + 1 líneas); las matrices 5×5 son idénticas en los 10 conjuntos de cada layout (4 matrices
  distintas) y son asimétricas.
- Número de líneas de transporte = número de operaciones (p. ej. `EX11`: 13), todas `1 2 1 2`.
- `EX11`: la solución CPLEX publicada termina en 96 con el último proceso (trabajo 2, inicio 78 + 18 en
  M2); los viajes L/U→M1 (22→28) y M1→M2 (36→42) coinciden con la matriz del layout 1. Es decir, el valor
  publicado es el fin del último proceso, sin regreso a L/U.
- Valores de referencia extraídos con `grep` de `Makespan`, `Status` y `MIP Relative Gap` en los 40
  ficheros de resultado: 38 `OPTIMAL` (gap 0.00%) y 2 `FEASIBLE` (`EX71` 112, gap 0.23%; `EX74` 127,
  gap 0.39%). La tabla completa está en la sección «Instancias» del ADR.

## Candidatos descartados

| Candidato | Motivo |
|---|---|
| Extensión flexible de Bilge-Ulusoy (Deroussi y Norre, 2010) | No se encontró URL pública con los ficheros (búsqueda web del 17-dic-2026); no se transcribe de memoria. |
| FJSPT de Homayouni y Fontes (2021): Brandimarte y otros con L/U y 2 vehículos | Ídem: el artículo describe el benchmark pero no se localizó una descarga pública. |
| JSPT-C (Oussama et al., `JSPT-C.zip`) | Transporte cooperativo (varios robots por pieza): FMS tiene `Vehicle.capacity` = 1 y un vehículo por misión. |
| FJSP sin transporte (Brandimarte, Hurink…) | No ejercitan el transporte, que es lo que el plan pide comparar. |

## Lectura del código (sin cambiarlo)

`src/fms/cli.py:68` (perfiles) y `:203-213` (`validate-instance` con `arm_separation`),
`src/fms/domain/schemas.py` (clases de instancia y validación de `fleet_transport`),
`src/fms/scheduling/handling_model.py` (pasos de brazo, origen/sumidero, `sink_makespan`),
`src/fms/scheduling/fleet_model.py` (requisitos del perfil `fleet`, viajes vacíos y cargados),
`src/fms/validation/arm_separation.py` (regla D-05). Las líneas citadas están en el ADR.

## Oráculo y checks de alcance

Ejecutados desde la raíz del árbol de la rama, tras el commit:

```text
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P14-T04a/check_adr.py
ORACLE PASS                                   (exit 0)
$ B=$(git merge-base main HEAD) && test -z "$(git diff --name-only $B HEAD | grep -vxE '…')"
                                              (exit 0; únicos cambios: los dos documentos)
$ B=$(git merge-base main HEAD) && git diff --quiet $B HEAD -- src tests instances tools experiments results \
    .github pyproject.toml setup.py requirements.lock AGENTS.md INVARIANTS.md docs/phases
                                              (exit 0)
$ cd ~/fms_agent_runs/tasks/P14-T04a && sha256sum -c --quiet --strict SHA256SUMS
                                              (exit 0)
```
