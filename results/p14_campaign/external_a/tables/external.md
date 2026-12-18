# Benchmark externo (D-06): comparación con el valor publicado

Conjunto separado de la batería propia. Estados OPTIMAL / FEASIBLE / UNKNOWN copiados de `fms solve`; los demás van en `other`. El gap es (Cmax - best_bound) / Cmax con la cota `best_bound` de CP-SAT del perfil fleet. C_proc es el fin de la última operación de proceso; la «diferencia con el valor publicado» es (C_proc - publicado) / publicado y no es un gap ni una cota: el valor publicado procede de otro modelo (D-06). `below published OPTIMAL` > 0 es un hallazgo que revisar (posible error de conversión), no un resultado.

| instance | id | method | runs | OPTIMAL | FEASIBLE | UNKNOWN | other | valid | C_proc min (s) | C_proc median (s) | published (s) | published status | diferencia con el valor publicado (mediana) | gap median (best_bound) | below published OPTIMAL |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| instances/external/bilge_ulusoy/EX11.json | EX11 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 104.17 | 104.17 | 96.0 | OPTIMAL | 0.08510416666666669 | 0.22464973730297721 | 0 |
| instances/external/bilge_ulusoy/EX12.json | EX12 | fleet | 10 | 10 | 0 | 0 | 0 | 10 | 82.12 | 82.12 | 82.0 | OPTIMAL | 0.001463414634146397 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX13.json | EX13 | fleet | 10 | 10 | 0 | 0 | 0 | 10 | 88.15 | 88.15 | 84.0 | OPTIMAL | 0.04940476190476197 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX14.json | EX14 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 108.21000000000001 | 114.69 | 103.0 | OPTIMAL | 0.113495145631068 | 0.26499907962685176 | 0 |
| instances/external/bilge_ulusoy/EX21.json | EX21 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 109.23 | 113.215 | 100.0 | OPTIMAL | 0.13215000000000005 | 0.23981327555633525 | 0 |
| instances/external/bilge_ulusoy/EX22.json | EX22 | fleet | 10 | 10 | 0 | 0 | 0 | 10 | 76.17 | 76.17 | 76.0 | OPTIMAL | 0.0022368421052631803 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX23.json | EX23 | fleet | 10 | 7 | 3 | 0 | 0 | 10 | 86.15 | 87.25 | 86.0 | OPTIMAL | 0.014534883720930232 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX24.json | EX24 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 122.22 | 128.705 | 108.0 | OPTIMAL | 0.19171296296296303 | 0.3079490910644711 | 0 |
| instances/external/bilge_ulusoy/EX31.json | EX31 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 109.23 | 119.26 | 99.0 | OPTIMAL | 0.2046464646464647 | 0.26782608695652177 | 0 |
| instances/external/bilge_ulusoy/EX32.json | EX32 | fleet | 10 | 9 | 1 | 0 | 0 | 10 | 85.2 | 85.2 | 85.0 | OPTIMAL | 0.002352941176470622 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX33.json | EX33 | fleet | 10 | 5 | 5 | 0 | 0 | 10 | 89.23 | 92.24 | 86.0 | OPTIMAL | 0.07255813953488366 | 0.05582700904459923 | 0 |
| instances/external/bilge_ulusoy/EX34.json | EX34 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 137.25 | 141.265 | 111.0 | OPTIMAL | 0.27265765765765765 | 0.34434099662184214 | 0 |
| instances/external/bilge_ulusoy/EX41.json | EX41 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 122.21000000000001 | 133.245 | 112.0 | OPTIMAL | 0.18968750000000004 | 0.391766805214122 | 0 |
| instances/external/bilge_ulusoy/EX42.json | EX42 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 94.24 | 97.275 | 87.0 | OPTIMAL | 0.11810344827586214 | 0.2631999195452631 | 0 |
| instances/external/bilge_ulusoy/EX43.json | EX43 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 100.26 | 104.78999999999999 | 89.0 | OPTIMAL | 0.17741573033707864 | 0.2955550465790905 | 0 |
| instances/external/bilge_ulusoy/EX44.json | EX44 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 141.3 | 156.835 | 121.0 | OPTIMAL | 0.29615702479338846 | 0.4479662641178892 | 0 |
| instances/external/bilge_ulusoy/EX51.json | EX51 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 89.22 | 99.725 | 87.0 | OPTIMAL | 0.14626436781609198 | 0.3127136090861641 | 0 |
| instances/external/bilge_ulusoy/EX52.json | EX52 | fleet | 10 | 7 | 3 | 0 | 0 | 10 | 69.18 | 69.18 | 69.0 | OPTIMAL | 0.0026086956521740117 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX53.json | EX53 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 79.16 | 79.56 | 74.0 | OPTIMAL | 0.07513513513513517 | 0.17742176415423577 | 0 |
| instances/external/bilge_ulusoy/EX54.json | EX54 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 104.19 | 123.20500000000001 | 96.0 | OPTIMAL | 0.2833854166666667 | 0.34343526932942575 | 0 |
