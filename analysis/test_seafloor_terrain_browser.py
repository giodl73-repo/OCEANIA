"""Check cross-linked local terrain, reference lines, outlines and CSVs in Chromium."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from test_seafloor_browser import QuietHandler, ROOT


def export(page, link):
    with page.expect_download() as event:
        page.locator(link).click()
    with event.value.path().open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert all(None not in row and None not in row.values() for row in rows)
    return rows


def check_examples(page, base, records):
    def select(query):
        page.goto(f"{base}/almanac/seafloor-inventory.html?{query}")
        expect(page.locator("#terrain-view")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

    select("feature=378&through=extremum&offset=500#local-terrain")
    expect(page.locator("#inventory-record-name")).to_have_text("Bouchard Seamount")
    expect(page.locator("#terrain-readout")).to_contain_text("199 m deep")
    expect(page.locator("#terrain-relief")).to_contain_text("3,424 m")
    expect(page.locator("#terrain-relief")).to_contain_text("17.75 km²")
    expect(page.locator("#terrain-relief")).to_contain_text("5.5 × 4 km")
    expect(page.locator("#terrain-relief")).to_contain_text("26 of 71 distinct grid cells inside this contour")
    expect(page.locator("#terrain-map .terrain-patch")).to_have_count(1)
    expect(page.locator("#inventory-shared-cell")).to_be_hidden()
    expect(page.locator(".terrain-shared-sample")).to_have_count(0)
    expect(page.locator("#terrain-chart .terrain-width")).to_have_count(1)
    expect(page.locator("#terrain-section-note")).to_contain_text("5.58 km")
    page.locator("#terrain-axis").select_option("sn")
    expect(page.locator("#terrain-section-note")).to_contain_text("3.5 km")
    page.locator("#terrain-station").press("ArrowRight")
    expect(page.locator("#terrain-station")).to_have_value("51")
    page.locator("#terrain-layer").select_option("slope")
    expect(page.locator("#terrain-legend")).to_contain_text("≥20°")
    link = page.locator("#terrain-link").get_attribute("href")
    assert parse_qs(urlsplit(link).query) == {"feature": ["378"], "axis": ["sn"], "layer": ["slope"],
                                             "through": ["extremum"], "offset": ["500"], "station": ["51"]}
    before = page.locator("#terrain-readout").text_content()
    select(link[1:])
    expect(page.locator("#terrain-readout")).to_have_text(before)
    sections = export(page, "#terrain-csv")
    assert len(sections) == 194 and {r["through"] for r in sections} == {"extremum"}
    assert sections[49]["submerged_depth_m"] == sections[97 + 50]["submerged_depth_m"] == "199"
    assert sections[49]["grid_east_km"] == "0.5" and sections[49]["grid_north_km"] == "1"
    footprint_grid = export(page, "#terrain-grid-csv")
    footprint_cells = {(r["native_row"], r["native_column"]): int(r["surface_tid"])
                       for r in footprint_grid if r["inside_closed_footprint"] == "1"}
    assert len(footprint_cells) == 71
    assert sum(10 <= code <= 17 for code in footprint_cells.values()) == 26
    page.locator("#terrain-origin").select_option("locator")
    expect(page.locator("#terrain-map .terrain-patch")).to_have_count(0)
    expect(page.locator("#terrain-station")).to_have_value("48")

    select("coverage=shared_cell&feature=2006")
    shared = page.locator("#inventory-shared-cell")
    expect(shared).to_contain_text("21.018750° N, 144.527083° E")
    expect(shared).to_contain_text("1.7 km")
    expect(page.locator(".terrain-shared-sample")).to_have_count(1)
    expect(page.locator("#terrain-map-note")).to_contain_text("blue diamond")
    expect(page.locator("#terrain-map-note")).to_contain_text("Mixed direct methods (TID 17)")
    shared_rows = export(page, "#inventory-csv")
    assert len(shared_rows) == 46
    pair = {r["gebco_id"]: r for r in shared_rows if r["gebco_id"] in {"1995", "2006"}}
    assert {r["shared_extremum_native_cell"] for r in pair.values()} == {"26644:77886"}
    assert {r["shared_cell_longitude"] for r in pair.values()} == {"144.5270833"}
    assert {r["shared_cell_latitude"] for r in pair.values()} == {"21.01875"}
    assert 1.7 < float(pair["2006"]["shared_cell_approx_distance_from_locator_km"]) < 1.8
    shared.get_by_role("link", name="View section through the 482 m sample").click()
    expect(page.locator("#terrain-origin")).to_have_value("extremum")
    expect(page.locator("#terrain-readout")).to_contain_text("482 m deep")
    shared.get_by_role("link", name="Middle Mariana Ridge").click()
    expect(page.locator("#terrain-origin")).to_have_value("extremum")
    expect(page.locator("#terrain-readout")).to_contain_text("482 m deep")
    expect(shared).to_contain_text("3.5 km")
    select("feature=890239")
    expect(page.locator("#terrain-map-note")).to_contain_text("Satellite gravity prediction (TID 40)")

    page.set_viewport_size({"width": 390, "height": 844})
    select("feature=59&depth=100")
    expect(page.locator("#terrain-relief")).to_contain_text("8.85 km")
    expect(page.locator("#terrain-relief")).to_contain_text("11.05 km")
    page.locator("#terrain-width").select_option("50")
    expect(page.locator("#terrain-section-note")).to_contain_text("7.74 km")
    expect(page.locator("#terrain-source-title")).to_contain_text("9.6%")
    page.locator("#terrain-layer").select_option("source")
    expect(page.locator("#terrain-legend")).to_contain_text("Optical sensing")
    page.locator("#inventory-search").fill("Albatross")
    expect(page.locator("#inventory-results li")).to_have_count(3)
    rows = export(page, "#inventory-csv")
    assert {r["gebco_id"] for r in rows} == {"57", "58", "59"}
    abc = next(r for r in rows if r["gebco_id"] == "59")
    assert abc["local_ew_width_at_100m_km"] == "8.85" and abc["survey_scope"] == "local"
    assert not abc["shared_cell_longitude"] and not abc["shared_cell_approx_distance_from_locator_km"]

    select("feature=890565")
    expect(page.locator("#inventory-record-name")).to_have_text("Segawa Trough")
    expect(page.locator("#inventory-limit")).to_contain_text("ice-surface elevation grid")
    expect(page.locator("#terrain-readout")).to_contain_text("-871 m bed elevation")
    expect(page.locator("#terrain-chart")).to_contain_text("Bed elevation")
    expect(page.locator("#terrain-origin-label")).to_be_hidden()
    grid = export(page, "#terrain-grid-csv")
    assert len(grid) == 9409
    centre = grid[len(grid) // 2]
    assert centre["bed_elevation_m"] == "-871" and centre["surface_elevation_m"] == "36"
    assert not centre["submerged_depth_m"]
    assert all(not r["inside_closed_footprint"] for r in grid)
    select("feature=2685")
    expect(page.locator("#terrain-section-note")).to_contain_text("40 of 97")
    assert page.locator("#terrain-chart .section-depth").count() == 1
    page.locator("#terrain-axis").select_option("sn")
    expect(page.locator("#terrain-section-note")).to_contain_text("54 of 97")
    assert page.locator("#terrain-chart .section-depth").count() == 3
    select("feature=6561")
    expect(page.locator("#terrain-map .terrain-traces")).to_have_count(1)
    page.locator("#terrain-traces").uncheck()
    expect(page.locator("#terrain-map .terrain-traces")).to_have_count(0)
    assert "geometry=off" in page.url
    expect(page.locator("#terrain-readout")).to_contain_text("Multibeam sonar")
    select("feature=6234")
    assert page.locator("#terrain-map .terrain-traces circle").count() > 0
    select("feature=1186")
    expect(page.locator("#inventory-record-name")).to_have_text("Grand Banks of Newfoundland")
    page.locator("#inventory-mapped").click()
    expect(page.locator("#basin-name")).to_have_text("Grand Banks of Newfoundland")
    expect(page.locator("#basin-facts")).to_contain_text("90 m")
    expect(page.locator("#basin-inventory")).to_have_attribute("href", "seafloor-inventory.html?type=UNKNOWN&feature=1186")
    page.locator("#basin-select").select_option("890115")
    expect(page.locator("#basin-limit")).to_be_visible()
    expect(page.locator("#basin-map")).to_be_visible()
    expect(page.locator("#basin-histogram-figure")).to_be_hidden()
    page.locator("#basin-select").select_option("2245")
    page.locator("#basin-band").select_option("margin-slope")
    expect(page.locator("#basin-name")).to_have_text("Northwind Ridge")
    expect(page.locator("#basin-distribution-title")).to_contain_text("slope")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    select("feature=1867")
    page.locator("#inventory-mapped").click()
    expect(page.locator("#ridge-name")).to_have_text("Marcus-Wake Seamount Group")
    page.locator("#ridge-station").select_option("16")
    expect(page.locator("#ridge-stats")).to_contain_text("3,881")
    assert parse_qs(urlsplit(page.locator("#ridge-inventory").get_attribute("href")).query) == {
        "type": ["Seamount Group"], "feature": ["1867"]}
    assert len(export(page, "#ridge-section-csv")) == 241
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

    page.set_viewport_size({"width": 320, "height": 720})
    select("feature=1990")
    expect(page.locator("#terrain-map .terrain-traces polyline").first).to_be_visible()
    assert page.locator("#inventory-type-rows tr").count() == 83
    totals = page.locator("#inventory-type-rows tr").evaluate_all("""rows => rows.reduce((totals, row) =>
        totals.map((count, i) => count + Number(row.cells[i + 1].textContent.replaceAll(",", ""))), [0,0,0,0,0])""")
    assert totals == [5358, 2802, 2920, 219, 2219]
    for option, count in [("specialist", 2920), ("mapped", 219), ("local", 2219), ("paired", 2634), ("closed", 2158),
                          ("shallow", 210), ("direct", 836), ("indirect", 213), ("high", 2480), ("low", 191),
                          ("geometry", 2802), ("locator_processed", 2229), ("other_terms", 51),
                          ("sizes", 1852), ("axes", 1563), ("range", 38), ("unit", 20), ("depth_check", 25),
                          ("profile_coverage_gap", 209), ("mapped_limit", 25), ("dry", 23), ("bed", 10)]:
        page.locator("#inventory-coverage").select_option(option)
        expect(page.locator("#inventory-matches")).to_have_text(f"{count:,} of 5,358 records match.")
    page.locator("#inventory-search").fill("not a seafloor name")
    expect(page.locator("#inventory-record")).to_be_hidden()
    page.locator("#inventory-search").fill("")
    page.locator("#inventory-coverage").select_option("")
    page.locator("#inventory-search").fill("890115")
    page.locator("#inventory-search").fill("378")
    expect(page.locator("#terrain-view")).to_be_visible()
    expect(page.locator("#inventory-record-name")).to_have_text("Bouchard Seamount")
    expect(page.locator("#terrain-readout")).to_contain_text(f"{records[378]['locator_sample']['depth_m']:,} m deep")
    page.goto(f"{base}/almanac/seafloor-inventory.html?feature=99999999")
    expect(page.locator("#inventory-problem")).to_contain_text("absent from the pinned snapshot")
    expect(page.locator("#inventory-record")).to_be_hidden()
    page.locator("#inventory-search").fill("378")
    expect(page.locator("#inventory-problem")).to_be_hidden()
    expect(page.locator("#inventory-record-name")).to_have_text("Bouchard Seamount")
    page.goto(f"{base}/almanac/seafloor-inventory.html?feature=378&type=Trench")
    expect(page.locator("#inventory-problem")).to_contain_text("outside these filters")
    expect(page.locator("#inventory-record")).to_be_hidden()
    page.locator("#inventory-problem a").click()
    expect(page.locator("#inventory-record-name")).to_have_text("Bouchard Seamount")
    expect(page.locator("#terrain-view")).to_be_visible()
    expect(page.locator("#inventory-name-evidence")).to_contain_text("no name history")

    select("coverage=other_terms&feature=3478#inventory-naming")
    expect(page.locator("#inventory-matches")).to_have_text("51 of 5,358 records match.")
    expect(page.locator("#inventory-naming-title")).to_be_in_viewport()
    expect(page.locator("#inventory-name-evidence")).to_contain_text("SCUFN-23")
    page.locator("#inventory-name-evidence a").filter(has_text="Hakuho-maru").click()
    expect(page.locator("#inventory-field")).to_have_value("discoverer")
    expect(page.locator("#inventory-matches")).to_have_text("5 of 5,358 records match.")
    rows = export(page, "#inventory-csv")
    assert {int(row["gebco_id"]) for row in rows} == {711, 714, 717, 1480, 3478}
    volcano = next(row for row in rows if row["gebco_id"] == "3478")
    assert volcano["discovery_year"] == "2007" and volcano["discoverer"] == records[3478]["naming"]["discoverer"]
    assert volcano["nearest_gebco_id"] == "1306" and volcano["nearest_locator_distance_m"] == "124403"
    for field, count in (("origin", 4084), ("discoverer", 2301), ("proposer", 3576), ("notes", 2881),
                         ("meetings", 3698), ("proposal_year", 3550), ("discovery_year", 2246)):
        page.locator("#inventory-field").select_option(field)
        expect(page.locator("#inventory-matches")).to_have_text(f"{count:,} of 5,358 records match.")
    page.locator("#inventory-search").fill("2007")
    expect(page.locator("#inventory-matches")).to_have_text("67 of 5,358 records match.")
    select("field=origin&q=northwind&feature=2245#inventory-naming")
    expect(page.locator("#inventory-matches")).to_have_text("3 of 5,358 records match.")
    expect(page.locator("#inventory-name-evidence")).to_contain_text("1957")
    select("field=notes&q=conical+shaped+knoll")
    expect(page.locator("#inventory-name-evidence details p")).to_be_visible()
    expect(page.locator("#inventory-record-name")).to_have_text("Medée Hakuho Mud Volcano")
    select("field=meetings&q=SCUFN-39&feature=890565")
    expect(page.locator("#inventory-matches")).to_have_text("47 of 5,358 records match.")
    expect(page.locator("#inventory-nearest a").first).to_contain_text("Doi Escarpment")
    page.locator("#inventory-nearest a").first.click()
    expect(page.locator("#inventory-record-name")).to_have_text("Doi Escarpment")
    expect(page.locator("#inventory-mapped")).to_be_visible()
    select("feature=47")
    expect(page.locator("#inventory-nearest li").first).to_contain_text("Same locator")
    select("feature=1463#inventory-nearby")
    expect(page.locator("#inventory-nearby-title")).to_be_in_viewport()
    expect(page.locator("#inventory-namesakes a")).to_have_count(2)
    page.locator("#inventory-namesakes a").filter(has_text="Japan Basin").click()
    expect(page.locator("#inventory-record-kind")).to_contain_text("GEBCO 1461")
    select("feature=6045")
    expect(page.locator("#inventory-name-evidence")).to_contain_text("predates the recorded discovery")
    select("feature=318")
    expect(page.locator("#inventory-name-evidence")).to_contain_text("year is unknown")
    select("feature=6144&type=Mud+Volcano#inventory-evidence")
    expect(page.locator("#inventory-metrics")).to_contain_text("2500 m x 1500 m")
    expect(page.locator("#inventory-metrics")).to_contain_text("2.5 km")
    sizes = export(page, "#inventory-sizes-csv")
    assert [(s["gebco_id"], s["quantity"], s["value_km"]) for s in sizes] == [
        ("6144", "axis_1", "2.5"), ("6144", "axis_2", "1.5"),
        ("6145", "axis_1", "2"), ("6145", "axis_2", "0.75")]
    select("feature=6054#inventory-evidence")
    expect(page.locator("#inventory-limit")).to_contain_text("source unit is ambiguous")
    expect(page.locator("#inventory-limit")).to_contain_text("2,748 m")
    select("feature=188#inventory-evidence")
    expect(page.locator("#inventory-limit")).to_contain_text("minimum depth exceeds")
    expect(page.locator("#inventory-metrics")).to_contain_text("2,300 m")
    select("feature=6004#inventory-evidence")
    expect(page.locator("#inventory-metrics")).to_contain_text("50 to 25 km")

    select("feature=47&map=near#inventory-world")
    canvas = page.locator("#location-canvas")
    expect(canvas).to_be_in_viewport()
    expect(page.locator("#location-readout")).to_contain_text("425 in view")
    canvas.click()
    expect(page.locator("#location-neighbours")).to_be_visible()
    page.locator("#location-options").select_option("2123")
    expect(page.locator("#inventory-record-kind")).to_contain_text("GEBCO 2123")
    expect(page.locator("#location-readout")).to_contain_text("GEBCO 2123")
    page.locator("#location-extent").select_option("world")
    expect(page.locator("#location-readout")).to_contain_text("5,358 in view")
    expect(page.locator("#location-neighbours")).to_be_hidden()
    page.locator("#location-next").click()
    expect(page.locator("#inventory-record-kind")).not_to_contain_text("GEBCO 2123")
    page.locator("#location-prev").click()
    expect(page.locator("#inventory-record-kind")).to_contain_text("GEBCO 2123")
    assert parse_qs(urlsplit(page.url).query)["map"] == ["world"]
    page.locator("#inventory-coverage").select_option("other_terms")
    expect(page.locator("#location-readout")).to_contain_text("51 in view")
    page.locator("#inventory-search").fill("no such record")
    expect(page.locator("#location-readout")).to_contain_text("0 in view")
    expect(page.locator("#location-record")).to_be_hidden()
    expect(page.locator("#inventory-sizes-csv")).to_be_hidden()
    page.set_viewport_size({"width": 1400, "height": 1050})
    select("type=Trench&map=world&feature=1463#inventory-world")
    expect(page.locator("#location-readout")).to_contain_text("39 in view")
    dateline = min((r for r in records.values() if r["type"] == "Trench"), key=lambda r: 180 - abs(r["locator"][0]))
    lon, lat = dateline["locator"]
    box = canvas.bounding_box()
    canvas.click(position={"x": max(1, min(box["width"] - 1, (180 + lon) * box["width"] / 360)),
                           "y": (90 - lat) * box["height"] / 180})
    expect(page.locator("#inventory-record-kind")).to_contain_text(f"GEBCO {dateline['id']}")
    page.locator("#location-extent").select_option("region")
    expected = sum(r["type"] == "Trench" and abs((r["locator"][0] - lon + 180) % 360 - 180) <= 45
                   and abs(r["locator"][1] - lat) <= 22.5 for r in records.values())
    expect(page.locator("#location-readout")).to_contain_text(f"{expected} in view")
    page.reload()
    expect(page.locator("#location-extent")).to_have_value("region")
    expect(page.locator("#location-readout")).to_contain_text(f"GEBCO {dateline['id']}")
    page.set_viewport_size({"width": 320, "height": 720})


def check_catalog_links(page, base, records, links):
    """Every linked ID must be selectable on its target page, even if its specialist test was limited."""
    groups = defaultdict(set)
    examples = {}
    for key, href in links.items():
        r = records[key]
        assert bool(href) == bool(r["atlas_type"]), key
        if not href:
            continue
        url = urlsplit(href)
        query = parse_qs(url.query)
        assert query.get("feature", query.get("trench")) == [str(key)], (key, href)
        group = (url.path, query.get("type", [""])[0])
        groups[group].add(str(key))
        examples.setdefault((*group, url.fragment), (key, href))
    checked = set()
    for (route, term, anchor), (key, href) in examples.items():
        selector, back = {"seafloor.html": ("#trench-select", "#catalog-inventory-record"),
                          "ridges.html": ("#ridge-select", "#ridge-inventory"),
                          "basins.html": ("#basin-select", "#basin-inventory")}[route]
        page.goto(f"{base}/almanac/{href}")
        expect(page.locator(selector)).to_have_value(str(key), timeout=15000)
        if anchor:
            # Several type-specific fragments route to a shared survey panel in JavaScript.
            panel = {"ridges.html": "ridge-survey", "basins.html": "basin-distribution"}.get(route, anchor)
            expect(page.locator("#" + panel), href).to_be_in_viewport()
        back_query = parse_qs(urlsplit(page.locator(back).get_attribute("href")).query)
        assert back_query == {"type": [records[key]["type"]], "feature": [str(key)]}, (href, back_query)
        if (route, term) not in checked:
            options = set(page.locator(selector + " option").evaluate_all("(nodes) => nodes.map(n => n.value)"))
            missing = groups[route, term] - options
            assert not missing, (href, sorted(missing))
            checked.add((route, term))
    print(f"Verified {sum(map(len, groups.values())):,} specialist catalog links in {len(checked)} views", flush=True)


def check_all(page, base, records):
    """Drive the deployed selectors, including the last partial pack and every limited outline."""
    for kind, route, target in (("line", "ridges", "ridge"), ("outline", "basins", "basin")):
        page.goto(f"{base}/almanac/{route}.html?type=seafloor-mapped")
        expect(page.locator(f"#{target}-atlas")).to_be_visible()
        options = page.locator(f"#{target}-select")
        expected = {str(k) for k, r in records.items() if r.get("mapped_survey", {}).get("kind") == kind}
        assert set(options.locator("option").evaluate_all("(nodes) => nodes.map(n => n.value)")) == expected
        for key in sorted(expected):
            options.select_option(key)
            assert f"feature={key}" in page.locator(f"#{target}-inventory").get_attribute("href")
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        print(f"Verified {len(expected)} mapped {kind} views", flush=True)
    page.goto(f"{base}/almanac/seafloor-inventory.html")
    expect(page.locator("#terrain-view")).to_be_visible()
    exported = export(page, "#inventory-csv")
    assert len(exported) == len(records)
    quantities = export(page, "#inventory-sizes-csv")
    assert len(quantities) == 3546 and len({r["gebco_id"] for r in quantities}) == 1852
    assert all(not r["value_km"] and not r["range_to_km"] for r in quantities if r["unit"] not in ("km", "m"))
    assert all(r["original_dimensions"] == records[int(r["gebco_id"])]["reported"]["dimensions"] for r in quantities)
    assert {int(row["gebco_id"]): row["survey_scope"] for row in exported} == {k: r["coverage"] for k, r in records.items()}
    for row in exported:
        record = records[int(row["gebco_id"])]
        assert row["name_origin"] == (record["naming"]["origin"] or "")
        assert int(row["nearest_gebco_id"]) == record["nearest"][0][0]
        patch = record["terrain"].get("extremum", {}).get("patch") or {}
        for key in ("span_km", "width_km"):
            value = row["local_patch_" + key]
            assert (float(value) if value else None) == patch.get(key)
    keys = sorted(records)
    links = {}
    for first in range(0, len(keys), 64):
        rows = page.evaluate("""async (ids) => {
          const el = id => document.getElementById(id);
          const search = el("inventory-search");
          const result = [];
          for (const id of ids) {
            search.value = id;
            search.dispatchEvent(new Event("input"));
            const deadline = performance.now() + 15000;
            while (el("terrain-view").hidden) {
              if (performance.now() > deadline || el("terrain-status").querySelector("button")) throw Error("Failed to load " + id);
              await new Promise(resolve => setTimeout(resolve, 5));
            }
            const locator = el("terrain-readout").textContent;
            if (!el("terrain-origin-label").hidden) {
              el("terrain-origin").value = "extremum";
              el("terrain-origin").dispatchEvent(new Event("change"));
            }
            const link = el("inventory-profile");
            result.push([new URL(location.href).searchParams.get("feature"), locator,
                         !!document.querySelector(".terrain-patch"), document.documentElement.scrollWidth - innerWidth,
                         link.hidden ? null : link.getAttribute("href")]);
          }
          return result;
        }""", keys[first:first + 64])
        for key, (actual, locator, patch, overflow, href) in zip(keys[first:first + 64], rows, strict=True):
            links[key] = href
            sample = records[key]["locator_sample"]
            assert str(key) == actual and overflow == 0, (key, actual, overflow)
            assert f"Cell {sample['row']}, {sample['column']}" in locator, (key, locator)
            expected = records[key]["terrain"].get("extremum", {}).get("patch") or {}
            assert patch == (expected.get("status") == "closed"), key
        if first % 512 == 0 or first + len(rows) == len(keys):
            print(f"Verified {first + len(rows):,} local views", flush=True)
    check_catalog_links(page, base, records, links)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Exercise every terrain window and supplementary survey")
    args = parser.parse_args()
    records = {r["id"]: r for r in json.loads((ROOT / "almanac/seafloor-inventory.json").read_bytes())["records"]}
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT))) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.environ.get("OSW_TEST_BROWSER"))
                page = browser.new_page(viewport={"width": 1400, "height": 1000}, reduced_motion="reduce")
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("console", lambda msg: errors.append((msg.text, msg.location))
                        if msg.type == "error" and msg.location.get("url") != f"{base}/favicon.ico" else None)
                page.on("request", lambda request: errors.append(request.url) if not request.url.startswith(base) else None)
                check_examples(page, base, records)
                assert not errors, errors
                if args.all:
                    check_all(page, base, records)
                    assert not errors, errors[:10]
                browser.close()
        finally:
            server.shutdown()
    print("PASS: local measurements, maps, source codes, paired sections, linked surveys and CSV exports")


if __name__ == "__main__":
    main()
