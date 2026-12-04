import os
from pathlib import Path
ROOT=Path('/home/isecapstone/fms_project');BASE=ROOT/'artifacts/concurrency_detour_audit/implementer'
os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(ROOT/'.venv-browser/browsers')
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(headless=True)
 page=b.new_page(viewport={'width':1400,'height':1000},offline=True)
 for name in ['parallel_all_original','static_differential_detour']:
  page.goto((BASE/'visuals'/f'{name}_witness_gantt.svg').as_uri())
  page.locator('svg').screenshot(path=str(BASE/'browser'/f'{name}_gantt.png'))
 b.close()
