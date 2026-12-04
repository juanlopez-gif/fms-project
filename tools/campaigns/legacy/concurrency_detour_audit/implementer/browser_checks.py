import json,hashlib,os,time,math
from pathlib import Path
ROOT=Path('/home/isecapstone/fms_project');BASE=Path(os.environ.get('FMS_AUDIT_OUTPUT_ROOT',str(ROOT/'artifacts/concurrency_detour_audit/implementer'))).absolute();os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.venv-browser/browsers')
from playwright.sync_api import sync_playwright
provenance=json.loads((BASE/'visuals/provenance.json').read_text());out=BASE/'browser';out.mkdir(exist_ok=False);reports=[]
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True)
 for name,row in provenance.items():
  data=json.loads((ROOT/row['bundle']).read_text());context=browser.new_context(viewport={'width':1380,'height':1080},offline=True);page=context.new_page();errors=[];network=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:network.append(r.url) if r.url.startswith(('http:','https:')) else None)
  path=BASE/'visuals'/(name+'.html');page.goto(path.as_uri());page.locator('#scene').wait_for();assert 'SPATIOTEMPORAL_VALIDATED' in page.locator('#status').inner_text()
  target=row['witness_time']
  page.locator('#time').evaluate('(el,t)=>{el.value=t;el.dispatchEvent(new Event("input"))}',target);shown=json.loads(page.locator('#state').inner_text());poses={}
  for v in data['instance']['vehicles']:
   seg=next(s for s in data['trajectories']['segments'] if s['vehicle_id']==v['id'] and s['start']<=target<s['end']);f=(target-seg['start'])/(seg['end']-seg['start']);pos=[a+f*(b-a)for a,b in zip(seg['start_position'],seg['end_position'])];actual=shown['vehicles'][v['id']]['pose']['position'];assert all(abs(a-b)<1e-8 for a,b in zip(pos,actual));poses[v['id']]=dict(expected=pos,actual=actual,type=seg['type'])
  expected_rows=sum(s['type'] in {'MOVE','EMPTY_MOVE','TURN'} for s in data['trajectories']['segments']);assert page.locator('table tr').count()==expected_rows+1
  page.screenshot(path=str(out/(name+'.png')));page.locator('#play').click();page.wait_for_timeout(180);page.locator('#play').click();clock=page.locator('#clock').inner_text();page.wait_for_timeout(100);assert clock==page.locator('#clock').inner_text()
  page.locator('#time').evaluate('(el,t)=>{el.value=t;el.dispatchEvent(new Event("input"))}',data['trajectories']['horizon'])
  for job in data['instance']['jobs']:
   page.locator('#piece').select_option(job['id']);piece=json.loads(page.locator('#pieceState').inner_text());assert piece['location']['kind']=='sink'
  page.set_viewport_size({'width':760,'height':1000});page.locator('#reset').click();assert page.locator('#play').is_visible();page.screenshot(path=str(out/(name+'_narrow.png')))
  assert not errors and not network
  reports.append(dict(name=name,passed=True,html_sha=hashlib.sha256(path.read_bytes()).hexdigest(),target=target,poses=poses,waypoint_segment_table_rows=expected_rows,errors=errors,network_requests=network));context.close()
 version=browser.version;browser.close()
(out/'report.json').write_text(json.dumps(dict(browser=version,reports=reports,visual_inspection='pending actual screenshot review'),indent=2)+'\n');print(json.dumps(reports))
