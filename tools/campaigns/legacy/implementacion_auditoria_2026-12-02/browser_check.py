"""Exercise the installed exporter with a local Chromium and all networking disabled."""
import json,sys,os
from pathlib import Path
from playwright.sync_api import sync_playwright
source,out=map(Path,sys.argv[1:3])
evidence=[]
with sync_playwright() as playwright:
    browser=playwright.chromium.launch(executable_path=os.getenv('FMS_CHROMIUM'))
    for width in (1440,390):
        page=browser.new_page(viewport=dict(width=width,height=900),offline=True)
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(source.resolve().as_uri())
        status=page.locator('#status').inner_text()
        def clock():return page.locator('#clock').inner_text()
        first=clock();page.locator('#tick').click();tick=clock()
        page.locator('#event').click();event=clock()
        page.locator('#reset').click();reset=clock()
        viewport=page.evaluate('document.documentElement.scrollWidth')
        if tick==first or first!=reset or errors or viewport>width or 'VALIDATED' not in status:
            raise ValueError(str((first,tick,event,reset,errors,viewport,status)))
        evidence.append(dict(width=width,document_width=viewport,first=first,tick=tick,next_event=event,reset=reset,
                             status=status,errors=errors,window=page.locator('#window-summary').inner_text()))
        page.close()
    browser.close()
out.write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n')
