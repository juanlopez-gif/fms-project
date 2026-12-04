from pathlib import Path
p=Path(__file__).with_name('build_report.py');s=p.read_text()
needle="by={x['path']:x for x in I}; prov={x['bundle_path']:x for x in P}"
insert='''
for x in R:
 plan=json.loads((ROOT/x['bundle']).read_text())['plan']; passes=plan.get('optimization_passes',[])
 derived=x['origin'].startswith(('manual','derived'))
 primary=passes[0].get('status') if passes else None
 secondary=passes[1].get('status') if len(passes)>1 else None
 label=('Referencia factible; sin certificado de óptimo' if derived else
        'Óptimo primario y secundario del modelo finito' if primary=='OPTIMAL' and secondary=='OPTIMAL' else
        'Óptimo primario; no lexicográfico' if primary=='OPTIMAL' else
        'Factible; sin certificado de óptimo' if x['status']=='FEASIBLE' else x['status']+'; consultar pasadas')
 decomp=plan.get('method')=='reservation_decomposition'
 seed=plan.get('metadata',{}).get('production_seed',{}).get('build_runtime')
 x['reporting']={'raw_status':x['status'],'primary_status':primary,'secondary_status':secondary,'optimality_label':label,'optimization_passes_raw':passes,'raw_top_level_build_runtime':plan.get('build_runtime'),'raw_seed_build_runtime':seed,'build_total_seconds_measured':None if derived or decomp else plan.get('build_runtime'),'build_total_label':'N/A: construcción solver no ejecutada en esta referencia' if derived else 'N/A: total no instrumentado; 0.0 superior es placeholder' if decomp else 'Construcción conjunta medida','seed_build_seconds_measured':seed if decomp and not derived else None,'seed_build_label':'N/A: metadata heredada no se atribuye a esta referencia' if derived else 'Construcción de semilla separada' if decomp else 'N/A'}
def statuscols(x):
 q=x['reporting'];return [esc(q['optimality_label']),esc(q['primary_status'] or 'N/A'),esc(q['secondary_status'] or 'N/A')]
def buildcols(x):
 q=x['reporting'];return [esc(q['build_total_seconds_measured']) if q['build_total_seconds_measured'] is not None else esc(q['build_total_label']),esc(q['seed_build_seconds_measured']) if q['seed_build_seconds_measured'] is not None else 'N/A']
'''
s=s.replace(needle,needle+insert)
s=s.replace("esc(x['status']),x.get('build_runtime'),x.get('solver_seconds')","*statuscols(x),*buildcols(x),x.get('solver_seconds')")
s=s.replace("'Estado','Build s','CP usado s'","'Alcance de optimalidad','Primario','Secundario','Build total s','Seed build s','CP usado s'")
s=s.replace("esc(x['status']),x.get('requested_solver_seconds_per_pass'),x.get('build_runtime'),x.get('solver_seconds')","*statuscols(x),x.get('requested_solver_seconds_per_pass'),*buildcols(x),x.get('solver_seconds')")
s=s.replace("'Estado','CP nominal/pasada','Build s','CP usado s'","'Alcance de optimalidad','Primario','Secundario','CP nominal/pasada','Build total s','Seed build s','CP usado s'")
s=s.replace('E1 reference usó120s nominales por pasada, timeout450s y wall174.536655s.','E1 reference tuvo límite efectivo150s CP por pasada según optimization_passes; el argumento120 del comando limita build. Timeout450s y wall174.536655s.')
s=s.replace("'Los resultados OPTIMAL se interpretan por pasada.","'Build total descompuesto no está instrumentado: el 0.0 superior es un placeholder, no construcción instantánea; se muestra N/A y aparte seed build medido (E1:0.006554055958986282s). En referencias manuales/derivadas, construcción solver es N/A y ninguna metadata heredada se atribuye como tiempo ejecutado aquí. JSON conserva campos raw con etiquetas. Los resultados OPTIMAL se interpretan por pasada.")
s=s.replace('Los recibos anteriores al endurecimiento del runner conservan su formato y common_v*_retained.py. El manifiesto sella versiones finales.', 'Los recibos anteriores al endurecimiento del runner conservan su formato; existen common_v*_retained.py específicos, sin afirmar disponibilidad de todas las versiones históricas. En verifier/check_receipts.json, los recibos históricos de compare.py y supplement.py registran SHA previos; los scripts y stdout actuales corresponden a sus últimos recibos exitosos y coinciden, según contraste del decisor sobre seis scripts. La prueba final depende de estos últimos checks actuales y de independent.py y los demás instrumentos estables, no de tratar cada recibo histórico como reproducible con el archivo final. El manifiesto sella versiones finales.')
p.write_text(s)
