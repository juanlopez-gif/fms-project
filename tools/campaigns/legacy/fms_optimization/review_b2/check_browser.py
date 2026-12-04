"""Run real Chromium against four artifacts re-exported by the frozen candidate."""
from hashlib import sha256
import json
from math import ceil, isclose
from pathlib import Path
import time
from xml.etree import ElementTree

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
CHROMIUM = Path.home()/'.cache/ms-playwright/chromium-1193/chrome-linux/chrome'


def dump(raw):
    return json.loads(raw)


def at(page):
    return float(page.locator('#time').input_value())


def seek(page, tick):
    page.locator('#time').evaluate('(item, tick) => { item.value = tick; item.dispatchEvent(new Event("input", {bubbles: true})); }', tick)
    assert isclose(at(page), tick, abs_tol=1e-8)


def playwright_state(page):
    return dump(page.locator('#state').inner_text())


def reported_clock(page, tick, unit):
    text = page.locator('#clock').inner_text()
    first, second = text.split(' ticks / ')
    assert isclose(float(first), tick, abs_tol=.00501), (text, tick)
    assert isclose(float(second.removesuffix(' s simulados')), tick*unit, abs_tol=.00501), (text, tick, unit)
    return text


def live_playback(page, unit, limit):
    timings = []
    for rate in (1, 5):
        page.locator('#reset').click()
        page.locator('#speed').select_option(str(rate))
        started = time.monotonic()
        page.locator('#play').click()
        page.wait_for_function('rate => Number(document.querySelector("#time").value) >= 1.2 * rate', arg=rate, timeout=3000)
        page.locator('#play').click()
        elapsed = time.monotonic() - started
        stopped_tick = at(page)
        clock = float(page.locator('#playback-clock').inner_text().split()[0])
        assert 0.2 < elapsed < 2 and 0.2 < clock < 1.8, (elapsed, clock)
        assert abs(clock - stopped_tick*unit/rate) <= 0.0051
        assert page.locator('#play').inner_text() == 'Play'
        page.wait_for_timeout(120)
        assert at(page) == stopped_tick
        timings.append(dict(rate=rate, real_wall=elapsed, display_playback_seconds=clock, ticks=stopped_tick))
    page.locator('#reset').click()
    seek(page, limit-3)
    page.locator('#play').click()
    page.wait_for_function('limit => Number(document.querySelector("#time").value) === limit && document.querySelector("#play").textContent === "Play"', arg=limit, timeout=3500)
    assert 'Ejecución finalizada' == page.locator('#end-status').inner_text()
    assert at(page) == limit
    assert reported_clock(page, limit, unit)
    return timings


def active_end(raw):
    trace = raw['trace']
    events = [event['action'] for event in trace['events'] if event['type']=='END']
    deliveries = [event for event in events if event['type']=='D_sink']
    assert sorted(row['job_id'] for row in deliveries) == sorted(job['id'] for job in raw['instance']['jobs'])
    makespan = max(row['end'] for row in deliveries)
    physical = raw['trajectories']['segments']
    action_ids = {row['action_id'] for row in physical}
    active_actions = [row['end'] for row in events if row['type'] not in {'WAIT','MOVE','EMPTY_MOVE'}
                      or row['type'] in {'MOVE','EMPTY_MOVE'} and row['id'] not in action_ids]
    return makespan, max([makespan, *active_actions, *(row['end'] for row in physical if row['type'] != 'WAIT')])


def state_at(trace, tick):
    recorded = [trace['initial_state'], *trace['snapshots']]
    return [row for row in recorded if row['timestamp'] <= tick][-1]


def seek_bar(page, proof, limit):
    segments = proof['trajectories']['segments']
    move = next(row for row in segments if row['type'] == 'MOVE' and row['start'] < row['end'] <= limit)
    exact = (move['start']+move['end'])/2
    seek(page, exact)
    expected = [(p+q)/2 for p,q in zip(move['start_position'],move['end_position'])]
    displayed = playwright_state(page)['vehicles'][move['vehicle_id']]['pose']
    assert displayed['action_id'] == move['action_id']
    assert all(isclose(x, y, abs_tol=1e-9) for x,y in zip(displayed['position'], expected))
    selector = (f'#gantt-useful [data-resource="vehicle:{move["vehicle_id"]}"]'
                f'[data-start-tick="{move["start"]:g}"][data-end-tick="{move["end"]:g}"]')
    rows = page.locator('#gantt-useful rect[data-resource]').evaluate_all('rows => rows.map(x => [x.dataset.resource, Number(x.dataset.startTick), Number(x.dataset.endTick), x.querySelector("title").textContent])')
    assert any(resource == f'vehicle:{move["vehicle_id"]}' and start == move['start'] and end == move['end']
               and label.startswith('MOVE ') for resource,start,end,label in rows), (selector, displayed)
    return len(rows), dict(id=move['action_id'], tick=exact, position=displayed['position'], vehicle=move['vehicle_id'])


