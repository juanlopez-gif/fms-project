"""Include relative, verifiable scientific inputs and baseline sources in the offline kit."""
import json
from pathlib import Path
import subprocess

def extras(phase, source, wheel, out, put, tree):
    tree(source/'experiments','experiments')
    for name in ('protocolo_16.json','protocolos_27_28.json'):
        put(phase/'planificacion'/name,'planificacion/'+name)
    tree(phase/'planificacion/reservas_16','planificacion/reservas_16')
    for version, root in [('base',phase/'planned_base'),('candidato',source)]:
        paths=subprocess.check_output(['git','-C',str(root),'ls-files','-z']).decode().split('\0')
        for name in filter(None, paths):
            if (root/name).is_symlink() or name.split('/')[0] in ('artifacts','state'):
                raise ValueError('archivo inesperado en la fuente congelada')
            put(root/name,Path('fuentes')/version/name)
    put(phase/'evidence/physical/probe.py','tools/medir_grafo.py')
    paired=(phase/'evidence/calificacion/paired28.py').read_text()
    original="VERSIONS = {'base': PHASE.parent/'fms_reliability/final_v2', 'candidate':Path(os.environ['FMS_FROZEN_SOURCE'])}"
    if original not in paired:raise ValueError('cambió el instrumento de simulación')
    paired=paired.replace("PHASE = HERE.parents[1]","PHASE = Path(os.environ['FMS_BUNDLE_ROOT']).resolve()")
    paired=paired.replace(original,"VERSIONS = {'base': PHASE/'fuentes/base', 'candidate':PHASE/'fuentes/candidato'}")
    paired=paired.replace("HERE/(name+", "Path(os.environ['FMS_BUNDLE_RESULTS'])/(name+")
    (out/'tools/medir_simulacion.py').write_text(paired)
    build=wheel.parent.parent
    for origin,dest in [('reserve16/summary.json','reserva16.json'),('p1.json','oraculo.json'),('replay14.json','planes14.json')]:
        if (build/origin).exists():
            data=json.loads((build/origin).read_bytes())
            def redact(obj):
                if isinstance(obj,dict):return {k:redact(v) for k,v in obj.items() if k not in ('hostname','source','executable_path','command','argv','cwd','wheel','ledger','solver_ledger','solver_ledgers','test_command')}
                if isinstance(obj,list):return [redact(v) for v in obj]
                if isinstance(obj,str) and ('/home/' in obj or '/tmp/' in obj):return Path(obj).name
                return obj
            (out/'evidence'/dest).write_text(json.dumps(redact(data),indent=2,ensure_ascii=False)+'\n')
    (out/'CAMPANAS.md').write_text("""# Repetir los experimentos

Después del bloque de instalación de REPRODUCIR.md, la variable `py` identifica el intérprete instalado y `bundle` la carpeta extraída. Las mediciones de tiempo y memoria dependen de la máquina. La ejecución completa requiere varios minutos. Para esta campaña use un ledger de solver con al menos 360 segundos de saldo.

```bash
export FMS_BUNDLE_ROOT="$bundle" FMS_BUNDLE_RESULTS="$work/mediciones"
mkdir -p "$FMS_BUNDLE_RESULTS"
export FMS_FROZEN_PYTHON="$py" FMS_ARCHIVE_PYTHON="$py"
"$py" -I -m fms.experiments.portfolio_campaign --protocol "$bundle/planificacion/protocolo_16.json" --wheel "$bundle"/dist/*.whl --out "$work/reserva16"
"$py" "$bundle/tools/medir_simulacion.py"
for version in base candidato; do
  (cd "$bundle/fuentes/$version"
   for i in 1 2 3 4 5; do
     for ensayo in 27 27-positive; do
       PYTHONPATH="$PWD/src" "$py" -B "$bundle/tools/medir_grafo.py" "$work/mediciones/$version-$ensayo-$i.json" "$ensayo"
     done
   done
   PYTHONPATH="$PWD/src" "$py" -B "$bundle/tools/medir_grafo.py" "$work/mediciones/$version-estados.json" 27-counts)
done
```

La reserva contiene tres geometrías, dos estrategias, dos semillas y dos arranques en frío. El comparador de simulación ejecuta 36 procesos y coteja los pares físicos antes de publicar los resúmenes. El ensayo de grafo incluye cinco repeticiones, el arco de 20.000 ticks y el control pequeño con óptimo 12/4. Los dos árboles fuente incluidos permiten repetir el contraste con las dependencias distribuidas. La medición original de simulación se hizo con el entorno histórico en el brazo base. Use `FMS_ARCHIVE_PYTHON` para seleccionar ese intérprete si está disponible.
""")
