"""Replay the operational reviewers' published C6 witnesses without changing the originals."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

phase = Path(__file__).resolve().parent
build = phase / 'builds' / sys.argv[1]
review = phase / 'evidence' / 'software_v6'
target = phase / 'evidence' / ('regresiones_c6_' + build.name)
target.mkdir(mode=0o700)
(target / 'casos').mkdir()
(target / 'externo').mkdir()
snapshot = json.loads((build / 'wheel.json').read_bytes())['snapshot']
reference = review / 'hallazgos_p9.json'
if sha256(reference.read_bytes()).hexdigest() != '43e351fcd7dfbef70be9126e2c3829bda5be4f6c6a99d23c8e3847b38396d0f2':
    raise ValueError('changed reviewer index')
index = json.loads(reference.read_bytes())
for relative, expected in index['sha256'].items():
    if sha256((phase / relative).read_bytes()).hexdigest() != expected:
        raise ValueError('changed original evidence '+relative)
results = {}
for file in ('cotejar_prefijo.py','cotejar_ocupacion.py'):
    original = (review / file).read_bytes()
    source = original.replace(b'builds/corregida6/source', ('builds/'+build.name+'/source').encode())
    if source == original:
        raise ValueError('source location was not rebound')
    script = target / file
    script.write_bytes(source)
    p = subprocess.run([sys.executable,'-I',str(script)],cwd=target/'externo',capture_output=True)
    (target / (file + '.log')).write_bytes(p.stdout+p.stderr)
    if p.returncode:
        raise ValueError(file+' failed; see its log')
    results[file] = dict(original=sha256(original).hexdigest(),executed=sha256(source).hexdigest())
def load(name):
    return json.loads((target/name).read_bytes())
prefix = load('prefijo.json')
hold = load('ocupacion.json')
if prefix['snapshot'] != snapshot or hold['snapshot'] != snapshot:
    raise ValueError('installed identity differs')
for file, records, expectations, exit_field in (
        ('prefijo', prefix['resultados'], [True,True,False,False],'cli'),
        ('ocupacion', hold['resultados'], [True,True,False],'rc')):
    if ([r['ejecutable'] for r in records] != expectations or
            [r[exit_field] == 0 for r in records] != expectations):
        raise ValueError('unexpected operational verdicts on '+file)
    results[file] = records
if not prefix['reanudacion_conserva_segmento']:
    raise ValueError('changed motion after resume')
summary = dict(snapshot=snapshot,original_version=index['snapshot'],results=results)
(target/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(dict(snapshot=snapshot,controls=7)))
