"""Reexecute both independent C4 witnesses from their original bytes on a new installed wheel."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

phase = Path(__file__).resolve().parent
build = phase / 'builds' / sys.argv[1]
snapshot = json.loads((build / 'freeze.json').read_bytes())['snapshot']
target = phase / 'evidence' / ('regresiones_c4_' + build.name)
target.mkdir(mode=0o700, exist_ok=False)
references = [('matematica_c4/auditar_angulo.py', '34737a009b177e9991638186492512b57c2c03e37b7a6a0f0426482c1a2dff87'),
              ('software_c4/grafos_publicos.py', None)]
results = []
for relative, expected in references:
    src = phase / 'evidence' / relative
    original = src.read_bytes()
    actual = sha256(original).hexdigest()
    if expected is not None and actual != expected:
        raise ValueError('changed original reviewer probe ' + relative)
    new = original.replace(b'5496c49d2e54493bcd4034caf47885e166f555d933e55f2cdb874232334e0da2', snapshot.encode())
    probe = target / src.name
    probe.write_bytes(new)
    cp = subprocess.run([sys.executable,'-I',str(probe)],cwd=build/'source',stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (target / (src.stem + '.log')).write_bytes(cp.stdout)
    results.append(dict(original=relative,original_sha256=actual,rebound_sha256=sha256(new).hexdigest(),exit_code=cp.returncode))
    if cp.returncode:
        raise ValueError('retained witness failed: ' + relative)
angles=json.loads((target/'angular_result.json').read_bytes())
graphs=json.loads((target/'grafos/resultados.json').read_bytes())
if (angles['drift']['replay']['executable'] or angles['drift']['replay']['cli_rc']==0 or angles['mutant']['executable']
        or angles['nominal']['cli_rc']!=0 or not angles['nominal']['executable']
        or not angles['drift']['exhaustive'] or angles['drift']['oracle']!='INFEASIBLE'):
    raise ValueError('inconsistent yaw witness')
if any(graphs[key]['bundle'] or graphs[key]['rc']!=5 for key in ('nodos-lista','espera-texto','mapa-vacio')):
    raise ValueError('malformed graph published')
summary={'snapshot':snapshot,'evidence':results,'valid_control':[12,4],'graph_invalid':3,'impossible_angular_plans_rejected':2}
(target/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary))
