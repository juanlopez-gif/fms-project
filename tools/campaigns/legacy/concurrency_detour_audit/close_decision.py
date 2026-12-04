"""DECISOR: evidence adjudication only; no scheduler, solver or state mutation."""
import json,hashlib,time
from pathlib import Path
R=Path('/home/isecapstone/fms_project');B=R/'artifacts/concurrency_detour_audit'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
review=read(B/'verifier/review_report.json');doc=read(B/'documentation/document_report.json');checkpoint=read(B/'checkpoint.json');checks=read(B/'decision_gate_checks.json');ledger=read(B/'solver_budget.json')
assert review['audit_complete'] and review['verdict']=='pass' and not review['production_quality_approved']
for role in ['implementer','verifier','documentation']:
 m=read(B/role/'manifest.json')
 for rel,value in m['files'].items():assert sha(B/role/rel)==(value['sha256'] if isinstance(value,dict) else value),(role,rel)
for p,h in checkpoint['protected_files'].items():assert sha(R/p)==h,p
rows=read(B/'documentation/results.json')['results'];by={r['case']:r for r in rows}
assert by['e1_reference_v1']['reporting']['primary_status']=='OPTIMAL'
assert by['e1_reference_v1']['reporting']['secondary_status']=='FEASIBLE'
assert 'no lexicográfico' in by['e1_reference_v1']['reporting']['optimality_label']
assert by['e1_decomp_v1']['reporting']['build_total_seconds_measured'] is None
assert by['e1_decomp_v1']['reporting']['seed_build_seconds_measured']>0
for key in ['e1_manual_parallel_all_v2','e4_cell_derived_shift_100','e4_expanded_derived_shift_120']:
 assert by[key]['reporting']['build_total_seconds_measured'] is None
