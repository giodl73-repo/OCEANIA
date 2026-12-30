"""Cross-check the complete seafloor inventory against the native terrain and mapped surveys."""

from collections import Counter, defaultdict
import csv
import hashlib
from io import StringIO
import json
import re
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import numpy as np
from scipy.spatial import ConvexHull
from shapely import from_wkt

from build_seafloor_gazetteer_v1 import GEOD, ROOT, SOURCE
from build_seafloor_inventory_v1 import ARCHIVE, OUTPUT, PAGES, match_inventory
from seafloor_dimensions import dimension_facts
from seafloor_terrain import CENTRE, MID, OUTPUT as TERRAIN, SIZE, STEP_KM, local_extremum, patch_dimensions, read_terrain, width


def check_width(values, addresses, index, level, high, observed):
    """Find the connected interval independently, keeping unsupported positions as gaps."""
    signed = np.where(values > 0, level - values if high else values - level, -1)
    if signed[index] < 0:
        assert observed is None
        return
    left = np.flatnonzero(signed[:index] < 0)
    right = np.flatnonzero(signed[index:] < 0) + index
    if not len(left) or not len(right):
        assert observed is None
        return
    a, b = left[-1], right[0]
    if not (values[a] and values[b]) or len(set(addresses[a + 1:b])) < 2:
        assert observed is None
        return
    start = (a + signed[a] / (signed[a] - signed[a + 1]) - MID) * STEP_KM
    end = (b - signed[b] / (signed[b] - signed[b - 1]) - MID) * STEP_KM
    assert observed is not None and abs(start - observed[0]) < .00051 and abs(end - observed[1]) < .00051
    assert abs(end - start - observed[2]) < .00501


def check_patch_dimensions(seen, patch):
    """Test every edge orientation of a hull built independently from all four corners of every square."""
    corners = np.asarray(list(seen))[:, None, :] + np.array([[0, 0], [1, 0], [1, 1], [0, 1]])
    points = corners.reshape(-1, 2) * STEP_KM
    hull = points[ConvexHull(points).vertices]
    axes = np.roll(hull, 1, axis=0) - hull
    axes /= np.linalg.norm(axes, axis=1)[:, None]
    along = np.ptp(hull @ axes.T, axis=0)
    across = np.ptp(hull @ (axes[:, ::-1] * [-1, 1]).T, axis=0)
    minimum = np.isclose(along * across, np.min(along * across), rtol=1e-10)
    lengths = np.maximum(along, across)
    widths = np.minimum(along, across)
    assert np.any(minimum & (np.abs(lengths - patch["span_km"]) <= .005001)
                  & (np.abs(widths - patch["width_km"]) <= .005001)), patch


def check_extremum(point, depth, addresses):
    col, row = point["position"]
    high = point["kind"] == "high"
    anchor = point["depth_m"]
    assert depth[row, col] == anchor
    rim_cells = point.get("core_radius_km", 4) / STEP_KM - 1
    assert (row - MID)**2 + (col - MID)**2 <= rim_cells**2
    axes = ((depth[row], addresses[row], col, "ew"), (depth[::-1, col], addresses[::-1, col], 2 * MID - row, "sn"))
    flanks = []
    for values, cells, index, direction in axes:
        for sign in (-1, 1):
            by_cell = {}
            for offset in range(1, 37):
                i = index + sign * offset
                if not 0 <= i < len(values) or not values[i]:
                    break
                if offset >= 12:
                    by_cell[cells[i]] = values[i]
            assert len(by_cell) >= 10
            flanks.append(float(np.median(list(by_cell.values()))))
        for w in point["widths"]:
            level = anchor + (1 if high else -1) * w["offset_m"]
            assert w["offset_m"] <= point["relief_m"]
            check_width(values, cells, index, level, high, w[direction])
    assert point["flanks_m"] == flanks
    assert point["relief_m"] == (min(flanks) - anchor if high else anchor - max(flanks)) >= 25
    patch = point["patch"]
    if patch is None:
        assert point["relief_m"] < point["plane_m"]
        return
    stack, seen = [(row, col)], set()
    open_patch = False
    volume = 0
    while stack:
        y, x = stack.pop()
        if (y, x) in seen:
            continue
        if not (0 <= y < SIZE and 0 <= x < SIZE and depth[y, x] > 0):
            open_patch = True
            continue
        distance = (depth[y, x] - anchor) * (1 if high else -1)
        if distance >= point["plane_m"]:
            continue
        seen.add((y, x))
        volume += int(point["plane_m"] - distance)
        stack.extend(((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)))
    if open_patch:
        assert patch["status"] == "open"
    elif len({addresses[cell] for cell in seen}) < 4:
        assert patch["status"] == "too_small"
    else:
        assert patch["status"] == "closed"
        assert patch["area_km2"] == len(seen) * .25 and patch["positions"] == len(seen)
        assert patch["volume_km3"] == round(volume / 4000, 3)
        check_patch_dimensions(seen, patch)


