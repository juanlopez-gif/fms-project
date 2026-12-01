"""Deterministic SVG of executed actions, physical waits and reservations."""
from html import escape

def gantt(trace):
    tr=trace.model_dump() if hasattr(trace,'model_dump') else trace;bars=[]
    for event in tr['events']:
        if event['type']!='END':continue
        a=event['action']
        for r in a.get('resources',[]):bars.append((r['kind']+':'+r['id'],a['start'],a['end'],a['type']))
    snaps=[tr['initial_state']]+tr['snapshots']
    for s,n in zip(snaps,snaps[1:]):
        start,end=s['timestamp'],n['timestamp']
        if start==end:continue
        for mid,owner in s['machines'].items():
            if owner:bars.append(('machine occupation:'+mid,start,end,'OCCUPIED'))
        for bid,b in s['buffers'].items():
            if b['reservations']:bars.append(('buffer:'+bid,start,end,'RESERVED '+','.join(b['reservations'])))
        for vid,v in s['vehicles'].items():
            where=v['location']
            if v['active'] is None:bars.append(('vehicle:'+vid,start,end,'WAIT'))
            if where['kind'] in {'dock','parking'}:bars.append((where['kind']+':'+where['id'],start,end,vid))
    rows=sorted({b[0] for b in bars});h=65+30*len(rows);end=max((b[2] for b in bars),default=1);scale=800/max(1,end)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="{h}" viewBox="0 0 1100 {h}">','<rect width="100%" height="100%" fill="white"/>','<text x="10" y="20">Temporal replay — geometry not validated</text>']
    for i,row in enumerate(rows):out.append(f'<text x="8" y="{55+i*30}" font-size="12">{escape(row)}</text>')
    for row,start,finish,label in bars:
        y=38+rows.index(row)*30;x=250+start*scale;w=max(1,(finish-start)*scale);color='#ddd' if label=='WAIT' else '#70b7d8' if label=='PROCESS' else '#a0c88b' if label.startswith('RESERVED') else '#d6ad77'
        out.append(f'<rect x="{x:.3f}" y="{y}" width="{w:.3f}" height="20" fill="{color}" stroke="white"><title>{escape(label)} [{start},{finish})</title></rect>')
    out.append(f'<text x="250" y="{h-5}">0</text><text x="1040" y="{h-5}">{end} ticks</text></svg>');return '\n'.join(out)