text=(B/'documentation/report.txt').read_text();assert 'recibos históricos de compare.py y supplement.py' in text
exp=B/'implementer/experiments'
e1=[read(exp/n/'bundle.json') for n in ['e1_decomp_v1','e1_reference_v1','e1_manual_parallel_all_v2']]
assert e1[0]['instance']==e1[1]['instance']==e1[2]['instance']
for name,shift in [('cell',100),('expanded',120)]:assert read(R/f'artifacts/p10/final3/{name}/spatial_bundle.json')['instance']==read(exp/f'e4_{name}_retiming/shift_{shift}/bundle.json')['instance']
closed_at=time.time();evidence=[B/'decision1.json',B/'decision_gate_checks.json',B/'implementer/manifest.json',B/'verifier/review_report.json',B/'verifier/manifest.json',B/'documentation/manifest.json',B/'documentation/report.html',B/'documentation/report.txt',B/'documentation/results.json',B/'documentation/document_report.json']
result={
 'schema_version':'1','role':'DECISOR','session_id':'/root/audit_decisor','iteration':2,'status':'audit_complete_with_explicit_operational_limits','audit_complete':True,'production_quality_approved':False,'production_modified':False,'original_acceptance_reopened':False,'closed_at':closed_at,
 'snapshot':checkpoint['snapshot'],
 'cycle':['DECISOR /root/audit_decisor initial decision1','IMPLEMENTADOR /root/audit_implementador: instruments/experiments','VERIFICADOR /root/audit_verificador1: alternate calculations/counterexamples','DOCUMENTADOR /root/audit_documentador: evidence report','DECISOR /root/audit_decisor: adjudication','DOCUMENTADOR /root/audit_documentador: three presentation corrections','DECISOR same active session: corrections checked and closure'],
 'scope_decision':'Se cierra la auditoría solicitada, no una mejora del scheduler. La evidencia demuestra límites operativos relevantes y oportunidades de mejora; dejar esos límites explícitos es el resultado del encargo, no una aprobación de calidad a escala.',
 'gates':{
  'A_inventory_and_hashes':{'passed':True,'evidence':['implementer/inventory/code_inventory.json','implementer/inventory/algorithm_inventory.json','implementer/inventory/provenance_expanded.json'],'qualification':'Código disponible, ejecutado y demostrado separados; 703 archivos implementación,50verificación y27documentación sellados sin discrepancias.'},
  'B_measured_parallelism':{'passed':True,'evidence':['verifier/independent_results.json','verifier/metric_comparison.json','documentation/witnesses.json'],'qualification':'154 bundles raw;153 comparaciones válidas sin diferencias; negativo manual1 retenido. Recursos/piezas deduplicados, [s,e), traslación/giro/servicio/proceso/ocupación, cruces y ventanas separadas.'},
  'C_causal_diagnosis':{'passed':True,'evidence':['src/fms/routing/decomposed.py','documentation/report.html#causas'],'qualification':'Clock global, job completo, espera durante PROCESS y primer candidato validado explican serialización; mismo input admite calendario paralelo. No existe etapa posterior de mejora en la ruta examinada.'},
  'D_controlled_experiments':{'passed':True,'evidence':['implementer/summary/results.json','verifier/route_verification.json','verifier/expanded_build120/receipt.json'],'qualification':'E1 mismo input2jobs2machines2vehicles; E2 blockerpermanente/desvío real; E3 espera/desvío/DP con otro fijado; E4 demos reales e intentosjoint fallidos acotados +retimings exactinput. Fallos no demuestran imposibilidad.'},
  'E_layout_impact':{'passed':True,'evidence':['verifier/provenance_rankings.json','implementer/experiments/layout_ranking.json'],'qualification':'Tres layouts con ambos evaluadores y dos budgets; ranking medido dependiente de incumbente secundario/desempate, sin óptimo físico global ni campañaoptimize completa.'},
  'independent_verification':{'passed':True,'session':'/root/audit_verificador1','qualification':'Cálculo alternativo sin importar fms/instrumentos implementador, geometría cuadrática yDPpropia, regresiones/microtests y repetición E1decomp+intentoexpanded. No mera repetición de tests de autor.'},
  'visual_reproducible_evidence':{'passed':True,'evidence':['implementer/visuals/parallel_all_original.html','implementer/visuals/static_differential_detour.html','verifier/visual_checks.json','documentation/link_and_render_checks.json'],'qualification':'HTML/Gantt derivados de bundlesidentificados y validados; nuevevisualizaciones; reporte411links sinrotos. No visualización usada como únicooráculo.'},
  'budget_and_preservation':{'passed':True,'qualification':'Ledger nuevo separado,7llamadas autorizadas,6usadas al cierre según checkpoint; sin nuevasAPI/hardware; SHA de3stateoriginales intactos.'},
  'documentation_corrections':{'passed':True,'qualification':'Estadosporpasada/alcance explítico; decomp buildtotalNA+seedmedido, manualNA; históricosSHAprevios separados deúltimosrecibos actuales. v1retained conservada. Últimos6checks verifier coinciden script/stdoutfinal/exit0.'}
 },
 'answers':{
  'simultaneous_work_demonstrated':'Sí, en salidas concretas spatial-reference de instancias pequeñas: E1 dos vehículos y dosmáquinas; E5left120 también dosbrazos. No son pruebas universales ni de robotsfísicos.',
  'large_original_demos':'No. Originales4AMR/6jobs y8AMR/12jobs tienen máximo1 por categoría activa y0tiempo con>=2 dentrodeella; Cmax483/1163. Las92salidas históricas auditadas son seriales en categorías medidas.',
  'why_serial':'Serialización algorítmica explícita por trabajo y retorno del primerplan factible, no necesidad física universal. E1originaldecomp80 frentejoint38 ymanual45. Derivados con inputsgrandesoriginales logran391/1076, mismo movimiento358/798.',
  'waypoint_detours':'Sí. En E2 blockerfijo[2,1] durante0..16, ruta originalcalculada[1,1]→[2,2]→[3,1] evita rectabloqueada; jointCmax14,mov6. Variante diferencial usaTURNtemporales yCmax17. Los puntos intermedios no son pick/place.',
  'wait_vs_detour':'E3holonómico corto libre/directo/desvío5/5/6 y largo6/13/6; diferencial5/5/9 y9/23/9. Confirma selección local dependiente delconflicto, con otrovehículo fijado. No demuestra mejora conjunta de amboshorarios ni mínimoCmaxglobal.',
  'quality':'El sistema demuestra coordinación concurrente ydesvíos en pequeño. El schedulerdecomp usado aescala no cumple aprovechamiento deconcurrencia/optimización decalidad solicitado. La auditoría queda cerrada con esta limitación operativa confirmada, no subsanada.'
 },
 'limitations_and_impacts':[
 {'id':'SERIAL_PRODUCTION','impact':'high','status':'confirmed_unmodified','detail':'Demosseriales yCmaxevitable. No recomendar descomposición actual como optimizador de calidad aescala.'},
 {'id':'REFERENCE_SCALE','impact':'high','status':'bounded_negative_result','detail':'Ningúnplanjoint en demos completas; deadline/señal11 bajo límites registrados. Causa de señal11 no demostrada; no afirmar INFEASIBLE ni imposibilidadparalela.'},
 {'id':'SECONDARY_OPTIMALITY','impact':'medium','status':'explicit','detail':'E1/E5primarioOPTIMALmodelo finito; movimientoFEASIBLE. No óptimolexicográfico.'},
 {'id':'ROUTE_SCOPE','impact':'medium','status':'explicit','detail':'E3 optimiza llegada local frente reservas fijas y grafofinito; no replanificación de ambos. Diferenciallong cambia duracióndereserva, no aisla cinemática.'},
 {'id':'LAYOUT_RANKING','impact':'medium','status':'explicit','detail':'Cambio de ranking de muestras porincumbentes secundarios/desempate; no ranking físico global ni causalidadsolo paralelo.'},
 {'id':'SIMULATION_ONLY','impact':'high_for_hardware_claims','status':'explicit','detail':'Discos+márgenes, brazoshomecirculares; perfilesdiferenciales hipotéticos. No Alvik real ni certificación cinemática/hardware.'},
 {'id':'HISTORICAL_SCRIPT_RETENTION','impact':'low_reproducibility_precision','status':'explicit','detail':'AlgunosSHAhistóricos compare/supplement no corresponden al scriptfinal conservado; no se promete reejecución de esaversión. Últimosrecibos/script/stdout actuales comprobados ydatos originales preservados.'}
 ],
 'recommendation':[
 'Utilizar ya checker/replay/router bajo hipótesis declaradas, y spatial-reference pequeño como referencia; no equiparar factibilidad serial con calidad operacional.',
 'Propuesta mínima antes de cambiar producción: etapa explícita de mejora de incumbente por retiming/inserción validada que conserve rutas, precedencias, reservas yocupaciónfinal; E4 demuestra oportunidad pero no garantía general.',
 'Después, refinamiento por eventos/recursos que libere AMR trasD, solapePROCESS ycoordine misiones/alternativasde ruta; no basta quitar clock.',
 'Si se autoriza cambio scheduler, repetir E1–E4/P6 geométrico/temporal, P7/P8 con cacheinvalidado,semillas/heldout/budgets yP9regresiones; nuevo ciclo independiente, sin reutilizar aprobaciónsobreotrafuente.'
 ],
 'no_additional_solver_experiments_required_for_this_audit':'Las incertidumbres remanentes son límites operativos explícitos o investigación para una mejora no autorizada; más CP sin cambio de pregunta no es necesario para el diagnóstico yloscontraejemplos existentes. Presupuesto sobrante no equivale a obligacióndeconsumo.',
 'resource_snapshot':{'agent_calls':checkpoint.get('agent_calls'),'solver_measured_seconds':ledger['measured_seconds'],'solver_reserved_seconds':sum(v['reserved_seconds'] for v in ledger['leases'].values() if v['status']!='settled'),'solver_limit_seconds':ledger['limit_seconds'],'elapsed_wall_seconds':closed_at-checkpoint['started_at'],'wall_limit_seconds':checkpoint['budget']['max_wall_time'],'solver_calls_this_decision':0},
 'evidence_hashes':{str(p.relative_to(R)):sha(p) for p in evidence},
 'next_action':'Root entrega resultados y checkpoint de auditoría. No modificar código ni continuar solver sin nueva pregunta/cambio autorizado.'
}
assert all(x['passed'] for x in result['gates'].values())
assert result['resource_snapshot']['agent_calls']<=checkpoint['budget']['max_agent_calls']
assert result['resource_snapshot']['elapsed_wall_seconds']<checkpoint['budget']['max_wall_time']
assert ledger['measured_seconds']+result['resource_snapshot']['solver_reserved_seconds']<=ledger['limit_seconds']
(B/'decision_final.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
(B/'decision_final.txt').write_text('DECISIÓN FINAL — /root/audit_decisor\n\nAuditoría completa con límites operativos explícitos. No aprobación de calidad del scheduler de producción.\n\n'+ '\n\n'.join(k+': '+v for k,v in result['answers'].items())+'\n\nCriterios A–E e independencia satisfechos por evidencia identificada. Presentación corregida y comprobada: estados por pasada, build descompuesto no instrumentado y versiones históricas de recibos. Las limitaciones relevantes quedan descritas con impacto; no se ocultan ni se convierten en aprobaciones.\n\nLas mejoras de producción propuestas requieren autorización separada. Fuente y resultados anteriores conservados. Detalles, hashes, consumo y criterios en decision_final.json.\n')
print(json.dumps({'status':result['status'],'gates':len(result['gates']),'resources':result['resource_snapshot'],'decision_sha256':sha(B/'decision_final.json')},indent=2))
