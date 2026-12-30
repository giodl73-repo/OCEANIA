"""Check the working atlas's question-led Gulf Stream width comparison."""
from argparse import ArgumentParser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
AUDIT = "research/gulf-stream-published-width-definitions-scope-audit.json"
ENTRY = "almanac/gulf-stream-widths.html"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def main(output=None):
    audit = json.loads((ROOT / AUDIT).read_bytes())
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/"
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.environ.get("OSW_TEST_BROWSER"))
                page = browser.new_page(viewport={"width": 1440, "height": 1024}, reduced_motion="reduce")
                errors, requests = [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("request", lambda request: requests.append(request.url))

                page.goto(base)
                journeys = page.get_by_role("navigation", name="Featured atlas journeys")
                expect(journeys.get_by_role("link", name="Look below the Kuroshio Extension")).to_have_attribute(
                    "href", "almanac/kuroshio-extension-section.html"
                )
                journeys.get_by_role("link", name="Why Gulf Stream widths differ").click()
                assert page.url == base + ENTRY
                cards = page.locator(".width-case")
                expect(cards).to_have_count(2)
                for record in audit["measurements"]:
                    card = page.locator(f'.width-case[data-study-id="{record["id"]}"]')
                    expect(card.locator(".width-estimate")).to_have_text(f'≈{record["approximate_width_km"]} km')
                    expect(card.get_by_role("link")).to_have_attribute("href", record["source_url"])
                expect(cards.nth(0)).to_contain_text("120–145 km across the three completed crossings")
                expect(cards.nth(0)).to_contain_text("curves to zero")
                expect(cards.nth(1)).to_contain_text("100 and 400 dbar pressure contours")
                expect(cards.nth(1)).to_contain_text("Near 70° W")
                cards.nth(1).get_by_text("Study scope and source page", exact=True).click()
                expect(cards.nth(1)).to_contain_text("April 1990")
                assert len([url for url in requests if AUDIT in url]) == 1

                if output:
                    page.screenshot(path=output / "gulf-stream-widths.png", full_page=True, animations="disabled")
                for width in (390, 320):
                    page.set_viewport_size({"width": width, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
                    assert cards.nth(1).bounding_box()["y"] > cards.nth(0).bounding_box()["y"]
                    if output and width == 390:
                        page.screenshot(path=output / "gulf-stream-widths-mobile.png", full_page=True, animations="disabled")

                page.goto(base + "almanac/public-map.html?atlas-feature=current%3Agulf-stream")
                page.get_by_role("link", name="Why Gulf Stream widths differ", exact=True).click()
                expect(cards).to_have_count(2)
                assert page.url == base + ENTRY

                page.route(f"**/{AUDIT}?*", lambda route: route.abort())
                page.reload()
                expect(page.locator("#width-status")).to_contain_text("Could not load the width comparison")
                expect(cards).to_have_count(0)
                page.unroute(f"**/{AUDIT}?*")
                page.get_by_role("button", name="Retry comparison").click()
                expect(cards).to_have_count(2)

                assert all(url.startswith(base) for url in requests), requests
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
    print("PASS: featured journey, atlas handoff, exact published widths and citations, distinct definitions, mobile layout, and retry")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--output", type=Path, help="Optional directory for browser screenshots")
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    main(args.output)
