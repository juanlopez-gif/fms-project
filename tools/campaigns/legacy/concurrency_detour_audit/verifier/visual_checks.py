from independent import *
import re
index=read(IMP/'visuals/provenance.json');out=[]
for name,x in index.items():
 text=(IMP/'visuals'/(name+'.html')).read_text();match=re.search(r'<script[^>]*id="fms-data"[^>]*>(.*?)</script>',text,re.S);assert match,name;data=json.loads(match[1]);b=read(ROOT/x['bundle']);issues=[]
 for k in ['instance','trajectories','trace','report']:
  if data[k]!=b[k]:issues.append(k)
 if sha(ROOT/x['bundle'])!=x['bundle_sha']:issues.append('bundle_hash')
 t=x['witness_time'];rows=records(b['plan']);active={c:[z for z in rows if z[0]==c and z[1]<=t<z[2]] for c in ['translation','handling','processing','active_jobs']}
 category=x['witness_category'];witness_ok= len({r[3] for r in active.get(category,[])})>=2 if category in active else any(s['loaded'] and s['type']=='MOVE' and s['start']<=t<s['end'] for s in b['plan']['trajectories'])
 if not witness_ok:issues.append('witness')
 out.append(dict(name=name,bundle=x['bundle'],time=t,category=category,raw_activity=active,issues=issues))
emit('visual_checks.json',dict(visuals=out,images_viewed=['parallel_all_original.png','static_detour.png','cell_derived_parallel.png','parallel_differential_manual.png'],observation='Capturas coherentes con estados y etiquetas original/manual; algunos textos de vehículos/docks se superponen, detalle cosmético. Los 9 HTML embeben datos idénticos a bundles auditados. No se hereda aprobación de navegador del implementador.',scope='Raw HTML data equivalence and exact witness cross-check; four screenshots visually inspected; not a fresh all-browser interaction test.'))
print('visuals',len(out),'issues',sum(len(x['issues']) for x in out))
