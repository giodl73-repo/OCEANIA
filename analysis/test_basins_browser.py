"""Check basin depth measurements and their interactive evidence views."""

from base64 import b64decode
from collections import Counter
from contextlib import closing
import csv
from functools import partial
import hashlib
from http.server import ThreadingHTTPServer
import json
import os
from threading import Thread
from zipfile import ZipFile

import numpy as np
from playwright.sync_api import expect, sync_playwright

from build_basins_v1 import ARCHIVE, BAND_M, CELLS, OUTPUT, VOLUME_PLANE_M
from build_banks_v1 import BAND_EDGES_M, SHALLOW_DEPTHS_M
from test_seafloor_browser import QuietHandler, ROOT


def verify_banks(inventory):
    data = json.loads((ROOT / "almanac/bank-data.json").read_bytes())
    records = {item["id"]: item for item in inventory["records"] if item["type"] == "Bank"}
    features = {item["id"]: item for item in data["features"]}
    assert features.keys() == records.keys() and len(features) == 417
    mapped = {key for key, item in features.items() if item["bathymetry"]}
    assert len(mapped) == 55 and mapped == {key for key, item in records.items() if item["outline_area_km2"] is not None}
    assert set(data["maps"]) == {str(key) for key in mapped} and tuple(data["band_edges_m"]) == BAND_EDGES_M
    with ZipFile(ARCHIVE.with_name("bank-cells.zip")) as archive:
        raw = archive.read("native-bank-cells.json")
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 80574
    totals = Counter()
    for key, feature in features.items():
        record = records[key]
        assert record["atlas_type"] == "bank"
        statistics = feature["bathymetry"]
        if not statistics:
            assert record["status"] == "locator_processed"
            continue
        source = data["maps"][str(key)]
        grid = np.frombuffer(b64decode(source["depths_i16le"]), dtype="<i2").reshape(source["shape"])
        depths = grid[grid > 0]
        assert statistics["sample_count"] == np.count_nonzero(grid >= -1) and statistics["wet_count"] == len(depths)
        totals["sampled"] += statistics["sample_count"]
        totals["wet"] += len(depths)
        if statistics.get("limit"):
            assert key in (890104, 5964) and 0 < len(depths) < 10
            assert record["status"] == "profile_coverage_gap" and record["profile_limit"] == statistics["limit"]
            continue
        totals["measured"] += 1
        assert record["status"] == "profiled"
        weights = np.minimum(np.searchsorted(BAND_EDGES_M, depths, side="right") - 1, len(BAND_EDGES_M) - 2)
        assert np.bincount(weights, minlength=len(BAND_EDGES_M) - 1).tolist() == statistics["band_counts"]
        assert tuple(item["depth_m"] for item in statistics["shallow_thresholds"]) == SHALLOW_DEPTHS_M
        for threshold in statistics["shallow_thresholds"]:
            count = np.count_nonzero(depths < threshold["depth_m"])
            area_per_sample = feature["outline_area_km2"] / statistics["sample_count"]
            assert threshold["count"] == count
            assert threshold["wet_area_pct"] == round(100 * count / len(depths), 2)
            assert threshold["estimated_area_km2"] == round(count * area_per_sample, 2)
        for label, expected in (("shallowest", min(depths)), ("deepest", max(depths))):
            cell = statistics[f"{label}_sample"]
            column, row = cell["map_cell"]
            assert grid[row, column] == cell["depth_m"] == expected
            assert native[tuple(cell["native_cell"])] == (-cell["depth_m"], cell["tid"])
    assert totals == {"sampled": 80574, "wet": 77694, "measured": 53}
    return features


