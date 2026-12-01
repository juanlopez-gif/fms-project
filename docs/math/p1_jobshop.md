# P1 — Relajación de procesamiento

Para operación o, alternativas m ∈ M_o: x_om ∈ {0,1}, sum_m x_om=1.
Duración entera p_om=ceil(original_duration / seconds_per_tick).
Variables s_o,e_o ∈ [0,H]. Intervalo opcional I_om=[s_o,e_o) de duración p_om,
presente si x_om. Su presencia enlaza duración y máquina elegida.

Para operaciones consecutivas de una pieza: e_o ≤ s_next.
Primera operación: s_first ≥ ceil(release/Δ).
Por máquina: NoOverlap(intervalos opcionales presentes, unión de indisponibilidades).
Cmax ≥ e_last_j para todo job j; minimizar Cmax.

Este Cmax es final de procesamiento. No representa e(D_sink) hasta incorporar
la cadena física en fases posteriores. No se obtiene certificado ejecutable.
Las capacidades y movimientos omitidos se enumeran en el perfil exportado.

Se preservan OPTIMAL, FEASIBLE, INFEASIBLE, MODEL_INVALID y UNKNOWN. Cuando no
hay incumbente no se extraen valores de variables y objetivo/gap son null.
Con incumbente, gap se define respecto de la cota registrada, con denominador
max(1, |objetivo|). OPTIMAL se limita a esta relajación y al horizonte entero.

Independencia: el checker recorre acciones exportadas y compara duraciones,
precedencias, releases, asignaciones y pares de intervalos directamente. El
oráculo enumera alternativas e inicios posibles sin usar funciones del constructor
CP-SAT como verdad. Su presupuesto limita la búsqueda de prueba, no el dominio.

Referencias vinculantes: MATHEMATICAL_SPEC secciones 1, 4 y 9; fase P1;
ACCEPTANCE_CONTRACT líneas 28, 40, 42, 49 y 67. Los tests y evidencias concretas
se enlazan en el mapa P1 y los informes versionados de artifacts/p1.
