"""Independent Chromium checks for V4 player, Gantt and exported evidence."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
import json
from math import isclose
from pathlib import Path
import xml.etree.ElementTree as ET

from playwright.sync_api import sync_playwright


HERE = Path(__file__).resolve().parent
OUTPUT = HERE/'views'
SVG = '{http://www.w3.org/2000/svg}'


def read(path):
    return json.loads(path.read_text())


def tick(page):
    return float(page.locator('#time').input_value())


def seek(page, value):
    page.locator('#time').evaluate("(el, t) => {el.value = t; el.dispatchEvent(new Event('input'));}", value)
    assert tick(page) == value


def trigger(page, identity):
    page.locator('#'+identity).evaluate("(el) => el.click()")


def send_change(page, identity, value):
    page.locator('#'+identity).evaluate("(el, value) => { el.value = value; el.dispatchEvent(new Event('change')); }", value)


def dashboard(page):
    installed = page.locator('#clock').inner_text()
    return installed


def bars_match(svg, bundle, visual):
    root = ET.fromstring(svg)
    assert float(root.attrib['data-end-tick']) == visual
    bars = [row for row in root.iter(SVG+'rect') if 'data-resource' in row.attrib]
    found = set()
    for row in bars:
        start, stop = (float(row.attrib[k]) for k in ('data-start-tick', 'data-end-tick'))
        assert 0 <= start <= stop <= visual
        if visual:
            assert isclose(float(row.attrib['x']), 250+800*start/visual, abs_tol=0.001)
            assert isclose(float(row.attrib['width']), max(1, 800*(stop-start)/visual), abs_tol=0.001)
        title = row.findtext(SVG+'title').split(' [', 1)[0]
        found.add((row.attrib['data-resource'], start, stop, title))
    segments = bundle['trajectories']['segments']
    for row in segments:
        start, stop = row['start'], min(row['end'], visual)
        if start < visual or start == row['end'] == visual:
            assert (f"vehicle:{row['vehicle_id']}", start, stop, row['type']) in found
    for event in bundle['trace']['events']:
        action = event['action']
        if event['type']=='END' and action['type']=='PROCESS' and action['start'] < visual:
            assert ('machine:'+action['machine_id'], action['start'], min(action['end'], visual), 'PROCESS') in found
    return len(bars), sum(row[-1] == 'WAIT' for row in found)


def sample_state(page, bundle, visual, inspect):
    trace, segments = bundle['trace'], bundle['trajectories']['segments']
    # A fractional tick checks pose interpolation, while the inspector follows
    # the last completed event state.  Dock and parked poses are also sampled.
    frames = [trace['initial_state'], *trace['snapshots']]
    samples = [0, visual]
    if visual:
        samples.extend([visual*0.171875, min(visual, 1)])
    if inspect:
        samples.extend([e['timestamp'] for e in trace['events'] if e['action'].get('job_id') == inspect][:5])
        send_change(page, 'piece', inspect)
    pose_count = 0
    for mark in sorted(set(t for t in samples if t <= visual)):
        seek(page, mark)
        state = [f for f in frames if f['timestamp'] <= mark][-1]
        screen = json.loads(page.locator('#state').inner_text())
        if inspect:
            assert json.loads(page.locator('#pieceState').inner_text()) == state['pieces'][inspect]
        assert screen['machines'] == state['machines'] and screen['buffers'] == state['buffers']
        for ident, info in screen['vehicles'].items():
            paths = [s for s in segments if s['vehicle_id'] == ident]
            live = next((s for s in paths if s['start'] <= mark < s['end']), None)
            if live is None:
                live = next((s for s in reversed(paths) if s['end'] == mark), None)
            if live is None or not isinstance(info['pose'], dict):
                continue  # The interrupted receipt may have no visible motion.
            a, b = live['start_position'], live['end_position']
            alpha = (mark-live['start'])/(live['end']-live['start']) if live['end'] != live['start'] else 1
            xy = [x*(1-alpha)+y*alpha for x, y in zip(a, b)]
            assert all(isclose(x, y, abs_tol=1e-8) for x, y in zip(info['pose']['position'], xy))
            pose_count += 1
    return pose_count


def run_case(browser, name, case):
    page = browser.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.clock.install(time=datetime(2026, 12, 2, tzinfo=timezone.utc))
    page.goto((OUTPUT/name/'animation.html').as_uri())
    info = case['expected']
    limit = info['visual_end']
    seconds_per_tick = case['unit']
    bundle = page.locator('#fms-data').evaluate('(el) => JSON.parse(el.textContent)')
    assert bundle['instance']['time_unit']['seconds_per_tick'] == seconds_per_tick
    assert float(page.locator('#time').get_attribute('max')) == limit
    assert bundle['trace']['status'] == info['status']
    source = read(Path(case['input']))
    original = source.get('receipt', {}).get('bundle', source)
    if info['complete']:
        assert all(bundle[k] == original[k] for k in ('trace', 'report', 'trajectories'))
    else:
        receipt = source['receipt']
        assert bundle['trace'] == receipt['actual_trace']
        assert bundle['trajectories']['segments'] == [*receipt['checkpoint']['paths'], *receipt['checkpoint']['pending_segments']]
    state = bundle['render']['window']
    assert all(state[k] == info[k] for k in ('makespan', 'operational_end', 'visual_end', 'complete'))
    assert state['horizon'] == case['horizon']
    assert f"Horizonte de validación {case['horizon']} ticks" in page.locator('#window-summary').inner_text()
    assert f"Ventana visual 0–{limit:g} ticks" in page.locator('#window-summary').inner_text()
    raw_svg = (OUTPUT/name/'gantt.svg').read_text()
    exported_bars, waits = bars_match(raw_svg, bundle, limit)
    html_bars, _ = bars_match(page.locator('#gantt-useful svg').evaluate('(el) => el.outerHTML'), bundle, limit)
    assert html_bars == exported_bars
    jobs = bundle['instance']['jobs']
    ident = jobs[-1]['id'] if jobs else None
    checked_poses = sample_state(page, bundle, limit, ident)
    if info['complete']:
        assert checked_poses > 0
    if name in {'cell', 'expanded'}:
        assert any(row['type']=='WAIT' and 0 < row['start'] < row['end'] < limit
                   for row in bundle['trajectories']['segments'])
    if name == 'detour':
        moves = [s for s in bundle['trajectories']['segments'] if s['type']=='MOVE' and s['loaded']]
        waypoint = None
        for a,b in zip(moves,moves[1:]):
            if a['action_id'] != b['action_id'] or a['end'] != b['start']:
                continue
            u = [q-p for p,q in zip(a['start_position'],a['end_position'])]
            v = [q-p for p,q in zip(b['start_position'],b['end_position'])]
            if abs(u[0]*v[1]-u[1]*v[0])>1e-8:
                waypoint = dict(tick=a['end'], position=a['end_position'], vehicle=a['vehicle_id'])
                break
        assert waypoint is not None
        seek(page, waypoint['tick'])
        screen = json.loads(page.locator('#state').inner_text())
        assert screen['vehicles'][waypoint['vehicle']]['pose']['position']==waypoint['position']
    else:
        waypoint = None
    trigger(page, 'reset')
    assert tick(page) == 0 and '0.00 s reales' in page.locator('#playback-clock').inner_text()
    if limit > 0:
        trigger(page, 'tick')
        assert tick(page) == min(1, limit)
        assert dashboard(page).startswith(f"{min(1,limit):.2f} ticks / {min(1,limit)*seconds_per_tick:.2f} s simulados")
        if name == 'cell':
            seek(page, max(0, limit-1))
        observed = [
            *(e['timestamp'] for e in bundle['trace']['events']),
            *(t for s in [*bundle['trajectories']['segments'], *bundle['render']['observed_intervals']]
              for t in (s['start'], s['end'])),
            *(int((Decimal(str(j['release']))/Decimal(str(seconds_per_tick))).to_integral_value(rounding=ROUND_CEILING))
              for j in jobs),
        ]
        want = min((t for t in observed if tick(page) < t <= limit), default=limit)
        trigger(page, 'event')
        assert tick(page) == want
        trigger(page, 'reset')
        send_change(page, 'speed', '5')
        trigger(page, 'play')
        assert page.locator('#play').inner_text() == 'Pause'
        page.clock.run_for(120)
        trigger(page, 'play')
        paused = tick(page)
        assert 0.51 < paused*seconds_per_tick < 0.9, paused
        assert page.locator('#play').inner_text() == 'Play'
        page.clock.run_for(100)
        assert tick(page) == paused
        send_change(page, 'speed', '2')
        trigger(page, 'play')
        page.clock.run_for(100)
        trigger(page, 'play')
        speed_step = (tick(page)-paused)*seconds_per_tick
        assert 0.16 < speed_step < 0.38, speed_step
        seek(page, max(0, limit-0.25/seconds_per_tick))
        send_change(page, 'speed', '5')
        trigger(page, 'play')
        page.clock.run_for(200)
        assert tick(page) == limit and page.locator('#play').inner_text() == 'Play'
        end_label = page.locator('#end-status').inner_text()
        if info['complete']:
            assert end_label == 'Ejecución finalizada'
        else:
            assert info['status'] in end_label and 'Ejecución finalizada' not in end_label
    else:
        assert all(page.locator('#'+item).is_disabled() for item in ('play', 'tick', 'event', 'time'))
        assert 'TIMEOUT' in page.locator('#end-status').inner_text()
    if info['complete'] and limit < case['horizon']:
        trigger(page, 'full-horizon')
        assert page.locator('#gantt-useful').is_hidden() and page.locator('#gantt-full').is_visible()
        assert float(page.locator('#time').get_attribute('max')) == case['horizon']
        bars_match(page.locator('#gantt-full svg').evaluate('(el) => el.outerHTML'), bundle, case['horizon'])
        seek(page, case['horizon'])
        trigger(page, 'full-horizon')
        assert tick(page) == limit and page.locator('#gantt-useful').is_visible()
    else:
        assert page.locator('#horizon-option').is_hidden()
    assert not errors, errors
    if name in {'cell', 'detour', 'failure'}:
        page.screenshot(path=str(HERE/f'{name}-chromium.png'))
    page.close()
    return dict(**info, horizon=case['horizon'], seconds_per_tick=seconds_per_tick, geometry_samples=checked_poses,
                gantt_bars=exported_bars, waits_in_useful_window=waits, detour_waypoint=waypoint,
                actual_browser_controls=True, page_errors=errors)


def main():
    manifest = read(OUTPUT/'manifest.json')
    results = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        version = browser.version
        for name, case in manifest['cases'].items():
            print(name, flush=True)
            results[name] = run_case(browser, name, case)
        browser.close()
    (HERE/'chromium_results.json').write_text(json.dumps(dict(chromium=version, snapshot=manifest['snapshot'],
                                                          cases=results), indent=2)+'\n')


if __name__ == '__main__':
    main()
