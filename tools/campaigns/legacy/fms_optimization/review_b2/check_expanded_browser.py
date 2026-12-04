"""Check only the official Expanded HTML selected for release."""
from hashlib import sha256
import json
from math import ceil
from math import isclose
from xml.etree import ElementTree

from check_browser import CHROMIUM, OUT, at, playwright_state, reported_clock, seek
from playwright.sync_api import sync_playwright

PHASE = OUT.parent
SOURCE = PHASE/'evidence/public_final_v1/public_final_v1_expanded_warm_31_portfolio'
VIEW = PHASE/'visuales_v4_final/expanded'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    receipt = read(PHASE/'receipts/render_final_v4_best.json')
    proof = read(OUT/'supplement_expand_plan_checks.json')
    assert receipt['status']=='finished' and receipt['exit_code']==0
    assert receipt['source_snapshot']==receipt['snapshot_after']==proof['source_snapshot']
    assert sha(PHASE/receipt['log'])==receipt['log_sha256']
    plan_bundle = read(SOURCE/'bundle.json')
    manifest = read(VIEW.parent/'manifest.json')
    assert manifest['renderer_snapshot']==manifest['validator_snapshot']==proof['source_snapshot']
    entry = manifest['views']['expanded']
    assert entry['bundle']==str(SOURCE/'bundle.json')
    assert sha(SOURCE/'bundle.json')==proof['bundle_sha256']==entry['bundle_sha256']
    assert all(sha(VIEW/name)==digest for name,digest in entry['files'].items())
    expected_window = proof['waits_and_parking']['operational_end']
    useful_horizon = plan_bundle['trajectories']['horizon']
    terminal = proof['waits_and_parking']['parking']
    timeline = plan_bundle['trajectories']['segments']
    last_vehicle = max(terminal,key=lambda ident:terminal[ident]['arrival'])
    final_move = next(row for row in timeline if row['vehicle_id']==last_vehicle and row['end']==expected_window)
    assert final_move['type']=='EMPTY_MOVE'
    errors, web = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=CHROMIUM, headless=True)
        page = browser.new_page(viewport={'height':910,'width':1400})
        page.set_default_timeout(7000)
        page.on('pageerror', lambda exc:errors.append(str(exc)))
        page.on('request', lambda request: web.append(request.url) if request.url.startswith(('http:','https:')) else None)
        page.goto((VIEW/'animation.html').as_uri(), wait_until='load')
        data = json.loads(page.locator('#fms-data').text_content())
        for key in ('instance','trace','trajectories','report'):
            assert data[key]==plan_bundle[key], key
        assert at(page)==0
        assert float(page.locator('#time').get_attribute('max'))==278
        assert 'Última entrega 270 ticks' in page.locator('#window-summary').inner_text()
        assert 'Fin operativo 278 ticks' in page.locator('#window-summary').inner_text()
        assert float(page.locator('#gantt-useful svg').get_attribute('data-end-tick'))==278
        svg = ElementTree.parse(VIEW/'gantt.svg').getroot()
        assert float(svg.attrib['data-end-tick'])==278
        page.locator('#tick').click()
        assert at(page)==1
        page.locator('#event').click()
        step = at(page)
        future = {event['timestamp'] for event in data['trace']['events']}
        future.update(marker for row in timeline for marker in (row['start'],row['end']))
        future.update(ceil(job["release"]/data["instance"]["time_unit"]["seconds_per_tick"]) for job in data["instance"]["jobs"])
        assert step == min(tick for tick in future if tick>1)
        page.locator('#piece').select_option(proof['last_delivered'])
        seek(page,269.5)
        assert json.loads(page.locator('#pieceState').inner_text())['location']['kind']=='transfer'
        seek(page,270)
        assert json.loads(page.locator('#pieceState').inner_text())['location']['kind']=='sink'
        mix = (final_move['start']+final_move['end'])/2
        seek(page,mix)
        midpoint = playwright_state(page)['vehicles'][last_vehicle]['pose']
        assert midpoint['type']=='EMPTY_MOVE' and midpoint['action_id']==final_move['action_id']
        assert all(isclose(p,(x+y)/2,abs_tol=1e-9) for p,x,y in zip(midpoint['position'],final_move['start_position'],final_move['end_position']))
        seek(page,277)
        page.locator('#speed').select_option('5')
        page.locator('#play').click()
        page.wait_for_function('document.querySelector("#time").value === "278" && document.querySelector("#play").textContent === "Play"', timeout=3500)
        assert at(page)==278 and page.locator('#end-status').inner_text()=='Ejecución finalizada'
        simulated_clock = reported_clock(page, 278, 1)
        states = playwright_state(page)['vehicles']
        for vehicle, park in terminal.items():
            assert states[vehicle]['pose']['position']==park['position'] and states[vehicle]['cargo'] is None
        bars = page.locator(f'#gantt-useful rect[data-resource="vehicle:{last_vehicle}"]').evaluate_all(
            'rows => rows.map(x => [Number(x.dataset.startTick), Number(x.dataset.endTick), x.querySelector("title").textContent])')
        assert any(start==final_move['start'] and end==278 and label.startswith('EMPTY_MOVE') for start,end,label in bars)
        assert all(end<=278 for _,end,_ in bars)
        page.locator('#full-horizon').check()
        assert page.locator('#gantt-full svg').is_visible() and float(page.locator('#time').get_attribute('max'))==useful_horizon==2000
        full_bars = page.locator(f'#gantt-full rect[data-resource="vehicle:{last_vehicle}"]').evaluate_all(
            'rows => rows.map(x => [Number(x.dataset.startTick), Number(x.dataset.endTick), x.querySelector("title").textContent])')
        assert any(start==278 and end==2000 and label.startswith('WAIT') for start,end,label in full_bars)
        seek(page,2000)
        assert playwright_state(page)['vehicles'][last_vehicle]['pose']['position']==terminal[last_vehicle]['position']
        page.locator('#full-horizon').uncheck()
        assert at(page)==278 and page.locator('#gantt-useful svg').is_visible()
        assert not errors and not web, (errors,web)
        screenshot = OUT/'supplement_expand_chromium.png'
        page.screenshot(path=screenshot, animations='disabled')
        output = dict(chromium=browser.version, viewport=[1400,910], render_receipt='render_final_v4_best',
                      html_sha256=sha(VIEW/'animation.html'), gantt_sha256=sha(VIEW/'gantt.svg'),
                      screenshot_sha256=sha(screenshot), useful_end=278, full_horizon=2000,
                      last_return_vehicle=last_vehicle, last_return_segment=final_move,
                      mid_return=[mix,midpoint['position']], auto_stopped=True, clock=simulated_clock,
                      standalone_matches=True, page_errors=errors, network_requests=web)
        (OUT/'supplement_expand_browser_checks.json').write_text(json.dumps(output,indent=2)+'\n')
        browser.close()
    print('Chromium confirms delivery at 270, last parking and automatic stop at 278, full horizon 2000.',flush=True)


if __name__ == '__main__':
    main()
