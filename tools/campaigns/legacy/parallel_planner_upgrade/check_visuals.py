"""Verify exported witness pages in the locally installed offline browser."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path

ROOT=Path(__file__).absolute().parents[2]
os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.venv-browser/browsers')

from playwright.sync_api import sync_playwright


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_page(context, name, folder, output):
    p=folder/'animation.html'
    provenance=json.loads((folder/'visual_provenance.json').read_text())
    source=Path(provenance['bundle_path'])
    assert digest(source)==provenance['bundle_sha256']
    assert digest(p)==provenance['files']['animation.html']
    bundle=json.loads(source.read_text())
    page=context.new_page()
    errors=[]
    remote=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('request',lambda request:remote.append(request.url) if request.url.startswith(('http:','https:')) else None)
    page.goto(p.as_uri())
    assert 'SPATIOTEMPORAL_VALIDATED' in page.locator('#status').inner_text()
    timeline=bundle['trajectories']['segments']
    witnesses=provenance['witnesses']
    for category, witness in witnesses.items():
        page.locator(f'[data-witness="{category}"]').click()
        assert page.locator('#clock').inner_text().startswith(f"{witness['tick']:.2f} ticks")
    if not witnesses:
        segment=next(s for s in timeline if s['type']=='MOVE' and s['loaded'])
        tick=(segment['start']+segment['end'])/2
        page.evaluate('(tick)=>setTime(tick)',tick)
    else:
        category=next(iter(witnesses))
        page.locator(f'[data-witness="{category}"]').click()
        tick=witnesses[category]['tick']
    shown=json.loads(page.locator('#state').inner_text())['vehicles']
    for vehicle in bundle['instance']['vehicles']:
        vid=vehicle['id']
        seg=next(s for s in timeline if s['vehicle_id']==vid and s['start']<=tick<s['end'])
        f=(tick-seg['start'])/(seg['end']-seg['start'])
        expected=[a+f*(b-a) for a,b in zip(seg['start_position'],seg['end_position'])]
        assert all(abs(a-b)<1e-8 for a,b in zip(expected,shown[vid]['pose']['position']))
    actual_segments=page.locator('table tr').count()-1
    assert actual_segments==sum(s['type'] in {'MOVE','EMPTY_MOVE','TURN'} for s in timeline)
    page.locator('#path-vehicle').select_option(bundle['instance']['vehicles'][0]['id'])
    page.locator('#draw-paths').uncheck()
    page.locator('#draw-paths').check()
    page.locator('#path-vehicle').select_option('')
    page.screenshot(path=output/(name+'_witness.png'))
    page.locator('#play').click()
    page.wait_for_timeout(120)
    page.locator('#play').click()
    paused=page.locator('#clock').inner_text()
    page.wait_for_timeout(100)
    assert page.locator('#clock').inner_text()==paused
    page.evaluate('(tick)=>setTime(tick)',bundle['trajectories']['horizon'])
    for job in bundle['instance']['jobs']:
        page.locator('#piece').select_option(job['id'])
        assert json.loads(page.locator('#pieceState').inner_text())['location']['kind']=='sink'
    page.set_viewport_size({'width':760,'height':1000})
    assert page.locator('#play').is_visible()
    page.screenshot(path=output/(name+'_narrow.png'))
    assert not errors and not remote
    page.close()
    return dict(name=name,visual_sha256=digest(p),tested_tick=tick,witnesses=list(witnesses),
                segment_rows=actual_segments,errors=errors,remote_requests=remote,
                images={mode:digest(output/(name+'_'+mode+'.png')) for mode in ('witness','narrow')})


def check_turn(context, name, case, record, output):
    path=case/'cli'/'animation.html'
    page=context.new_page()
    errors=[]
    remote=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('request',lambda request:remote.append(request.url) if request.url.startswith(('http:','https:')) else None)
    page.goto(path.as_uri())
    assert 'SPATIOTEMPORAL_VALIDATED' in page.locator('#status').inner_text()
    data=json.loads(page.locator('#fms-data').text_content())
    turn=next(seg for seg in data['trajectories']['segments'] if seg['type']=='TURN'
              and seg['start']<record['tick']<seg['end'])
    origin=(math.cos(turn['start_yaw']),math.sin(turn['start_yaw']))
    target=(math.cos(turn['end_yaw']),math.sin(turn['end_yaw']))
    arc=math.atan2(origin[0]*target[1]-origin[1]*target[0],
                   origin[0]*target[0]+origin[1]*target[1])
    samples=[]
    for tick in (turn['start'],record['tick'],turn['end']):
        page.evaluate('(tick)=>setTime(tick)',tick)
        pose=json.loads(page.locator('#state').inner_text())['vehicles'][turn['vehicle_id']]['pose']
        assert pose['position']==turn['start_position']
        assert isinstance(pose['yaw'],(int,float)) and math.isfinite(pose['yaw'])
        f=(tick-turn['start'])/(turn['end']-turn['start'])
        c,s=math.cos(f*arc),math.sin(f*arc)
        expected=(origin[0]*c-origin[1]*s,origin[0]*s+origin[1]*c)
        if 'expected_samples' in record:
            reference=record['expected_samples'][str(float(tick))]
            expected=(math.cos(reference),math.sin(reference))
        error=math.hypot(math.cos(pose['yaw'])-expected[0],math.sin(pose['yaw'])-expected[1])
        assert error<1e-12, (name,tick,pose,error)
        samples.append(dict(tick=tick,yaw=pose['yaw'],chord_error=error))
    page.evaluate('(tick)=>setTime(tick)',record['tick'])
    image=output/f'{name}_turn.png'
    page.screenshot(path=image)
    page.close()
    assert not errors and not remote
    return dict(name=name,visual_sha256=digest(path),image_sha256=digest(image),
                samples=samples,errors=errors,remote_requests=remote)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--visuals',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--regressions',type=Path,action='append',default=[])
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        context=browser.new_context(offline=True,viewport={'width':1440,'height':1020})
        rows=[check_page(context,folder.name,folder,args.out) for folder in sorted(args.visuals.iterdir())
              if (folder/'animation.html').is_file()]
        assert rows
        result=dict(browser=browser.version,cases=rows,passed=True)
        if args.regressions:
            result['turn_regressions']=[
                check_turn(context,name,directory/name,record,args.out)
                for directory in args.regressions
                for name,record in json.loads((directory/'summary.json').read_text())['visuals'].items()
            ]
        context.close()
        browser.close()
    (args.out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__=='__main__':
    main()
