"""Generate trajectory overlays and activity charts from a validated bundle."""
import argparse
from hashlib import sha256
from html import escape
import importlib.util
import json
from pathlib import Path

from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import validate_bundle
from fms.visualization.spatial import html

BASE = Path(__file__).absolute().parent
METRICS = BASE.parent/'concurrency_detour_audit/implementer/metrics.py'
COLORS = ('#0576a5','#ab4b1c','#7442a2','#327451','#956400','#53618c')
CATEGORIES = {'translation':'Traslación','turn':'Giro','vehicle_service':'Carga y descarga',
              'processing':'Proceso','handling':'Manipulación'}


def load_metrics():
    spec=importlib.util.spec_from_file_location('archived_concurrency_metrics', METRICS)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def chart(plan, rows):
    productive=[r for r in rows if r['category'] in CATEGORIES and r['start']<plan['objective']]
    lanes=sorted({(r['category'],r['resource']) for r in productive})
    ids=sorted({r['job'] for r in productive if r.get('job') is not None})
    color={name:COLORS[i%len(COLORS)] for i,name in enumerate(ids)}
    top=54
    line=27
    left=220
    height=top+line*len(lanes)+30
    cm=plan['objective']
    scale=790/max(1,cm)
    shapes=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 {height}" role="img" aria-label="Actividad validada hasta la última descarga">',
            '<rect width="100%" height="100%" fill="white"/>',
            '<text x="14" y="26" font-family="sans-serif" font-size="16">Actividad validada en [0, Cmax)</text>']
    tick_step=max(1,int(cm/6))
    for x in sorted(set(range(0,cm,tick_step))|{cm}):
        point=left+x*scale
        shapes.append(f'<path d="M {point} {top-7} V {height-30}" stroke="#dce4ea"/>')
        shapes.append(f'<text x="{point}" y="{height-10}" font-family="sans-serif" font-size="11">{x}</text>')
    lane_indices={lane:i for i,lane in enumerate(lanes)}
    for index,(category,resource) in enumerate(lanes):
        y=top+line*index
        shapes.append(f'<text x="12" y="{y+14}" font-family="sans-serif" font-size="13">{CATEGORIES[category]} · {escape(resource)}</text>')
    for row in productive:
        y=top+line*lane_indices[row['category'],row['resource']]
        x=left+row['start']*scale
        width=(min(cm,row['end'])-row['start'])*scale
        label=escape(f"{row['id']} · {row['job']} · [{row['start']}, {row['end']})")
        shapes.append(f'<rect x="{x}" y="{y}" width="{width}" height="19" fill="{color.get(row["job"],"#728799")}"><title>{label}</title></rect>')
    return '\n'.join(shapes+['</svg>'])


OVERLAY = """
if(el('draw-paths').checked){
 const wanted=el('path-vehicle').value;
 for(const [n,v] of I.vehicles.entries()){
  if(wanted && v.id!==wanted)continue;
  ctx.strokeStyle=['#0576a57a','#ab4b1c7a','#7442a27a','#3274517a','#9564007a','#53618c7a'][n%6];
  ctx.lineWidth=1.5;
  for(const z of T.segments){
   if(z.vehicle_id!==v.id || !['MOVE','EMPTY_MOVE'].includes(z.type))continue;
   const a=xy(z.start_position),b=xy(z.end_position);
   ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke();
   circle(z.start_position,.028,'#495e70');
   circle(z.end_position,.028,'#495e70');
  }
 }
}
"""


def emit(path, out):
    bundle=json.loads(path.read_text())
    instance=validate_bundle(bundle)
    assert bundle['report']['executable']
    instrument=load_metrics()
    plan=bundle['plan']
    metrics=instrument.measure(plan,bundle['trace'])
    assert metrics['replay_action_identity']
    out.mkdir(parents=True,exist_ok=False)
    svg=chart(plan,metrics['intervals'])
    (out/'gantt.svg').write_text(svg)
    content=html(instance,bundle['trajectories'],bundle['trace'],bundle['report'])
    marker='for(const v of I.vehicles){const p=poseAt(v,time);'
    assert content.count(marker)==1
    content=content.replace(marker,OVERLAY+marker)
    options=''.join(f'<option>{escape(v.id)}</option>' for v in instance.vehicles)
    controls=('<label><input type="checkbox" id="draw-paths" checked onchange="draw()">'
              'Trayectorias exportadas</label>'
              '<label for="path-vehicle">Vehículo</label>'
              f'<select id="path-vehicle" onchange="draw()"><option value="">Todos</option>{options}</select>')
    witnesses={}
    for category,label in [('processing','Máquinas simultáneas'),('handling','Brazos simultáneos'),
                           ('translation','Vehículos simultáneos')]:
        samples=metrics['productive']['categories'][category]['witnesses']
        if samples:
            sample=samples[0]
            tick=(sample['start']+sample['end'])/2
            witnesses[category]=dict(tick=tick,**sample)
            controls+=f'<button type="button" data-witness="{category}" onclick="pause();setTime({tick})">{label} · t={tick:g}</button>'
    segments=[segment for segment in bundle['trajectories']['segments']
              if segment['type'] in {'MOVE','EMPTY_MOVE','TURN'}]
    table=['<details><summary>Segmentos exportados</summary><div style="overflow:auto"><table>',
           '<tr><th>AMR</th><th>Tipo</th><th>Intervalo</th><th>Posición inicial</th><th>Posición final</th></tr>']
    for segment in segments:
        row=[segment['vehicle_id'],segment['type'],f"[{segment['start']}, {segment['end']})",
             segment['start_position'],segment['end_position']]
        table.append('<tr>'+''.join(f'<td>{escape(str(item))}</td>' for item in row)+'</tr>')
    table.append('</table></div></details>')
    content=content.replace('<div class="controls">','<div class="controls">'+controls)
    content=content.replace('</main>','<details open><summary>Gantt de actividad validada</summary>'+svg+'</details>'+''.join(table)+'</main>')
    (out/'animation.html').write_text(content)
    atomic_json(out/'visual_provenance.json',dict(
        bundle_path=str(path.absolute()),bundle_sha256=sha256(path.read_bytes()).hexdigest(),
        snapshot=plan['code_snapshot'],witnesses=witnesses,
        files={name:sha256((out/name).read_bytes()).hexdigest() for name in ('animation.html','gantt.svg')},
    ))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    emit(args.bundle,args.out)
