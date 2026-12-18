# Benchmark externo (D-06): comparación con el valor publicado

Conjunto separado de la batería propia. Estados OPTIMAL / FEASIBLE / UNKNOWN copiados de `fms solve`; los demás van en `other`. El gap es (Cmax - best_bound) / Cmax con la cota `best_bound` de CP-SAT del perfil fleet. C_proc es el fin de la última operación de proceso; la «diferencia con el valor publicado» es (C_proc - publicado) / publicado y no es un gap ni una cota: el valor publicado procede de otro modelo (D-06). `below published OPTIMAL` > 0 es un hallazgo que revisar (posible error de conversión), no un resultado.

| instance | id | method | runs | OPTIMAL | FEASIBLE | UNKNOWN | other | valid | C_proc min (s) | C_proc median (s) | published (s) | published status | diferencia con el valor publicado (mediana) | gap median (best_bound) | below published OPTIMAL |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| instances/external/bilge_ulusoy/EX101.json | EX101 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 160.32 | 169.35000000000002 | 146.0 | OPTIMAL | 0.15993150684931512 | 0.2511833868364347 | 0 |
| instances/external/bilge_ulusoy/EX102.json | EX102 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 135.24 | 139.79500000000002 | 135.0 | OPTIMAL | 0.03551851851851853 | 0.15397830972430782 | 0 |
| instances/external/bilge_ulusoy/EX103.json | EX103 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 137.27 | 149.345 | 137.0 | OPTIMAL | 0.09010948905109488 | 0.19698862207498036 | 0 |
| instances/external/bilge_ulusoy/EX104.json | EX104 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 187.32 | 191.83499999999998 | 157.0 | OPTIMAL | 0.2218789808917197 | 0.33249532583774843 | 0 |
| instances/external/bilge_ulusoy/EX61.json | EX61 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 126.26 | 128.765 | 118.0 | OPTIMAL | 0.09122881355932204 | 0.1585725020209528 | 0 |
| instances/external/bilge_ulusoy/EX62.json | EX62 | fleet | 10 | 5 | 5 | 0 | 0 | 10 | 98.23 | 98.23 | 98.0 | OPTIMAL | 0.002346938775510245 | 4.889497359671426e-05 | 0 |
| instances/external/bilge_ulusoy/EX63.json | EX63 | fleet | 10 | 3 | 7 | 0 | 0 | 10 | 103.18 | 103.18 | 103.0 | OPTIMAL | 0.0017475728155340467 | 0.02808668377530653 | 0 |
| instances/external/bilge_ulusoy/EX64.json | EX64 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 145.27 | 149.81 | 120.0 | OPTIMAL | 0.24841666666666667 | 0.2960208890426904 | 0 |
| instances/external/bilge_ulusoy/EX71.json | EX71 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 131.3 | 144.83499999999998 | 112.0 | FEASIBLE | 0.2931696428571428 | 0.44417099871519083 | 0 |
| instances/external/bilge_ulusoy/EX72.json | EX72 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 91.27 | 96.28999999999999 | 79.0 | OPTIMAL | 0.2188607594936709 | 0.2242230321980107 | 0 |
| instances/external/bilge_ulusoy/EX73.json | EX73 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 95.24 | 102.72 | 83.0 | OPTIMAL | 0.2375903614457831 | 0.25328487559407326 | 0 |
| instances/external/bilge_ulusoy/EX74.json | EX74 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 155.26 | 170.825 | 127.0 | FEASIBLE | 0.3450787401574803 | 0.5227753813186071 | 0 |
| instances/external/bilge_ulusoy/EX81.json | EX81 | fleet | 10 | 6 | 4 | 0 | 0 | 10 | 161.22 | 161.22 | 161.0 | OPTIMAL | 0.0013664596273291855 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX82.json | EX82 | fleet | 10 | 10 | 0 | 0 | 0 | 10 | 151.22 | 151.22 | 151.0 | OPTIMAL | 0.0014569536423840984 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX83.json | EX83 | fleet | 10 | 10 | 0 | 0 | 0 | 10 | 153.22 | 153.22 | 153.0 | OPTIMAL | 0.0014379084967320187 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX84.json | EX84 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 171.28 | 176.31 | 163.0 | OPTIMAL | 0.08165644171779143 | 0.08534450978689578 | 0 |
| instances/external/bilge_ulusoy/EX91.json | EX91 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 122.21000000000001 | 122.27 | 116.0 | OPTIMAL | 0.054051724137931 | 0.1675113261153344 | 0 |
| instances/external/bilge_ulusoy/EX92.json | EX92 | fleet | 10 | 10 | 0 | 0 | 0 | 10 | 102.2 | 102.2 | 102.0 | OPTIMAL | 0.001960784313725518 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX93.json | EX93 | fleet | 10 | 9 | 1 | 0 | 0 | 10 | 105.2 | 105.2 | 105.0 | OPTIMAL | 0.0019047619047619319 | 0.0 | 0 |
| instances/external/bilge_ulusoy/EX94.json | EX94 | fleet | 10 | 0 | 10 | 0 | 0 | 10 | 134.23 | 140.26 | 120.0 | OPTIMAL | 0.1688333333333334 | 0.28640706909843494 | 0 |
