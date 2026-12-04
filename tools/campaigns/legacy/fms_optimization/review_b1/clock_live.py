"""Measure wall-clock playback across an in-flight speed change."""

import json
from math import isclose
from pathlib import Path
import re

from playwright.sync_api import sync_playwright


HERE = Path(__file__).resolve().parent
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto((HERE/'views/quarter_tick/animation.html').as_uri())
    result = page.evaluate("""async () => {
        const play = document.getElementById('play');
        const speed = document.getElementById('speed');
        const setRate = rate => {speed.value = rate; speed.dispatchEvent(new Event('change'));};
        const wait = delay => new Promise(resolve => setTimeout(resolve, delay));
        setRate('5');
        const start = performance.now();
        play.click();
        await wait(180);
        const change = performance.now();
        setRate('2');
        await wait(180);
        const pause = performance.now();
        play.click();
        const paused = Number(document.getElementById('time').value);
        await wait(100);
        return {
            timing_ms: [start, change, pause],
            paused_tick: paused,
            final_tick: Number(document.getElementById('time').value),
            simulated_reading: document.getElementById('clock').textContent,
            physical_reading: document.getElementById('playback-clock').textContent,
            playing_button: play.textContent
        };
    }""")
    result['chromium'] = browser.version
    browser.close()

start, change, pause = result['timing_ms']
wall = (pause-start)/1000
sim = (5*(change-start)+2*(pause-change))/1000
assert result['playing_button']=='Play' and result['paused_tick']==result['final_tick']
assert isclose(result['paused_tick']*.25, sim, abs_tol=.03)
assert isclose(float(re.search(r'/ ([\d.]+) s simulados',result['simulated_reading']).group(1)), sim, abs_tol=.035)
assert isclose(float(result['physical_reading'].split()[0]),wall,abs_tol=.025)
result.update(seconds_per_tick=.25, expected_real_seconds=wall, expected_simulated_seconds=sim)
(HERE/'chromium_clock_live.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
