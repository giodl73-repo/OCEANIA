"""Check the working atlas's two pinned Kuroshio Extension model sections."""
from argparse import ArgumentParser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Thread
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "research/source-data/zonal-current-depth-sections-v1"
JAN = "2022-01-15"
JUL = "2022-07-15"


def snapshot_name(date, section=145):
    return f"{date}-kuroshio-extension-section-{section}e.json"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def sample_text(frame, column, level):
    row = frame["columns"][column]
    latitude = row["native_source_latitude_degrees_north"]
    depth = frame["depth_levels_m"][level]
    value = row["eastward_velocity_m_s"][level]
    if value is None:
        reading = "No model sample"
    else:
        direction = " eastward" if value > 0 else " westward" if value < 0 else ""
        reading = f"{abs(value):.3f} m/s{direction}"
    return f"{latitude:.2f}° N · {depth:,.0f} m · {reading}"


def main(output=None):
    cases = {
        section: {date: json.loads((SOURCES / snapshot_name(date, section)).read_bytes()) for date in (JAN, JUL)}
        for section in (145, 150, 155, 160)
    }
    snapshots = cases[145]
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/"
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.environ.get("OSW_TEST_BROWSER"))
                page = browser.new_page(viewport={"width": 1440, "height": 1024}, reduced_motion="reduce")
                page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base.rstrip("/"))
                requests, errors = [], []
                page.on("request", lambda request: requests.append(request.url))
                page.on("pageerror", lambda error: errors.append(str(error)))

                page.goto(base + "almanac/public-map.html?atlas-feature=current%3Akuroshio-extension")
                assert not any(snapshot_name(JAN) in url or snapshot_name(JUL) in url for url in requests)
                page.get_by_role("link", name="Look below the surface", exact=True).click()
                status = page.locator("#frame-status")
                source = page.locator("#frame-source")
                chart = page.locator("#velocity-chart")
                latitude = page.locator("#latitude-sample")
                depth = page.locator("#depth-sample")
                reading = page.locator("#velocity-sample")
                expect(status).to_contain_text("January 15, 2022 · 00:00 UTC")
                expect(source).to_have_attribute("href", "../research/source-data/zonal-current-depth-sections-v1/" + snapshot_name(JAN))
                assert not any(snapshot_name(JUL) in url for url in requests)
                assert latitude.locator("option").count() == 126
                active_track = page.locator('#section-tracks a[aria-current="true"] .cut-line')
                expect(active_track).to_have_attribute("x1", "559.359375")
                expect(active_track).to_have_attribute("y2", "208")

                latitude.select_option("88")
                level = snapshots[JAN]["depth_levels_m"].index(400.0)
                depth.select_option(str(level))
                expect(reading).to_have_text(sample_text(snapshots[JAN], 88, level))
                sample_url = page.locator("#sample-link").get_attribute("href")
                sample = parse_qs(urlsplit(sample_url).query)
                assert float(sample["lat"][0]) == snapshots[JAN]["columns"][88]["native_source_latitude_degrees_north"]
                assert sample["depth"] == ["400"]
                page.get_by_role("button", name="Copy sample link").click()
                expect(page.locator("#sample-share-status")).to_have_text("Sample link copied.")
                assert page.evaluate("navigator.clipboard.readText()") == sample_url
                page.goto(sample_url)
                expect(reading).to_have_text(sample_text(snapshots[JAN], 88, level))
                january_chart = chart.evaluate("element => element.toDataURL()")
                if output:
                    page.screenshot(path=output / "kuroshio-extension-january.png", animations="disabled")

                page.get_by_role("radio", name="Jul 15, 2022").check()
                expect(status).to_contain_text("July 15, 2022 · 00:00 UTC")
                expect(source).to_have_attribute("href", "../research/source-data/zonal-current-depth-sections-v1/" + snapshot_name(JUL))
                expect(latitude).to_have_value("88")
                expect(depth).to_have_value(str(level))
                expect(reading).to_have_text(sample_text(snapshots[JUL], 88, level))
                assert january_chart != chart.evaluate("element => element.toDataURL()")
                chart.click(position={"x": 205, "y": 118})
                picked_column = int(latitude.input_value())
                picked_level = int(depth.input_value())
                assert (picked_column, picked_level) != (88, level)
                expect(reading).to_have_text(sample_text(snapshots[JUL], picked_column, picked_level))
                latitude.select_option("88")
                depth.select_option(str(level))
                if output:
                    page.screenshot(path=output / "kuroshio-extension-july.png", animations="disabled")

                page.locator("#depth-limit").select_option("5000")
                expect(chart).to_have_attribute("aria-label", re.compile("5,000 metres"))
                assert depth.locator("option").count() == 40
                missing_column, missing_level = next(
                    (i, j)
                    for i, row in enumerate(snapshots[JUL]["columns"])
                    for j, value in enumerate(row["eastward_velocity_m_s"])
                    if value is None
                )
                latitude.select_option(str(missing_column))
                depth.select_option(str(missing_level))
                expect(reading).to_have_text(sample_text(snapshots[JUL], missing_column, missing_level))

                section_url = base + "almanac/kuroshio-extension-section.html"
                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(section_url + "?" + urlencode({"date": JUL, "extent": 1500}))
                expect(status).to_contain_text("July 15, 2022")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
                if output:
                    page.locator(".velocity-panel").evaluate("(panel) => panel.scrollIntoView({block:'start'})")
                    page.screenshot(path=output / "kuroshio-extension-mobile.png", animations="disabled")
                page.set_viewport_size({"width": 320, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

                page.route(f"**/{snapshot_name(JAN)}?*", lambda route: route.abort())
                page.get_by_role("radio", name="Jan 15, 2022").check()
                expect(status).to_contain_text("Could not load January 15, 2022")
                expect(source).to_be_hidden()
                page.unroute(f"**/{snapshot_name(JAN)}?*")
                page.get_by_role("button", name="Retry snapshot").click()
                expect(status).to_contain_text("January 15, 2022 · 00:00 UTC")

                page.set_viewport_size({"width": 1440, "height": 1024})
                picker = page.locator("#section-picker")
                for section in (150, 155, 160):
                    assert not any(snapshot_name(JAN, section) in url or snapshot_name(JUL, section) in url for url in requests)
                    if section == 150:
                        track = page.get_by_role("link", name="Show 150° E section", exact=True)
                        track.locator(".cut-target").click()
                    else:
                        picker.select_option(str(section))
                    expect(picker).to_have_value(str(section))
                    expect(source).to_have_attribute("href", re.compile(snapshot_name(JAN, section) + "$"))
                    january = cases[section][JAN]
                    south = january["columns"][0]["native_source_latitude_degrees_north"]
                    north = january["columns"][-1]["native_source_latitude_degrees_north"]
                    assert abs(float(active_track.get_attribute("x1")) - (january["actual_source_longitude_degrees_east"] - 110) * 16) < 1e-6
                    assert abs(float(active_track.get_attribute("y1")) - (45 - north) * 16) < 1e-6
                    assert abs(float(active_track.get_attribute("y2")) - (45 - south) * 16) < 1e-6
                    column, level = int(latitude.input_value()), int(depth.input_value())
                    expect(reading).to_have_text(sample_text(january, column, level))
                    assert not any(snapshot_name(JUL, section) in url for url in requests)

                    page.get_by_role("radio", name="Jul 15, 2022").check()
                    expect(source).to_have_attribute("href", re.compile(snapshot_name(JUL, section) + "$"))
                    expect(latitude).to_have_value(str(column))
                    expect(depth).to_have_value(str(level))
                    expect(reading).to_have_text(sample_text(cases[section][JUL], column, level))
                    assert f"date={JUL}" in page.url and f"section={section}" in page.url
                    if output and section == 160:
                        page.screenshot(path=output / "kuroshio-extension-160e.png", animations="disabled", full_page=True)
                    page.get_by_role("radio", name="Jan 15, 2022").check()
                    expect(source).to_have_attribute("href", re.compile(snapshot_name(JAN, section) + "$"))

                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(section_url + "?" + urlencode({"section": 160, "date": JUL, "extent": 5000}))
                expect(source).to_have_attribute("href", re.compile(snapshot_name(JUL, 160) + "$"))
                expect(picker).to_have_value("160")
                expect(depth).to_have_value(str(cases[160][JUL]["depth_levels_m"].index(300.0)))
                expect(page.locator("#depth-limit")).to_have_value("5000")
                assert latitude.locator("option").count() == 125
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

                page.get_by_role("link", name="Open the comparison sample", exact=True).click()
                expect(picker).to_have_value("145")
                expect(reading).to_contain_text("35.00° N · 300 m · 0.438 m/s eastward")
                page.get_by_role("radio", name="Jul 15, 2022").check()
                expect(reading).to_contain_text("35.00° N · 300 m · 0.038 m/s eastward")
                assert not errors, errors
                assert all(url.startswith(base) for url in requests), requests
                browser.close()
        finally:
            server.shutdown()
    print("PASS: atlas handoff, eight exact section snapshots, map selection, shared grids, source links, missing cells, mobile deep link, and retry")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--output", type=Path, help="Optional directory for browser screenshots")
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    main(args.output)
