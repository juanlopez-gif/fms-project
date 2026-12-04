from common import *
def canonical(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
entries=[]
for r in read(BASE/'inventory/catalog.json'):
 b=read(ROOT/r['bundle_path']);entry=dict(r,canonical_hashes={k:canonical(b[k]) for k in ['instance','plan','trace','trajectories','report']},hash_convention='sha256 UTF-8 json.dumps(sort_keys=True,separators=(comma,colon)); files separately byte SHA256')
 entry['sibling_files']={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/r['bundle_path']).parent.iterdir() if p.name in {'plan.json','trace.json','trajectories.json','instance.json','receipt.json','spatial_report.json'}};entries.append(entry)
dump(BASE/'inventory/provenance_expanded.json',entries);print(len(entries))
