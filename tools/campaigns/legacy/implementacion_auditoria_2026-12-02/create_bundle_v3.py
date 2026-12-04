"""Prepare portable offline installation and verification media without provider originals."""
from argparse import ArgumentParser
from hashlib import file_digest,sha256
import json, shutil, tarfile
from pathlib import Path
p=Path(__file__).resolve().parent
parser=ArgumentParser()
parser.add_argument('wheel',type=Path);parser.add_argument('source',type=Path);parser.add_argument('out',type=Path)
parser.add_argument('snapshot')
args=parser.parse_args()
o=args.out;o.mkdir(parents=True,exist_ok=False)
def put(src,dest):
    target=o/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target)
def tree(src,dest):
    for f in sorted(src.rglob('*')):
        if f.is_file() and '__pycache__' not in f.parts:
            put(f,Path(dest)/f.relative_to(src))
put(args.wheel,'dist/'+args.wheel.name)
for f in sorted((p/'wheels').glob('*.whl')):
    put(f,'wheels/'+f.name)
put(args.source/'requirements.lock','requirements.lock')
for name in ['check_installed','replay_archive','verify_index']:
    put(args.source/'tools'/(name+'.py'),'tools/'+name+'.py')
tree(args.source/'instances','instances')
tree(p/'evidence/release/historical_archive','archive')
tree(p/'evidence/documentacion/p1','p1')
put(p/'evidence/release/recuperacion24.json','evidence/recuperacion24.json')
put(p/'evidence/release/pypi.json','evidence/pypi.json')
put(p/'evidence/release/native_9_15.json','evidence/native_9_15.json')
for f in ['model.pb','parameters.pb','capture.json']:
    if f=='capture.json':
        capture=json.loads((p.parents[1]/'artifacts/fms_optimization/layout_campaign/ortools_legacy_reproducer'/f).read_bytes())
        capture.pop('origin',None)
        (o/'native').mkdir(exist_ok=True);(o/'native'/f).write_text(json.dumps(capture,indent=2)+'\n')
    else:put(p.parents[1]/'artifacts/fms_optimization/layout_campaign/ortools_legacy_reproducer'/f,'native/'+f)
put(p/'evidence/release/native_archive.py','tools/native_archive.py')
(o/'REPRODUCIR.md').write_text("""# Reproducir en una instalación nueva

Se requiere Linux x86-64, CPython 3.12 y espacio para crear un entorno virtual. Desde el directorio extraído, con el archivo comprimido y su SHA-256 cotejados con la decisión de entrega, ejecute el siguiente bloque. El entorno y las salidas quedan en una carpeta temporal.

```bash
set -eu
unset PYTHONPATH
bundle=$(pwd)
work=$(mktemp -d)
python3.12 -I tools/verify_index.py "$bundle"
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install --no-index --require-hashes --find-links "$bundle/wheels" -r "$bundle/requirements.lock"
"$py" -m pip install --no-index --no-deps "$bundle"/dist/*.whl
"$py" -m pip check
cd "$work"
export PYTHONDONTWRITEBYTECODE=1
if [ -z "${FMS_SOLVER_LEDGERS:-}" ]; then
  "$py" -I -c 'import json,sys; from pathlib import Path; from fms.orchestration.schemas import Budget; from fms.orchestration.supervisor import Supervisor; Supervisor(Path(sys.argv[1]),Budget(max_agent_calls=0,max_solver_seconds=900)).initialize()' "$work"
  FMS_SOLVER_LEDGERS=$("$py" -c 'import json,sys;print(json.dumps([sys.argv[1]]))' "$work/state/solver_budget.json")
  export FMS_SOLVER_LEDGERS
fi
ledger=$("$py" -c 'import json,os; print(json.loads(os.environ["FMS_SOLVER_LEDGERS"])[0])')
expected=$("$py" -c 'import json,sys; print(json.load(open(sys.argv[1]))["code_snapshot"])' "$bundle/INDEX.json")
"$py" -I "$bundle/tools/check_installed.py" "$bundle" "$work/smoke" --expect "$expected"
"$py" -I "$bundle/tools/replay_archive.py" "$bundle/archive"
"$py" "$bundle/p1/comparar.py" --wheel "$bundle"/dist/*.whl --snapshot "$expected" --ledger "$ledger" --out "$work/oraculo.json"
"$py" -I "$bundle/tools/native_archive.py" "$bundle/native" "$work/native-result.json"
```

El primer control resuelve el caso de procesamiento con óptimo 5 en dos directorios y reproduce una trayectoria espacial. El segundo comprueba las acciones, los eventos, la custodia y las trayectorias de 14 planes frente a las copias aprobadas. Los 24 casos de procesamiento comparan la búsqueda con enumeración independiente. El último control reproduce un modelo nativo archivado con los parámetros de origen.
""")
from kit_campanas import extras
extras(p,args.source,args.wheel,o,put,tree)
def hash_file(path):
    with path.open('rb') as fd:return file_digest(fd,'sha256').hexdigest()
inventory={f.relative_to(o).as_posix():hash_file(f) for f in sorted(o.rglob('*')) if f.is_file()}
(o/'INDEX.json').write_text(json.dumps(dict(schema_version=1,code_snapshot=args.snapshot,files=inventory),sort_keys=True,indent=2)+'\n')
archive=o.with_name(o.name+'.tar.gz')
with tarfile.open(archive,'x:gz',compresslevel=1) as tar:tar.add(o,arcname='fms')
print(json.dumps(dict(files=len(inventory),archive=archive.name,sha256=hash_file(archive)),indent=2))
