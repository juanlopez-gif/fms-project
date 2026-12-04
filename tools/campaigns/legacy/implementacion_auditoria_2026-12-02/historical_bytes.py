"""Recover the exact pre-decision narrative from project copies or Git objects."""
from pathlib import Path
from hashlib import sha256
import json, os, subprocess
from fms.orchestration.state import atomic_json
p=Path(__file__).resolve().parent
root=p.parents[1]
decision=json.loads((root/'artifacts/fms_reliability/decision.json').read_text())
relative='artifacts/fms_reliability/INFORME.md'
wanted=decision['evidence'][relative]
out=p/'evidence/release'
def file_hash(path):
    d=sha256()
    with path.open('rb') as src:
        while block:=src.read(1024*1024):d.update(block)
    return d.hexdigest()
checks={name:file_hash(root/name)==h for name,h in decision['evidence'].items()}
found=[];git_roots=set();candidates=0
for directory,dirs,files in os.walk(root,followlinks=False):
    here=Path(directory)
    if '.git' in dirs or '.git' in files:
        g=subprocess.run(['git','-C',str(here),'rev-parse','--path-format=absolute','--git-common-dir'],text=True,capture_output=True)
        if not g.returncode:git_roots.add(g.stdout.strip())
    dirs[:]=[d for d in dirs if d not in {'.git','site-packages','__pycache__','wheels','browsers'} and not d.startswith('.venv') and here/d!=p]
    for name in files:
        path=here/name
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in {'.md','.txt','.log','.jsonl','.json','.bak',''}:continue
        if not 500 < path.stat().st_size < 1048576:continue
        data=path.read_bytes();candidates+=1
        if sha256(data).hexdigest()==wanted:
            (out/wanted).write_bytes(data);found.append(str(path.relative_to(root)))
count=0
for git_dir in sorted(git_roots):
    listing=subprocess.run(['git','--git-dir',git_dir,'cat-file','--batch-all-objects','--batch-check=%(objectname) %(objecttype) %(objectsize)'],check=True,capture_output=True,text=True)
    ids=[row.split()[0] for row in listing.stdout.splitlines() if row.split()[1]=='blob' and 500<int(row.split()[2])<1048576]
    proc=subprocess.Popen(['git','--git-dir',git_dir,'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    for ident in ids:
        proc.stdin.write((ident+'\n').encode());proc.stdin.flush();head=proc.stdout.readline().split();data=proc.stdout.read(int(head[-1]));proc.stdout.read(1);count+=1
        if sha256(data).hexdigest()==wanted:
            (out/wanted).write_bytes(data);found.append('git:'+ident)
    proc.stdin.close();proc.wait()
atomic_json(out/'historico24.json',dict(hash_busqueda=wanted,referencias=checks,copias_examinadas=candidates,objetos_git=count,objetos_recuperados=found,alcance='Archivos de texto de 501 a 1048575 bytes del proyecto y objetos Git disponibles, incluidos inalcanzables. Entornos, wheels y la fase actual excluidos.',historical_status='verified' if found else 'original_bytes_missing'))
print('originales',len(found), 'comparados',candidates,count)
