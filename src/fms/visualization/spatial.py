"""Offline visual evidence of actual trajectories and event-engine snapshots.

The browser performs no network requests. PNG uses a tiny standard-library RGB
rasterizer; no plotting/browser runtime is required to export the artifacts.
"""
import json
import math
from pathlib import Path
import re
import struct
import zlib
from fms.domain.units import ticks
from fms.validation.spatial import _angle
from fms.validation.yaw import shortest_signed_arc
from fms.visualization.gantt import gantt
from fms.visualization.timeline import playback_window


def _raw(value):
    return value.model_dump() if hasattr(value, 'model_dump') else value


def _heading_arc(segment):
    start, end = segment['start_yaw'], segment['end_yaw']
    return _angle(start), _angle(end), shortest_signed_arc(start, end)


def state_at(trace, timestamp):
    """Right-continuous state after the event batch at timestamp."""
    trace = _raw(trace)
    state = trace['initial_state']
    for candidate in trace.get('snapshots', []):
        if candidate['timestamp'] <= timestamp:
            state = candidate
        else:
            break
    return state


def pose_at(trajectories, vehicle, timestamp, *, recorded_turn_arcs=None):
    """Interpolate only a real segment; gaps stay unknown, never teleport."""
    vehicle = _raw(vehicle)
    segments = _raw(trajectories)['segments']
    index = next((i for i, s in enumerate(segments) if s['vehicle_id'] == vehicle['id']
                  and s['start'] <= timestamp < s['end']), None)
    if index is None:
        index = next((i for i in reversed(range(len(segments))) if segments[i]['vehicle_id'] == vehicle['id']
                      and segments[i]['end'] == timestamp), None)
    if index is None:
        if timestamp == 0:
            return dict(position=vehicle['initial_position'], yaw=_angle(vehicle.get('initial_yaw', 0)),
                        type='INITIAL', loaded=False, known=True)
        return dict(position=None, yaw=None, type='NO TRAJECTORY', loaded=False, known=False)
    active = segments[index]
    duration = active['end'] - active['start']
    fraction = (timestamp - active['start']) / duration if duration else 1
    a, b = active['start_position'], active['end_position']
    # WAIT, TURN and SERVICE must remain stationary. Invalid input is displayed
    # faithfully, but a marker is never animated along an invented connection.
    position = [a[i] + fraction * (b[i] - a[i]) for i in (0, 1)]
    if fraction == 0:
        yaw = _angle(active['start_yaw'])
    elif fraction == 1:
        yaw = _angle(active['end_yaw'])
    elif recorded_turn_arcs is not None and index in recorded_turn_arcs:
        arc = recorded_turn_arcs[index]
        yaw = None if arc is None else _angle(_angle(active['start_yaw']) + fraction * arc)
    else:
        start_yaw, _, arc = _heading_arc(active)
        yaw = _angle(start_yaw + fraction * arc)
    return dict(position=position, yaw=yaw,
                type=active['type'], loaded=active['loaded'], known=True,
                action_id=active.get('action_id'), job_id=active.get('job_id'))


def _visual_data(instance, trajectories, trace, report, terminal_poses, observed_intervals=(),
                 recorded_turn_arcs=None):
    data = dict(instance=_raw(instance), trajectories=_raw(trajectories),
                trace=_raw(trace), report=_raw(report))
    unit = data['instance']['time_unit']['seconds_per_tick']
    # Keep derived presentation data separate from the original evidence.
    data['render'] = dict(
        window=playback_window(data['instance'], data['trajectories'], data['trace'], data['report']),
        heading_arcs=[_heading_arc(s) for s in [*data['trajectories']['segments'], *observed_intervals]],
        releases=sorted({ticks(job.get('release', 0), unit) for job in data['instance']['jobs']}),
        terminal_poses=terminal_poses or {},
        observed_intervals=observed_intervals,
        recorded_turn_arcs=recorded_turn_arcs or {},
    )
    return data


def _chart(data, end):
    return gantt(data['trace'], window_end=end,
                 segments=[*data['trajectories']['segments'], *data['render']['observed_intervals']],
                 releases=data['render']['releases'], validated=data['render']['window']['complete'],
                 seconds_per_tick=data['instance']['time_unit']['seconds_per_tick'])