def run_case(browser, case):
    directory = OUT/'views'/case
    proof = dump((directory/'expected.json').read_text())
    successful = proof['report']['executable'] and proof['trace']['status']=='COMPLETED'
    trace, trajectories, instance = (proof[key] for key in ('trace','trajectories','instance'))
    last_state = max(row['timestamp'] for row in [trace['initial_state'], *trace['snapshots']])
    horizon = trajectories['horizon']
    unit = instance['time_unit']['seconds_per_tick']
    makespan, operating_end = active_end(proof) if successful else (None,None)
    limit = min(horizon, last_state, operating_end if successful else horizon)
    page = browser.new_page(viewport={'height': 850, 'width': 1280})
    page.set_default_timeout(4000)
    errors, remote = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: remote.append(request.url) if request.url.startswith(('https:', 'http:')) else None)
    page.goto((directory/'animation.html').as_uri(), wait_until='load')
    browser_payload = dump(page.locator('#fms-data').text_content())
    for field in ('instance','trajectories','trace','report'):
        assert browser_payload[field] == proof[field], (case, field)
    assert browser_payload['render']['observed_intervals'] == proof['observed_intervals']
    assert browser_payload['render']['terminal_poses'] == proof['terminal_poses']
    assert at(page)==0 and float(page.locator('#time').get_attribute('max')) == limit
    assert float(page.locator('#gantt-useful svg').get_attribute('data-end-tick')) == limit
    standalone = ElementTree.parse(directory/'gantt.svg').getroot()
    assert float(standalone.attrib['data-end-tick']) == limit
    if limit:
        page.locator('#tick').click()
        assert at(page)==min(limit,1)
        clock = reported_clock(page, min(limit,1), unit)
        interesting = {row['timestamp'] for row in trace['events']}
        interesting.update(ceil(job.get('release',0)/unit) for job in instance['jobs'])
        interesting.update(t for row in [*trajectories['segments'], *proof['observed_intervals']] for t in (row['start'],row['end']))
        next_event = min([tick for tick in interesting if 1 < tick <= limit] + [limit])
        page.locator('#event').click()
        assert at(page)==next_event
    else:
        clock = reported_clock(page, 0, unit)
        assert all(page.locator('#'+ident).is_disabled() for ident in ('play','time','tick','event'))
    evidence = dict(case=case, trace_status=trace['status'], last_state=last_state, limit=limit,
                    makespan=makespan, operating_end=operating_end, horizon=horizon, unit=unit, clock=clock)
    if successful:
        assert 'SPATIOTEMPORAL_VALIDATED' in page.locator('#status').inner_text()
        bars, interpolation = seek_bar(page, proof, limit)
        evidence.update(bars=bars, interpolation=interpolation)
        delivery = max((e['action'] for e in trace['events'] if e['type']=='END' and e['action']['type']=='D_sink'),
                       key=lambda action: action['end'])
        piece = delivery['job_id']
        page.locator('#piece').select_option(piece)
        seek(page, delivery['start'])
        assert dump(page.locator('#pieceState').inner_text()) == state_at(trace, delivery['start'])['pieces'][piece]
        seek(page, delivery['end'])
        assert dump(page.locator('#pieceState').inner_text())['location']['kind'] == 'sink'
        page.locator('#full-horizon').check()
        assert page.locator('#gantt-full svg').is_visible() and not page.locator('#gantt-useful svg').is_visible()
        assert float(page.locator('#time').get_attribute('max')) == horizon
        assert float(page.locator('#gantt-full svg').get_attribute('data-end-tick')) == horizon
        seek(page, horizon)
        assert playwright_state(page)['vehicles'] == {
            ident: {**state, 'pose': playwright_state(page)['vehicles'][ident]['pose']}
            for ident,state in state_at(trace,horizon)['vehicles'].items()}
        page.locator('#full-horizon').uncheck()
        assert at(page)==limit and page.locator('#gantt-useful svg').is_visible()
        if case == 'cell':
            assert makespan < operating_end
            parks = {park['id']: park['position'] for park in instance['parking_slots']}
            # At the final displayed tick every used vehicle holds its actual assigned parking.
            states = playwright_state(page)['vehicles']
            for vehicle in instance['vehicles']:
                intended = vehicle.get('terminal_parking_id')
                if intended and any(row['vehicle_id'] == vehicle['id'] and row['action_id'] for row in trajectories['segments']):
                    assert states[vehicle['id']]['pose']['position'] == parks[intended]
        else:
            assert case == 'quarter_tick' and unit == .25
            evidence['live_rates'] = live_playback(page, unit, limit)
    else:
        assert page.locator('#horizon-option').is_hidden()
        assert trace['status'] in page.locator('#status').inner_text()
        if limit:
            seek(page, limit)
            states = playwright_state(page)['vehicles']
            for ident, pose in proof['terminal_poses'].items():
                assert states[ident]['pose']['position'] == pose['position']
        assert page.locator('#end-status').inner_text().startswith('Fin del registro')
    assert not errors and not remote, (case, errors, remote)
    shot = OUT/f'chromium_{case}.png'
    page.screenshot(path=shot, animations='disabled')
    evidence['screenshot_sha256'] = sha256(shot.read_bytes()).hexdigest()
    evidence['html_sha256'] = sha256((directory/'animation.html').read_bytes()).hexdigest()
    page.close()
    return evidence


def main():
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=CHROMIUM, headless=True)
        reports = []
        for name in ('cell','quarter_tick','failure','no_activity'):
            row = run_case(browser, name)
            print(json.dumps(row), flush=True)
            reports.append(row)
        (OUT/'chromium.json').write_text(json.dumps(dict(browser=browser.version, cases=reports),indent=2)+'\n')
        browser.close()


if __name__ == '__main__':
    main()
