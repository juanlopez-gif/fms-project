# P10 — Trazabilidad y síntesis científica

La matriz conserva los 237 identificadores originales: 229 líneas obligatorias de
los cinco documentos normativos y ocho obligaciones de arranque. Los encabezados,
las líneas vacías y los delimitadores de bloques no son requisitos independientes.
No se reescriben las fuentes, sus líneas ni sus textos para facilitar aceptación.

`status: implemented` describe enlaces de implementación; no certifica resultados.
Cada fila enlaza ecuaciones o invariantes documentados, archivos y selectores de
pruebas. Para requisitos de proceso, el invariante es la transición legal del
supervisor, no una ecuación física inventada. `evidence_lookup.row_id` resuelve la
fila en el manifiesto final registrado por el supervisor. La lista estática
`evidence` permanece vacía deliberadamente: no contiene recibos antiguos presentados
como si fueran ejecuciones del snapshot final.

La evidencia concreta contiene hashes de las fuentes, nodeids reales ejecutados,
JUnit sin fallos/omisiones, recibos con sesión propietaria y artefactos verificables.
Un selector parametrizado enlaza sus casos ejecutados, no una mera declaración de
que existe una función. Las obligaciones de instalación, demos, experimentos,
portabilidad, runtime y auditoría tienen predicados adicionales. Una lista no vacía
de enlaces no prueba por sí sola el cumplimiento semántico: las revisiones A/B y C
examinan ese contenido además de las comprobaciones mecánicas.

Los hallazgos históricos no se borran ni se cambia el `open` de sus informes
inmutables. El manifiesto de cierre relaciona cada contraejemplo con su regresión
actual, evidencia de corrección y rondas independientes posteriores. Las fuentes
modificadas invalidan las aprobaciones afectadas. Las pruebas sintéticas de la
máquina de estados y el backend de replay nunca se presentan como agentes reales.

## Informe científico

`python -m fms.experiments.report --root . --config <config.json> --out <directorio>`
genera JSON y Markdown desde artefactos reales. El informe expone problema,
supuestos, ecuaciones, métodos, arquitectura, complejidad observada y resultados.
Separa Cmax en ticks de segundos, coste condicionado al éxito de cobertura total,
y los casos de diseño de la evaluación reservada. Los intervalos son descriptivos,
con escenarios como unidades de remuestreo; no garantizan una fábrica desconocida.

La complejidad CP de la semilla de producción se conserva en
`metadata.production_seed.model_statistics`, junto a construcción, búsqueda, versión
y cota de esa relajación. No se transforma esa cota en cota espacial integrada. El
plan descompuesto mantiene su propia cota trivial y no recibe una certificación de
optimalidad global. La memoria sólo puede informarse como medida si se ha medido.

Las limitaciones históricas del controlador residual serial se identifican por su
snapshot histórico y no sustituyen las demos nominales coordinadas actuales. Los
fallos y timeouts mantienen objetivo nulo. Los dos perfiles móviles son hipotéticos
y simulados; no representan medidas de una marca ni validación de hardware real.
No se afirma novedad bibliográfica, garantía física universal o aceptación de paper.

El informe se genera antes de la auditoría y no declara `completed`. La aceptación
final se calcula después de comprobar el runtime real, las fases, las dos rondas y
el auditor C. Esto evita que un documento se use para aprobar su propia conclusión.
