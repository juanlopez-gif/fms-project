from independent import *
import csv, datetime
rr=read(OUT/'independent_results.json')
integrity=read(OUT/'integrity.json');supp=read(OUT/'supplement.json')
metrics=read(OUT/'metric_comparison.json');routes=read(OUT/'route_verification.json')
prov=read(OUT/'provenance_rankings.json');visual=read(OUT/'visual_checks.json')
receipts=read(OUT/'check_receipts.json')
assert not integrity['mismatches'] and all(x['ok'] for x in integrity['protected'].values())
assert not metrics['differences'] and all(not x['violations'] for x in supp['checks'])
assert all(x['exit_code']==0 for x in receipts)
invalid=[dict(path=r['path'],geometry=r['geometry']['violations'],declared_executable=read(ROOT/r['path'])['report']['executable']) for r in rr if r['geometry']['violations'] or r['semantic']['violations']]
assert len(invalid)==1 and not invalid[0]['declared_executable']
selected=[r for r in rr if r['path'] in {x['bundle'] for x in read(IMP/'visuals/provenance.json').values()} or r['path'] in [f'artifacts/p10/final3/{x}/spatial_bundle.json' for x in ('cell','expanded','tiny')] or r['path'].endswith('/e1_decomp_v1/bundle.json') or r['path'].endswith('/e1_diff_decomp_v1/bundle.json')]
with (OUT/'independent_table.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['path','Cmax','movement','translation_ge2','processing_ge2','handling_ge2','active_jobs_ge2','turn_ticks','loaded_translation','empty_translation','wait_productive_empty','wait_tail_empty'])
 for r in selected:
  c=r['windows'][0]['categories']
  w.writerow([r['path'],r['Cmax'],r['movement']]+[c.get(k,{}).get('duration_ge2',0) for k in ('translation','processing','handling','active_jobs')]+[c.get(k,{}).get('resource_ticks',0) for k in ('turning','translation_loaded','translation_empty')]+[r['wait']['productive_empty'],r['wait']['tail_empty']])
bench=[]
for case in ('benchmark','benchmark_demo'):
 rows=read(ROOT/f'artifacts/p10/final3/{case}/raw_runs.json');counts={}
 for r in rows:counts[r['method']+'/'+r['status']]=counts.get(r['method']+'/'+r['status'],0)+1
 bench.append(dict(campaign=case,rows=len(rows),counts=counts))
own=read(OUT/'reproduce_e1/receipt.json');old=set(own['solver_before']['leases'])
cp=sum(v['measured_seconds'] for k,v in own['solver_after']['leases'].items() if k not in old)
findings=[
 dict(finding_id='OBS-SERIAL',severity='high_operational_limitation_not_audit_blocker',requirement_id='C/E1/E4',observed='Descomposición serializa trabajos completos por clock global, espera vehículo durante PROCESS y devuelve primer candidato validado; oportunidad paralela factible demostrada.',expected='Mejora futura debe explorar concurrencia y calidad de Cmax. Factibilidad y rapidez no bastan.',reproduction='E1 decomp80 vs joint38 y manual45; execute.py child reproduce_e1 con entorno registrado.',evidence=['src/fms/routing/decomposed.py:151','src/fms/routing/decomposed.py:170','src/fms/routing/decomposed.py:266','independent_results.json'],status='Confirmed audit finding; production deliberately unchanged'),
 dict(finding_id='OBS-NEGATIVE-RETURN',severity='informational',requirement_id='D/E1',observed='Manual v1 retenido colisiona al retorno t42.99610894941634, distancia0.11158567053033425<0.24000001. Reporte original lo rechaza; v2 limpia.',expected='No promover negativo como plan factible.',reproduction='independent.py, registro e1_manual_parallel_all, comparar v2.',status='Already correctly retained/rejected; independently reproduced'),
 dict(finding_id='DOC-CONVENTIONS',severity='low_documentation_condition',requirement_id='A/E',observed='plan_sha heredado usa JSON sort_keys con espacios; canonical_hashes usa separadores compactos; hash de archivo usa bytes. E5 presupuestos grandes emparejan envolvente90/270s, no routing_seconds idénticos.',expected='Nombrar convenciones y presupuesto por pasada/total explícitamente.',reproduction='inventory.py:17; enrich_provenance.py; layout_parallel_cases*.py y provenance_rankings.json.',status='Nonblocking precision recorded; documenter must preserve')]
conditions=[
 'No convertir pass de auditoría en aprobación de calidad operativa ni nuevo completed original.',
 'Separar originales, manuales derivados y experimentos con alternativas de grafo restringidas.',
 'OPTIMAL E1 certifica primario del modelo finito; secundario no óptimo.',
 'E3 fija el otro vehículo, no replanifica ambos. La variante long diferencial también cambia duración de reserva (hasta20 vs10 holonómico). No aislar efecto cinemático con esa comparación.',
 'E5 left30 cambia a center120 por incumbentes de movimiento y desempate ID, no prueba ranking físico global ni causalidad exclusivamente por paralelismo.',
 'E5 envolvente planeada90=30build+2x30CP frente90 total decomp;270=30build+2x120CP frente270 total decomp. Geometría/replay y overruns cooperativos aparte.',
 'Referencias E4 exact-input son contraejemplos factibles derivados, no alternativas encontradas por scheduler.',
 'Demos holonómicas y perfiles diferenciales hipotéticos; sin Alvik real ni certificación hardware.',
 'Conservar negativos; señal11 observada no prueba causa memoria definitiva ni INFEASIBLE.',
 'canonical_hashes, plan_sha legado y SHA de bytes son convenciones distintas.']
limitations=[
 'Instancias enumeradas y geometría de discos/brazos circulares home: no prueba universal del código, cinemática real, incertidumbre ni óptimo continuo.',
 'No repetí todas las invocaciones CP: outputs e integridad contrastados, decompE1 reproducido y expanded120 añadido. Las cotas CP registradas no son nueva demostración independiente del solver.',
 '9 HTML confrontados con raw;4 capturas inspeccionadas; no nueva prueba exhaustiva de interacción navegador. Etiquetas superpuestas menores.',
 'Conservación, servicios, disponibilidad, alcance, duración, calendarios y reservas auditados para estas trazas; no cubre todos estados iniciales fuera del perfil.']
proposal='Propuesta no implementada: refinamiento por eventos/disponibilidad de recurso, liberar vehículo tras D, permitir PROCESS concurrente, insertar misiones con reservas full-H/terminales, reprogramar conflictos y mejorar incumbente más allá del primero. Borrar clock aislado no conserva precedencias/recursos.'
results=dict(
 originals='92/92 seriales en categorías medidas; cell4AMR Cmax483/movement358; expanded8AMR Cmax1163/movement798. No paralelismo activo demostrado en esas salidas.',
 E1='Mismo input: decomp80, joint38 (primario OPTIMAL bound38, secundario FEASIBLE36 bound13), manual45. JointE1: traslación concurrente5ticks/procesos15ticks. OriginalE5 left120 también brazos2 simultáneos. Manualv2: traslación4/proceso20/brazos2/piezas25ticks>=2. Diferencial decomp89/manual49; joint sin incumbente útil conservado.',
 E2=routes['E2'],
 E3='12 comparaciones locales verificadas con DP propio, también diferencial. Holonómico short:5/5/6 free/direct/detour;long:6/13/6. Diferencial short:5/5/9;long:9/23/9.',
 E4='Conjunto sin plan: cell señal11 AS2GiB/build120; build10 UNKNOWN. Expanded nuevo intento independiente build120 señal11 en33.56s sin CP. Referencias derivadas exact-input cell391 vs483,expanded1076 vs1163,mismo movimiento358/798. No salidas scheduler original ni prueba de imposibilidad.',
 E5={k:v['rankings'] for k,v in prov['rankings'].items()},benchmark_counts=bench)
report=dict(schema_version='1',reviewer_session_id='/root/audit_verificador1',role='independent_verifier_new_session',snapshot=supp['snapshot'],implementation_manifest_sha256=integrity['manifest_sha256'],verdict='pass',audit_complete=True,production_quality_approved=False,original_acceptance_reopened=False,completed_project_state_written=False,scope='Auditoría A–E completa con límites; apta para documentador y decisor. No aprobación del scheduler como optimizador de calidad ni hardware.',date=datetime.datetime.now(datetime.timezone.utc).isoformat(),checks_executed=receipts,independent_evidence=dict(bundles_raw=154,original_bundles=92,promoted_bundles_valid=153,retained_negative_bundles=invalid,metric_files_compared=153,metric_differences=0,synthetic_microtests=metrics['synthetic_passed'],geometry_method='Cuadrática de posición relativa sobre todo solape cerrado; distancia convexa por tramos a rectángulos y discos; fullH; sin imports fms.',counting_method='Punto interior, conjuntos de recurso/job, [s,e), categorías y ventanas separadas; métricas del implementador no usadas como oráculo.',semantic_method='Custodia origen/destino, precedencias/duraciones/recursos, misión capacidad1, SERVICE, disponibilidad/orientación/reach, reservas, END y snapshots.',tolerances=dict(pose=1e-8,metric_compare=1e-8,geometry='suma radios+márgenes+max(1e-8,tolerancia instancia), <= rechaza'),source_files=supp['source_files'],source_and_protected_unchanged=True,new_solver_seconds=cp,new_expanded_attempt_exit_code=-11),results=results,findings=findings,mandatory_documentation_conditions=conditions,limitations=limitations,minimum_change_proposal=proposal,repeat_after_change=['E1 mismas instancias/métodos/manuales','E2 blocker/negativos continuos','E3 wait/detour/orientaciones','demos4/8 fullH/replay/colas','P7/P8 semillas,heldout,caches,secundario','regresiones P9 y aceptación aplicable en ciclo autorizado'],evidence_paths=['independent_results.json','metric_comparison.json','supplement.json','route_verification.json','provenance_rankings.json','visual_checks.json','independent_table.csv','check_receipts.json','reproduce_e1/receipt.json','expanded_build120/receipt.json'])
emit('review_report.json',report)
lines=[
 'INFORME DEL VERIFICADOR INDEPENDIENTE — AUDITORÍA FMS CONCURRENCIA Y DESVÍOS',
 'Sesión: /root/audit_verificador1. Snapshot: '+report['snapshot'],
 'DICTAMEN: PASS de auditoría A–E completa con límites. NO aprobación de calidad del scheduler ni hardware. No se reabrió aceptación ni escribió completed original.',
 'MÉTODO Y EVIDENCIA PROPIOS',
 '154 bundles raw incluidos92 históricos.153 promociones limpias;1 negativo manual rechazado correctamente.153 archivos de métricas contrastados, cero diferencias. Control E4 sin concurrency.json también contado directamente.',
 'Calculadores independent.py/routes.py/supplement.py no importan fms ni instrumentos del implementador. Conteo por punto interior y conjuntos de IDs; [s,e), ventanas [0,Cmax], [primera actividad,Cmax], [0,H]. FullH incluye retornos, esperas y ociosos. TURN separado de traslación; PROCESS distinto de ocupación; transferencia multirecurso cuenta una vez; piezas activas excluyen envolvente MOVE con WAIT.',
 'Geometría alternativa: cuadrática relativa continua y distancia por tramos a rectángulos/círculos; velocidad/orientación/servicios. Custodia reconstruida desde acciones/misiones/reservas, END idénticos y snapshots de piezas. Tolerancia1e-8; exclusión radios+márgenes+tolerancia, contacto rechazado.',
 'Freeze propio,703 archivos del manifiesto y92 bundles históricos íntegros;3 SHA de state intactos;34 recibos contrastados. Mi decomp consumió %.9fs CP; expanded120 no invocó CP. Ledger total %.9fs,37leases settled, sin reservas ni denegaciones.'%(cp,prov['ledger']['measured']),
 'RESULTADOS']
for k,v in results.items():
 if isinstance(v,str):lines.append(k+': '+v)
lines += [
 'E2:14=C_source1+ruta4+D1+L1+PROCESS2+U1+C1+ruta2+D_sink1; movimiento6. Polilínea[1,1]→[2,2]→[3,1]. Directo atraviesa blocker[2,1], permanente todoH e incompatible con carga. Joint alcanza cotas en este grafo.',
 'E5 unjob: center(12,4),left/right(13,5), ambos métodos. Dosjobs30s/pasada joint:left(38,59),center(38,93),right(38,108);decomp todos(80,36),desempate center.120s joint:left/center(38,39),right(38,46),desempate center. Regla P7 [mediaCmax,mediaMovimiento,ID] aplicada a un escenario; search/optimize completo no ejecutado en este ensayo.',
 'Benchmarks originales108filas tiny: B/C/C_fixed_parking12UNKNOWN y6FEASIBLE cada uno; A/local_advance/local_coordinated_arms18FEASIBLE cada uno. Demo18filas:A6TIMEOUT,B6FEASIBLE,C6FEASIBLE. No se transforma UNKNOWN/TIMEOUT en imposibilidad ni éxito.',
 'CAUSAS Y ALCANCE',
 'CLI auto lee default_solver_profile. Demos spatial-decomposed; layout.yaml/comparison.yaml reference; comparison_demo.yaml decomp y un candidato, sin demostración de ganancia por búsqueda de layout demo.',
 'decomposed.py obtiene primer seed, ordena jobs, impone wait(max(clock,release,availability)), ejecuta L/PROCESS/U consecutivos y espera vehículo; vuelve al parking cuando configurado o habrá siguiente uso. Retorna primer candidato válido. Recursos compartidos no fuerzan serialización universal: E1/E4 son contraejemplos.',
 'route considera WAIT, vecinos, orientación y tiempo contra recorridos fijos. Los desvíos se calculan y exportan. Earliest-arrival comprobado en12casos específicos, no teorema universal para toda orientación terminal. Joint acopla producción/servicios/vehículos sobre grafo. Ninguna garantía de escala ni óptimo continuo.',
 'TESTIGOS Y TABLAS',
 'independent_results.json contiene máximos, resource_ticks, duraciones/porcentajes>=2, timelines y testigos con intervalos/IDs. independent_table.csv resume selección.',
 'ManualE1v2: procesos M0/M1[17,37), brazos[37,38) y[38,39), piezas>=2 durante25/45=55.5556%;traslación4/45=8.8889%. JointE1 proceso15/38=39.4737%,traslación5/38=13.1579%; ese incumbente no brazos simultáneos. OriginalE5left120 sí brazos R1/R_source[7,8),máquinas[12,28).',
 'Cell derivado shift100:Cmax391,traslación41ticks,proceso3,piezas43; brazos simultáneos en otro plan shift120 (1tick),mismoCmax391. Expanded seleccionado shift120:Cmax1076,traslación37,proceso3,brazos1,piezas25. No combinar testigos de planes distintos como uno solo.',
 'HALLAZGOS Y CONDICIONES']
for f in findings:lines += [f['finding_id']+' / '+f['severity']+': '+f['observed'],'Estado: '+f['status']]
lines += conditions+['LIMITACIONES']+limitations+['PROPUESTA NO IMPLEMENTADA',proposal,'Repetir tras cambio: '+'; '.join(report['repeat_after_change']),'REPRODUCCIÓN','Comandos exactos, tiempos, hashes, entorno y exit codes: check_receipts.json y recibos execute.py. Python absoluto .venv-p10-final3/bin/python, PYTHONPATH eliminado y ledger nuevo. Sin Supervisor original ni escrituras producción.','Se preserva supplement_v1_false_default.json: error inicial de mi instrumento al copiar default spatial_config, corregido a .5/5 según schema. Todas identidades pasan después. Hash JSON con espacios frente canónico también fue diferencia de convención, no corrupción.','Auditoría suficientemente completa para documentar observado, causa, contraejemplos y límites. La adjudicación final corresponde al decisor.']
(OUT/'review_report.txt').write_text('\n\n'.join(lines)+'\n')
manifest={str(p.relative_to(OUT)):dict(sha256=sha(p),bytes=p.stat().st_size) for p in OUT.rglob('*') if p.is_file() and p.name!='manifest.json' and '__pycache__' not in p.parts}
emit('manifest.json',dict(session='/root/audit_verificador1',snapshot=report['snapshot'],verdict='pass',files=manifest))
print('report complete',len(manifest),'files')