def _page(data, useful_chart):
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(',', ':'))
    # Script raw-text parsing occurs before JSON parsing: escape all angle
    # brackets, ampersands and U+2028/U+2029 regardless of the caller's IDs.
    payload = payload.replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    window = data['render']['window']
    fields = {
        '__PAYLOAD__': payload,
        '__GANTT_USEFUL__': useful_chart,
        '__GANTT_FULL__': _chart(data, window['horizon']) if window['full_horizon_available'] else '',
    }
    return re.sub(r'__PAYLOAD__|__GANTT_USEFUL__|__GANTT_FULL__', lambda match: fields[match[0]], _HTML)


def html(instance, trajectories, trace, report):
    data = _visual_data(instance, trajectories, trace, report, None)
    return _page(data, _chart(data, data['render']['window']['visual_end']))


_HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FMS spatial replay</title><style>
*{box-sizing:border-box}body{margin:0;background:#eef2f5;color:#183247;font:15px system-ui,sans-serif}header{background:#183247;color:white;padding:18px 26px}h1{font-size:23px;margin:0 0 5px}header p{margin:0;color:#c8d6e1}.wrap{padding:20px;max-width:1500px;margin:auto}.status{padding:12px;border-left:6px solid #d99522;background:#fff4d9;margin-bottom:14px;font-weight:600}.status.ok{border-color:#267456;background:#e4f5ec}.status.bad{border-color:#c93b3b;background:#ffe6e6}.controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap;background:white;padding:12px;border-radius:6px;margin-bottom:14px}button,select,input{font:inherit}button,select{padding:7px 10px;border:1px solid #b1c1cd;border-radius:4px;background:white}button{cursor:pointer}#time{flex:1;min-width:180px}#clock{font-variant-numeric:tabular-nums;min-width:160px}.grid{display:grid;grid-template-columns:minmax(0,3fr) minmax(250px,1fr);gap:16px}canvas{display:block;background:white;width:100%;height:auto;border:1px solid #cad5df;border-radius:6px}.panel{background:white;border:1px solid #cad5df;border-radius:6px;padding:15px;overflow:auto;max-height:650px}h2{font-size:16px;margin:0 0 10px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px ui-monospace,monospace;line-height:1.5}.legend{display:flex;gap:16px;flex-wrap:wrap;padding:12px 0;font-size:13px}.dot{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:5px}.note{font-size:12px;color:#526b7e;margin-top:12px}details{margin-top:12px}#piece{width:100%}@media(max-width:850px){.grid{grid-template-columns:1fr}.panel{max-height:400px}}
</style></head><body><header><h1>FMS · Spatial replay</h1><p>Recorded segments and event-engine states · metres / ticks · simulated execution</p></header><main class="wrap">
<div id="status" class="status" role="status"></div>
<div class="controls"><button id="play" type="button">Play</button><button id="tick" type="button">+1 tick</button><button id="event" type="button">Next event</button><button id="reset" type="button">Reset</button><label for="time">Time</label><input id="time" type="range" min="0" step="any" value="0"><output id="clock"></output><label for="speed">Velocidad de reproducción</label><select id="speed"><option value="0.25">0.25×</option><option value="1" selected>1×</option><option value="2">2×</option><option value="5">5×</option></select><output id="playback-clock"></output><label id="horizon-option" hidden><input id="full-horizon" type="checkbox">Mostrar horizonte completo</label></div>
<p id="window-summary" class="note"></p><p id="end-status" class="note" role="status"></p>
<div class="grid"><section><canvas id="scene" width="1080" height="650" aria-label="Recorded cell geometry and vehicle positions"></canvas><div class="legend"><span><i class="dot" style="background:#536b7e"></i>Machine / solid body</span><span><i class="dot" style="background:#b98a4d"></i>Arm</span><span><i class="dot" style="background:#61a48b"></i>Buffer</span><span><i class="dot" style="background:#246da4"></i>Vehicle</span><span><i class="dot" style="background:#e8b43b"></i>Piece</span><span><i class="dot" style="background:#c93b3b"></i>Conflict</span></div><div id="profiles" class="note"></div><div class="note">Dashed rings show mobile radius + margin. Docks and parking are service locations, not solids. Missing trajectory coverage is shown as unknown; no path is invented.</div></section>
<aside class="panel"><h2>Piece inspection</h2><label for="piece">Selected piece</label><select id="piece"></select><pre id="pieceState"></pre><h2>State at this time</h2><pre id="state"></pre><details><summary>Validation diagnostics</summary><pre id="diagnostics"></pre></details><details><summary>Evidence identities</summary><pre id="identity"></pre></details></aside></div>
<details open><summary>Gantt</summary><div id="gantt-useful" style="overflow:auto">__GANTT_USEFUL__</div><div id="gantt-full" style="overflow:auto" hidden>__GANTT_FULL__</div></details></main>
<script id="fms-data" type="application/json">__PAYLOAD__</script>
<script>
'use strict';
const data=JSON.parse(document.getElementById('fms-data').textContent), I=data.instance, T=data.trajectories, R=data.report, trace=data.trace;
const el=id=>document.getElementById(id), canvas=el('scene'), ctx=canvas.getContext('2d');
const windowData=data.render.window, delta=I.time_unit.seconds_per_tick;
const displaySegments=[...T.segments,...data.render.observed_intervals];
let limit=windowData.visual_end, time=0, playing=false, last=null, frameId=null;
let playbackSeconds=0, rate=Number(el('speed').value);
const snapshots=[trace.initial_state,...(trace.snapshots||[])];
const events=[...new Set([
  ...(trace.events||[]).map(e=>e.timestamp),
  ...displaySegments.flatMap(s=>[s.start,s.end]),
  ...data.render.releases,
])].sort((a,b)=>a-b);
const traceFailure=trace.status && trace.status!=='COMPLETED' ? trace.status : null;
const failure=[R.status,traceFailure].filter((s,i,states)=>s && states.indexOf(s)===i).join(' · ') || 'INCOMPLETE';
const warning=windowData.complete?'SPATIOTEMPORAL_VALIDATED · simulated plan validated':(failure+' · NOT EXECUTABLE — inspect diagnostics');
el('status').textContent=warning;el('status').className='status '+(windowData.complete?'ok':'bad');
el('horizon-option').hidden=!windowData.full_horizon_available;
el('diagnostics').textContent=JSON.stringify(R.diagnostics||R.violations||[],null,2);
el('identity').textContent=JSON.stringify({instance_hash:T.instance_hash,code_snapshot:T.code_snapshot,plan_hash:T.plan_hash,trace_hash:T.trace_hash},null,2);
el('profiles').textContent=I.vehicles.map(v=>v.id+': '+v.profile.motion+', radius '+v.profile.radius+' m + margin '+v.profile.margin+' m, '+v.profile.speed+' m/s').join(' · ');
for(const j of I.jobs){const option=document.createElement('option');option.value=j.id;option.textContent=j.id;el('piece').appendChild(option)}
function stateAt(t){let s=trace.initial_state;for(const x of snapshots){if(x.timestamp<=t)s=x;else break}return s}
function reduceAngle(angle){return Math.atan2(Math.sin(angle),Math.cos(angle))}
function interpolateAngle([start,end,arc],fraction){
  if(fraction===0)return start;
  if(fraction===1)return end;
  return reduceAngle(start+fraction*arc);
}
function poseAt(v,t){
  let index=displaySegments.findIndex(s=>s.vehicle_id===v.id&&s.start<=t&&t<s.end);
  if(index<0){
    for(let i=displaySegments.length-1;i>=0;i--){
      const candidate=displaySegments[i];
      if(candidate.vehicle_id===v.id&&candidate.end===t){index=i;break}
    }
  }
  const terminalPoses=data.render.terminal_poses;
  const recorded=t===windowData.last_state && Object.hasOwn(terminalPoses,v.id) ? terminalPoses[v.id] : null;
  if(index<0){
    if(recorded)return {position:recorded.position,yaw:reduceAngle(recorded.yaw),type:'OBSERVED',loaded:stateAt(t).vehicles[v.id]?.cargo!=null};
    return t===0?{position:v.initial_position,yaw:reduceAngle(v.initial_yaw||0),type:'INITIAL',loaded:false}:null;
  }
  const s=displaySegments[index], f=s.end===s.start?1:(t-s.start)/(s.end-s.start);
  if(recorded)return {...s,position:recorded.position,yaw:reduceAngle(recorded.yaw)};
  const [ax,ay]=s.start_position, [bx,by]=s.end_position;
  const arcs=data.render.recorded_turn_arcs;
  const useRecorded=f>0 && f<1 && Object.hasOwn(arcs,index);
  const yaw=useRecorded ? (arcs[index]===null?null:reduceAngle(reduceAngle(s.start_yaw)+f*arcs[index]))
                        : interpolateAngle(data.render.heading_arcs[index],f);
  return {...s,position:[ax+f*(bx-ax),ay+f*(by-ay)],yaw};
}
const scale=Math.min((canvas.width-100)/I.layout.width,(canvas.height-100)/I.layout.height),ox=(canvas.width-I.layout.width*scale)/2,oy=(canvas.height-I.layout.height*scale)/2;
function xy(p){return [ox+p[0]*scale,canvas.height-oy-p[1]*scale]}
function circle(p,r,fill,stroke){const [x,y]=xy(p);ctx.beginPath();ctx.arc(x,y,Math.max(2,r*scale),0,Math.PI*2);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=1.5;ctx.stroke()}}
function label(p,text,color='#183247',offset=0){const [x,y]=xy(p);ctx.fillStyle=color;ctx.font='12px system-ui';ctx.textAlign='center';ctx.fillText(text,x,y-9-offset)}
function piecePosition(piece,poses,state){const l=piece.location;if(!l)return null;if(l.kind==='source')return I.layout.source;if(l.kind==='sink')return I.layout.sink;if(l.kind==='vehicle')return poses[l.id]?.position||null;if(l.kind==='transfer'){const action=state.active?.[l.id];const arm=action?.resources?.find(r=>r.kind==='arm');return I.arms.find(a=>a.id===arm?.id)?.position||null}return [...I.machines,...I.buffers,...I.arms].find(x=>x.id===l.id)?.position||null}
function draw(){ctx.clearRect(0,0,canvas.width,canvas.height);ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.strokeStyle='#d9e1e6';ctx.lineWidth=1;ctx.strokeRect(ox,oy,I.layout.width*scale,I.layout.height*scale);const s=stateAt(time),poses=Object.create(null);
for(const o of I.obstacles){const [x,y]=xy([o.minimum[0],o.maximum[1]]);ctx.fillStyle='#a5afb8';ctx.fillRect(x,y,(o.maximum[0]-o.minimum[0])*scale,(o.maximum[1]-o.minimum[1])*scale);label([(o.minimum[0]+o.maximum[0])/2,(o.minimum[1]+o.maximum[1])/2],o.id)}
for(const m of I.machines){circle(m.position,m.radius,s.machines[m.id]?'#d5a15c':'#536b7e');label(m.position,m.id,'#183247',m.radius*scale)}
for(const a of I.arms){circle(a.position,a.radius,'#b98a4d');label(a.position,a.id,'#183247',a.radius*scale)}
for(const b of I.buffers){circle(b.position,b.radius,'#61a48b');const z=s.buffers[b.id];label(b.position,b.id+' '+(z?.pieces?.length||0)+'/'+b.capacity,'#183247',b.radius*scale)}
for(const d of I.docks){circle(d.position,d.radius,null,'#728a9c');label(d.position,d.id,'#526b7e',d.radius*scale)}
for(const p of I.parking_slots){circle(p.position,p.radius,null,'#85aab9');label(p.position,'P '+p.id,'#526b7e',p.radius*scale)}
label(I.layout.source,'SOURCE','#267456',18);label(I.layout.sink,'SINK','#267456',18);
for(const v of I.vehicles){const p=poseAt(v,time);
  poses[v.id]=p;
  if(!p)continue;
  ctx.setLineDash([4,3]);circle(p.position,v.profile.radius+v.profile.margin,null,'#246da4');ctx.setLineDash([]);
  circle(p.position,v.profile.radius,'#246da4');
  if(Number.isFinite(p.yaw)){
    const [x,y]=xy(p.position);
    ctx.strokeStyle='white';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x,y);
    ctx.lineTo(x+Math.cos(p.yaw)*v.profile.radius*scale,y-Math.sin(p.yaw)*v.profile.radius*scale);ctx.stroke();
  }
  label(p.position,v.id+' '+p.type,'#246da4',(v.profile.radius+v.profile.margin)*scale+8);
}
for(const [id,piece] of Object.entries(s.pieces)){const p=piecePosition(piece,poses,s);if(!p)continue;const [x,y]=xy(p);ctx.fillStyle='#e8b43b';ctx.strokeStyle=id===el('piece').value?'#8f6114':'#fff';ctx.lineWidth=2;ctx.fillRect(x-4,y-4,8,8);ctx.strokeRect(x-4,y-4,8,8)}
for(const d of R.diagnostics||[]){if(!d||typeof d!=='object')continue;const when=d.timestamp??d.time??d.closest_time;const vids=[d.vehicle_id,d.other_vehicle_id,d.resource_id,...(d.vehicle_ids||[])].filter(Boolean);if(when===undefined||Math.abs(time-when)<0.25){for(const id of vids){if(poses[id])circle(poses[id].position,I.vehicles.find(v=>v.id===id).profile.radius+0.12,null,'#c93b3b')}if(d.position)circle(d.position,0.15,null,'#c93b3b')}}
const clock=time.toFixed(2)+' ticks / '+formatSeconds(time*delta)+' s simulados';
ctx.fillStyle='#183247';ctx.font='14px system-ui';ctx.textAlign='left';ctx.fillText('t = '+clock,20,25);
el('clock').textContent=clock;el('time').value=time;
el('playback-clock').textContent=formatSeconds(playbackSeconds)+' s reales de reproducción';
el('end-status').textContent=time===limit?(windowData.complete?'Ejecución finalizada':'Fin del registro · '+failure):'';
el('pieceState').textContent=JSON.stringify(s.pieces[el('piece').value]||{},null,2);
el('state').textContent=JSON.stringify({vehicles:Object.fromEntries(I.vehicles.map(v=>[v.id,{...s.vehicles[v.id],pose:poses[v.id]||'UNKNOWN — trajectory gap'}])),machines:s.machines,buffers:s.buffers},null,2)}
function formatSeconds(seconds){
  return seconds>0 && seconds<0.005 ? seconds.toExponential(3) : seconds.toFixed(2);
}
function setTime(t){
  time=Math.max(0,Math.min(limit,t));
  if(time===limit)pause();
  draw();
}
function pause(){
  if(frameId!==null)cancelAnimationFrame(frameId);
  frameId=null;playing=false;last=null;el('play').textContent='Play';
}
function advance(now){
  if(!playing || now<=last)return;
  const elapsed=(now-last)/1000;
  last=now;
  const remaining=(limit-time)*delta/rate;
  playbackSeconds+=Math.min(elapsed,remaining);
  setTime(elapsed>=remaining ? limit : time+(elapsed*rate)/delta);
}
function frame(now){
  frameId=null;
  advance(now);
  if(playing)frameId=requestAnimationFrame(frame);
}
function pauseForAction(){
  advance(performance.now());
  pause();
}
function setWindow(){
  pauseForAction();
  const expanded=windowData.full_horizon_available && el('full-horizon').checked;
  limit=expanded ? windowData.horizon : windowData.visual_end;
  el('gantt-useful').hidden=expanded;
  el('gantt-full').hidden=!expanded;
  el('time').max=limit;
  for(const id of ['play','tick','event','time'])el(id).disabled=limit===0;
  const tickLabel=t=>t===null?'sin determinar':t+' ticks';
  el('window-summary').textContent=
    'Horizonte de validación '+tickLabel(windowData.horizon)+
    ' · Última entrega '+tickLabel(windowData.makespan)+
    ' · Fin operativo '+tickLabel(windowData.operational_end)+
    ' · Ventana visual 0–'+tickLabel(limit);
  setTime(time);
}
el('play').onclick=()=>{
  if(playing){pauseForAction();return}
  if(limit===0)return;
  if(time===limit){playbackSeconds=0;setTime(0)}
  playing=true;last=performance.now();el('play').textContent='Pause';
  frameId=requestAnimationFrame(frame);
};
el('speed').onchange=()=>{advance(performance.now());rate=Number(el('speed').value)};
el('tick').onclick=()=>{pauseForAction();setTime(time+1)};
el('event').onclick=()=>{pauseForAction();setTime(events.find(t=>t>time&&t<=limit)??limit)};
el('reset').onclick=()=>{pause();playbackSeconds=0;setTime(0)};
el('time').oninput=()=>{
  const destination=Number(el('time').value);
  pauseForAction();
  setTime(destination);
};
el('full-horizon').onchange=setWindow;
el('piece').onchange=draw;
setWindow();
</script></body></html>'''


# A compact readable 3x5 raster font for exported static annotations.
_FONT = dict(zip('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.-:/ ', [
'111101101101111','010110010010111','111001111100111','111001111001111','101101111001001','111100111001111','111100111101111','111001010010010','111101111101111','111101111001111',
'010101111101101','110101110101110','111100100100111','110101101101110','111100110100111','111100110100100','111100101101111','101101111101101','111010010010111','001001001101111','101101110101101','100100100100111','101111111101101','101111111111101','111101101101111','111101111100100','111101101111001','110101110101101','111100111001111','111010010010010','101101101101111','101101101101010','101101111111101','101101010101101','101101010010010','111001010100111','000000000000010','000000111000000','000010000010000','001001010100100','000000000000000']))


class _Raster:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.data = bytearray([255]) * (width * height * 3)

    def pixel(self, x, y, color):
        x, y = int(x), int(y)
        if 0 <= x < self.width and 0 <= y < self.height:
            k = (y * self.width + x) * 3
            self.data[k:k+3] = bytes(color)

    def rect(self, x0, y0, x1, y1, color):
        for y in range(max(0, int(y0)), min(self.height, int(y1)+1)):
            a, b = max(0, int(x0)), min(self.width, int(x1)+1)
            if a < b:
                k = (y * self.width + a) * 3
                self.data[k:k+(b-a)*3] = bytes(color) * (b-a)

    def line(self, a, b, color):
        n = max(1, int(max(abs(a[0]-b[0]), abs(a[1]-b[1]))))
        for i in range(n+1):
            self.pixel(a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n, color)

    def circle(self, x, y, radius, color, filled=True):
        r = max(2, radius)
        for py in range(max(0, int(y-r-1)), min(self.height, int(y+r+2))):
            for px in range(max(0, int(x-r-1)), min(self.width, int(x+r+2))):
                d = math.hypot(px-x, py-y)
                if d <= r and (filled or d >= r-1.5):
                    self.pixel(px, py, color)

    def text(self, x, y, text, color=(24, 50, 71), size=2):
        for char in str(text).upper():
            glyph = _FONT.get(char, '111001010000010')
            for i, bit in enumerate(glyph):
                if bit == '1':
                    px, py = x+(i % 3)*size, y+(i//3)*size
                    self.rect(px, py, px+size-1, py+size-1, color)
            x += 4*size

    def png(self, metadata):
        def chunk(kind, value):
            return struct.pack('!I', len(value)) + kind + value + struct.pack('!I', zlib.crc32(kind+value) & 0xffffffff)
        scan = b''.join(b'\0'+bytes(self.data[y*self.width*3:(y+1)*self.width*3]) for y in range(self.height))
        return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', self.width, self.height, 8, 2, 0, 0, 0))
                + chunk(b'tEXt', b'FMS evidence\0'+json.dumps(metadata, ensure_ascii=True).encode('ascii'))
                + chunk(b'IDAT', zlib.compress(scan, 9)) + chunk(b'IEND', b''))


def png_snapshot(instance, trajectories, trace, report, *, timestamp=0, width=1080, height=650,
                 recorded_turn_arcs=None):
    """Return RGB PNG bytes from the exact same scene and right-continuous state."""
    I, T, tr, R = map(_raw, (instance, trajectories, trace, report))
    if not math.isfinite(timestamp) or not 0 <= timestamp <= T['horizon']:
        raise ValueError('snapshot timestamp outside trajectory horizon')
    if width < 200 or height < 150:
        raise ValueError('snapshot dimensions too small')
    image = _Raster(width, height)
    scale = min((width-100)/I['layout']['width'], (height-120)/I['layout']['height'])
    ox, oy = (width-I['layout']['width']*scale)/2, (height-I['layout']['height']*scale)/2
    def xy(p): return ox+p[0]*scale, height-oy-p[1]*scale
    state = state_at(tr, timestamp)
    colors = {'machines': (83,107,126), 'arms': (185,138,77), 'buffers': (97,164,139),
              'docks': (114,138,156), 'parking_slots': (133,170,185)}
    border = (200,210,220)
    corners = [xy([0,0]),xy([I['layout']['width'],0]),xy([I['layout']['width'],I['layout']['height']]),xy([0,I['layout']['height']])]
    for a,b in zip(corners,corners[1:]+corners[:1]): image.line(a,b,border)
    for obstacle in I['obstacles']:
        x0,y0 = xy([obstacle['minimum'][0],obstacle['maximum'][1]])
        x1,y1 = xy([obstacle['maximum'][0],obstacle['minimum'][1]])
        image.rect(x0,y0,x1,y1,(165,175,184));image.text(x0,y0-13,obstacle['id'])
    for group,color in colors.items():
        for body in I[group]:
            x,y = xy(body['position']); r = body['radius']*scale
            body_color = (213,161,92) if group=='machines' and state['machines'].get(body['id']) else color
            image.circle(x,y,r,body_color,group not in {'docks','parking_slots'})
            image.text(x-len(body['id'])*4,y-r-14,body['id'])
    poses = {}
    for vehicle in I['vehicles']:
        pose = pose_at(T,vehicle,timestamp,recorded_turn_arcs=recorded_turn_arcs);poses[vehicle['id']] = pose
        if not pose['known']: continue
        x,y = xy(pose['position']);r=vehicle['profile']['radius']*scale
        image.circle(x,y,(vehicle['profile']['radius']+vehicle['profile']['margin'])*scale,(115,165,200),False)
        image.circle(x,y,r,(36,109,164))
        if pose['yaw'] is not None:
            image.line((x,y),(x+math.cos(pose['yaw'])*r,y-math.sin(pose['yaw'])*r),(255,255,255))
        image.text(x-len(vehicle['id'])*4,y+r+5,vehicle['id']+' '+pose['type'])
    for jid,piece in state['pieces'].items():
        location=piece.get('location',{});kind=location.get('kind');position=None
        if kind in {'source','sink'}: position=I['layout'][kind]
        elif kind=='vehicle': position=poses.get(location.get('id'),{}).get('position')
        elif kind=='transfer':
            action=state.get('active',{}).get(location.get('id'),{})
            arm_ref=next((r['id'] for r in action.get('resources',[]) if r['kind']=='arm'),None)
            arm=next((a for a in I['arms'] if a['id']==arm_ref),None)
            if arm: position=arm['position']
        else:
            body=next((b for g in ('machines','arms','buffers') for b in I[g] if b['id']==location.get('id')),None)
            if body: position=body['position']
        if position is not None:
            x,y=xy(position);image.rect(x-4,y-4,x+4,y+4,(232,180,59))
    for diagnostic in R.get('diagnostics',[]):
        if not isinstance(diagnostic, dict):
            continue
        when=diagnostic.get('timestamp',diagnostic.get('time',diagnostic.get('closest_time')))
        if when is not None and abs(timestamp-when)>=.25:continue
        ids=[diagnostic.get('vehicle_id'),diagnostic.get('other_vehicle_id'),diagnostic.get('resource_id'),*diagnostic.get('vehicle_ids',[])]
        for vid in ids:
            pose=poses.get(vid)
            if pose and pose['known']:
                x,y=xy(pose['position']);image.circle(x,y,15,(201,59,59),False)
    image.text(15,12,'FMS SPATIAL REPLAY - T '+format(timestamp,'.2f')+' TICKS')
    message='VALIDATED SIMULATION' if R.get('executable') else 'NOT EXECUTABLE - '+R.get('status','TEMPORAL RELAXATION')
    image.text(15,height-22,message,(38,116,86) if R.get('executable') else (201,59,59))
    metadata=dict(timestamp=timestamp,instance_hash=T.get('instance_hash'),code_snapshot=T.get('code_snapshot'),
                  plan_hash=T.get('plan_hash'),trace_hash=T.get('trace_hash'),executable=bool(R.get('executable')))
    return image.png(metadata)


def export_spatial(instance, trajectories, trace, report, out, *, timestamp=0, terminal_poses=None,
                   observed_intervals=(), recorded_turn_arcs=None):
    """Export local HTML, real PNG and event-derived Gantt with evidence intact."""
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    paths=dict(html=out/'animation.html',png=out/'snapshot.png',gantt=out/'gantt.svg')
    data = _visual_data(instance, trajectories, trace, report, terminal_poses, observed_intervals,
                        recorded_turn_arcs)
    chart = _chart(data, data['render']['window']['visual_end'])
    paths['html'].write_text(_page(data, chart),encoding='utf-8')
    display_trajectories = dict(data['trajectories'],
        segments=[*data['trajectories']['segments'], *observed_intervals])
    paths['png'].write_bytes(png_snapshot(instance,display_trajectories,trace,report,timestamp=timestamp,
                                          recorded_turn_arcs=recorded_turn_arcs))
    paths['gantt'].write_text(chart,encoding='utf-8')
    return {key:str(path) for key,path in paths.items()}
