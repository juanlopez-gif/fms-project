"""Audit-only trace renderer overlay: actual exported polyline vertices, no invented motion."""
from common import *
from html import escape
from fms.domain.schemas import Instance
from fms.simulation.spacetime_replay import validate_bundle
from fms.visualization.spatial import html
from metrics import intervals,measure

def svg_gantt(plan,window=None):
 rows=[r for r in intervals(plan) if r['category'] in {'translation','turn','vehicle_service','processing','handling'}]
 lo,hi=window or (0,plan['horizon']);rows=[r for r in rows if r['start']<hi and r['end']>lo];lanes=sorted({r['category']+':'+r['resource'] for r in rows});cm=plan['objective'];h=plan['horizon'];width=1100;left=240;scale=800/max(1,hi-lo);height=95+30*len(lanes);colors={'J0':'#2878ad','J1':'#d36a32'}
 out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">','<rect width="100%" height="100%" fill="white"/>','<text x="12" y="22" font-family="sans-serif" font-size="16">Actividad real · replay temporal y espacial validado · intervalos [inicio,fin)</text>']
 for n,lane in enumerate(lanes):out.append(f'<text x="10" y="{64+30*n}" font-family="sans-serif" font-size="12">{escape(lane)}</text>')
 for r in rows:
  n=lanes.index(r['category']+':'+r['resource']);x=left+(max(lo,r['start'])-lo)*scale;y=46+30*n;w=(min(hi,r['end'])-max(lo,r['start']))*scale;label=f"{r['id']} {r['job']} [{r['start']},{r['end']})"
  out.append(f'<rect x="{x}" y="{y}" width="{w}" height="22" fill="{colors.get(r["job"],"#6f8390")}" stroke="white"><title>{escape(label)}</title></rect>')
 out.append(f'<text x="{left}" y="{height-14}" font-size="12">t={lo}</text><text x="960" y="{height-14}" font-size="12">t={hi}; Cmax={cm}</text></svg>');return '\n'.join(out)

out=BASE/'visuals';out.mkdir(exist_ok=True);sources={'parallel_joint':'e1_reference_v1','parallel_manual':'e1_manual_parallel_all_v2','static_detour':'e2_reference_v1','static_differential_detour':'e2_decomp_diff_v1','parallel_differential_manual':'e1_diff_manual_all_v1'};index={}
sources['parallel_all_original']=next(r['evidence']['bundle']['path'] for r in read(BASE/'experiments/e5_parallel_layout_v2/results.json') if r['candidate_id']=='left' and r['budget']['profile']=='spatial-reference')
for demo in ['cell','expanded']:
 sources[demo+'_derived_parallel']=str(ROOT/read(BASE/f'experiments/e4_{demo}_retiming/presentation_selection.json')['selected']['bundle'])
sources['cell_derived_arms']=str(BASE/'experiments/e4_cell_retiming/shift_120/bundle.json')
for name,folder in sources.items():
 bpath=Path(folder) if Path(folder).is_absolute() else BASE/'experiments'/folder/'bundle.json';b=read(bpath);i=validate_bundle(b);content=html(i,b['trajectories'],b['trace'],b['report'])
 note='<div class="note"><strong>Auditoría: trayectorias y puntos intermedios exportados.</strong> Líneas tenues: segmentos reales de MOVE/EMPTY_MOVE. Los puntos no son estaciones. El movimiento sigue exclusivamente los timestamps grabados. '+('Programa manual factible; NO es salida del planificador original ni óptimo.' if ('manual' in name or 'derived' in name) else 'Plan calculado por el código original congelado.')+'</div>'
 m=measure(b['plan'],b['trace']);buttons='';witness_time=None;witness_category=None
 for category,label in [('handling','Brazos simultáneos'),('processing','Procesos simultáneos'),('translation','Vehículos simultáneos')]:
  ws=m['productive']['categories'][category]['witnesses']
  if ws:
   w=ws[0];t=(w['start']+w['end'])/2
   if witness_time is None:witness_time=t;witness_category=category
   buttons+=f'<button type="button" onclick="pause();setTime({t})">{label} · t={t}</button>'
 content=content.replace('<div class="controls">',note+'<div class="controls">'+buttons)
 marker="for(const v of I.vehicles){const p=poseAt(v,time);"
 overlay="""for(const v of I.vehicles){const parts=T.segments.filter(z=>z.vehicle_id===v.id&&['MOVE','EMPTY_MOVE'].includes(z.type));ctx.strokeStyle=v.id==='AMR0'?'#2878ad66':'#d36a3266';ctx.lineWidth=2;for(const z of parts){const a=xy(z.start_position),b=xy(z.end_position);ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke();circle(z.start_position,.035,'#566e80');circle(z.end_position,.035,'#566e80')} }\n"""
 assert marker in content;content=content.replace(marker,overlay+marker)
 if witness_time is None:
  z=next(s for s in b['trajectories']['segments'] if s['type']=='MOVE');witness_time=(z['start']+z['end'])/2;witness_category='loaded_detour'
 focus=(max(0,witness_time-10),min(b['plan']['horizon'],witness_time+10))
 focused=svg_gantt(b['plan'],focus)
 (out/(name+'_witness_gantt.svg')).write_text(focused)
 table='<details open><summary>Segmentos y puntos intermedios realmente calculados</summary><table style="width:100%;background:white;font:12px monospace"><tr><th>AMR</th><th>Tipo</th><th>[inicio,fin)</th><th>Origen</th><th>Destino</th><th>Pieza</th></tr>'
 for s in b['trajectories']['segments']:
  if s['type'] in {'MOVE','EMPTY_MOVE','TURN'}:table+='<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in [s['vehicle_id'],s['type'],[s['start'],s['end']],s['start_position'],s['end_position'],s.get('job_id')])+'</tr>'
 table+='</table></details>';content=content.replace('</main>','<details open><summary>Gantt testigo de actividad validada</summary><div style="overflow:auto">'+focused+'</div></details>'+table+'</main>')
 (out/(name+'.html')).write_text(content);(out/(name+'_gantt.svg')).write_text(svg_gantt(b['plan']));index[name]=dict(witness_time=witness_time,witness_category=witness_category,bundle=str(bpath.relative_to(ROOT)),bundle_sha=sha(bpath),html_sha=sha(out/(name+'.html')),gantt_sha=sha(out/(name+'_gantt.svg')),validated=True,scope='manual feasible witness' if ('manual' in name or 'derived' in name) else 'original scheduler')
dump(out/'provenance.json',index);print(index)
