"""Drive the stand-alone HTML through its visible playback controls."""

from hashlib import sha256
import json
from math import atan2, cos, dist, sin
from pathlib import Path

from playwright.sync_api import sync_playwright


OUT = Path(__file__).resolve().parent
BASE = OUT.parent
ROOT = BASE.parent.parent
BROWSER = next((ROOT / '.venv-browser/browsers').glob('chromium-*/chrome-linux64/chrome'))


def read(path):
    return json.loads(path.read_text())


def browser_state(page):
    return json.loads(page.locator('#state').inner_text())


def seek(page, tick):
    control = page.locator('#time')
    control.evaluate('(element, tick) => { element.value=tick; element.dispatchEvent(new Event("input")); }', tick)
    assert float(control.input_value()) == tick
    return browser_state(page)


def angle_close(a, b):
    return abs(atan2(sin(a - b), cos(a - b))) <= 1e-8


def vehicle(state, vid):
    return state['vehicles'][vid]


def verify_page(browser, mode, evidence):
    directory = BASE / f'alvik/product_v1_{mode}'
    animation = directory / 'animation.html'
    bundle = read(directory / 'bundle.json')
    scope = evidence['alvik'][mode]
    page = browser.new_page(viewport={'width': 1450, 'height': 950})
    errors, network = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: network.append(r.url) if r.url.startswith(('http:', 'https:')) else None)
    page.goto(animation.as_uri(), wait_until='load')
    assert 'SPATIOTEMPORAL_VALIDATED' in page.locator('#status').inner_text()
    identities = page.get_by_text('Evidence identities', exact=True)
    identities.click()
    shown_identities = json.loads(page.locator('#identity').inner_text())
    assert shown_identities == scope['product_links']
    identities.click()
    dom_payload = json.loads(page.locator('#fms-data').text_content())
    assert dom_payload['trajectories'] == bundle['trajectories'] and dom_payload['trace'] == bundle['trace']
    page.locator('#piece').select_option('J0')
    before_turn = seek(page, 10.5)
    assert vehicle(before_turn, 'Alvik0')['pose']['type'] == 'EMPTY_MOVE'
    page.locator('#event').click()
    assert float(page.locator('#time').input_value()) == 11
    turn = vehicle(seek(page, 11.5), 'Alvik0')
    service = vehicle(seek(page, 12.5), 'Alvik0')
    loaded = vehicle(seek(page, 13.5), 'Alvik0')
    turn_evidence = scope['heading_change']['empty_turn']
    expected_yaw = (turn_evidence['start_yaw'] + turn_evidence['end_yaw']) / 2
    assert turn['pose']['type'] == 'TURN' and not turn['pose']['loaded'] and turn['cargo'] is None
    assert dist(turn['pose']['position'], turn_evidence['start_position']) <= 1e-8
    assert angle_close(turn['pose']['yaw'], expected_yaw)
    assert service['pose']['type'] == 'SERVICE' and not service['pose']['loaded']
    assert service['pose']['position'] == turn['pose']['position']
    assert angle_close(service['pose']['yaw'], turn_evidence['end_yaw'])
    assert loaded['pose']['type'] == 'MOVE' and loaded['pose']['loaded'] and loaded['cargo'] == 'J0'
    assert angle_close(loaded['pose']['yaw'], turn_evidence['end_yaw'])
    terminals = {}
    parking = {p['id']: p for p in bundle['instance']['parking_slots']}
    for vid, (start, end, terminal, yaw) in scope['product']['geometry']['parking_returns'].items():
        incoming = vehicle(seek(page, end - 0.25), vid)
        assert incoming['pose']['type'] in {'EMPTY_MOVE', 'TURN'} and not incoming['pose']['loaded']
        at = vehicle(seek(page, end), vid)
        assert dist(at['pose']['position'], parking[terminal]['position']) <= 1e-8
        assert angle_close(at['pose']['yaw'], yaw)
        terminals[vid] = [start, end, at['pose']['position'], at['pose']['yaw']]
    if page.locator('#horizon-option').get_attribute('hidden') is None:
        page.locator('#full-horizon').check()
    assert float(page.locator('#time').get_attribute('max')) == 300
    last = seek(page, 300)
    for vid, (_, _, end_position, yaw) in terminals.items():
        at = vehicle(last, vid)
        assert at['cargo'] is None
        assert dist(at['pose']['position'], end_position) <= 1e-8
        assert angle_close(at['pose']['yaw'], yaw)
    assert page.locator('#end-status').inner_text() == 'Ejecución finalizada'
    seek(page, 11.5)
    screenshot = OUT / f'alvik_{mode}_empty_turn.png'
    page.screenshot(path=str(screenshot))
    assert not errors and not network
    page.close()
    return dict(shown_identities=shown_identities,
                positions={'empty_turn': turn['pose'], 'service': service['pose'], 'loaded_move': loaded['pose']},
                parking=terminals, animation_sha256=sha256(animation.read_bytes()).hexdigest(),
                screenshot=str(screenshot.relative_to(ROOT)), errors=errors, network=network)


with sync_playwright() as pw:
    checks = read(OUT / 'checks.json')
    browser = pw.chromium.launch(executable_path=BROWSER, headless=True)
    result = dict(chromium=browser.version, snapshot=checks['snapshot'],
                  cases={mode: verify_page(browser, mode, checks) for mode in ('one', 'two')})
    browser.close()
    (OUT / 'browser.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print('Browser independently renders validated empty turn, transfer and terminal poses for both Alvik maps.')
