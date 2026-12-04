"""Run the original A7/B7 checkpoint, custody, clock and metric witnesses on the release wheel."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

phase = Path(__file__).resolve().parent
build = phase/'builds'/sys.argv[1]
expected = json.loads((build/'wheel.json').read_bytes())
folder = phase/'evidence'/('regresiones_c7_'+build.name)
folder.mkdir(mode=0o700)
(folder/'cases').mkdir()
(folder/'external').mkdir()
sources = {
    'revision_a7/custodia.py':'6fed2101db436ff917d11e5d49811c43fe504553d89166e0bace82dd4a5946dd',
    'revision_b7/sonda.py':'4efab49ce39808caf4f1bc3100857d42a05dfe82ee0d8363c718d228a30f7321',
}
for name,checksum in sources.items():
    src=phase/'evidence'/name
    raw=src.read_bytes()
    if sha256(raw).hexdigest()!=checksum:
        raise ValueError('changed original evidence '+name)
    script=folder/src.name
    script.write_bytes(raw.replace(b'builds/corregida7/source',('builds/'+build.name+'/source').encode()))
    with (folder/(src.name+'.log')).open('xb') as log:
        subprocess.run([sys.executable,'-I',str(script)],cwd=build/'source',stdout=log,stderr=subprocess.STDOUT,check=True)
a=json.loads((folder/'custodia.json').read_bytes())
b=json.loads((folder/'sonda.json').read_bytes())
if a['snapshot']!=expected['snapshot'] or b['snapshot']!=a['snapshot'] or b['wheel']!=expected['sha256']:
    raise ValueError('mixed release identity')
arows=[r for r in a['experiments'] if r['experiment'] in ('timeline-cargo','timeline-action','held-cargo')]
if len(arows)!=3 or any(r['checkpoint_result']['valid'] or r['hold_valid'] for r in arows):
    raise ValueError('altered checkpoint acknowledged')
if not all(r['valid'] for r in a['experiments'] if r['experiment']=='original'):
    raise ValueError('valid original checkpoint rejected')
if [r['valid'] for r in a['experiments'] if r['experiment']=='path-binding']!=[True,False]:
    raise ValueError('changed trajectory regression')
bcases={r['name']: r for r in b['cases']}
valid={'original','subdivision'}
if len(bcases)!=10 or set(k for k,r in bcases.items() if r['executable'] and r['rc']==0)!=valid:
    raise ValueError('CLI failed a horizon, profile or pose witness')
if any(r['executable'] or r['rc']==0 for k,r in bcases.items() if k not in valid):
    raise ValueError('false public certificate')
summary=dict(snapshot=a['snapshot'],wheel=b['wheel'],checkpoint_controls=len(a['experiments']),cli_controls=len(bcases),
             baseline=b['control_metrics'],true_resume=b['resume_equal'],source_hashes=sources)
(folder/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary))
