"""Record a new candidate and the signed reports retained for its predecessors."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from fms.orchestration.solver_budget import _locks, _read
from fms.orchestration.state import atomic_json

phase=Path(__file__).resolve().parent
read=lambda path:json.loads(path.read_bytes())
label=sys.argv[1];current=read(phase/'builds'/label/'freeze.json')
reports={}
for path in sorted((phase/'evidence').glob('**/review.json')):
    try:report=read(path)
    except (OSError,ValueError):continue
    if report.get('task_id')!='FMS-AUD-RELEASE' or not path.with_name('rows.json').is_file():continue
    reports[str(path.relative_to(phase))]=(report['snapshot'],report['verdict'],sha256(path.read_bytes()).hexdigest())
next_step='Ejecutar los controles sobre la distribución congelada, registrar las rondas independientes y revalidar P0–P10 antes de integrar.'
checkpoint=read(phase/'checkpoint.json')
versions={v['version']:v for v in checkpoint['versions']}
for f in sorted((phase/'builds').glob('*/freeze.json'),key=lambda f:read(f)['created_at']):
    row=read(f);name=f.parent.name
    v=versions.setdefault(name,dict(version=name,commit=row['commit'],snapshot=row['snapshot']))
    linked=[path for path,values in reports.items() if values[0]==row['snapshot']]
    if linked:v['reports']=linked
    if any(reports[file][1]=='changes' for file in linked):v['status']='changes_requested'
    elif name==label:v['status']='review'
    if name=='corregida10':
        v['observations']=['El contador manipulado y la conciliación suprimida se rechazaron en la distribución. Las dos reparaciones de parking completaron en una llamada. Seis ejecuciones de dos etiquetas del mismo muelle se agruparon correctamente en la comparación de C9.',
            'A produjo nueve planes válidos: los calendarios equivalentes conservaron todos los ticks y las tolerancias de 3,2 y 4 rad aceptaron todo el círculo. Se permitió un diseño dentro de la reserva y se informaron dos grupos para un único caso.',
            'B recuperó ocho veces un control con latencia y fallo simulado conservando órdenes, acuses y eventos. La versión se retiró antes de P10.']
    if name=='corregida9':
        v['observations']=['La malla decimal y los acuses fuera del tiempo observado superaron las reproducciones instaladas de C8.',
            'A identificó realizaciones duplicadas por el orden de tablas dirigidas y la tolerancia sin orientación objetivo.',
            'B reanudó con un contador adelantado en 1.000 y observó un cambio de dos ticks en la entrega. Suprimir la última conciliación todavía permitía certificar el historial y el retorno al parking reparado exigía otra invocación.',
            'Cotejo del wheel y de las campañas 108 y 18. Se retiró la versión antes de GLOBAL P10.']
    if name=='corregida8':
        v['observations']=['El supervisor verificó las 1.294 pruebas y las 237 filas de requisitos. Las dos campañas y las 18 filas de portabilidad coincidieron con sus evidencias.',
            'A encontró la malla decimal rechazada por una diferencia de representación y un agotamiento de max_nodes clasificado como invalidez al desbordar la división de flotantes.',
            'B demostró la aceptación de una descarga adicional sin efecto físico, así como de acuses posteriores al instante confirmado.',
            'Los recibos de sus rondas y la extracción validada del kit se conservaron. El ciclo GLOBAL no procedía en esta versión objetada.']
    if name=='corregida7':
        v['observations']=['El wheel rechaza las cuatro alteraciones de ruta, posición, custodia final y ticks de movimiento de C6.',
            'El revisor A produjo un checkpoint aceptado cuyo timeline tenía la carga o el id de acción alterados. La reanudación falló. Una espera con pieza fantasma también pasó.',
            'El revisor B certificó una ejecución hasta 199 y hasta 13 con horizonte 200; las métricas exigían la observación completa. Cambios de modo y perfil de la traza también pasaron.',
            'El coordinador retuvo los ensayos de contadores y propiedad de rutas. El ciclo de proveedor se omitió en esta versión retirada.']
    if name=='corregida6':
        v['observations']=['La suite externa pasó 1.287 pruebas. La revisión contrastó el recorrido final con la trayectoria confirmada y encontró un desplazamiento de 22 cm aceptado.',
                           'La espera terminal permitió acumular una deriva de 1,2e-7 m. El coordinador reprodujo también una custodia y un objetivo de movimiento falsos en el replay de perturbaciones.',
                           'El ciclo real se interrumpió y reanudó pero concluyó ATTEMPTS_EXHAUSTED en ocho invocaciones.']
    if name=='corregida4':v['observations']=['certificación de cambios diminutos de orientación sin giro','permisos de espera en un grafo explícito con tipo incorrecto']
checkpoint.update(candidate_commit=current['commit'],candidate_snapshot=current['snapshot'],corrected_worktree_commit=current['commit'],versions=list(versions.values()),
        completed_reports={k:v[2] for k,v in reports.items()},next_action=next_step,phase_status='review',
        quorum='En curso para la versión congelada; integración y auditor C pendientes.',blocked_product_rows=[],
        pending_verification_rows=[f'{i:02d}' for i in range(1,32)],updated=datetime.now(timezone.utc).isoformat(),real_runtime_cycle='verificar para el candidato vigente')
current_reviews = [name for name, values in reports.items() if values[0] == current['snapshot']]
open_refs = sorted({r['ref'] for name in current_reviews
                    for r in read((phase/name).with_name('rows.json'))['rows'] if r['verdict'] == 'changes'})
if open_refs:
    checkpoint.update(phase_status='changes_requested', blocked_product_rows=open_refs,
                      quorum='Los revisores solicitaron correcciones sobre la versión congelada.',
                      real_runtime_cycle='ATTEMPTS_EXHAUSTED' if 'runtime' in open_refs and label == 'corregida6' else checkpoint['real_runtime_cycle'])
    next_step='Corregir los contraejemplos, conservar los dictámenes y validar una distribución nueva antes de integrar.'
    checkpoint['next_action']=next_step
atomic_json(phase/'checkpoint.json',checkpoint)
matrix=read(phase/'matriz.json')
for row in matrix:
    row.update(candidate=dict(snapshot=current['snapshot'],commit=current['commit'],estado='en revisión'),estado='review',
               reviews=list(reports),revisiones_vigentes=[file for file,values in reports.items() if values[0]==current['snapshot']])
    if row['ref'] in open_refs:
        row['estado']='changes_requested'
    changes={
        '01':['src/fms/validation/controller_history.py','src/fms/validation/perturbations.py'],
        '03':['src/fms/validation/controller_history.py','src/fms/validation/perturbations.py','src/fms/validation/trajectory_history.py','src/fms/validation/spatial.py'],
        '10':['src/fms/validation/perturbations.py'],
        '28':['src/fms/validation/controller_history.py','src/fms/validation/perturbations.py','src/fms/validation/trajectory_history.py','src/fms/validation/spacetime.py','src/fms/validation/spatial.py'],
        '06':['src/fms/validation/spatial.py','src/fms/validation/spacetime.py','src/fms/validation/yaw.py','src/fms/routing/spacetime_model.py','src/fms/validation/spacetime_enumeration.py','src/fms/validation/perturbations.py'],
        '07':['src/fms/routing/pathfinding.py','src/fms/routing/reservations.py'],
        '04':['src/fms/validation/perturbations.py'],
        '27':['src/fms/domain/spatial.py','src/fms/routing/graph.py','src/fms/routing/spacetime_model.py','src/fms/validation/spacetime_enumeration.py','docs/math/p6-spacetime.md'],
        '08':['src/fms/routing/graph.py','src/fms/domain/spatial.py','src/fms/routing/spacetime_model.py','src/fms/validation/spacetime_enumeration.py'],
        '15':['src/fms/domain/schemas.py','src/fms/experiments/scenarios.py','src/fms/layout/candidates.py','docs/math/p8-analysis.md'],
        '20':['src/fms/orchestration/state.py'],
        '24':['src/fms/orchestration/seals.py']}
    if label not in ('round1',*(f'corregida{i}' for i in range(1,10))):
        for ref in ('03','04','28'):
            changes[ref].extend(['src/fms/experiments/local.py','src/fms/simulation/controller.py',
                                 'src/fms/scheduling/replan.py','docs/math/p9-perturbations.md'])
    if label.startswith('corregida') and int(label.removeprefix('corregida'))>=11:
        for ref in ('12','15'):
            changes.setdefault(ref,[]).extend(['src/fms/experiments/runner.py','src/fms/experiments/analysis.py',
               'src/fms/experiments/scenarios.py','src/fms/experiments/campaign.py','src/fms/layout/candidates.py',
               'src/fms/domain/schemas.py','src/fms/validation/yaw.py','docs/math/p8-analysis.md'])
    rel='artifacts/'+phase.name+'/builds/'+label+'/source/'
    for field,paths in [('fuentes_modificadas',changes.get(row['ref'],[])),('pruebas_modificadas',['tests/integration/test_physical_audit.py'] if row['ref'] in ('06','07','08','27') else ['tests/unit/test_parallel_layout_search.py','tests/integration/test_science_audit.py'] if row['ref'] in ('12','15') else ['tests/integration/test_audit_simulation.py'] if row['ref'] in ('01','03','04','10','28') else [])]:
        row[field].extend(rel+f for f in paths if (phase/current['source']/f).is_file())
    for field in ('fuentes_modificadas','pruebas_modificadas'):
        row[field]=[f[:f.index('/builds/')]+'/builds/'+label+'/source/'+f.split('/source/',1)[1] if '/builds/' in f and '/source/' in f else f for f in row[field]]
        row[field]=list(dict.fromkeys(row[field]))
atomic_json(phase/'matriz.json',matrix)
with _locks([phase/'ledger.json']):
    data=_read(phase/'ledger.json')
    data.setdefault('first_candidate_snapshot',data.get('candidate_snapshot'))
    data.update(candidate_snapshot=current['snapshot'],candidate_commit=current['commit'],
                candidate_build=label,next_action=next_step)
    atomic_json(phase/'ledger.json',data)
print(label,current['snapshot'],len(reports))
