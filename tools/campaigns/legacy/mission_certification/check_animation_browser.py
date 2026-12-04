"""Exercise the exported time controls in an offline Chromium instance."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re

from playwright.sync_api import sync_playwright


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def assert_gantt_end(page, label, end):
    chart = page.locator(label)
    assert chart.is_visible(), label
    assert re.search(rf"\b{end:g}(?:\.0+)?\s+ticks\b", chart.text_content()), (label, end)


def inspect(context, name, expected, exports, images):
    path = exports / name / "animation.html"
    page = context.new_page()
    errors, remote = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: remote.append(req.url) if req.url.startswith(("http:", "https:")) else None)
    page.goto(path.as_uri())
    page.clock.install()
    slider, play = page.locator("#time"), page.locator("#play")
    completion, full = page.locator("#end-status"), page.locator("#full-horizon")
    data = json.loads(page.locator("#fms-data").text_content())
    end = expected["visual_end"]
    assert float(slider.get_attribute("max")) == end
    assert float(slider.input_value()) == 0
    window = data["render"]["window"]
    for key in ("horizon", "makespan", "visual_end", "complete"):
        assert window[key] == expected[key], (name, key, window[key], expected[key])
    if expected["complete"]:
        assert window["operational_end"] == expected["operational_end"]
    assert_gantt_end(page, "#gantt-useful", end)
    original = json.loads(Path(expected["path"]).read_text())
    if expected["kind"] == "bundle":
        assert data["trajectories"] == original["trajectories"] and data["trace"] == original["trace"]
        assert data["report"] == original["report"]
    if not expected["complete"]:
        assert not full.is_enabled() or not full.is_visible()
        assert not window["full_horizon_available"]
        assert expected["status"] in page.locator("#status").inner_text()
    if end:
        page.locator("#event").click()
        assert 0 < float(slider.input_value()) <= end
        page.locator("#reset").click()
        page.locator("#tick").click()
        assert float(slider.input_value()) == min(1, end)
        slider.press("Home")
        assert float(slider.input_value()) == 0
        play.click()
        page.clock.run_for(600)
        reached = float(slider.input_value())
        assert 0 < reached < end, (name, reached)
        assert math.isfinite(reached)
        assert play.inner_text() in {"Pause", "Pausar"}, (name, play.inner_text())
        play.click()
        paused = float(slider.input_value())
        page.clock.run_for(200)
        assert float(slider.input_value()) == paused
        if name == "quarter_tick":
            assert 1.7 < reached < 3.4, reached
            assert re.search(r"0[.,][0-9]+\s*s", page.locator("#playback-clock").inner_text())
        slider.evaluate("(input, t) => {input.value = String(t); input.dispatchEvent(new Event('input'));}", end - 0.25)
        assert float(slider.input_value()) < end
        play.click()
        page.clock.run_for(600)
        assert float(slider.input_value()) == end and play.inner_text() in {"Play", "Reproducir"}
        page.clock.run_for(250)
        assert float(slider.input_value()) == end
    else:
        assert not play.is_enabled()
        assert float(slider.input_value()) == 0
    final = completion.inner_text()
    assert ("Ejecución finalizada" in final) == expected["complete"], (name, final)
    assert not errors and not remote
    page.screenshot(path=images / f"{name}.png", animations="disabled")
    if expected["complete"] and end < expected["horizon"]:
        assert window["full_horizon_available"]
        full.check()
        slider.press("End")
        assert float(slider.input_value()) == expected["horizon"]
        assert float(slider.get_attribute("max")) == expected["horizon"]
        assert_gantt_end(page, "#gantt-full", expected["horizon"])
        full.uncheck()
        assert float(slider.input_value()) == end
        assert_gantt_end(page, "#gantt-useful", end)
    page.goto((exports / name / "gantt.svg").as_uri())
    assert_gantt_end(page, "svg", end)
    if name == "cell":
        assert "[10,16)" in page.locator("svg").text_content() or "[10.0,16.0)" in page.locator("svg").text_content()
    assert not errors and not remote
    page.close()
    return {**{k: expected[k] for k in ("horizon", "makespan", "operational_end", "visual_end", "seconds_per_tick")},
            "status_at_end": final, "html_sha256": digest(path), "gantt_sha256": digest(exports / name / "gantt.svg"),
            "capture_sha256": digest(images / f"{name}.png"), "errors": errors, "remote": remote}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--exports", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[2]
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(root / ".venv-browser/browsers")
    cases = json.loads((args.inputs / "manifest.json").read_text())["cases"]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(offline=True, viewport={"width": 1440, "height": 1030})
        verified = {name: inspect(context, name, case, args.exports, args.out) for name, case in cases.items()}
        version = browser.version
        browser.close()
    (args.out / "report.json").write_text(json.dumps(dict(browser=version, cases=verified), indent=2) + "\n")
    print(json.dumps({name: row["visual_end"] for name, row in verified.items()}))


if __name__ == "__main__":
    main()
