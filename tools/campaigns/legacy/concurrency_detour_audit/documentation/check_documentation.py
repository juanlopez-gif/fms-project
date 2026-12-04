from pathlib import Path
from html.parser import HTMLParser
import json,os,hashlib
D=Path(__file__).resolve().parent
class Links(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.ids=set()
 def handle_starttag(self,t,a):
  q=dict(a)
  if 'href'in q:self.links.append(q['href'])
  if 'id'in q:self.ids.add(q['id'])
checked=[];bad=[]
for f in D.glob('*.html'):
 p=Links();p.feed(f.read_text())
 for h in p.links:
  file,_,fragment=h.partition('#'); target=(f.parent/file).resolve() if file else f
  ok=target.exists()
  if fragment:
   tp=Links();tp.feed(target.read_text());ok=ok and fragment in tp.ids
  checked.append({'from':f.name,'href':h,'exists':ok})
  if not ok:bad.append(checked[-1])
assert not bad,bad
os.environ['PLAYWRIGHT_BROWSERS_PATH']='/home/isecapstone/fms_project/.venv-browser/browsers'
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1440,'height':1080},offline=True);errors=[];requests=[]
 page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url) if r.url.startswith(('http:','https:')) else None)
 page.goto((D/'report.html').as_uri());page.screenshot(path=str(D/'report_top.png'))
 page.locator('#testigos').scroll_into_view_if_needed();page.screenshot(path=str(D/'report_witnesses.png'))
 page.locator('#visuales').scroll_into_view_if_needed();page.screenshot(path=str(D/'report_visuals.png'))
 print('Title:',page.title(),'headings:',page.locator('h2').count(),'horizontal body overflow:',page.evaluate('document.body.scrollWidth>innerWidth'))
 assert not errors and not requests
 b.close()
(D/'link_and_render_checks.json').write_text(json.dumps({'local_links_checked':len(checked),'broken':bad,'browser_errors':errors,'external_requests':requests,'screenshots':['report_top.png','report_witnesses.png','report_visuals.png'],'checks':checked},ensure_ascii=False,indent=2)+'\n')
print('Links OK',len(checked))