def check_mapped(records, receipt):
    raw = (OUTPUT.parent / receipt["file"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == receipt["sha256"]
    data = json.loads(raw)
    with ZipFile(ARCHIVE.with_name(receipt["archive"])) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = np.asarray(json.loads(raw), dtype=np.int64)
    ids = native[:, 0] * 86400 + native[:, 1]
    assert np.all(np.diff(ids) > 0) and len(ids) == data["source"]["cell_count"] == 543257
    features = {f["id"]: f for f in data["features"]}
    assert len(features) == len(data["features"]) == receipt["count"] == 244
    assert set(features) == {r["id"] for r in records.values() if r["status"] != "profiled"
                             and (r["outline_area_km2"] is not None or r["reference_line_km"] is not None)}
    counts = Counter()
    for key, f in features.items():
        r = records[key]
        assert (r["type"], r["state_id"]) == (f["type"], f["state_id"])
        m = r["mapped_survey"]
        counts[m["kind"], bool(m["limit"])] += 1
        assert r["coverage"] == ("local" if m["limit"] else "mapped")
        if m["kind"] == "line":
            stations = [s for part in f["parts"] for s in part["stations"]]
            assert len(stations) == m["sections"]
            assert m["paired_flanks"] == sum(s["contrast_m"] is not None for s in stations)
            for s in stations:
                if s["contrast_m"] is not None:
                    assert s["flank_depths_m"][1] - s["flank_depths_m"][0] == s["contrast_m"]
        else:
            assert str(key) in data["maps"]
            assert (m["wet_native_count"] < 10) == bool(m["limit"])
            if not m["limit"]:
                assert m["median_depth_m"] == f["bathymetry"]["depth_p50_m"]
                assert sum(f["bathymetry"]["band_counts"]) == f["bathymetry"]["wet_count"]
    assert counts == {("outline", False): 128, ("outline", True): 24, ("line", False): 91, ("line", True): 1}
    assert sum(f["coverage"].get("supported", 0) for f in features.values()) == 1406
    assert sum(sum(f["coverage"].values()) for f in features.values()) == 1428
    assert sum(r["type"] == "Ridge" and r.get("mapped_survey", {}).get("kind") == "outline"
               and r["coverage"] == "mapped" for r in records.values()) == 105
    return ids, native


def check_names(records, items, source):
    with ZipFile(SOURCE) as archive:
        raw = archive.read(source["file"])
    assert SOURCE.name == source["archive"] and hashlib.sha256(raw).hexdigest() == source["sha256"]
    census = {}
    for row in csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline="")):
        point = from_wkt(row["Coordinates"])
        address = (row["Specific Term"].strip(), row["Generic Term"], round(point.x, 7), round(point.y, 7))
        assert address not in census
        census[address] = row
    zero, reversed_dates = set(), set()
    for item in items:
        key = int(item["featureId"])
        record = records[key]
        row = census.pop((record["name"], record["type"], *(round(v, 7) for v in record["locator"])))
        name = record["naming"]
        for role in ("discoverer", "proposer"):
            assert name[role] == (row[role.title()].strip() or None)
            assert name[role + "_id"] == item.get(role + "Id")
        assert name["origin"] == item.get("history") and name["notes"] == item.get("comments")
        assert name["meetings"] == [entry.strip() for entry in item["meetings"]]
        assert name["version"] == item["version"] and name["updated"] == item["timeLastUpdated"]
        assert name["proposal_year"] == (int(row["Year of Proposal"] or 0) or None)
        assert name["discovery_year"] == (int(row["Year of Discovery"] or 0) or None)
        assert bool(name.get("discovery_year_zero")) == (row["Year of Discovery"] == "0")
        if name.get("discovery_year_zero"):
            zero.add(key)
        if name["proposal_year"] and name["discovery_year"] and name["proposal_year"] < name["discovery_year"]:
            reversed_dates.add(key)
    assert not census
    assert zero == {318, 541, 1994, 2091, 2301, 3417}
    assert reversed_dates == {6045, 5840, 2717, 6001}
    assert source["counts"] == {"origin": 4084, "notes": 2881, "discoverer": 2301, "discovery_year": 2246,
                                "proposer": 3576, "proposal_year": 3550, "meetings": 3698}
    for field, expected in source["counts"].items():
        assert sum(bool(r["naming"][field]) for r in records.values()) == expected
    others = [r for r in records.values() if not r["atlas_type"]]
    assert len(others) == 51 and len({r["type"] for r in others}) == 31
    assert Counter(r["coverage"] for r in others) == {"mapped": 30, "local": 21}