def verify_shoals(inventory):
    data = json.loads((ROOT / "almanac/shoal-data.json").read_bytes())
    records = {record["id"]: record for record in inventory["records"] if record["type"] in ("Shoal", "Shoals")}
    features = {feature["id"]: feature for feature in data["features"]}
    assert records.keys() == features.keys() and len(records) == 25
    assert Counter(record["type"] for record in records.values()) == {"Shoal": 22, "Shoals": 3}
    assert Counter(record["status"] for record in records.values()) == {"locator_processed": 19, "profiled": 2, "profile_coverage_gap": 4}
    source = data["source"]
    with ZipFile(ARCHIVE.with_name(source["archive"])) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 1045
    assert set(data["maps"]) == {str(key) for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(data["maps"]) == 6
    for key, feature in features.items():
        stats = feature["bathymetry"]
        if stats is None:
            continue
        raster = data["maps"][str(key)]
        samples = np.frombuffer(b64decode(raster["depths_i16le"]), dtype="<i2")
        wet = samples[samples > 0]
        assert stats["sample_count"] == np.count_nonzero(samples >= -1) and stats["wet_count"] == len(wet)
        if stats.get("limit"):
            coverage = raster["coverage_cells"]
            assert len(coverage) == stats["native_cell_count"]
            assert all(len(cell["outline"]) == 4 and native[tuple(cell["native_cell"])] == (cell["elevation_m"], cell["tid"]) for cell in coverage)
            assert stats["wet_native_count"] == {890317: 4, 890297: 4, 890319: 1, 890315: 0}[key]
            assert records[key]["profile_limit"] == stats["limit"] and "shallow_thresholds" not in stats
            continue
        witness = stats["shallowest_sample"]
        assert witness["depth_m"] == min(wet) and native[tuple(witness["native_cell"])] == (-min(wet), witness["tid"])
        assert len(stats["shallow_thresholds"]) == 4
        for level in stats["shallow_thresholds"]:
            assert level["count"] == np.count_nonzero(wet < level["depth_m"])
    drina = features[889189]["bathymetry"]
    assert features[889189]["reported"]["min_depth_m"] == 48 and drina["shallowest_sample"]["depth_m"] == 343 and drina["shallow_limit"]
    levels = {level["depth_m"]: level for level in features[6330]["bathymetry"]["shallow_thresholds"]}
    assert levels[50]["largest_patch"] == {"sample_count": 157, "area_km2": 9.815, "closed": True, "length_km": 5.61, "width_km": 2.73}
    assert levels[100]["largest_patch"] == {"sample_count": 310, "area_km2": 19.38, "closed": True, "length_km": 7.95, "width_km": 3.71}


def verify_saddles(inventory):
    data = json.loads((ROOT / "almanac/saddle-data.json").read_bytes())
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Saddle"}
    features = {feature["id"]: feature for feature in data["features"]}
    assert records.keys() == features.keys() and len(records) == 13
    assert Counter(record["status"] for record in records.values()) == {"locator_processed": 4, "profiled": 9}
    source = data["source"]
    with ZipFile(ARCHIVE.with_name(source["archive"])) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 26885
    assert set(data["maps"]) == {str(key) for key, record in records.items() if record["status"] == "profiled"}
    assert sum(bool(evidence.get("reference_lines")) for evidence in data["maps"].values()) == 7
    supported = {key for key, item in features.items() if item["bathymetry"] and item["bathymetry"].get("saddle")}
    assert supported == {2935, 6405, 888784}
    for key, feature in features.items():
        stats = feature["bathymetry"]
        if not stats:
            continue
        evidence = data["maps"][str(key)]
        raster = np.frombuffer(b64decode(evidence["depths_i16le"]), dtype="<i2").reshape(evidence["shape"])
        assert sum(stats["band_counts"]) == stats["wet_count"] == np.count_nonzero(raster > 0)
        if key not in supported:
            assert stats["saddle_limit"]
            continue
        saddle = stats["saddle"]
        deeper, shallower = saddle["axes"]
        assert deeper["direction"] == "deepens" and shallower["direction"] == "shoals"
        assert abs(deeper["bearing_deg"] - shallower["bearing_deg"]) == 90
        depth = saddle["depth_m"]
        minimum_offset, maximum_offset = saddle["arm_band_km"]
        for axis, sign in ((deeper, 1), (shallower, -1)):
            samples = axis["samples"]
            middle = samples[len(samples) // 2]
            assert middle == [0, *saddle["map_cell"], *saddle["native_cell"], depth, saddle["tid"]]
            assert all(raster[row, col] == value and native[r, c] == (-value, tid) for _, col, row, r, c, value, tid in samples)
            for direction, expected in zip((-1, 1), axis["arm_depths_m"]):
                distinct = {(r, c): value for offset, _, _, r, c, value, _ in samples
                            if minimum_offset <= direction * offset <= maximum_offset and [r, c] != saddle["native_cell"]}
                assert len(distinct) >= 3 and np.median(list(distinct.values())) == expected
                assert sign * (expected - depth) >= saddle["minimum_relief_m"] >= 50
            for width in axis["widths"]:
                assert width["depth_m"] == depth + sign * width["offset_m"]
                assert width["west_km"] < 0 < width["east_km"]
                assert abs(width["east_km"] - width["west_km"] - width["width_km"]) < .011
    assert features[2935]["bathymetry"]["saddle"]["minimum_relief_m"] == 141


def verify_calderas(inventory):
    data = json.loads((ROOT / "almanac/caldera-data.json").read_bytes())
    records = {record["id"]: record for record in inventory["records"] if record["type"] in {"Caldera", "Calderas"}}
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 11
    assert Counter(record["type"] for record in records.values()) == {"Caldera": 10, "Calderas": 1}
    assert Counter(record["status"] for record in records.values()) == {"profiled": 8, "locator_processed": 3}
    assert set(data["maps"]) == {str(key) for key, item in records.items() if item["status"] == "profiled"}
    source = data["source"]
    with ZipFile(ARCHIVE.with_name(source["archive"])) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 6846

    def flood(raster, floor, threshold):
        pending = [floor]
        seen = {floor}
        edges = set()
        while pending:
            row, col = pending.pop()
            for y, x in ((row - 1, col), (row, col - 1), (row + 1, col), (row, col + 1)):
                if (y, x) in seen:
                    continue
                if not (0 <= y < raster.shape[0] and 0 <= x < raster.shape[1]) or raster[y, x] <= 0:
                    edges.add((row, col))
                elif raster[y, x] >= threshold:
                    pending.append((y, x))
                    seen.add((y, x))
        return seen, edges

    counts = {}
    for key, feature in features.items():
        stats = feature["bathymetry"]
        if not stats:
            continue
        map_data = data["maps"][str(key)]
        raster = np.frombuffer(b64decode(map_data["depths_i16le"]), dtype="<i2").reshape(map_data["shape"])
        assert [level["height_m"] for level in stats["floor_levels"]] == [25, 50, 100, 250, 500]
        enclosures = stats["enclosures"]
        if not enclosures:
            assert "enclosure_labels_i16le" not in map_data
            continue
        counts[key] = len(enclosures)
        labels = np.frombuffer(b64decode(map_data["enclosure_labels_i16le"]), dtype="<i2").reshape(raster.shape)
        assert set(np.unique(labels)) == set(range(len(enclosures) + 1))
        for i, enclosure in enumerate(enclosures, 1):
            floor = tuple(reversed(enclosure["floor"]["map_cell"]))
            floor_depth = enclosure["floor"]["depth_m"]
            depth = enclosure["boundary_depth_m"]
            assert floor_depth == raster[floor] and enclosure["height_above_floor_m"] == floor_depth - depth >= 25
            assert enclosure["native_cell_count"] >= 4
            patch, edges = flood(raster, floor, depth + 1)
            assert not edges and patch == set(zip(*np.where(labels == i)))
            assert len(patch) == enclosure["sample_count"]
            connected, edges = flood(raster, floor, depth)
            witness = tuple(reversed(enclosure["limiting_cell"]))
            assert tuple(reversed(enclosure["boundary_cell"])) in edges
            assert witness in connected and raster[witness] == depth
            assert native[tuple(enclosure["limiting_native_cell"])] == (-depth, enclosure["tid"])
            assert native[tuple(enclosure["floor"]["native_cell"])] == (-floor_depth, enclosure["floor"]["tid"])
            cell_area = stats["survey_area_km2"] / stats["sample_count"]
            assert abs(enclosure["area_km2"] - len(patch) * cell_area) < .0006
            assert abs(enclosure["volume_km3"] - sum(int(raster[position]) - depth for position in patch) * cell_area / 1000) < .00006
    assert counts == {6136: 4, 889588: 9, 5740: 6, 889160: 1}
    assert features[889160]["bathymetry"]["enclosures"][0]["area_km2"] == 35.269


def main():
    data = json.loads(OUTPUT.read_bytes())
    inventory = json.loads((ROOT / "almanac/seafloor-inventory.json").read_bytes())
    bank_features = verify_banks(inventory)
    verify_shoals(inventory)
    verify_saddles(inventory)
    verify_calderas(inventory)
    records = {item["id"]: item for item in inventory["records"] if item["type"] == "Basin"}
    basins = {item["id"]: item for item in data["features"]}
    assert basins.keys() == records.keys() and len(basins) == 277
    mapped = {key for key, item in basins.items() if item["bathymetry"]}
    assert mapped == {key for key, item in records.items() if item["outline_area_km2"] is not None}
    assert len(mapped) == 73 and set(data["maps"]) == {str(key) for key in mapped}
    with ZipFile(ARCHIVE) as archive:
        raw = archive.read(CELLS)
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 146680
    for item in inventory["records"]:
        grid = item["locator_sample"]
        key = grid["row"], grid["column"]
        if key in native:
            assert native[key] == (grid["elevation_m"], grid["tid"])
    totals = Counter()
    for key, item in basins.items():
        coverage = records[key]
        assert coverage["atlas_type"] == "basin"
        area = item["outline_area_km2"]
        statistics = item["bathymetry"]
        if not statistics:
            assert coverage["status"] == "locator_processed"
            continue
        evidence = data["maps"][str(key)]
        raster = np.frombuffer(b64decode(evidence["depths_i16le"]), dtype="<i2").reshape(evidence["shape"])
        wet = raster[raster > 0].astype(np.int64)
        sample_count = statistics["sample_count"]
        assert np.sum(raster >= -1) == sample_count >= len(wet) == statistics["wet_count"]
        assert sum(statistics["tid_counts"].values()) == len(wet)
        totals["samples"] += sample_count
        totals["wet"] += len(wet)
        if statistics.get("limit"):
            assert key == 2530 and coverage["status"] == "profile_coverage_gap"
            assert coverage["profile_limit"] == statistics["limit"] and len(wet) == 0 and sample_count == 1882
            continue
        assert coverage["status"] == "profiled"
        totals["supported"] += 1
        assert np.bincount(np.minimum(wet // BAND_M, 23), minlength=24).tolist() == statistics["band_counts"]
        quantiles = np.quantile(wet, [.1, .5, .9], method="inverted_cdf").tolist()
        assert quantiles == [statistics[field] for field in ("depth_p10_m", "depth_p50_m", "depth_p90_m")]
        assert statistics["supported_area_km2"] == round(area * len(wet) / sample_count, 1)
        volume = round(float(np.maximum(wet - VOLUME_PLANE_M, 0).sum()) * (area / sample_count) / 1000, 3)
        assert volume == statistics["volume_below_3000m_km3"]
        cell = statistics["deepest_sample"]
        column, row = cell["map_cell"]
        assert cell["depth_m"] == raster[row, column] == max(wet)
        assert native[tuple(cell["native_cell"])] == (-cell["depth_m"], cell["tid"])
    assert totals == {"samples": 146680, "wet": 143806, "supported": 72}
    assert basins[6216]["bathymetry"]["band_counts"][9] == 2966
    assert basins[1832]["bathymetry"]["depth_p50_m"] == 2800

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=ROOT)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/almanac"
        try:
            with sync_playwright() as playwright:
                with closing(playwright.chromium.launch(executable_path=os.environ.get("OSW_TEST_BROWSER"))) as browser:
                    page = browser.new_page(viewport={"width": 1280, "height": 900}, accept_downloads=True)
                    page.set_default_timeout(12000)
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(f"{base}/basins.html?feature=6216&band=4500#basin-distribution")
                    expect(page.locator("#basin-status")).to_contain_text("277 named GEBCO basins · 73 mapped outlines surveyed · 72 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Tasman Basin")
                    expect(page.locator("#basin-facts")).to_contain_text("4,688 m")
                    expect(page.locator("#basin-band-note")).to_contain_text("72.9%")
                    expect(page.get_by_label("Depth band to highlight")).to_have_value("9")
                    image = page.locator("#basin-map image")
                    initial = image.get_attribute("href")
                    assert initial.startswith("data:image/png;")
                    page.locator('#basin-histogram [data-band="8"]').click()
                    expect(page.get_by_label("Depth band to highlight")).to_have_value("8")
                    assert image.get_attribute("href") != initial
                    link = page.get_by_role("link", name="Link to this basin").get_attribute("href")
                    assert "band=4000" in link
                    page.goto(f"{base}/basins.html{link}")
                    expect(page.get_by_label("Depth band to highlight")).to_have_value("8")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download depth bands (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert sum(int(row["submerged_samples"]) for row in rows) == 4069
                    assert next(row for row in rows if row["shallower_depth_m"] == "4500")["submerged_samples"] == "2966"
                    page.get_by_label("Coverage", exact=True).select_option("limited")
                    expect(page.locator("#basin-name")).to_have_text("Quar Basin")
                    expect(page.locator("#basin-facts")).to_contain_text("0 of 1,882")
                    expect(page.locator("#basin-limit")).to_contain_text("ice-surface grid")
                    expect(page.locator("#basin-distribution")).to_be_hidden()
                    page.goto(f"{base}/seafloor-inventory.html?type=Basin&feature=6216")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?feature=6216#basin-distribution")
                    page.set_viewport_size({"width": 390, "height": 844})
                    page.get_by_role("link", name="Open depth distribution").click()
                    expect(page.locator("#basin-name")).to_have_text("Tasman Basin")
                    page.get_by_text("Browse the depth-band table").click()
                    expect(page.locator("#basin-rows tr").first).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    page.set_viewport_size({"width": 1280, "height": 900})
                    page.goto(f"{base}/basins.html?type=bank&feature=6202&shallow=200#bank-distribution")
                    expect(page.locator("#basin-title")).to_have_text("Banks")
                    expect(page.locator("#basin-status")).to_contain_text("417 named GEBCO banks · 55 mapped outlines surveyed · 53 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Pūkākī Bank")
                    expect(page.locator("#basin-facts")).to_contain_text("1,324.1 km²")
                    expect(page.locator("#basin-facts")).to_contain_text("0 sampled cells")
                    expect(page.locator("#basin-band-note")).to_contain_text("39.2%")
                    expect(page.get_by_label("Depth range to highlight")).to_have_value("under-200")
                    image = page.locator("#basin-map image")
                    prior = image.get_attribute("href")
                    page.get_by_label("Depth range to highlight").select_option("under-100")
                    expect(page.locator("#basin-band-note")).to_contain_text("Shallower than 100 m", ignore_case=True)
                    assert image.get_attribute("href") != prior
                    link = page.get_by_role("link", name="Link to this bank").get_attribute("href")
                    assert "shallow=100" in link and "type=bank" in link
                    page.goto(f"{base}/basins.html{link}")
                    expect(page.get_by_label("Depth range to highlight")).to_have_value("under-100")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download depth bands (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert sum(int(row["submerged_samples"]) for row in rows) == bank_features[6202]["bathymetry"]["wet_count"]
                    assert next(row for row in rows if row["deeper_depth_m"] == "100")["submerged_samples"] == "2"
                    page.get_by_label("Coverage", exact=True).select_option("limited")
                    expect(page.locator("#basin-matches")).to_have_text("2 of 417 banks match.")
                    expect(page.locator("#basin-facts")).to_contain_text("1 of 1")
                    expect(page.locator("#basin-distribution")).to_be_hidden()
                    page.goto(f"{base}/seafloor-inventory.html?type=Bank&feature=6202")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=bank&feature=6202#bank-distribution")
                    page.set_viewport_size({"width": 390, "height": 844})
                    page.get_by_role("link", name="Open depth distribution").click()
                    expect(page.locator("#basin-name")).to_have_text("Pūkākī Bank")
                    page.get_by_text("Browse the depth-band table").click()
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    page.goto(f"{base}/basins.html?type=shoal")
                    expect(page.locator("#basin-status")).to_have_text("25 named GEBCO shoals · 6 mapped outlines surveyed · 2 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Nachtigaller Shoal")
                    expect(page.locator("#basin-band-note")).to_contain_text("9.82 km²")
                    expect(page.locator("#basin-band-note")).to_contain_text("5.61 × 2.73 km")
                    expect(page.get_by_label("Depth band or threshold")).to_have_value("under-50")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download shallow areas (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 4 and rows[2]["largest_patch_width_km"] == "2.73" and rows[3]["area_in_outline_km2"] == "19.38"
                    page.get_by_label("Shoal", exact=True).select_option("889189")
                    expect(page.locator("#basin-facts")).to_contain_text("48 m")
                    expect(page.locator("#basin-facts")).to_contain_text("343 m")
                    expect(page.locator("#basin-limit")).to_contain_text("does not resolve the shoal depth")
                    page.goto(f"{base}/seafloor-inventory.html?type=Shoal&feature=890319")
                    page.get_by_role("link", name="Open grid coverage map").click()
                    expect(page.locator("#basin-name")).to_have_text("Matahari Shoal")
                    expect(page.locator("#basin-sampling")).to_contain_text("1 distinct native cell")
                    expect(page.locator("#basin-map [data-native-cell]")).to_have_count(3)
                    expect(page.locator("#basin-histogram-figure")).to_be_hidden()
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download native grid cells (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 3 and rows[2] == {"row": "20254", "column": "68769", "elevation_m": "-1", "tid": "44"}
                    page.goto(f"{base}/seafloor-inventory.html?type=Shoals&feature=1054")
                    page.get_by_role("link", name="Open atlas record").click()
                    expect(page.locator("#basin-name")).to_have_text("French Frigate Shoals")
                    expect(page.locator("#basin-distribution")).to_be_hidden()
                    expect(page.locator("#basin-inventory")).to_have_attribute("href", "seafloor-inventory.html?type=Shoals&feature=1054")
                    page.goto(f"{base}/seafloor-inventory.html?type=Saddle&feature=2935")
                    page.get_by_role("link", name="Open saddle survey").click()
                    expect(page.locator("#basin-status")).to_have_text("13 named saddles · 9 mapped surveys · 3 with paired sections")
                    expect(page.locator("#basin-name")).to_have_text("South Tasman Saddle")
                    expect(page.locator("#basin-band-note")).to_contain_text("2,971 m")
                    expect(page.locator("#basin-facts")).to_contain_text("4.4 km")
                    expect(page.locator("#basin-map [data-saddle-axis]")).to_have_count(2)
                    expect(page.locator("#basin-histogram [data-saddle-profile]")).to_have_count(2)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download paired saddle sections (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 30 and {row["depth_m"] for row in rows if row["offset_km"] == "0"} == {"2971"}
                    page.get_by_label("Coverage", exact=True).select_option("saddle")
                    expect(page.locator("#basin-matches")).to_have_text("3 of 13 saddles match.")
                    page.get_by_label("Coverage", exact=True).select_option("measured")
                    page.get_by_label("Saddle", exact=True).select_option("888904")
                    expect(page.locator("#basin-limit")).to_contain_text("No paired sections")
                    expect(page.locator("#basin-distribution")).to_be_visible()
                    expect(page.locator("#basin-histogram [data-band]").first).to_be_visible()
                    page.get_by_label("Coverage", exact=True).select_option("gazetteer")
                    expect(page.locator("#basin-name")).to_have_text("Bérrio Saddle")
                    expect(page.locator("#basin-distribution")).to_be_hidden()
                    page.goto(f"{base}/seafloor-inventory.html?type=Caldera&feature=889160")
                    page.get_by_role("link", name="Open depth distribution").click()
                    expect(page.locator("#basin-status")).to_have_text("11 named calderas · 8 mapped outlines · 8 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Monowai Caldera")
                    expect(page.locator("#basin-band-note")).to_contain_text("502 m above the floor")
                    expect(page.locator("#basin-band-note")).to_contain_text("35.27 km²")
                    expect(page.locator("#basin-map [data-enclosure-limit='1100']")).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download enclosed floors (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 1 and rows[0]["floor_depth_m"] == "1602" and rows[0]["volume_km3"] == "8.7603"
                    page.get_by_label("Coverage", exact=True).select_option("enclosed")
                    expect(page.locator("#basin-matches")).to_have_text("4 of 11 calderas match.")
                    page.get_by_label("Caldera", exact=True).select_option("889588")
                    page.get_by_label("Map layer or depth band").select_option("enclosure-2")
                    expect(page.locator("#basin-band-note")).to_contain_text("1,036.26 km²")
                    page.reload()
                    expect(page.get_by_label("Map layer or depth band")).to_have_value("enclosure-2")
                    page.get_by_label("Map layer or depth band").select_option("")
                    page.reload()
                    expect(page.get_by_label("Map layer or depth band")).to_have_value("")
                    page.get_by_label("Coverage", exact=True).select_option("outline")
                    page.get_by_label("Caldera", exact=True).select_option("889451")
                    expect(page.locator("#basin-limit")).to_contain_text("did not resolve an enclosed depression")
                    expect(page.locator("#basin-distribution-title")).to_have_text("Connected depression floor")
                    page.get_by_label("Coverage", exact=True).select_option("gazetteer")
                    expect(page.locator("#basin-name")).to_have_text("Albacora Caldera")
                    expect(page.locator("#basin-distribution")).to_be_hidden()
                    assert not errors, errors
        finally:
            server.shutdown()
            thread.join()
    print("PASS: basin, bank, shoal, saddle, and caldera surveys, 144 depth distributions, linked views and CSV")


if __name__ == "__main__":
    main()
