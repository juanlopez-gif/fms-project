"""Check recorded first pickup poses with the existing offline Chromium."""

import json
from math import dist, isclose, pi
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parent
PILOT = ROOT.parent / 'pilot'


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(args=['--disable-background-networking', '--no-first-run'])
    context = browser.new_context(offline=True)
    records = {'chromium': browser.version, 'cases': {}}
    for name, expectations in {
        'one': [('Alvik0', 9.5, [2, 1], 'TURN', pi / 4), ('Alvik0', 11, [2, 2], 'EMPTY_MOVE', pi / 2),
                ('Alvik0', 12, [2, 3], 'SERVICE', pi / 2)],
        'reactive': [('Alvik0', 11, [2, 1], 'WAIT', 0), ('Alvik0', 12.5, [2, 1], 'TURN', pi / 4),
                     ('Alvik0', 14, [2, 2], 'EMPTY_MOVE', pi / 2), ('Alvik0', 15, [2, 3], 'SERVICE', pi / 2)],
        'two': [('Alvik1', 6, [2, 3], 'WAIT', None), ('Alvik1', 12, [2, 3], 'SERVICE', None)],
    }.items():
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto((PILOT / name / 'animation.html').as_uri())
        assert 'simulated plan validated' in page.locator('#status').text_content()
        rows = []
        for vehicle, tick, expected_position, kind, angle in expectations:
            page.locator('#time').evaluate('(el, tick) => { el.value = tick; el.dispatchEvent(new Event("input")) }', tick)
            clock = page.locator('#clock').text_content()
            assert clock == f'{tick:.2f} ticks / {tick:.2f} s'
            pose = json.loads(page.locator('#state').text_content())['vehicles'][vehicle]['pose']
            assert pose['type'] == kind and dist(pose['position'], expected_position) <= 1e-8
            if angle is not None:
                assert isclose(pose['yaw'], angle, abs_tol=1e-8)
            rows.append({'vehicle': vehicle, 'tick': tick, 'position': pose['position'],
                         'yaw': pose['yaw'], 'segment': pose['type']})
        assert not errors
        records['cases'][name] = rows
        page.close()
    context.close()
    browser.close()
(ROOT / 'browser.json').write_text(json.dumps(records, indent=2) + '\n')