def check_reported(records, items, summary):
    """Independently account for all source numbers, including ranges, repeated parts and depths."""
    counts = Counter()
    for item in items:
        key = int(item["featureId"])
        reported = records[key]["reported"]
        for api, field in (("minDepth", "min_depth_m"), ("maxDepth", "max_depth_m"),
                           ("totalRelief", "relief_m"), ("dimension", "dimensions")):
            assert item.get(api) == reported[field]
        low, high, relief = (reported[x] for x in ("min_depth_m", "max_depth_m", "relief_m"))
        check = "incomplete" if None in (low, high, relief) else (
            "reversed_depths" if low > high else "equal" if high == low + relief else "different_relief")
        assert reported.get("depth_check", "incomplete") == check
        counts[check] += 1
        if "dimension" not in item:
            assert "sizes" not in reported
            continue
        facts = reported["sizes"]
        counts["records"] += 1
        counts["quantities"] += len(facts)
        counts["unclear"] += any(f.get("unit_unclear") for f in facts)
        counts["range"] += any("range_to" in f for f in facts)
        counts["axes"] += any(f["kind"] == "axis_1" for f in facts)
        # Exclude ordinals, counts of peaks and the exponent in a unit such as km2.
        source = re.sub(r"(\d)[, ](?=\d{3}(?!\d))", r"\1", item["dimension"])
        tokens = re.findall(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?", re.sub(r"\d+(?:st|nd|rd| peaks)", "", source))
        assert [float(x) for x in tokens] == [f[k] for f in facts for k in ("value", "range_to") if k in f], key
        for f in facts:
            assert bool(f.get("unit_unclear")) == (f["unit"] in ("M", "M²", "nm", "miles"))
            assert f["unit"] in item["dimension"].replace("km2", "km²").replace("km3", "km³")
            if f["kind"] == "area":
                assert f["unit"] in ("km²", "M²")
            if f["kind"] == "volume":
                assert f["unit"] == "km³"
    assert (counts["records"], counts["quantities"], counts["range"], counts["unclear"], counts["axes"]) == (
        1852, 3546, 38, 20, 1563)
    assert summary == {"records": 1852, "quantities": 3546, "depth_checks": {
        "incomplete": 3167, "equal": 2166, "different_relief": 24, "reversed_depths": 1}}
    assert all(counts[key] == value for key, value in summary["depth_checks"].items())
    assert records[188]["reported"]["depth_check"] == "reversed_depths"
    assert records[6004]["reported"]["sizes"][1]["range_to"] == 25
    assert [x["scope"] for x in records[6117]["reported"]["sizes"]] == ["base", "base", "top", "top"]
    assert records[6139]["reported"]["sizes"][-1]["qualifier"] == "approximate"
    assert [x["qualifier"] for x in records[6175]["reported"]["sizes"][:2]] == ["at least", "up to"]
    assert dimension_facts("75 km x 5-12 km")[1] == {"kind": "axis_2", "unit": "km", "value": 5, "range_to": 12}
    print(f"Verified {counts['quantities']:,} reported quantities for {counts['records']:,} named features")


def check_neighbours(records):
    """Check the spatial index against a complete, unpruned geodesic search."""
    ids = np.asarray(sorted(records))
    lon, lat = np.asarray([records[key]["locator"] for key in ids]).T
    for i, key in enumerate(ids):
        bearings, _, distances = GEOD.inv(np.full_like(lon, lon[i]), np.full_like(lat, lat[i]), lon, lat)
        distances[i] = np.inf
        nearest = records[key]["nearest"]
        indices = np.argsort(distances, kind="stable")[:5]
        assert [n[0] for n in nearest] == ids[indices].tolist(), key
        for j, (_, metres, azimuth) in zip(indices, nearest, strict=True):
            assert abs(metres - distances[j]) <= .5
            if distances[j] == 0:
                assert azimuth is None
            else:
                assert 0 <= azimuth < 360 and abs((azimuth - bearings[j] + 180) % 360 - 180) < .050001
    print(f"Verified {len(ids) * 5:,} neighbour links against every WGS84 locator")


def test_all_records():
    data = json.loads(OUTPUT.read_bytes())
    records = {r["id"]: r for r in data["records"]}
    with ZipFile(ARCHIVE) as archive:
        items = match_inventory({page: archive.read(page) for page in PAGES})
    assert len(records) == len(items) == data["count"] == 5358
    assert {int(x["featureId"]): (int(x["featureStateId"]), x["genericTerm"], x["name"].strip()) for x in items} == {
        k: (r["state_id"], r["type"], r["name"]) for k, r in records.items()}
    assert len(data["types"]) == 83
    check_names(records, items, data["sources"]["naming"])
    check_reported(records, items, data["reported_dimensions"])
    check_neighbours(records)
    assert Counter(r["coverage"] for r in records.values()) == data["coverage"] == {
        "specialist": 2920, "mapped": 219, "local": 2219}
    assert data["statuses"] == {"profiled": 2920, "locator_processed": 2229, "profile_coverage_gap": 209}
    mapped_ids, native = check_mapped(records, data["sources"]["mapped"])
    raw = (TERRAIN / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == data["sources"]["terrain"]["sha256"]
    manifest = json.loads(raw)
    assert len(manifest["packs"]) == 84
    assert {p.name for p in TERRAIN.glob("*.bin")} == {p["file"] for p in manifest["packs"]}
    visited, counts = set(), Counter()
    locators_by_cell, extrema_by_cell = defaultdict(set), defaultdict(set)
    for key, pack, addresses, z, tid, bed in read_terrain(manifest):
        r = records[key]
        t = r["terrain"]
        assert key not in visited and t["pack"] == pack
        visited.add(key)
        assert (r["coverage"] == "specialist") == (r["status"] == "profiled")
        sample = r["locator_sample"]
        assert addresses[CENTRE] == sample["row"] * 86400 + sample["column"]
        locators_by_cell[int(addresses[CENTRE])].add(key)
        assert (z[CENTRE], tid[CENTRE]) == (sample["elevation_m"], sample["tid"])
        # Independently acquired native reads must agree for every position shared by the two datasets.
        indices = np.searchsorted(mapped_ids, addresses).clip(max=len(native) - 1)
        shared = mapped_ids[indices] == addresses
        assert np.array_equal(z[shared], native[indices[shared], 2])
        assert np.array_equal(tid[shared], native[indices[shared], 3])
        counts["overlap"] += int(shared.sum())
        if bed is not None:
            assert t["grid"] == "bed" and t["bed_at_locator_m"] == bed[CENTRE]
            assert sample["depth_m"] is None and r["locator"][1] < -60 and "depth_m" not in t
            values, valid, quantiles = bed, bed != -32767, t["bed_elevation_m"]
            counts["bed"] += 1
        else:
            assert t["grid"] == "surface"
            valid = (z < 0) & (z >= -12000) & (tid > 0) & (tid < 127)
            values = np.where(valid, -z, 0).astype(int)
            quantiles = t["depth_m"]
            assert t["distinct_cells"] == sum(t["source_cells"].values())
            assert t["direct_cells"] == sum(count for code, count in t["source_cells"].items() if 10 <= int(code) <= 17)
            e = t["extremum"]
            if "wider_search_status" in t:
                assert r["coverage"] == "local"
                original = local_extremum(r["type"], values, addresses)
                assert original["status"] == "edge"
                wider = local_extremum(r["type"], values, addresses, core_km=8)
                assert wider["status"] == t["wider_search_status"]
                assert e == ({**wider, "core_radius_km": 8} if wider["status"] == "resolved" else original)
                counts["wider_attempts"] += 1
                counts["wider_resolved"] += wider["status"] == "resolved"
            elif r["coverage"] == "local":
                assert e["status"] != "edge"
            if e["status"] == "resolved":
                check_extremum(e, values, addresses)
                col, row = e["position"]
                extrema_by_cell[int(addresses[row, col])].add(key)
                counts[e["kind"]] += 1
                counts["paired"] += any(w["ew"] and w["sn"] for w in e["widths"])
                counts["closed"] += (e["patch"] or {}).get("status") == "closed"
            else:
                assert "widths" not in e and "patch" not in e
            if "shallow_spans" in t:
                counts["shallow"] += 1
                counts["spans"] += any(w["ew"] or w["sn"] for w in t["shallow_spans"])
                for w in t["shallow_spans"]:
                    plane = w["level_m"]
                    assert np.count_nonzero(valid & (values < plane)) == w["positions_shallower"]
                    if not valid[CENTRE] or values[CENTRE] >= plane:
                        assert not w["ew"] and not w["sn"]
                    else:
                        check_width(values[MID], addresses[MID], MID, plane, True, w["ew"])
                        check_width(values[::-1, MID], addresses[::-1, MID], MID, plane, True, w["sn"])
        assert [valid[MID].sum(), valid[:, MID].sum()] == t["section_counts"] and min(t["section_counts"]) >= 40
        assert t["positions"] == valid.sum() and t["distinct_cells"] == len(np.unique(addresses[valid]))
        ordered = np.sort(values[valid])
        assert [ordered[max(0, (p * len(ordered) + 9) // 10 - 1)] for p in (0, 1, 5, 9, 10)] == quantiles
        assert 0 < t["slope_count"] <= (SIZE - 2)**2 and 0 <= t["median_slope_deg"] < 90
        if "local_traces" in r:
            counts["overlay"] += 1
            assert not r["geometry_issue"]
            for kind, paths in r["local_traces"].items():
                assert kind in ("outlines", "lines", "points")
                for path in paths:
                    assert np.max(np.abs(path)) <= 24
    assert visited == set(records) and counts["overlap"] == 209647
    expected_shared = {}
    for address, ids in extrema_by_cell.items():
        for key in ids:
            locators = sorted(locators_by_cell[address] - {key})
            extrema = sorted(ids - {key})
            if locators or extrema:
                expected_shared[key] = {"native_cell": list(divmod(address, 86400)),
                                        "other_locators": locators, "other_extrema": extrema}
    observed_shared = {key: r["terrain"]["shared_extremum_cell"] for key, r in records.items()
                       if "shared_extremum_cell" in r["terrain"]}
    assert observed_shared == expected_shared and len(observed_shared) == 46
    assert (counts["bed"], counts["high"], counts["low"], counts["paired"], counts["closed"]) == (10, 2480, 191, 2634, 2158)
    assert (counts["wider_attempts"], counts["wider_resolved"]) == (955, 393)
    assert (counts["shallow"], counts["spans"], counts["overlay"]) == (553, 210, 2709)
    print(f"Verified {len(visited):,} IDs and {counts['overlap']:,} positions shared with the independent mapped-cell archive")


def test_documented_term_coverage():
    """Keep both the short tour and the full 83-term table aligned with the approved inventory."""
    data = json.loads(OUTPUT.read_bytes())
    counts = Counter((r["type"], r["coverage"]) for r in data["records"])
    guide = (ROOT / "almanac/README.md").read_text(encoding="utf-8")
    table = guide.split("| GEBCO term | Records |", 1)[1].split("</details>", 1)[0]
    terms = set()
    for line in table.splitlines():
        if not line.startswith("| ["):
            continue
        link, *columns = (cell.strip() for cell in line.strip("|").split("|"))
        term, target = link[1:-1].split("](")
        assert term not in terms
        terms.add(term)
        url = urlsplit(target)
        assert url.path == "seafloor-inventory.html" and url.fragment == "inventory-world"
        assert parse_qs(url.query) == {"type": [term], "map": ["world"]}
        assert columns == [f"{data['types'][term]:,}", *(f"{counts[term, c]:,}" for c in ("specialist", "mapped", "local"))]
    assert terms == set(data["types"])
    totals = [data["count"], *(data["coverage"][k] for k in ("specialist", "mapped", "local"))]
    assert "| **Total** | " + " | ".join(f"**{n:,}**" for n in totals) + " |" in table
    overview = (ROOT / "README.md").read_text(encoding="utf-8")
    examples = overview.split("## Inside the seafloor collection", 1)[1].split("**How much is measured?", 1)[0]
    shown = re.findall(r"([A-Z][a-zA-Z ]+) \(([0-9,]+)\)", examples)
    assert shown and all(data["types"][term] == int(count.replace(",", "")) for term, count in shown)
    print(f"Verified {len(terms)} documented terms and {len(shown)} README examples")


def test_measurement_limits():
    ids = np.arange(SIZE**2).reshape(SIZE, SIZE)
    bowl = np.full((SIZE, SIZE), 4000)
    bowl[MID - 2:MID + 3, MID - 2:MID + 3] = 4500
    result = local_extremum("Basin", bowl, ids)
    assert result["relief_m"] == 500 and result["kind"] == "low"
    assert result["plane_m"] == 100
    assert result["patch"]["area_km2"] == 6.25 and result["patch"]["volume_km3"] == .625
    assert result["patch"]["span_km"] == result["patch"]["width_km"] == 2.5
    # A diagonal band has a longer axis than either fixed-direction crossing.
    diagonal = np.abs(np.arange(10)[:, None] - np.arange(10)) <= 1
    assert patch_dimensions(diagonal) == (7.07, 1.41)
    assert local_extremum("UNKNOWN", bowl, ids) == {"status": "context"}
    bowl[MID, MID + 8] = 4500
    assert local_extremum("Basin", bowl, ids)["status"] == "edge"
    bowl[MID, MID + 8] = 0
    assert local_extremum("Basin", bowl, ids)["status"] == "incomplete_core"
    bowl[MID, MID + 8] = 4000
    bowl[MID, MID + 11] = 0
    assert local_extremum("Basin", bowl, ids)["status"] == "incomplete_flanks"
    section = bowl[MID].copy()
    section[MID + 1] = 0
    assert width(section, ids[MID], MID, 4250, False) is None
    assert width(bowl[MID], np.zeros(SIZE), MID, 4250, False) is None


if __name__ == "__main__":
    test_documented_term_coverage()
    test_measurement_limits()
    test_all_records()
