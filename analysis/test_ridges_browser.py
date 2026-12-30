"""Verify the ridge survey evidence, interactive station links, and downloads."""

from collections import Counter, deque
from contextlib import closing
from base64 import b64decode
import csv
from functools import partial
import hashlib
from http.server import ThreadingHTTPServer
from itertools import combinations
import json
import math
import os
from statistics import median
from struct import iter_unpack
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

import build_abyssal_plains_v1 as plains
import build_fracture_zones_v1 as fractures
import build_escarpments_v1 as escarpments
import build_hill_groups_v1 as hill_groups
import build_plateaus_v1 as plateaus
import build_reefs_v1 as reefs
import build_rises_v1 as rises
import build_seamount_groups_v1 as seamount_groups
import build_sea_channels_v1 as channels
import build_terraces_v1 as terraces
import build_spurs_v1 as spurs
import build_valleys_v1 as valleys
from build_ridges_v1 import ARCHIVE, CELLS, OFFSETS, OUTPUT, SECTIONS
from test_seafloor_browser import QuietHandler, ROOT


def verify_fractures(inventory):
    records = {item["id"]: item for item in inventory["records"] if item["type"] == "Fracture Zone"}
    data = json.loads(fractures.OUTPUT.read_bytes())
    cuts = json.loads(fractures.SECTIONS.read_bytes())["cuts"]
    features = {item["id"]: item for item in data["features"]}
    assert features.keys() == records.keys() and len(features) == 157
    mapped = {key for key, item in records.items() if item["reference_line_km"] is not None}
    assert len(mapped) == 143 and {key for key, item in features.items() if item["parts"]} == mapped
    assert {str(key) for key in mapped} == cuts.keys()
    with ZipFile(fractures.ARCHIVE) as archive:
        raw = archive.read(fractures.CELLS)
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, column): (elevation, tid) for row, column, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 625873
    count = Counter()
    contrasts = 0
    for key, item in features.items():
        assert records[key]["atlas_type"] == "fracture-zone"
        assert records[key]["status"] == ("profiled" if key in mapped else "locator_processed")
        for part in item["parts"]:
            assert all(a["distance_km"] < b["distance_km"] for a, b in zip(part["stations"], part["stations"][1:]))
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(OFFSETS)
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    assert tid == source and (depth is None or depth == -elevation and tid not in (None, 0))
                assert cut[len(cut) // 2][2] == station["trace_depth_m"]
                a, b = fractures.flank_medians(cut, OFFSETS, station["flank_band_km"])
                assert station["status"] == "supported" and a is not None and b is not None
                assert station["flank_depths_m"] == [a, b] and b - a == station["contrast_m"]
                count["supported_sections"] += 1
                contrasts += abs(station["contrast_m"]) >= 250
                floor = station["trough"]
                if floor:
                    count["trough_sections"] += 1
                    i = floor["floor_index"]
                    assert floor["floor_depth_m"] == cut[i][2] and floor["relief_m"] >= 100
                    for width in floor["widths"]:
                        assert width["depth_m"] == floor["floor_depth_m"] - width["height_m"]
                        assert width["height_m"] <= floor["relief_m"] and width["start_km"] < OFFSETS[i] < width["end_km"]
    assert count == {"supported_sections": 2606, "trough_sections": 1063} and contrasts == 1253


def verify_valleys(inventory):
    records = {item["id"]: item for item in inventory["records"] if item["type"] == "Valley"}
    data = json.loads(valleys.OUTPUT.read_bytes())
    cuts = json.loads(valleys.SECTIONS.read_bytes())["cuts"]
    features = {item["id"]: item for item in data["features"]}
    assert features.keys() == records.keys() and len(features) == 102
    line = {key for key, item in features.items() if item["parts"]}
    outline = {key for key, item in features.items() if item["bathymetry"]}
    assert len(line) == 66 and len(outline) == 9 and len(line | outline) == 72
    assert {str(key) for key in line} == cuts.keys() and {str(key) for key in outline} == data["maps"].keys()
    assert line == {key for key, item in records.items() if item["reference_line_km"] is not None}
    assert outline == {key for key, item in records.items() if item["outline_area_km2"] is not None}
    with ZipFile(valleys.ARCHIVE) as archive:
        raw = archive.read(valleys.CELLS)
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 68432
    status = Counter()
    for key, feature in features.items():
        record = records[key]
        if key in outline:
            assert feature["bathymetry"]["wet_count"] >= 10
            witness = feature["bathymetry"]["deepest_sample"]
            assert native[tuple(witness["native_cell"])] == (-witness["depth_m"], witness["tid"])
        surveyed = bool(feature["coverage"].get("supported"))
        if surveyed or key in outline:
            assert record["status"] == "profiled"
        elif key in line:
            assert record["status"] == "profile_coverage_gap"
        else:
            assert record["status"] == "locator_processed"
        assert record["atlas_type"] == ("valley-outline" if key in outline and not surveyed else "valley")
        count = Counter()
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(valleys.OFFSETS) == 121
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    assert tid == source and (depth is None or depth == -elevation and tid not in (None, 0))
                count[station["status"]] += 1
                if station["status"] != "supported":
                    assert not station["widths"]
                    continue
                i = station["floor_index"]
                assert cut[i][2] == station["floor_depth_m"]
                assert abs(valleys.OFFSETS[i]) < station["floor_corridor_km"]
                assert min(station["flank_relief_m"]) == station["local_relief_m"] >= 50
                for width in station["widths"]:
                    assert width["height_m"] in (50, 100, 250) and width["height_m"] <= station["local_relief_m"]
                    assert width["depth_m"] == station["floor_depth_m"] - width["height_m"]
                    assert width["start_km"] < valleys.OFFSETS[i] < width["end_km"]
        assert count == feature["coverage"]
        status += count
    assert status == {"supported": 238, "floor_at_corridor_edge": 133, "insufficient_valley_relief": 117}


def verify_escarpments(inventory):
    records = {item["id"]: item for item in inventory["records"] if item["type"] == "Escarpment"}
    data = json.loads((ROOT / "almanac/escarpment-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/escarpment-sections.json").read_bytes())["cuts"]
    features = {item["id"]: item for item in data["features"]}
    assert features.keys() == records.keys() and len(features) == 74
    line = {key for key, item in features.items() if item["parts"]}
    outline = {key for key, item in features.items() if item["bathymetry"]}
    assert len(line) == 49 and len(outline) == 7 and len(line | outline) == 54
    assert {str(key) for key in line} == cuts.keys() and {str(key) for key in outline} == data["maps"].keys()
    assert line == {key for key, item in records.items() if item["reference_line_km"] is not None}
    assert outline == {key for key, item in records.items() if item["outline_area_km2"] is not None}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 125548
    status = Counter()
    slopes = 0
    for key, feature in features.items():
        record = records[key]
        if key in outline:
            assert feature["bathymetry"]["wet_count"] >= 10
            witness = feature["bathymetry"]["deepest_sample"]
            assert native[tuple(witness["native_cell"])] == (-witness["depth_m"], witness["tid"])
        supported = bool(feature["coverage"].get("supported"))
        assert record["status"] == ("profiled" if supported or key in outline else
                                   "profile_coverage_gap" if key in line else "locator_processed")
        assert record["atlas_type"] == ("escarpment-outline" if key in outline and not supported else "escarpment")
        count = Counter()
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(escarpments.OFFSETS) == 121
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected, source)
                assert station["trace_depth_m"] == cut[len(cut) // 2][2]
                a, b = fractures.flank_medians(cut, escarpments.OFFSETS, station["flank_band_km"])
                assert station["flank_depths_m"] == [a, b]
                contrast = None if a is None or b is None else b - a
                assert station["contrast_m"] == contrast
                assert station["status"] == ("supported" if contrast is not None else "insufficient_flank_cells")
                count[station["status"]] += 1
                slope = station["slope"]
                if slope is None:
                    continue
                slopes += 1
                start, end = slope["start_index"], slope["end_index"]
                offsets = escarpments.OFFSETS
                assert offsets[end] - offsets[start] == 2 and max(abs(offsets[start]), abs(offsets[end])) <= station["slope_corridor_km"]
                samples = cut[start:end + 1]
                assert len({tuple(row[:2]) for row in samples}) >= 4 and all(row[2] is not None for row in samples)
                changes = [right[2] - left[2] for left, right in zip(samples, samples[1:])]
                assert abs(contrast) >= 50 and all(change * contrast >= 0 for change in changes)
                assert abs(sum(changes)) == slope["depth_change_m"] > 0
                assert round(math.degrees(math.atan2(slope["depth_change_m"], 2000)), 2) == slope["angle_deg"]
        assert count == feature["coverage"]
        status += count
    assert status == {"supported": 1009, "insufficient_flank_cells": 6} and slopes == 979


def verify_spurs(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Spur"}
    data = json.loads((ROOT / "almanac/spur-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/spur-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 72
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    outlines = {key for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(lines) == 34 and len(outlines) == 24 and lines.isdisjoint(outlines)
    assert cuts.keys() == {str(key) for key in lines} and data["maps"].keys() == {str(key) for key in outlines}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 83276
    station_statuses, widths = Counter(), Counter()
    for key, feature in features.items():
        record = records[key]
        stats = feature["bathymetry"]
        assert bool(feature["parts"]) == (key in lines) and bool(stats) == (key in outlines)
        if stats:
            assert sum(stats["band_counts"]) == stats["wet_count"]
            witness = stats["deepest_sample"]
            assert native[tuple(witness["native_cell"])] == (-witness["depth_m"], witness["tid"])
        assert record["atlas_type"] == ("spur-outline" if key in outlines else "spur")
        measured = key in outlines or feature["coverage"].get("supported")
        assert record["status"] == ("profiled" if measured else "profile_coverage_gap" if key in lines else "locator_processed")
        count = Counter()
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(spurs.OFFSETS) == 121
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected, source)
                count[station["status"]] += 1
                if station["status"] != "supported":
                    assert station["local_relief_m"] is None and not station["widths"]
                    continue
                crest = station["crest_index"]
                assert abs(spurs.OFFSETS[crest]) < station["crest_corridor_km"]
                assert station["crest_depth_m"] == cut[crest][2]
                assert station["local_relief_m"] == min(station["flank_relief_m"]) >= 100
                for width in station["widths"]:
                    drop = width["below_crest_m"]
                    assert drop <= station["local_relief_m"] and width["depth_m"] == station["crest_depth_m"] + drop
                    assert width["start_km"] < spurs.OFFSETS[crest] < width["end_km"]
                    widths[drop] += 1
        assert count == feature["coverage"]
        station_statuses += count
    assert station_statuses == {"supported": 173, "crest_at_corridor_edge": 77, "insufficient_bilateral_relief": 47, "no_submerged_cell": 1}
    assert widths == {100: 169, 250: 131}


def verify_rises(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Rise"}
    data = json.loads((ROOT / "almanac/rise-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/rise-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 96
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    outlines = {key for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(lines) == 27 and len(outlines) == 21 and lines.isdisjoint(outlines)
    assert cuts.keys() == {str(key) for key in lines} and data["maps"].keys() == {str(key) for key in outlines}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 125988
    assert tuple(data["band_edges_m"]) == rises.BAND_EDGES_M
    stats = features[889914]["bathymetry"]
    bands = data["band_edges_m"]
    assert [stats["band_counts"][bands.index(depth)] for depth in (50, 75, 100)] == [336, 2565, 119]
    status, widths = Counter(), Counter()
    for key, feature in features.items():
        record = records[key]
        stats = feature["bathymetry"]
        assert bool(feature["parts"]) == (key in lines) and bool(stats) == (key in outlines)
        if stats:
            assert sum(stats["band_counts"]) == stats["wet_count"] and len(stats["band_counts"]) == len(bands) - 1
            witness = stats["deepest_sample"]
            assert native[tuple(witness["native_cell"])] == (-witness["depth_m"], witness["tid"])
        assert record["atlas_type"] == ("rise-outline" if key in outlines else "rise")
        assert record["status"] == ("profiled" if key in lines or key in outlines else "locator_processed")
        count = Counter()
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(rises.OFFSETS) == 161
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected, source)
                near, far = station["flank_band_km"]
                central = station["central_band_km"]
                medians = []
                for low, high in ((-far, -near), (-central, central), (near, far)):
                    depths = {(row, col): depth for offset, (row, col, depth, _) in zip(rises.OFFSETS, cut)
                              if low <= offset <= high and depth is not None}
                    medians.append(median(depths.values()) if len(depths) >= 10 else None)
                a, middle, b = medians
                assert station["central_depth_m"] == middle and station["flank_depths_m"] == [a, b]
                assert station["trace_depth_m"] == cut[len(cut) // 2][2]
                relief = min(a, b) - middle if None not in medians else None
                assert station["local_relief_m"] == relief
                assert station["status"] == ("supported" if relief is not None else "insufficient_rise_cells")
                count[station["status"]] += 1
                for width in station["widths"]:
                    drop = width["below_central_m"]
                    assert drop <= relief and width["depth_m"] == middle + drop
                    assert -160 <= width["start_km"] < 0 < width["end_km"] <= 160
                    assert all(row[2] is not None and row[2] <= width["depth_m"] for offset, row in zip(rises.OFFSETS, cut)
                               if width["start_km"] + .001 <= offset <= width["end_km"] - .001)
                    widths[drop] += 1
        assert count == feature["coverage"]
        status += count
    assert status == {"supported": 419, "insufficient_rise_cells": 3} and widths == {250: 176, 500: 113}


def verify_seamount_groups(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Seamounts"}
    data = json.loads((ROOT / "almanac/seamounts-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/seamounts-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 124
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    outlines = {key for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(lines) == 39 and len(outlines) == 40 and lines.isdisjoint(outlines)
    assert cuts.keys() == {str(key) for key in lines} and data["maps"].keys() == {str(key) for key in outlines}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 295655
    for key in outlines:
        feature = features[key]
        stats = feature["bathymetry"]
        raw_map = b64decode(data["maps"][str(key)]["depths_i16le"])
        depths = [depth for depth, in iter_unpack("<h", raw_map) if depth > 0]
        assert sum(stats["band_counts"]) == stats["wet_count"] == len(depths)
        count = stats["sample_count"]
        for threshold in stats["shallow_thresholds"]:
            wet = sum(depth < threshold["depth_m"] for depth in depths)
            assert wet == threshold["count"]
            assert threshold["estimated_area_km2"] == round(feature["outline_area_km2"] / count * wet, 2)
            assert threshold["patch_count"] * 4 <= wet
            assert 0 <= threshold["largest_patch_area_km2"] <= threshold["estimated_area_km2"]
    assert [item["patch_count"] for item in features[5681]["bathymetry"]["shallow_thresholds"]] == [0, 6, 8]
    high_counts, widths = Counter(), Counter()
    for key, feature in features.items():
        assert records[key]["atlas_type"] == ("seamounts-outline" if key in outlines else "seamounts")
        assert records[key]["status"] == ("profiled" if key in lines or key in outlines else "locator_processed")
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(seamount_groups.OFFSETS) == 241
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected, source)
                assert station["status"] == "supported"
                shallow = station["shallowest_index"]
                assert station["shallowest_depth_m"] == cut[shallow][2]
                highs = station["highs"]
                high_counts[len(highs)] += 1
                extents = []
                for high in highs:
                    index = high["sample_index"]
                    offset = seamount_groups.OFFSETS[index]
                    assert abs(offset) <= station["search_corridor_km"] and high["depth_m"] == cut[index][2]
                    medians = fractures.flank_medians(cut, seamount_groups.OFFSETS - offset, station["flank_band_km"])
                    assert medians == high["flank_depths_m"] and min(medians) - high["depth_m"] == high["relief_m"] >= 500
                    for width in high["widths"]:
                        drop = width["below_high_m"]
                        assert width["depth_m"] == high["depth_m"] + drop
                        assert width["start_km"] < offset < width["end_km"]
                        if drop == 500:
                            extents.append((width["start_km"], width["end_km"]))
                        widths[drop] += 1
                for (_, right), (next_left, _) in zip(sorted(extents), sorted(extents)[1:]):
                    assert right <= next_left
    assert high_counts == {0: 404, 1: 390, 2: 69, 3: 4} and widths == {250: 540, 500: 540}


def verify_terraces(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Terrace"}
    data = json.loads((ROOT / "almanac/terrace-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/terrace-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 35
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    outlines = {key for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(lines) == 8 and len(outlines) == 15 and lines.isdisjoint(outlines)
    assert cuts.keys() == {str(key) for key in lines} and data["maps"].keys() == {str(key) for key in outlines}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 55974
    for key in outlines:
        stats = features[key]["bathymetry"]["slope_coverage"]
        raster = data["maps"][str(key)]
        mask = b64decode(raster["slope_class_u8"])
        rows, columns = raster["shape"]
        depths = [depth for depth, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
        assert len(mask) == len(depths) == rows * columns and set(mask) <= {0, 1, 2}
        assert mask.count(1) == stats["gentle_count"] and mask.count(1) + mask.count(2) == stats["supported_count"]
        for index, value in enumerate(mask):
            if value == 0:
                continue
            assert depths[index] > 0 and index % columns not in (0, columns - 1) and columns <= index < (rows - 1) * columns
            a, b, c, d = (depths[index + step] for step in (-columns, columns, -1, 1))
            expected = math.degrees(math.atan2(math.hypot(a - b, c - d), stats["span_km"] * 1000))
            assert min(a, b, c, d) > 0 and value == (1 if expected <= 2 else 2)
        assert stats["gentle_pct"] == round(100 * stats["gentle_count"] / stats["supported_count"], 2)
    outcome = Counter()
    for key, feature in features.items():
        assert records[key]["atlas_type"] == ("terrace-outline" if key in outlines else "terrace")
        expected = "profiled" if key in outlines or feature["coverage"].get("supported") else "profile_coverage_gap" if key in lines else "locator_processed"
        assert records[key]["status"] == expected
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(terraces.OFFSETS) == 121
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected_depth = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected_depth, source)
                outcome[station["status"]] += 1
                span, bench = station["gentle_span"], station["bench"]
                if span:
                    start, end = span["start_index"], span["end_index"]
                    assert (end - start) * .5 == span["width_km"] >= 3
                    assert all(abs(grade) <= 2 for grade in terraces.grades(cut)[start:end + 1])
                    assert round(math.degrees(math.atan2(cut[end][2] - cut[start][2], span["width_km"] * 1000)), 2) == span["grade_deg"]
                if bench:
                    a, b = bench["shoulders"]
                    assert a["end_index"] <= bench["start_index"] < bench["end_index"] <= b["start_index"]
                    assert min(abs(a["grade_deg"]), abs(b["grade_deg"])) >= 3 and a["grade_deg"] * b["grade_deg"] > 0
                assert bool(bench) == (station["status"] == "supported")
    assert outcome == {"supported": 8, "unresolved_terrace_shoulders": 166, "no_gentle_bench": 6}


def verify_channels(inventory, slug, *, term_counts, mapped_count, native_count):
    records = {record["id"]: record for record in inventory["records"] if record["type"] in term_counts}
    data = json.loads((ROOT / f"almanac/{slug}-data.json").read_bytes())
    cuts = json.loads((ROOT / f"almanac/{slug}-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys()
    assert Counter(feature["type"] for feature in features.values()) == term_counts
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    assert len(lines) == mapped_count and cuts.keys() == {str(key) for key in lines} and not data["maps"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == native_count
    status, widths, grades = Counter(), Counter(), 0
    for key, feature in features.items():
        assert feature["type"] == records[key]["type"] and records[key]["atlas_type"] == slug
        assert bool(feature["parts"]) == (key in lines)
        expected = "profiled" if feature["coverage"].get("supported") else "profile_coverage_gap" if key in lines else "locator_processed"
        assert records[key]["status"] == expected
        count = Counter()
        for part in feature["parts"]:
            previous = None
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(channels.OFFSETS) == 81
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected_depth = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected_depth, source)
                count[station["status"]] += 1
                grade = station["floor_grade"]
                floor_supported = station["status"] == "supported"
                if previous and previous["status"] == "supported" and floor_supported:
                    distance = round(station["part_distance_km"] - previous["part_distance_km"], 3)
                    change = station["floor_depth_m"] - previous["floor_depth_m"]
                    assert grade == {"from_section_index": previous["section_index"], "distance_km": distance,
                                     "depth_change_m": change, "m_per_km": round(change / distance, 2)}
                    grades += 1
                else:
                    assert grade is None
                previous = station
                if not floor_supported:
                    assert station["local_relief_m"] is None and not station["widths"]
                    continue
                floor = station["floor_index"]
                assert abs(channels.OFFSETS[floor]) < station["floor_corridor_km"] and cut[floor][2] == station["floor_depth_m"]
                assert min(station["flank_relief_m"]) == station["local_relief_m"] >= 25
                for width in station["widths"]:
                    assert width["height_m"] <= station["local_relief_m"] and width["depth_m"] == station["floor_depth_m"] - width["height_m"]
                    assert width["start_km"] < channels.OFFSETS[floor] < width["end_km"]
                    widths[width["height_m"]] += 1
        assert count == feature["coverage"]
        status += count
    return status, widths, grades


def verify_plateaus(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Plateau"}
    data = json.loads((ROOT / "almanac/plateau-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/plateau-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 60
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    outlines = {key for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(lines) == 6 and len(outlines) == 11 and lines.isdisjoint(outlines)
    assert cuts.keys() == {str(key) for key in lines} and data["maps"].keys() == {str(key) for key in outlines}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 63791
    for key in outlines:
        feature = features[key]
        stats = feature["bathymetry"]
        raster = data["maps"][str(key)]
        depth = [value for value, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
        slopes = b64decode(raster["slope_class_u8"])
        assert len(depth) == len(slopes) and stats["slope_coverage"]["threshold_deg"] == 1
        assert stats["slope_coverage"]["supported_count"] == sum(slope > 0 for slope in slopes)
        per_sample = feature["outline_area_km2"] / stats["sample_count"]
        for level in stats["top_levels"]:
            interval = level["below_reference_m"]
            assert level["depth_m"] == stats["depth_p10_m"] + interval
            qualified = [slope == 1 and value <= level["depth_m"] for value, slope in zip(depth, slopes)]
            assert sum(qualified) == level["count"] and round(sum(qualified) * per_sample, 2) == level["estimated_area_km2"]
            largest = b64decode(raster["largest_top_patch_u8"][str(interval)])
            assert len(largest) == len(depth) and set(largest) <= {0, 1}
            assert all(in_top for in_top, in_patch in zip(qualified, largest) if in_patch)
            assert round(largest.count(1) * per_sample, 2) == level["largest_patch_area_km2"]
    assert features[1565]["bathymetry"]["top_levels"][1]["largest_patch_area_km2"] == 181755.08
    count, widths = 0, Counter()
    for key, feature in features.items():
        assert records[key]["atlas_type"] == ("plateau-outline" if key in outlines else "plateau")
        assert records[key]["status"] == ("profiled" if key in lines or key in outlines else "locator_processed")
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(plateaus.OFFSETS) == 241 and station["status"] == "supported"
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected, source)
                positions = {(row, col): depth for offset, (row, col, depth, _) in zip(plateaus.OFFSETS, cut)
                             if abs(offset) <= station["central_band_km"] and depth is not None}
                depths = sorted(positions.values())
                spread = depths[math.ceil(.9 * len(depths)) - 1] - depths[math.ceil(.1 * len(depths)) - 1]
                assert station["central_spread_m"] == spread
                assert station["local_relief_m"] == min(station["flank_depths_m"]) - station["central_depth_m"]
                widths.update(width["below_central_m"] for width in station["widths"])
                count += 1
    assert count == 119 and widths == {250: 46, 500: 33}


def verify_abyssal_plains(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Abyssal Plain"}
    data = json.loads((ROOT / "almanac/abyssal-plain-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/abyssal-plain-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 52
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    outlines = {key for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(lines) == 3 and len(outlines) == 13 and lines.isdisjoint(outlines)
    assert cuts.keys() == {str(key) for key in lines} and data["maps"].keys() == {str(key) for key in outlines}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 55820
    for key in outlines:
        stats = features[key]["bathymetry"]["slope_distribution"]
        raster = data["maps"][str(key)]
        mask = b64decode(raster["slope_band_u8"])
        rows, columns = raster["shape"]
        depths = [depth for depth, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
        assert len(mask) == len(depths) == rows * columns and set(mask) <= {0, 1, 2, 3, 4, 5}
        assert stats["counts"] == [mask.count(band) for band in range(1, 6)]
        assert sum(stats["counts"]) == stats["sample_count"] and stats["ceilings_deg"] == [0.1, 0.25, 0.5, 1]
        for idx, value in enumerate(mask):
            if value == 0:
                continue
            assert depths[idx] > 0 and idx % columns not in (0, columns - 1) and columns <= idx < (rows - 1) * columns
            north, south, west, east = (depths[idx + step] for step in (-columns, columns, -1, 1))
            grade = math.degrees(math.atan2(math.hypot(south - north, east - west), stats["span_km"] * 1000))
            assert min(north, south, west, east) > 0 and value == 1 + sum(grade > limit for limit in stats["ceilings_deg"])
    assert features[470]["bathymetry"]["slope_distribution"]["counts"] == [2693, 792, 264, 26, 0]
    count = 0
    for key, feature in features.items():
        assert records[key]["atlas_type"] == ("abyssal-plain-outline" if key in outlines else "abyssal-plain")
        assert records[key]["status"] == ("profiled" if key in lines or key in outlines else "locator_processed")
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(plains.OFFSETS) == 121 and station["status"] == "supported"
                eligible = []
                for i, (row, col, depth, tid) in enumerate(cut):
                    elevation, source = native[row, col]
                    expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected, source)
                    if abs(plains.OFFSETS[i]) <= 30:
                        window = cut[i - 2:i + 3]
                        if all(cell[2] is not None for cell in window) and len({tuple(cell[:2]) for cell in window}) == 5:
                            eligible.append((i, math.degrees(math.atan2(abs(window[-1][2] - window[0][2]), 4000))))
                intervals = station["near_level_intervals"]
                shown = [i for start, end in intervals for i in range(start, end + 1)]
                assert shown == [i for i, slope in eligible if slope <= 0.1]
                assert station["slope_count"] == len(eligible) and station["near_level_pct"] == round(100 * len(shown) / len(eligible), 2)
                assert station["longest_near_level_km"] == max((end - start for start, end in intervals), default=0)
                count += 1
    assert count == 54


def verify_reefs(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Reef"}
    data = json.loads((ROOT / "almanac/reef-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/reef-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 73
    assert cuts.keys() == {"217"} and len(data["maps"]) == 21
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 4594
    statuses, widths, limitations = Counter(), Counter(), Counter()
    for key, feature in features.items():
        record = records[key]
        stats = feature["bathymetry"]
        assert record["atlas_type"] == ("reef-outline" if stats else "reef")
        statuses[record["status"]] += 1
        if stats is None:
            continue
        raster = data["maps"][str(key)]
        samples = [value for value, in iter_unpack("<h", b64decode(raster["depths_i16le"])) if value >= -1]
        submerged = [value for value in samples if value > 0]
        assert len(samples) == stats["sample_count"] and len(submerged) == stats["wet_count"]
        assert stats["wet_native_count"] <= min(stats["native_cell_count"], len(submerged))
        if stats.get("limit"):
            assert record["status"] == "profile_coverage_gap" and stats["wet_native_count"] < 10
            assert "depth_p50_m" not in stats and "shallow_thresholds" not in stats
            limitations["some" if submerged else "no_wet" if samples else "no_positions"] += 1
            continue
        assert record["status"] == "profiled" and stats["wet_native_count"] >= 10
        for threshold in stats["shallow_thresholds"]:
            count = sum(depth < threshold["depth_m"] for depth in submerged)
            assert count == threshold["count"]
            assert round(100 * count / len(submerged), 2) == threshold["wet_area_pct"]
        witness = stats["shallowest_sample"]
        assert witness["depth_m"] == min(submerged)
        assert native[tuple(witness["native_cell"])] == (-witness["depth_m"], witness["tid"])
    assert statuses == {"profiled": 8, "profile_coverage_gap": 14, "locator_processed": 51}
    assert limitations == {"some": 8, "no_wet": 1, "no_positions": 5}
    for part in features[217]["parts"]:
        for station in part["stations"]:
            cut = cuts["217"][station["section_index"]]
            assert len(cut) == len(reefs.OFFSETS) == 65 and station["status"] == "supported"
            for row, col, depth, tid in cut:
                elevation, source = native[row, col]
                expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                assert (depth, tid) == (expected, source)
            assert station["trace_depth_m"] == cut[len(cut) // 2][2]
            assert station["shallowest_depth_m"] == cut[station["shallowest_index"]][2]
            widths.update(width["depth_m"] for width in station["widths"] if width["start_km"] < 0 < width["end_km"])
    assert len(cuts["217"]) == 10 and widths == {10: 4, 20: 4, 50: 4}


def verify_reef_groups(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Reefs"}
    data = json.loads((ROOT / "almanac/reefs-data.json").read_bytes())
    features = {feature["id"]: feature for feature in data["features"]}
    assert records.keys() == features.keys() and len(features) == 12
    assert Counter(item["status"] for item in records.values()) == {"profiled": 2, "profile_coverage_gap": 2, "locator_processed": 8}
    assert set(data["maps"]) == {"890102", "890322", "890328"}
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 362
    for key, distinct in ((890102, 9), (890322, 8)):
        stats = features[key]["bathymetry"]
        cells = data["maps"][str(key)]["coverage_cells"]
        assert records[key]["atlas_type"] == "reefs-outline" and records[key]["profile_limit"] == stats["limit"]
        assert len(cells) == stats["wet_native_count"] == distinct and stats["sample_count"] > distinct
        assert all(native[tuple(cell["native_cell"])] == (cell["elevation_m"], cell["tid"]) for cell in cells)
        assert all(len(cell["outline"]) == 4 for cell in cells)
    stats = features[890328]["bathymetry"]
    raster = data["maps"]["890328"]
    depths = [depth for depth, in iter_unpack("<h", b64decode(raster["depths_i16le"])) if depth > 0]
    assert stats["wet_native_count"] == 48 and len(depths) == stats["wet_count"] == 479
    assert records[890328]["atlas_type"] == "reefs-outline"
    for level, patch_count in zip(stats["shallow_thresholds"], [1, 2, 1]):
        assert level["count"] == sum(depth < level["depth_m"] for depth in depths)
        assert level["patch_count"] == patch_count
        patch = level["largest_patch"]
        assert not patch["closed"] and patch["touches_outline"] and patch["touches_missing_depth"]
        assert patch["length_km"] is None and patch["width_km"] is None
        assert all(ring[0] == ring[-1] for ring in raster["shallow_patch_outlines"][str(level["depth_m"])])
    assert stats["shallow_thresholds"][1]["estimated_area_km2"] == 4.335
    assert stats["shallow_thresholds"][1]["largest_patch"]["area_km2"] == 2.651
    cuts = json.loads((ROOT / "almanac/reefs-sections.json").read_bytes())["cuts"]
    stations = [station for part in features[2480]["parts"] for station in part["stations"]]
    assert set(cuts) == {"2480"} and len(cuts["2480"]) == len(stations) == 7
    assert records[2480]["atlas_type"] == "reefs"
    for station, cut in zip(stations, cuts["2480"]):
        assert station["status"] == "supported" and station["trace_depth_m"] == cut[32][2]
        assert len(cut) == 65 and all(native[row, col] == (-depth, tid) for row, col, depth, tid in cut if depth is not None)
    assert [width for station in stations for width in station["widths"]] == [
        {"depth_m": 50, "width_km": 3.63, "start_km": -3.106, "end_km": .522}]


def verify_hill_groups(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Hills"}
    data = json.loads((ROOT / "almanac/hills-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/hills-sections.json").read_bytes())["cuts"]
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 66
    lines = {key for key, record in records.items() if record["reference_line_km"] is not None}
    outlines = {key for key, record in records.items() if record["outline_area_km2"] is not None}
    assert len(lines) == 4 and len(outlines) == 49 and lines.isdisjoint(outlines)
    assert cuts.keys() == {str(key) for key in lines} and data["maps"].keys() == {str(key) for key in outlines}
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / data["source"]["archive"]) as archive:
        raw = archive.read(data["source"]["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == data["source"]["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == data["source"]["cell_count"] == 30726
    outlines_with_relief, mapped_highs, multi_highs = 0, 0, 0
    for key in outlines:
        stats = features[key]["bathymetry"]
        relief = stats["relief_distribution"]
        raster = data["maps"][str(key)]
        mask = b64decode(raster["relief_band_u8"])
        rows, columns = raster["shape"]
        assert len(mask) == rows * columns and set(mask) <= {0, 1, 2, 3, 4}
        assert relief["counts"] == [mask.count(band) for band in range(1, 5)]
        assert sum(relief["counts"]) == relief["sample_count"] and relief["ceilings_m"] == [25, 75, 150]
        outlines_with_relief += relief["sample_count"] > 0
        highs = stats["resolved_highs"]
        mapped_highs += len(highs)
        multi_highs += len(highs) > 1
        for high in highs:
            col, row = high["map_cell"]
            assert mask[row * columns + col] > 0 and high["relief_m"] >= 75
            assert native[tuple(high["native_cell"])] == (-high["depth_m"], high["tid"])
        if len(highs) > 1:
            positions = [high["map_cell"] for high in highs]
            nearest = min(math.dist(a, b) * stats["spacing_km"] for a, b in combinations(positions, 2))
            a, b = stats["nearest_high_pair"]
            assert nearest >= 2 and round(nearest, 2) == stats["nearest_high_spacing_km"]
            assert math.isclose(math.dist(positions[a], positions[b]) * stats["spacing_km"], nearest)
        else:
            assert stats["nearest_high_spacing_km"] is None and stats["nearest_high_pair"] is None
    assert (outlines_with_relief, mapped_highs, multi_highs) == (44, 213, 30)
    status, widths = Counter(), Counter()
    for key, feature in features.items():
        assert records[key]["atlas_type"] == ("hills-outline" if key in outlines else "hills")
        assert records[key]["status"] == ("profiled" if key in outlines or key in lines else "locator_processed")
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[str(key)][station["section_index"]]
                assert len(cut) == len(hill_groups.OFFSETS) == 101
                for row, col, depth, tid in cut:
                    elevation, source = native[row, col]
                    expected = -elevation if elevation is not None and -12000 <= elevation < 0 and source not in (None, 0) else None
                    assert (depth, tid) == (expected, source)
                for high in station["highs"]:
                    assert cut[high["sample_index"]][2] == high["depth_m"] and high["relief_m"] >= 75
                    widths.update(width["below_high_m"] for width in high["widths"])
                status[station["status"]] += 1
    assert status == {"supported": 37, "insufficient_group_cells": 3} and widths == {25: 16, 75: 20}


def verify_fans(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Fan"}
    data = json.loads((ROOT / "almanac/fan-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/fan-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 28165
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert Counter(record["status"] for record in records.values()) == {"profiled": 12, "locator_processed": 13}
    assert len(cuts) == len(data["maps"]) == 6
    grade_count = station_count = 0
    for fan in data["features"]:
        index = str(fan["id"])
        for part in fan["parts"]:
            previous = None
            for station in part["stations"]:
                assert station["status"] == "supported"
                cut = cuts[index][station["section_index"]]
                assert len(cut) == 61
                for row, col, depth, tid in cut:
                    elevation, source_tid = native[row, col]
                    assert tid == source_tid
                    assert depth == (-elevation if elevation is not None and -12000 <= elevation < 0 and tid not in (None, 0) else None)
                grade = station["central_grade"]
                if previous is None:
                    assert grade is None
                else:
                    distance = round(station["part_distance_km"] - previous["part_distance_km"], 3)
                    change = station["central_depth_m"] - previous["central_depth_m"]
                    assert grade == {"from_section_index": previous["section_index"], "distance_km": distance,
                                     "depth_change_m": change, "m_per_km": round(change / distance, 2)}
                    grade_count += 1
                station_count += 1
                previous = station
        if fan["bathymetry"]:
            stats = fan["bathymetry"]
            slope = stats["slope_distribution"]
            mask = b64decode(data["maps"][index]["slope_band_u8"])
            assert not stats.get("limit") and sum(stats["band_counts"]) == stats["wet_count"]
            assert slope["span_km"] == 2 * stats["spacing_km"]
            assert slope["sample_count"] == sum(slope["counts"]) == sum(bool(value) for value in mask)
            assert slope["counts"] == [mask.count(i) for i in range(1, 6)]
    assert (station_count, grade_count) == (90, 84)


def verify_holes(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Hole"}
    data = json.loads((ROOT / "almanac/hole-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/hole-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 15603
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert Counter(record["status"] for record in records.values()) == {"profiled": 9, "locator_processed": 20}
    assert len(cuts) == 2 and len(data["maps"]) == 7
    statuses, widths, closed = Counter(), Counter(), Counter()
    for hole in data["features"]:
        for part in hole["parts"]:
            for station in part["stations"]:
                statuses[station["status"]] += 1
                if station["status"] != "supported":
                    assert not station["widths"]
                    continue
                cut = cuts[str(hole["id"])][station["section_index"]]
                row, col, depth, tid = cut[station["floor_index"]]
                assert native[row, col] == (-depth, tid)
                assert depth == station["floor_depth_m"] and min(station["flank_relief_m"]) == station["local_relief_m"] >= 25
                for width in station["widths"]:
                    assert width["depth_m"] == depth - width["height_m"] and width["start_km"] < width["end_km"]
                    widths[width["height_m"]] += 1
        stats = hole["bathymetry"]
        if not stats:
            continue
        deepest = stats["deepest_sample"]
        assert native[tuple(deepest["native_cell"])] == (-deepest["depth_m"], deepest["tid"])
        raster = data["maps"][str(hole["id"])]
        rows, columns = raster["shape"]
        depths = [depth for depth, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
        for level in stats["floor_levels"]:
            mask = b64decode(raster["floor_patches_u8"][str(level["height_m"])])
            assert len(mask) == rows * columns and level["depth_m"] == deepest["depth_m"] - level["height_m"]
            col, row = deepest["map_cell"]
            pending = [(row, col)]
            patch, edges = set(pending), set()
            while pending:
                y, x = pending.pop()
                for neighbor in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    ny, nx = neighbor
                    depth = depths[ny * columns + nx] if 0 <= ny < rows and 0 <= nx < columns else -2
                    if depth < level["depth_m"] or depth <= 0:
                        edges.add(depth)
                    elif neighbor not in patch:
                        patch.add(neighbor)
                        pending.append(neighbor)
            assert patch == {divmod(i, columns) for i, present in enumerate(mask) if present}
            assert len(patch) == level["sample_count"]
            assert level["touches_outline"] == (-2 in edges) and level["touches_missing_depth"] == (-1 in edges)
            assert level["closed"] == (level["native_cell_count"] >= 4 and not (edges & {-2, -1}))
            if level["closed"]:
                assert level["length_km"] >= level["width_km"] > 0
                closed[hole["id"]] += 1
            else:
                assert level["length_km"] is None and level["width_km"] is None
    assert statuses == {"floor_at_corridor_edge": 29, "insufficient_hole_relief": 6, "supported": 21}
    assert widths == {25: 20, 50: 18, 100: 15}
    assert len(closed) == 5 and closed.total() == 13


def grid_steps(depths, columns, start, end, threshold):
    sources = [row * columns + col for col, row in start if depths[row * columns + col] >= threshold]
    destination = {row * columns + col for col, row in end}
    queue = deque((source, 0) for source in sources)
    seen = set(sources)
    while queue:
        index, distance = queue.popleft()
        if index in destination:
            return distance
        col = index % columns
        candidates = [index + step for step in (-columns, columns) if 0 <= index + step < len(depths)]
        if col > 0:
            candidates.append(index - 1)
        if col + 1 < columns:
            candidates.append(index + 1)
        for adjacent in candidates:
            if adjacent not in seen and depths[adjacent] >= threshold:
                seen.add(adjacent)
                queue.append((adjacent, distance + 1))
    return None


def verify_gaps(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Gap"}
    data = json.loads((ROOT / "almanac/gap-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/gap-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 22795
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert Counter(record["status"] for record in records.values()) == {"profiled": 12, "locator_processed": 8}
    assert len(cuts) == 6 and len(data["maps"]) == 7
    statuses, widths, passages = Counter(), Counter(), {}
    grades = 0
    for feature in data["features"]:
        key = str(feature["id"])
        for part in feature["parts"]:
            previous = None
            for station in part["stations"]:
                statuses[station["status"]] += 1
                grade = station["floor_grade"]
                if station["status"] == "supported":
                    row, col, depth, tid = cuts[key][station["section_index"]][station["floor_index"]]
                    assert native[row, col] == (-depth, tid) and station["floor_depth_m"] == depth
                    assert min(station["flank_relief_m"]) == station["local_relief_m"] >= 50
                    widths.update(width["height_m"] for width in station["widths"])
                if previous and previous["status"] == station["status"] == "supported":
                    distance = round(station["part_distance_km"] - previous["part_distance_km"], 3)
                    change = station["floor_depth_m"] - previous["floor_depth_m"]
                    assert grade == {"from_section_index": previous["section_index"], "distance_km": distance,
                                     "depth_change_m": change, "m_per_km": round(change / distance, 2)}
                    grades += 1
                else:
                    assert grade is None
                previous = station
        stats = feature["bathymetry"]
        if not stats:
            continue
        if "passage" not in stats:
            assert key == "6653" and stats.get("passage_limit") and not stats.get("limit")
            continue
        passage = stats["passage"]
        raster = data["maps"][key]
        route = raster["passage"]
        _, columns = raster["shape"]
        depths = [value for value, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
        threshold = passage["minimum_depth_m"]
        start, end = route["end_bands"]
        cells = route["cells"]
        assert cells[0][:2] in start and cells[-1][:2] in end and min(cell[2] for cell in cells) == threshold
        assert min(passage["end_native_counts"]) >= 4
        for col, row, depth, native_row, native_col, tid in cells:
            assert depths[row * columns + col] == depth and native[native_row, native_col] == (-depth, tid)
            if [col, row] == route["limiting_cell"]:
                assert depth == threshold and passage["limiting_cell"] == [native_row, native_col] and passage["tid"] == tid
        assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(cells, cells[1:]))
        assert grid_steps(depths, columns, start, end, threshold + 1) is None
        assert grid_steps(depths, columns, start, end, threshold) == len(cells) - 1
        assert passage["length_km"] == (len(cells) - 1) * stats["spacing_km"]
        passages[key] = threshold
    assert statuses.total() == 58 and statuses["supported"] == 38 and grades == 25
    assert widths == {50: 38, 100: 33, 250: 20}
    assert passages == {"6142": 1491, "6679": 1908, "890459": 3006, "888908": 5113, "889850": 1353, "890094": 3268}


def verify_canyon_groups(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Canyons"}
    data = json.loads((ROOT / "almanac/canyons-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/canyons-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 62655
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert Counter(record["status"] for record in records.values()) == {"profiled": 14, "locator_processed": 5}
    assert len(cuts) == 8 and len(data["maps"]) == 11
    floor_counts, widths = Counter(), Counter()
    for feature in data["features"]:
        key = str(feature["id"])
        stats = feature["bathymetry"]
        if stats:
            slope = stats["slope_distribution"]
            raster = data["maps"][key]
            mask = b64decode(raster["slope_band_u8"])
            assert slope["span_km"] >= 1 and slope["ceilings_deg"] == [0.5, 1, 2, 5]
            assert 0 < slope["sample_count"] == sum(slope["counts"]) <= stats["wet_count"]
            assert slope["counts"] == [mask.count(i) for i in range(1, 6)]
            if key == "888800":
                assert slope["sample_count"] == 1336 and slope["counts"][-1] == 834
        for part in feature["parts"]:
            for station in part["stations"]:
                cut = cuts[key][station["section_index"]]
                floors = station["floors"]
                assert station["status"] == "supported" and station["submerged_cell_count"] >= 10
                floor_counts[len(floors)] += 1
                positions = sorted(floor["sample_index"] for floor in floors)
                if len(positions) > 1:
                    assert station["nearest_floor_spacing_km"] == min(b - a for a, b in zip(positions, positions[1:])) * data["step_km"]
                else:
                    assert station["nearest_floor_spacing_km"] is None
                assert [floor["depth_m"] for floor in floors] == sorted((floor["depth_m"] for floor in floors), reverse=True)
                reference_spans = []
                for floor in floors:
                    row, col, depth, tid = cut[floor["sample_index"]]
                    assert depth == floor["depth_m"] and native[row, col] == (-depth, tid)
                    assert depth - max(floor["flank_depths_m"]) == floor["relief_m"] >= 100
                    for width in floor["widths"]:
                        height = width["above_floor_m"]
                        widths[height] += 1
                        assert width["depth_m"] == depth - height
                        if height == 100:
                            reference_spans.append((width["start_km"], width["end_km"]))
                reference_spans.sort()
                assert len(reference_spans) == len(floors)
                assert all(left[1] <= right[0] for left, right in zip(reference_spans, reference_spans[1:]))
    assert floor_counts == {0: 149, 1: 123, 2: 17, 3: 4} and widths == {50: 165, 100: 169}


def verify_shelves(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Shelf"}
    data = json.loads((ROOT / "almanac/shelf-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/shelf-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 35435
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert Counter(record["status"] for record in records.values()) == {"profiled": 9, "locator_processed": 9}
    assert len(cuts) == 5 and len(data["maps"]) == 4
    transitions, edges, sections = Counter(), Counter(), 0
    for feature in data["features"]:
        key = str(feature["id"])
        stats = feature["bathymetry"]
        if stats:
            raster = data["maps"][key]
            mask = b64decode(raster["slope_class_u8"])
            values = [value for value, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
            slope = stats["slope_coverage"]
            assert slope["threshold_deg"] == .3 and slope["supported_count"] == mask.count(1) + mask.count(2)
            assert {level["depth_m"] for level in stats["top_levels"]} == {100, 200, 500}
            for level in stats["top_levels"]:
                assert level["count"] == sum(code == 1 and 0 < depth <= level["depth_m"] for code, depth in zip(mask, values))
                expected_area = feature["outline_area_km2"] * level["count"] / stats["sample_count"]
                assert level["estimated_area_km2"] == round(expected_area, 2)
        for part in feature["parts"]:
            for station in part["stations"]:
                sections += 1
                cut = cuts[key][station["section_index"]]
                assert len(cut) == 241 and station["status"] == "supported"
                inner = {(row, col): depth for row, col, depth, _ in cut[90:151] if depth is not None}
                assert len(inner) == station["submerged_cell_count"] and median(inner.values()) == station["central_depth_m"]
                t = station["transition"]
                if t is None:
                    continue
                transitions[key] += 1
                edges[t["reaches_coverage_edge"]] += 1
                i = t["sample_index"]
                row, col, depth, tid = cut[i]
                assert abs(i - 120) <= 60 and native[row, col] == (-depth, tid) and t["depth_m"] == depth
                direction = {"A": -1, "B": 1}[t["deepens_towards"]]
                before, after = [], []
                for delta in range(2, 13):
                    for k, band in ((i - direction * delta, before), (i + direction * delta, after)):
                        window = cut[k - 2:k + 3]
                        assert len({tuple(cell[:2]) for cell in window}) == 5 and all(cell[2] is not None for cell in window)
                        band.append(math.degrees(math.atan2(direction * (window[-1][2] - window[0][2]), 4000)))
                assert t["inner_grade_deg"] == round(median(before), 3) and t["outer_grade_deg"] == round(median(after), 3)
                assert abs(median(before)) <= .3 and median(after) >= .75 and median(after) - median(before) >= .6
                assert t["gentle_end_index"] - t["gentle_start_index"] == t["gentle_span_km"] >= 3
    assert sections == 97 and transitions == {"889962": 7, "888785": 1, "3405": 13, "474": 1}
    assert edges == {False: 16, True: 6}


def verify_slopes(inventory):
    data = json.loads((ROOT / "almanac/slope-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/slope-sections.json").read_bytes())["cuts"]
    records = {record["id"]: record for record in inventory["records"] if record["type"] in {"Slope", "Continental Slope"}}
    features = {feature["id"]: feature for feature in data["features"]}
    assert features.keys() == records.keys() and len(features) == 12
    assert Counter(record["type"] for record in records.values()) == {"Slope": 11, "Continental Slope": 1}
    assert Counter(record["status"] for record in records.values()) == {"profiled": 7, "locator_processed": 5}
    assert set(data["maps"]) == {"890096", "888905", "6651", "6703", "6715"}
    assert set(cuts) == {"6215", "888786"}
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 20180
    for key, count in ((6215, 45), (888786, 5)):
        stations = [station for part in features[key]["parts"] for station in part["stations"]]
        assert len(stations) == len(cuts[str(key)]) == count
        assert records[key]["atlas_type"] == "slope"
        for station, cut in zip(stations, cuts[str(key)]):
            assert len(cut) == 121 and station["trace_depth_m"] == cut[60][2] and station["status"] == "supported"
            for row, col, depth, tid in cut:
                elevation, expected_tid = native[row, col]
                assert tid == expected_tid and (depth is None or depth == -elevation)
            run = station["slope"]
            start, end = run["start_index"], run["end_index"]
            sign = 1 if run["deepens_towards"] == "B" else -1
            assert 25 <= start < end <= 95 and end - start == run["length_km"] >= 6
            assert run["depth_change_m"] == sign * (cut[end][2] - cut[start][2]) >= 100
            assert run["depth_change_m"] == run["deep_depth_m"] - run["shallow_depth_m"]
            assert round(math.degrees(math.atan2(run["depth_change_m"], 1000 * (end - start))), 2) == run["angle_deg"] >= .75
            assert run["reaches_search_edge"] == (start == 25 or end == 95)
            for i in range(start, end + 1):
                window = cut[i - 2:i + 3]
                assert len({(row, col) for row, col, _, _ in window}) == 5 and all(cell[2] is not None for cell in window)
                assert math.degrees(math.atan2(sign * (window[-1][2] - window[0][2]), 4000)) >= .75
    for key, evidence in data["maps"].items():
        stats = features[int(key)]["bathymetry"]["slope_distribution"]
        assert records[int(key)]["atlas_type"] == "slope-outline" and stats["span_km"] >= 4
        classes = Counter(b64decode(evidence["slope_band_u8"]))
        assert [classes[i] for i in range(1, 6)] == stats["counts"]
        assert sum(stats["counts"]) == stats["sample_count"]
    assert features[888905]["bathymetry"]["slope_distribution"]["counts"] == [53, 168, 468, 1554, 1192]


def verify_knoll_groups(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Knolls"}
    data = json.loads((ROOT / "almanac/knolls-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/knolls-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 10653
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert Counter(record["status"] for record in records.values()) == {"profiled": 13, "locator_processed": 4}
    assert len(cuts) == 2 and len(data["maps"]) == 11
    highs, caps, sections = 0, Counter(), Counter()
    for feature in data["features"]:
        key = str(feature["id"])
        for part in feature["parts"]:
            for station in part["stations"]:
                sections[station["status"]] += 1
                sections["with_highs"] += bool(station["highs"])
                for high in station["highs"]:
                    row, col, depth, tid = cuts[key][station["section_index"]][high["sample_index"]]
                    assert native[row, col] == (-depth, tid) and depth == high["depth_m"]
                    assert min(high["flank_depths_m"]) - depth == high["relief_m"] >= 100
                    assert [width["below_high_m"] for width in high["widths"]] == [50, 100]
        stats = feature["bathymetry"]
        if stats is None:
            continue
        raster = data["maps"][key]
        rows, columns = raster["shape"]
        depths = [value for value, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
        mask = b64decode(raster["summit_cap_u8"])
        assert len(mask) == rows * columns and stats["cap_drop_m"] == 50
        origins = {tuple(high["map_cell"]) for high in stats["resolved_highs"]}
        closed_points = set()
        for high in stats["resolved_highs"]:
            highs += 1
            col, row = high["map_cell"]
            assert native[tuple(high["native_cell"])] == (-high["depth_m"], high["tid"])
            assert depths[row * columns + col] == high["depth_m"] and high["relief_m"] >= 75
            cap = high["cap"]
            assert cap["depth_m"] == high["depth_m"] + 50
            pending = [(col, row)]
            patch, boundary = set(pending), set()
            while pending:
                x, y = pending.pop()
                for neighbor in ((x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y)):
                    nx, ny = neighbor
                    depth = depths[ny * columns + nx] if 0 <= nx < columns and 0 <= ny < rows else -2
                    if not 0 < depth <= cap["depth_m"]:
                        boundary.add(depth)
                    elif neighbor not in patch:
                        patch.add(neighbor)
                        pending.append(neighbor)
            assert len(patch) == cap["sample_count"]
            assert cap["touches_outline"] == (-2 in boundary) and cap["touches_missing_depth"] == (-1 in boundary)
            assert cap["includes_other_high"] == (len(origins & patch) > 1)
            assert cap["closed"] == (cap["native_cell_count"] >= 4 and not (boundary & {-2, -1}) and len(origins & patch) == 1)
            if cap["closed"]:
                caps[key] += 1
                assert cap["length_km"] >= cap["width_km"] > 0
                closed_points.update(y * columns + x for x, y in patch)
            else:
                assert cap["length_km"] is None and cap["width_km"] is None
        assert {index for index, code in enumerate(mask) if code} == closed_points
        assert stats["closed_cap_count"] == caps[key]
    assert sections == {"supported": 9, "with_highs": 6}
    assert highs == 38 and caps.total() == 12 and caps["888968"] == 2


def verify_seamount_chains(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Seamount Chain"}
    data = json.loads((ROOT / "almanac/seamount-chain-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/seamount-chain-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 106790
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert len(records) == 16 and all(record["status"] == "profiled" for record in records.values())
    assert len(cuts) == 9 and len(data["maps"]) == 7
    line_totals, outline_highs = Counter(), 0
    for chain in data["features"]:
        key = str(chain["id"])
        for part in chain["parts"]:
            last = None
            stations = part["stations"]
            for i, station in enumerate(stations):
                assert station["status"] == "supported"
                line_totals["cuts"] += 1
                line_totals["cross_highs"] += len(station["highs"])
                summit = station["chain_summit"]
                if not summit:
                    continue
                line_totals["summits"] += 1
                cut = cuts[key][station["section_index"]]
                row, col, depth, tid = cut[summit["sample_index"]]
                assert native[row, col] == (-depth, tid) and summit["native_cell"] == [row, col] and summit["tid"] == tid
                assert summit["depth_m"] == depth == station["shallowest_depth_m"] == station["highs"][0]["depth_m"]
                assert station["highs"][0]["relief_m"] >= 500 and summit["along_relief_m"] >= 500
                assert 0 < i < len(stations) - 1 and depth <= min(stations[i - 1]["shallowest_depth_m"], stations[i + 1]["shallowest_depth_m"])
                distance = station["part_distance_km"]
                start, end = summit["start_km"], summit["end_km"]
                assert distance - 160 <= start < distance < end <= distance + 160
                assert math.isclose(summit["along_width_km"], end - start, abs_tol=.006)
                spacing = summit["spacing_from_previous_km"]
                if last is None:
                    assert spacing is None
                else:
                    assert abs(distance - last["part_distance_km"]) >= 30 and start >= last["chain_summit"]["end_km"]
                    assert spacing == round(distance - last["part_distance_km"], 2)
                    line_totals["spacings"] += 1
                last = station
        stats = chain["bathymetry"]
        if stats:
            assert stats["relief_distribution"]["radius_km"] == 10 and stats["relief_distribution"]["sample_count"] > 0
            assert stats["relief_distribution"]["ceilings_m"] == [250, 500, 1000]
            highs = stats["resolved_highs"]
            outline_highs += len(highs)
            for high in highs:
                assert native[tuple(high["native_cell"])] == (-high["depth_m"], high["tid"])
                assert high["relief_m"] >= 500
            assert all(math.dist(a["map_cell"], b["map_cell"]) * stats["spacing_km"] >= 10 for a, b in combinations(highs, 2))
    assert line_totals == {"cuts": 361, "cross_highs": 218, "summits": 37, "spacings": 29} and outline_highs == 47


def verify_passages(inventory):
    records = {record["id"]: record for record in inventory["records"] if record["type"] == "Passage"}
    data = json.loads((ROOT / "almanac/passage-data.json").read_bytes())
    cuts = json.loads((ROOT / "almanac/passage-sections.json").read_bytes())["cuts"]
    source = data["source"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1" / source["archive"]) as archive:
        raw = archive.read(source["cell_file"])
    assert hashlib.sha256(raw).hexdigest() == source["cell_sha256"]
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in json.loads(raw)}
    assert len(native) == source["cell_count"] == 39015
    assert {feature["id"] for feature in data["features"]} == records.keys()
    assert Counter(record["status"] for record in records.values()) == {"profiled": 7, "locator_processed": 6}
    assert cuts.keys() == data["maps"].keys() and len(cuts) == 7
    statuses, widths, limits = Counter(), Counter(), {}
    grades = 0
    for feature in data["features"]:
        key = str(feature["id"])
        assert feature["outline_area_km2"] is None
        for part in feature["parts"]:
            previous = None
            for station in part["stations"]:
                statuses[station["status"]] += 1
                if station["status"] == "supported":
                    row, col, depth, tid = cuts[key][station["section_index"]][station["floor_index"]]
                    assert native[row, col] == (-depth, tid) and station["floor_depth_m"] == depth
                    assert station["local_relief_m"] == min(station["flank_relief_m"]) >= 50
                    widths.update(width["height_m"] for width in station["widths"])
                grade = station["floor_grade"]
                if previous and previous["status"] == station["status"] == "supported":
                    distance = round(station["part_distance_km"] - previous["part_distance_km"], 3)
                    change = station["floor_depth_m"] - previous["floor_depth_m"]
                    assert grade == {"from_section_index": previous["section_index"], "distance_km": distance,
                                     "depth_change_m": change, "m_per_km": round(change / distance, 2)}
                    grades += 1
                else:
                    assert grade is None
                previous = station
        if not feature["parts"]:
            assert feature["bathymetry"] is None
            continue
        stats = feature["bathymetry"]
        assert stats["corridor_half_width_km"] == 5 and stats["corridor_area_km2"] > 0
        passage = stats["passage"]
        raster = data["maps"][key]
        assert len(raster["reference_lines"]) == len(feature["parts"])
        _, columns = raster["shape"]
        depths = [depth for depth, in iter_unpack("<h", b64decode(raster["depths_i16le"]))]
        threshold = passage["minimum_depth_m"]
        route = raster["passage"]
        start, end = route["end_bands"]
        cells = route["cells"]
        assert cells[0][:2] in start and cells[-1][:2] in end and min(cell[2] for cell in cells) == threshold
        for col, row, depth, native_row, native_col, tid in cells:
            assert depths[row * columns + col] == depth == -native[native_row, native_col][0] and native[native_row, native_col][1] == tid
        assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(cells, cells[1:]))
        assert grid_steps(depths, columns, start, end, threshold + 1) is None
        assert grid_steps(depths, columns, start, end, threshold) == len(cells) - 1
        limits[key] = threshold
    assert statuses == {"supported": 23, "floor_at_corridor_edge": 82, "insufficient_passage_relief": 54}
    assert widths == {25: 21, 50: 22, 100: 17} and grades == 10
    assert limits == {"265": 3888, "5181": 607, "504": 3845, "517": 4461, "1476": 5284, "1770": 792, "2686": 5352}


def main():
    index = json.loads(OUTPUT.read_bytes())
    sections = json.loads(SECTIONS.read_bytes())["cuts"]
    inventory = json.loads((ROOT / "almanac/seafloor-inventory.json").read_bytes())
    verify_fractures(inventory)
    verify_valleys(inventory)
    verify_escarpments(inventory)
    verify_spurs(inventory)
    verify_rises(inventory)
    verify_seamount_groups(inventory)
    verify_terraces(inventory)
    sea_channels = verify_channels(inventory, "sea-channel", term_counts={"Sea Channel": 22, "Seachannel": 30}, mapped_count=39, native_count=91794)
    assert sea_channels == ({"supported": 437, "floor_at_corridor_edge": 443, "insufficient_channel_relief": 262}, {25: 422, 50: 345, 100: 237}, 318)
    channel_records = verify_channels(inventory, "channel", term_counts={"Channel": 19}, mapped_count=7, native_count=30344)
    assert channel_records == ({"supported": 272, "floor_at_corridor_edge": 72, "insufficient_channel_relief": 33}, {25: 226, 50: 228, 100: 208}, 226)
    verify_plateaus(inventory)
    verify_abyssal_plains(inventory)
    verify_reefs(inventory)
    verify_reef_groups(inventory)
    verify_hill_groups(inventory)
    verify_fans(inventory)
    verify_holes(inventory)
    verify_gaps(inventory)
    verify_canyon_groups(inventory)
    verify_shelves(inventory)
    verify_slopes(inventory)
    verify_knoll_groups(inventory)
    verify_seamount_chains(inventory)
    verify_passages(inventory)
    records = {item["id"]: item for item in inventory["records"] if item["type"] == "Ridge"}
    ridges = {item["id"]: item for item in index["features"]}
    assert ridges.keys() == records.keys() and len(ridges) == 400
    mapped = {key for key, ridge in ridges.items() if ridge["parts"]}
    assert mapped == {key for key, record in records.items() if record["reference_line_km"] is not None}
    assert len(mapped) == 221 and set(sections) == {str(key) for key in mapped}
    assert sum(len(ridge["parts"]) > 1 for ridge in ridges.values()) == 6
    with ZipFile(ARCHIVE) as archive:
        raw = archive.read(CELLS)
    assert hashlib.sha256(raw).hexdigest() == index["source"]["cell_sha256"]
    samples = {(row, column): (elevation, tid) for row, column, elevation, tid in json.loads(raw)}
    assert len(samples) == index["source"]["cell_count"]
    for item in inventory["records"]:
        locator = item["locator_sample"]
        key = locator["row"], locator["column"]
        if key in samples:
            assert samples[key] == (locator["elevation_m"], locator["tid"]), key
    totals = Counter()
    for key, ridge in ridges.items():
        assert records[key]["atlas_type"] == "ridge"
        expected = "profiled" if ridge["coverage"].get("supported") else "profile_coverage_gap" if key in mapped else "locator_processed"
        assert records[key]["status"] == expected
        section_number = 0
        part_start = 0
        actual = Counter()
        for part in ridge["parts"]:
            assert 3 <= len(part["stations"]) <= 80
            assert all(a["distance_km"] < b["distance_km"] for a, b in zip(part["stations"], part["stations"][1:]))
            for station in part["stations"]:
                assert station["section_index"] == section_number
                assert abs(station["distance_km"] - station["part_distance_km"] - part_start) < .02
                cut = sections[str(key)][section_number]
                assert len(cut) == len(OFFSETS) == 241
                for row, col, depth, tid in cut:
                    elevation, source = samples[row, col]
                    assert tid == source and (depth is None or depth == -elevation and tid not in (None, 0))
                status = station["status"]
                actual[status] += 1
                if status == "supported":
                    crest_index = station["crest_index"]
                    assert cut[crest_index][2] == station["crest_depth_m"]
                    assert abs(OFFSETS[crest_index]) < station["crest_corridor_km"]
                    assert station["local_relief_m"] == min(station["flank_relief_m"]) >= 100
                    for width in station["widths"]:
                        assert width["below_crest_m"] in (250, 500)
                        assert width["depth_m"] == station["crest_depth_m"] + width["below_crest_m"]
                        assert width["start_km"] < OFFSETS[crest_index] < width["end_km"]
                else:
                    assert not station["widths"] and station["local_relief_m"] is None
                section_number += 1
            part_start += part["length_km"]
        assert actual == ridge["coverage"]
        totals += actual
    assert sum(totals.values()) == 2087
    assert ridges[1990]["reference_line_km"] == 15593.7 and len(ridges[1990]["parts"][0]["stations"]) == 80
    assert ridges[6187]["coverage"].get("supported") == 1
    assert ridges[6187]["parts"][0]["stations"][0]["crest_corridor_km"] == 4
    supported = sum(bool(ridge["coverage"].get("supported")) for ridge in ridges.values())
    limited = next(ridge for ridge in ridges.values() if ridge["profile_limit"])

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=ROOT)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/almanac"
        try:
            with sync_playwright() as playwright:
                with closing(playwright.chromium.launch(executable_path=os.environ.get("OSW_TEST_BROWSER"))) as browser:
                    page = browser.new_page(viewport={"width": 1280, "height": 900}, accept_downloads=True)
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(f"{base}/ridges.html?feature=1990&station=1#ridge-survey")
                    expect(page.locator("#ridge-status")).to_have_text(f"400 named GEBCO ridges · 221 surveyed · {supported} with supported crests")
                    expect(page.locator("#ridge-name")).to_have_text("Mid-Atlantic Ridge")
                    expect(page.locator("#ridge-facts")).to_contain_text("15,593.7 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("2,307 m")
                    expect(page.locator("#ridge-stats")).to_contain_text("32.69 km")
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(2)
                    extent = page.locator("#ridge-map").get_attribute("viewBox")
                    page.get_by_label("Map extent").select_option("section")
                    assert page.locator("#ridge-map").get_attribute("viewBox") != extent
                    page.get_by_label("Measurement", exact=True).select_option("width500")
                    expect(page.locator("#ridge-along .ridge-point").first).to_be_visible()
                    page.locator('#ridge-along [data-station="0"]').click()
                    expect(page.get_by_label("Cross-section", exact=True)).to_have_value("0")
                    link = page.get_by_role("link", name="Link to this ridge").get_attribute("href")
                    assert "station=0" in link and "metric=width500" in link
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download selected cut (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 241 and rows[120]["offset_km"] == "0"
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this ridge (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 80 and rows[1]["width_500m_km"] == "32.69"
                    page.goto(f"{base}/ridges.html{link}")
                    expect(page.get_by_label("Cross-section", exact=True)).to_have_value("0")
                    expect(page.get_by_label("Measurement", exact=True)).to_have_value("width500")
                    page.get_by_label("Survey coverage").select_option("limited")
                    page.get_by_role("searchbox", name="Name or GEBCO ID").fill(str(limited["id"]))
                    expect(page.locator("#ridge-name")).to_have_text(limited["name"])
                    expect(page.locator("#ridge-limit")).to_be_visible()
                    page.goto(f"{base}/seafloor-inventory.html?type=Ridge&feature=1990")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "ridges.html?feature=1990#ridge-survey")
                    page.set_viewport_size({"width": 390, "height": 844})
                    page.get_by_role("link", name="Open measured profile").click()
                    expect(page.locator("#ridge-name")).to_have_text("Mid-Atlantic Ridge")
                    page.get_by_text("Browse the along-ridge measurements").click()
                    expect(page.locator("#ridge-rows > tr")).to_have_count(80)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    page.set_viewport_size({"width": 1280, "height": 900})
                    page.goto(f"{base}/ridges.html?type=fracture-zone&feature=1966&station=0#fracture-survey")
                    expect(page.locator("#ridge-page-title")).to_have_text("Fracture zones")
                    expect(page.locator("#ridge-status")).to_have_text("157 named GEBCO fracture zones · 143 surveyed · 143 with depths on both sides")
                    expect(page.locator("#ridge-name")).to_have_text("Mendocino Fracture Zone")
                    expect(page.locator("#ridge-stats")).to_contain_text("-47 m")
                    expect(page.locator("#ridge-stats")).to_contain_text("31.43 km")
                    expect(page.locator("#ridge-along .survey-zero")).to_have_count(1)
                    expect(page.locator("#ridge-cross .survey-flank-median")).to_have_count(2)
                    page.get_by_label("Map extent").select_option("section")
                    expect(page.locator("#ridge-map text").first).to_have_text("A")
                    page.get_by_label("Measurement", exact=True).select_option("width100")
                    expect(page.locator("#ridge-along .ridge-active")).to_have_count(1)
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this fracture zone (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 62 and rows[0]["b_minus_a_depth_m"] == "-47"
                    assert rows[0]["trough_width_100m_km"] == "31.43" and not rows[0]["trough_width_250m_km"]
                    link = page.get_by_role("link", name="Link to this fracture zone").get_attribute("href")
                    assert "type=fracture-zone" in link and "station=0" in link and "metric=width100" in link
                    page.get_by_label("Survey coverage").select_option("contrast")
                    expect(page.locator("#ridge-matches")).to_have_text("141 of 157 fracture zones match.")
                    page.goto(f"{base}/seafloor-inventory.html?type=Fracture+Zone&feature=1966")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "ridges.html?type=fracture-zone&feature=1966#fracture-survey")
                    page.set_viewport_size({"width": 390, "height": 844})
                    page.get_by_role("link", name="Open measured profile").click()
                    expect(page.locator("#ridge-name")).to_have_text("Mendocino Fracture Zone")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    page.set_viewport_size({"width": 1280, "height": 900})
                    page.goto(f"{base}/ridges.html?type=valley&feature=890304&station=1#valley-survey")
                    expect(page.locator("#ridge-page-title")).to_have_text("Valleys")
                    expect(page.locator("#ridge-status")).to_have_text("102 named GEBCO valleys · 66 surveyed · 55 with supported floors")
                    expect(page.locator("#ridge-name")).to_have_text("Mansi Valley")
                    expect(page.locator("#ridge-stats")).to_contain_text("3,718 m")
                    expect(page.locator("#ridge-stats")).to_contain_text("5.93 km")
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(3)
                    expect(page.locator('#ridge-map polyline[stroke-dasharray="5 3"]')).to_be_visible()
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this valley (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 3 and rows[1]["width_100m_km"] == "5.93"
                    page.get_by_label("Cross-section", exact=True).select_option("2")
                    expect(page.locator("#ridge-stats")).to_contain_text("2.54 km")
                    page.get_by_role("link", name="Open depth map for the outline").click()
                    expect(page.locator("#basin-status")).to_have_text("9 valley outlines surveyed · 9 depth distributions")
                    expect(page.locator("#basin-facts")).to_contain_text("3,621 m")
                    expect(page.locator("#basin-map image")).to_be_visible()
                    page.get_by_role("link", name="Open the valley sections").click()
                    expect(page.locator("#ridge-name")).to_have_text("Mansi Valley")
                    page.goto(f"{base}/seafloor-inventory.html?type=Valley&feature=889211")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=valley&feature=889211#valley-outline")
                    page.set_viewport_size({"width": 390, "height": 844})
                    page.get_by_role("link", name="Open depth distribution").click()
                    expect(page.locator("#basin-name")).to_have_text("Morka Valley")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    page.goto(f"{base}/ridges.html?type=escarpment&feature=964&station=27&metric=slope#escarpment-survey")
                    expect(page.locator("#ridge-page-title")).to_have_text("Escarpments")
                    expect(page.locator("#ridge-status")).to_have_text("74 named GEBCO escarpments · 49 surveyed · 48 with depths on both sides")
                    expect(page.locator("#ridge-name")).to_have_text("Falkland Escarpment")
                    expect(page.locator("#ridge-stats")).to_contain_text("37.27°")
                    expect(page.locator("#ridge-stats")).to_contain_text("1,522 m")
                    expect(page.locator("#ridge-cross .survey-slope")).to_be_visible()
                    expect(page.locator("#ridge-along [data-station='27']")).to_have_class("ridge-active")
                    expect(page.get_by_label("Measurement", exact=True)).to_have_value("slope")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this escarpment (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 80 and rows[27]["slope_angle_deg"] == "37.27" and rows[27]["slope_start_km"] == "1.5"
                    page.get_by_label("Survey coverage").select_option("slope")
                    expect(page.locator("#ridge-matches")).to_have_text("47 of 74 escarpments match.")
                    page.get_by_label("Survey coverage").select_option("outline")
                    expect(page.locator("#ridge-matches")).to_have_text("7 of 74 escarpments match.")
                    page.get_by_label("Escarpment", exact=True).select_option("890302")
                    page.get_by_role("link", name="Open depth map for the outline").click()
                    expect(page.locator("#basin-status")).to_have_text("7 escarpment outlines surveyed · 7 depth distributions")
                    expect(page.locator("#basin-facts")).to_contain_text("3,192 m")
                    page.get_by_role("link", name="Open the escarpment sections").click()
                    expect(page.locator("#ridge-name")).to_have_text("Amfiro Escarpment")
                    page.goto(f"{base}/seafloor-inventory.html?type=Escarpment&feature=889553")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=escarpment&feature=889553#escarpment-outline")
                    page.get_by_role("link", name="Open depth distribution").click()
                    expect(page.locator("#basin-name")).to_have_text("Bagras Escarpment")
                    expect(page.locator("#basin-line-survey")).to_be_hidden()
                    page.goto(f"{base}/ridges.html?type=spur&feature=1086&station=0&metric=width100#spur-survey")
                    expect(page.locator("#ridge-status")).to_have_text("72 named GEBCO spurs · 34 surveyed · 33 with supported crests")
                    expect(page.locator("#ridge-name")).to_have_text("Gallieni Spur")
                    expect(page.locator("#ridge-stats")).to_contain_text("1.84 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("867 / 471 m")
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(2)
                    expect(page.locator("#ridge-cross .survey-flank-median")).to_have_count(2)
                    page.get_by_label("Cross-section", exact=True).select_option("4")
                    expect(page.locator("#ridge-stats")).to_contain_text("6.28 km")
                    expect(page.locator("#ridge-along [data-station='4']")).to_have_class("ridge-active")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this spur (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 31 and rows[4]["width_100m_km"] == "6.28" and rows[7]["width_100m_km"] == ""
                    page.get_by_label("Survey coverage").select_option("limited")
                    expect(page.locator("#ridge-name")).to_have_text("Tunebos Spur")
                    expect(page.locator("#ridge-limit")).to_contain_text("100 m of relief on both sides")
                    page.get_by_label("Survey coverage").select_option("outline")
                    expect(page.locator("#ridge-matches")).to_have_text("24 of 72 spurs match.")
                    page.get_by_label("Spur", exact=True).select_option("2806")
                    page.get_by_role("link", name="Open depth map for the outline").click()
                    expect(page.locator("#basin-status")).to_have_text("24 spur outlines surveyed · 24 depth distributions")
                    expect(page.locator("#basin-facts")).to_contain_text("3,145 m")
                    page.goto(f"{base}/seafloor-inventory.html?type=Spur&feature=2806")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=spur&feature=2806#spur-outline")
                    page.goto(f"{base}/ridges.html?type=rise&feature=1783&station=32&metric=width500#rise-survey")
                    expect(page.locator("#ridge-status")).to_have_text("96 named GEBCO rises · 27 surveyed · 27 with central and flank depths")
                    expect(page.locator("#ridge-name")).to_have_text("Lord Howe Rise")
                    expect(page.locator("#ridge-stats")).to_contain_text("208.85 km")
                    expect(page.locator("#ridge-cross .survey-flank-median")).to_have_count(3)
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(2)
                    page.get_by_label("Map extent").select_option("section")
                    expect(page.locator("#ridge-map polyline[data-band]")).to_have_count(3)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this rise (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 39 and rows[32]["width_500m_km"] == "208.85" and rows[5]["height_above_shallower_flank_m"] == "-65"
                    page.get_by_label("Survey coverage").select_option("width")
                    expect(page.locator("#ridge-matches")).to_have_text("25 of 96 rises match.")
                    page.get_by_label("Survey coverage").select_option("outline")
                    page.get_by_label("Rise", exact=True).select_option("889914")
                    page.get_by_role("link", name="Open depth map for the outline").click()
                    expect(page.locator("#basin-status")).to_have_text("21 rise outlines surveyed · 21 depth distributions")
                    expect(page.locator("#basin-facts")).to_contain_text("74–96 m")
                    page.locator("#basin-band").select_option(label="75–100 m")
                    expect(page.locator("#basin-band-note")).to_contain_text("84.9%")
                    colors = page.locator("#basin-histogram rect[data-band]").evaluate_all("bars => bars.map(bar => bar.getAttribute('fill'))")
                    assert len(set(colors)) == len(colors) == 3
                    page.goto(f"{base}/seafloor-inventory.html?type=Rise&feature=889914")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=rise&feature=889914#rise-outline")
                    page.goto(f"{base}/ridges.html?type=seamounts&feature=434&station=3&metric=highs#seamounts-survey")
                    expect(page.locator("#ridge-status")).to_have_text("124 named GEBCO seamount groups · 39 surveyed · 39 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Bunce Seamounts")
                    expect(page.locator("#ridge-cross [data-high]")).to_have_count(3)
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(6)
                    page.get_by_text("Browse the resolved highs on this section", exact=True).click()
                    expect(page.locator("#ridge-high-rows")).to_contain_text("17.22 km")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this group (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 7 and rows[3]["resolved_highs"] == "3" and rows[3]["shallowest_high_width_500m_km"] == "4.83"
                    page.get_by_label("Survey coverage").select_option("multiple")
                    expect(page.locator("#ridge-matches")).to_have_text("21 of 124 seamount groups match.")
                    page.get_by_label("Survey coverage").select_option("outline")
                    page.get_by_label("Seamount group", exact=True).select_option("5681")
                    page.get_by_role("link", name="Open depth map for the outline").click()
                    expect(page.locator("#basin-status")).to_have_text("40 seamount group outlines surveyed · 40 depth distributions")
                    page.get_by_label("Depth band or threshold").select_option("under-2000")
                    expect(page.locator("#basin-band-note")).to_contain_text("6 patches meet the four-sample minimum")
                    page.get_by_label("Depth band or threshold").select_option("under-3000")
                    expect(page.locator("#basin-band-note")).to_contain_text("8 patches meet the four-sample minimum")
                    page.goto(f"{base}/seafloor-inventory.html?type=Seamounts&feature=5681")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=seamounts&feature=5681#seamounts-outline")
                    page.goto(f"{base}/ridges.html?type=terrace&feature=286&station=9&metric=width#terrace-survey")
                    expect(page.locator("#ridge-status")).to_have_text("35 named GEBCO terraces · 8 surveyed · 4 with a bounded bench")
                    expect(page.locator("#ridge-name")).to_have_text("Bartolomeu Dias Terrace")
                    expect(page.locator("#ridge-stats")).to_contain_text("37 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("0.04°")
                    expect(page.locator("#ridge-cross [data-terrace]")).to_have_count(3)
                    page.get_by_label("Map extent").select_option("section")
                    expect(page.locator("#ridge-map polyline[data-band]")).to_have_count(3)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this terrace (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 11 and rows[9]["bench_width_km"] == "37" and rows[9]["a_shoulder_slope_deg"] == "3.03"
                    page.get_by_label("Survey coverage").select_option("limited")
                    expect(page.locator("#ridge-name")).to_have_text("Kucherov Terrace")
                    expect(page.locator("#ridge-limit")).to_contain_text("No sampled cut resolved a gentle bench")
                    expect(page.locator("#ridge-cross polyline[data-terrace]")).to_have_attribute("stroke-dasharray", "4 3")
                    page.get_by_label("Survey coverage").select_option("outline")
                    page.get_by_label("Terrace", exact=True).select_option("890392")
                    page.get_by_role("link", name="Open depth map for the outline").click()
                    expect(page.locator("#basin-status")).to_have_text("15 terrace outlines surveyed · 15 depth distributions")
                    page.get_by_label("Map layer or depth band").select_option("slope")
                    expect(page.locator("#basin-band-note")).to_contain_text("36.1% of the 577 positions")
                    expect(page.locator("#basin-distribution-title")).to_have_text("Seafloor slope and depth")
                    expect(page.locator("#basin-link")).to_have_attribute("href", "?feature=890392&type=terrace&layer=slope#terrace-outline")
                    page.reload()
                    expect(page.get_by_label("Map layer or depth band")).to_have_value("slope")
                    page.get_by_label("Map layer or depth band").select_option("")
                    expect(page.locator("#basin-band-note")).to_have_text("All depth bands shown.")
                    page.goto(f"{base}/seafloor-inventory.html?type=Terrace&feature=890392")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=terrace&feature=890392#terrace-outline")
                    page.goto(f"{base}/ridges.html?type=sea-channel&feature=6676&station=2&metric=grade#sea-channel-survey")
                    expect(page.locator("#ridge-status")).to_have_text("52 named GEBCO sea channels · 39 surveyed · 35 with supported floors")
                    expect(page.locator("#ridge-name")).to_have_text("Waitaki Sea Channel")
                    expect(page.locator("#ridge-stats")).to_contain_text("7.61 m/km")
                    expect(page.locator("#ridge-stats")).to_contain_text("1.33 km")
                    expect(page.locator("#ridge-along .survey-grade-span")).to_be_visible()
                    expect(page.locator("#ridge-map [data-grade-from='1']")).to_be_visible()
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(3)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this channel (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 12 and rows[2]["floor_grade_m_per_km"] == "7.61" and rows[2]["grade_from_section_index"] == "1"
                    assert rows[10]["floor_grade_m_per_km"] == "" and rows[11]["floor_grade_m_per_km"] == "4.8"
                    page.get_by_label("Cross-section", exact=True).select_option("10")
                    expect(page.locator("#ridge-along .survey-grade-span")).to_have_count(0)
                    page.get_by_label("Survey coverage").select_option("grade")
                    expect(page.locator("#ridge-matches")).to_have_text("29 of 52 sea channels match.")
                    page.goto(f"{base}/seafloor-inventory.html?type=Seachannel&feature=689")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "ridges.html?type=sea-channel&feature=689#sea-channel-survey")
                    page.get_by_role("link", name="Open measured profile").click()
                    expect(page.locator("#ridge-name")).to_have_text("Crozon Seachannel")
                    expect(page.locator("#ridge-inventory")).to_have_attribute("href", "seafloor-inventory.html?type=Seachannel&feature=689")
                    page.goto(f"{base}/ridges.html?type=plateau&feature=2307&station=21&metric=width500#plateau-survey")
                    expect(page.locator("#ridge-status")).to_have_text("60 named GEBCO plateaus · 6 surveyed · 6 with central and flank depths")
                    expect(page.locator("#ridge-name")).to_have_text("Ontong Java Plateau")
                    expect(page.locator("#ridge-stats")).to_contain_text("299.17 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("70 m")
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(2)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    page.get_by_label("Measurement", exact=True).select_option("spread")
                    expect(page.locator("#ridge-along [data-station='21']")).to_have_class("ridge-active")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this plateau (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 34 and rows[21]["width_500m_km"] == "299.17" and rows[21]["central_p90_minus_p10_m"] == "70"
                    page.get_by_role("link", name="Plateau top maps").click()
                    expect(page.locator("#basin-status")).to_have_text("11 plateau outlines surveyed · 11 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Kerguelen Plateau")
                    expect(page.locator("#basin-band-note")).to_contain_text("181,755 km²")
                    expect(page.locator("#basin-map-caption")).to_contain_text("Mint marks the largest connected patch")
                    page.get_by_label("Map layer or depth band").select_option("top-250")
                    expect(page.locator("#basin-band-note")).to_contain_text("73,782 km²")
                    page.reload()
                    expect(page.get_by_label("Map layer or depth band")).to_have_value("top-250")
                    page.goto(f"{base}/seafloor-inventory.html?type=Plateau&feature=1565")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=plateau&feature=1565&top=500#plateau-outline")
                    page.goto(f"{base}/ridges.html?type=abyssal-plain&feature=192&station=0#abyssal-plain-survey")
                    expect(page.locator("#ridge-status")).to_have_text("52 named GEBCO abyssal plains · 3 surveyed · 3 with supported depth and slope")
                    expect(page.locator("#ridge-name")).to_have_text("Argentine Abyssal Plain")
                    expect(page.locator("#ridge-stats")).to_contain_text("6,101 m")
                    expect(page.locator("#ridge-stats")).to_contain_text("55.7%")
                    expect(page.locator("#ridge-cross [data-near-level='span']").first).to_be_visible()
                    page.get_by_label("Map extent").select_option("section")
                    expect(page.locator("#ridge-map polyline[data-band='Near-level span']").first).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this plain (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 24 and rows[0]["pct_slope_at_or_below_0_1deg"] == "55.74" and rows[0]["longest_near_level_km"] == "8"
                    page.get_by_role("link", name="Abyssal plain slope maps").click()
                    expect(page.locator("#basin-status")).to_have_text("13 abyssal plain outlines surveyed · 13 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Sigsbee Abyssal Plain")
                    expect(page.locator("#basin-band-note")).to_contain_text("56.3% of the 3,830 positions")
                    expect(page.locator("#basin-histogram [data-slope-limit]")).to_have_count(5)
                    page.locator("#basin-histogram [data-slope-limit='0.25']").click()
                    expect(page.locator("#basin-band-note")).to_contain_text("89.3% of the 3,830 positions")
                    page.reload()
                    expect(page.get_by_label("Map layer or band")).to_have_value("plain-slope-0.25")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download slope bands (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 5 and rows[0]["slope_samples"] == "2158" and rows[4]["upper_slope_deg"] == ""
                    page.goto(f"{base}/seafloor-inventory.html?type=Abyssal+Plain&feature=470")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=abyssal-plain&feature=470&layer=slope#abyssal-plain-outline")
                    page.goto(f"{base}/ridges.html?type=reef&feature=217&station=4&metric=width10#reef-survey")
                    expect(page.locator("#ridge-status")).to_have_text("73 named GEBCO reefs · 1 surveyed · 1 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Ashmore Reef")
                    expect(page.locator("#ridge-stats")).to_contain_text("10.31 km")
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(3)
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this reef (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 10 and rows[4]["width_at_10m_km"] == "10.31" and rows[5]["width_at_10m_km"] == ""
                    page.get_by_role("link", name="Reef outline maps").click()
                    expect(page.locator("#basin-status")).to_have_text("21 reef outlines surveyed · 7 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Great Barrier Reef")
                    expect(page.locator("#basin-band-note")).to_contain_text("19,105 km²")
                    expect(page.locator("#basin-band-note")).to_contain_text("14.3%")
                    page.get_by_label("Reef", exact=True).select_option("890314")
                    expect(page.locator("#basin-distribution-title")).to_have_text("Grid coverage inside the reef outline")
                    expect(page.locator("#basin-facts")).to_contain_text("0.0058 km²")
                    expect(page.locator("#basin-map image")).to_be_visible()
                    expect(page.locator("#basin-map text").last).to_contain_text(" m")
                    expect(page.locator("#basin-band-controls")).to_be_hidden()
                    expect(page.locator("#basin-csv")).to_be_hidden()
                    page.get_by_label("Reef", exact=True).select_option("890101")
                    expect(page.locator("#basin-facts")).to_contain_text("75–86 m")
                    expect(page.locator("#basin-facts")).to_contain_text("35 m")
                    expect(page.locator("#basin-histogram-figure")).to_be_visible()
                    expect(page.locator("#basin-band-controls")).to_be_visible()
                    expect(page.locator("#basin-csv")).to_be_visible()
                    page.goto(f"{base}/seafloor-inventory.html?type=Reef&feature=890314")
                    expect(page.get_by_role("link", name="Open grid coverage map")).to_have_attribute("href", "basins.html?type=reef&feature=890314#reef-outline")
                    page.goto(f"{base}/seafloor-inventory.html?type=Reefs&feature=2480")
                    page.get_by_role("link", name="Open measured profile").click()
                    expect(page.locator("#ridge-status")).to_have_text("12 named GEBCO reef groups · 1 surveyed · 1 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Portlock Reefs")
                    expect(page.locator("#ridge-stats")).to_contain_text("3.63 km")
                    expect(page.locator("#ridge-facts")).to_contain_text("23–1,202 m")
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(1)
                    page.get_by_role("link", name="Reef group outline maps").click()
                    expect(page.locator("#basin-status")).to_have_text("3 reef group outlines surveyed · 1 depth distribution")
                    expect(page.locator("#basin-name")).to_have_text("Daiktutu Reefs")
                    expect(page.locator("#basin-band-note")).to_contain_text("4.34 km²")
                    expect(page.locator("#basin-band-note")).to_contain_text("2 patches")
                    expect(page.locator('#basin-map [data-shallow-patches="20"]')).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download shallow areas (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert rows[1]["largest_patch_area_km2"] == "2.651" and rows[1]["touches_outline"] == "true"
                    page.goto(f"{base}/seafloor-inventory.html?type=Reefs&feature=890322")
                    page.get_by_role("link", name="Open grid coverage map").click()
                    expect(page.locator("#basin-name")).to_have_text("Morowali Reefs")
                    expect(page.locator("#basin-map [data-native-cell]")).to_have_count(8)
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download native grid cells (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 8 and set(rows[0]) == {"row", "column", "elevation_m", "tid"}
                    page.goto(f"{base}/ridges.html?type=hills&feature=2723&station=0&metric=width75#hills-survey")
                    expect(page.locator("#ridge-status")).to_have_text("66 named GEBCO hill groups · 4 surveyed · 4 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Santa Maria Hills")
                    expect(page.locator("#ridge-stats")).to_contain_text("6.65 km")
                    expect(page.locator("#ridge-cross [data-high]")).to_have_count(1)
                    expect(page.locator("#ridge-high-width-1")).to_have_text("Width 75 m below high")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this group (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 20 and rows[0]["shallowest_high_width_75m_km"] == "6.65"
                    page.get_by_role("link", name="Hill group relief maps").click()
                    expect(page.locator("#basin-status")).to_have_text("49 hill group outlines surveyed · 49 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Henza Hills")
                    expect(page.locator("#basin-facts")).to_contain_text("230 m")
                    expect(page.locator("#basin-band-note")).to_contain_text("local relief at 1,383 positions")
                    expect(page.locator("#basin-map [data-high]")).to_have_count(46)
                    expect(page.locator("#basin-map [data-high-pair='closest']")).to_have_count(1)
                    page.locator("#basin-histogram [data-relief-limit='150']").click()
                    expect(page.locator("#basin-band-note")).to_contain_text("22.5% of the 1,383 positions")
                    page.reload()
                    expect(page.get_by_label("Map layer or band")).to_have_value("hill-relief-150")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download relief bands (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 4 and rows[3]["relief_samples"] == "1072"
                    page.goto(f"{base}/seafloor-inventory.html?type=Hills&feature=6773")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=hills&feature=6773&layer=relief#hills-outline")
                    page.goto(f"{base}/ridges.html?type=fan&feature=1408&station=1&metric=grade#fan-survey")
                    expect(page.locator("#ridge-status")).to_have_text("25 named GEBCO fans · 6 surveyed · 6 with supported depth and slope")
                    expect(page.locator("#ridge-name")).to_have_text("Indus Fan")
                    expect(page.locator("#ridge-stats")).to_contain_text("4.75 m/km")
                    expect(page.locator("#ridge-along .survey-grade-span")).to_be_visible()
                    expect(page.locator("#ridge-map [data-grade-from='0']")).to_have_count(1)
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this fan (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 41 and rows[1]["central_grade_m_per_km"] == "4.75" and rows[0]["central_grade_m_per_km"] == ""
                    page.get_by_role("link", name="Fan slope maps").click()
                    expect(page.locator("#basin-status")).to_have_text("6 fan outlines surveyed · 6 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Bengal Fan")
                    expect(page.locator("#basin-facts")).to_contain_text("4,044 m")
                    page.locator("#basin-histogram [data-slope-limit='0.1']").click()
                    expect(page.locator("#basin-band-note")).to_contain_text("63.2% of the 3,732 positions")
                    page.reload()
                    expect(page.get_by_label("Map layer or band")).to_have_value("fan-slope-0.1")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download slope bands (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 5 and rows[0]["slope_samples"] == "2357" and rows[0]["slope_span_km"] == "47"
                    page.goto(f"{base}/seafloor-inventory.html?type=Fan&feature=318")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=fan&feature=318&layer=slope#fan-outline")
                    page.goto(f"{base}/ridges.html?type=hole&feature=2727&station=1&metric=width50#hole-survey")
                    expect(page.locator("#ridge-status")).to_have_text("29 named GEBCO holes · 2 surveyed · 2 with supported floors")
                    expect(page.locator("#ridge-name")).to_have_text("São Miguel Hole")
                    expect(page.locator("#ridge-stats")).to_contain_text("7.4 km")
                    expect(page.locator("#ridge-cross .ridge-width")).to_have_count(3)
                    page.get_by_role("link", name="Hole floor maps").click()
                    expect(page.locator("#basin-status")).to_have_text("7 hole outlines surveyed · 7 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Sakibaru Hole")
                    expect(page.locator("#basin-facts")).to_contain_text("6,560 m")
                    expect(page.locator("#basin-band-note")).to_contain_text("111.47 km²")
                    expect(page.locator("#basin-band-note")).to_contain_text("18.53 × 11.38 km")
                    page.get_by_label("Hole", exact=True).select_option("889910")
                    expect(page.locator("#basin-band-note")).to_contain_text("reaches the outline edge")
                    page.reload()
                    expect(page.get_by_label("Map layer or depth band")).to_have_value("floor-50")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download floor patches (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 3 and rows[0]["closed"] == "true" and rows[1]["length_km"] == "" and rows[1]["touches_outline"] == "true"
                    page.goto(f"{base}/seafloor-inventory.html?type=Hole&feature=6081")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=hole&feature=6081&floor=50#hole-outline")
                    page.goto(f"{base}/ridges.html?type=gap&feature=6744&station=1&metric=grade#gap-survey")
                    expect(page.locator("#ridge-status")).to_have_text("20 named GEBCO gaps · 6 surveyed · 6 with supported floors")
                    expect(page.locator("#ridge-name")).to_have_text("Ceará Gap")
                    expect(page.locator("#ridge-stats")).to_contain_text("-26.97 m/km")
                    expect(page.locator("#ridge-along .survey-grade-span")).to_be_visible()
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this gap (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 12 and rows[0]["width_100m_km"] == "4.19" and rows[1]["floor_grade_m_per_km"] == "-26.97"
                    page.get_by_role("link", name="Gap passage maps").click()
                    expect(page.locator("#basin-status")).to_have_text("7 gap outlines surveyed · 7 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Skaro Gap")
                    expect(page.locator("#basin-band-note")).to_contain_text("3,268 m")
                    expect(page.locator("#basin-sampling")).to_contain_text("250 m")
                    expect(page.locator("#basin-map [data-passage='route']")).to_be_visible()
                    expect(page.locator("#basin-map [data-passage-limit='3268']")).to_be_visible()
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download connected route (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 56 and min(int(row["depth_m"]) for row in rows) == 3268
                    page.get_by_label("Gap", exact=True).select_option("6653")
                    expect(page.locator("#basin-facts")).to_contain_text("too close to square")
                    expect(page.get_by_role("link", name="Download connected route (CSV)")).to_be_hidden()
                    expect(page.get_by_role("link", name="Download depth bands (CSV)")).to_be_visible()
                    page.goto(f"{base}/seafloor-inventory.html?type=Gap&feature=888908")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=gap&feature=888908&layer=passage#gap-outline")
                    page.goto(f"{base}/ridges.html?type=canyons&feature=890141&station=57&metric=width100#canyons-survey")
                    expect(page.locator("#ridge-status")).to_have_text("19 named GEBCO canyon groups · 8 surveyed · 8 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Calliari Canyons")
                    expect(page.locator("#ridge-cross [data-floor]")).to_have_count(3)
                    expect(page.locator("#ridge-stats")).to_contain_text("2.1 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("7.5 km")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all resolved floors (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 105
                    assert [row["floor_depth_m"] for row in rows if row["section_index"] == "57"] == ["3464", "3460", "3419"]
                    page.get_by_role("link", name="Canyon group slope maps").click()
                    expect(page.locator("#basin-status")).to_have_text("11 canyon group outlines surveyed · 11 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Pārengarenga Canyons")
                    expect(page.locator("#basin-facts")).to_contain_text("6.305 °")
                    page.locator("#basin-histogram [data-slope-limit='5']").click()
                    expect(page.locator("#basin-band-note")).to_contain_text("37.6% of the 1,336 positions")
                    page.reload()
                    expect(page.get_by_label("Map layer or band")).to_have_value("canyon-slope-5")
                    page.goto(f"{base}/seafloor-inventory.html?type=Canyons&feature=888800")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=canyons&feature=888800&layer=slope#canyons-outline")
                    page.goto(f"{base}/ridges.html?type=channel&feature=381&station=3&metric=grade#channel-survey")
                    expect(page.locator("#ridge-status")).to_have_text("19 named GEBCO channels · 7 surveyed · 7 with supported floors")
                    expect(page.locator("#ridge-name")).to_have_text("Bounty Channel")
                    expect(page.locator("#ridge-facts")).to_contain_text("315.4 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("3.86 m/km")
                    expect(page.locator("#ridge-stats")).to_contain_text("1.21 km")
                    expect(page.locator("#ridge-along .survey-grade-span")).to_be_visible()
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this channel (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 90 and rows[3]["floor_grade_m_per_km"] == "3.86" and rows[3]["width_100m_km"] == "1.21"
                    page.get_by_role("link", name="Sea-channel atlas").click()
                    expect(page.locator("#ridge-status")).to_have_text("52 named GEBCO sea channels · 39 surveyed · 35 with supported floors")
                    expect(page.get_by_role("link", name="Channel records")).to_have_attribute("href", "ridges.html?type=channel")
                    page.goto(f"{base}/seafloor-inventory.html?type=Channel&feature=6175")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "ridges.html?type=channel&feature=6175#channel-survey")
                    page.goto(f"{base}/ridges.html?type=shelf&feature=3405&station=12&metric=transition#shelf-survey")
                    expect(page.locator("#ridge-status")).to_have_text("18 named GEBCO shelves · 5 surveyed · 5 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Yucatán Shelf")
                    expect(page.locator("#ridge-stats")).to_contain_text("168 m")
                    expect(page.locator("#ridge-stats")).to_contain_text("106 km")
                    expect(page.locator("#ridge-cross [data-shelf-transition='150']")).to_be_visible()
                    expect(page.locator("#ridge-cross [data-shelf-span='gentle']")).to_be_visible()
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this shelf (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 25 and rows[12]["gentle_span_km"] == "106" and rows[12]["outer_slope_deg"] == "3.876"
                    page.get_by_role("link", name="Shelf depth and slope maps").click()
                    expect(page.locator("#basin-status")).to_have_text("4 shelf outlines surveyed · 4 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Auckland Islands Shelf")
                    expect(page.locator("#basin-band-note")).to_contain_text("10,602 km²")
                    page.get_by_label("Map layer or depth band").select_option("top-100")
                    page.reload()
                    expect(page.get_by_label("Map layer or depth band")).to_have_value("top-100")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download gentle-area estimates (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert rows[1]["area_km2"] == "10602.02" and rows[1]["slope_span_km"] == "5"
                    page.goto(f"{base}/seafloor-inventory.html?type=Shelf&feature=4")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=shelf&feature=4&top=200#shelf-outline")
                    page.goto(f"{base}/seafloor-inventory.html?type=Slope&feature=6215")
                    page.get_by_role("link", name="Open measured profile").click()
                    expect(page.locator("#ridge-status")).to_have_text("12 named GEBCO slopes · 2 surveyed · 2 with supported descents")
                    expect(page.locator("#ridge-name")).to_have_text("Subantarctic Slope")
                    expect(page.locator("#ridge-stats")).to_contain_text("2,690 m")
                    expect(page.locator("#ridge-stats")).to_contain_text("27 km")
                    expect(page.locator("#ridge-cross [data-slope-end]")).to_have_count(2)
                    page.goto(f"{base}/ridges.html?type=slope&feature=6215&station=11#slope-survey")
                    expect(page.locator("#ridge-section-status")).to_contain_text("35 km search limit")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this slope (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 45 and rows[36]["slope_depth_change_m"] == "2690" and rows[36]["descent_length_km"] == "27"
                    assert rows[11]["reaches_search_edge"] == "true"
                    page.get_by_role("link", name="Slope outline maps").click()
                    expect(page.locator("#basin-name")).to_have_text("Bicol Slope")
                    expect(page.locator("#basin-status")).to_have_text("5 slope outlines surveyed · 5 depth distributions")
                    page.get_by_label("Map layer or band").select_option("margin-slope-above-2")
                    expect(page.locator("#basin-band-note")).to_contain_text("79.9% of the 3,435 positions")
                    expect(page.locator("#basin-facts")).to_contain_text("20,802.7 km²")
                    page.reload()
                    expect(page.get_by_label("Map layer or band")).to_have_value("margin-slope-above-2")
                    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download slope bands (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert rows[3]["slope_samples"] == "1554" and rows[4]["slope_span_km"] == "5.5"
                    page.goto(f"{base}/ridges.html?type=slope&feature=48")
                    expect(page.locator("#ridge-name")).to_have_text("Aktivneset Continental Slope")
                    expect(page.locator("#ridge-inventory")).to_have_attribute("href", "seafloor-inventory.html?type=Continental+Slope&feature=48")
                    page.goto(f"{base}/ridges.html?type=knolls&feature=1382&station=1&metric=width100#knolls-survey")
                    expect(page.locator("#ridge-status")).to_have_text("17 named GEBCO knoll groups · 2 surveyed · 2 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Hydrate Knolls")
                    expect(page.locator("#ridge-stats")).to_contain_text("5.5 km")
                    expect(page.locator("#ridge-cross [data-high]")).to_have_count(1)
                    page.get_by_role("link", name="Knoll group maps").click()
                    expect(page.locator("#basin-status")).to_have_text("11 knoll group outlines surveyed · 11 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Hechi Knolls")
                    expect(page.locator("#basin-distribution-title")).to_have_text("Closed summit caps")
                    expect(page.locator("#basin-map [data-high]")).to_have_count(2)
                    expect(page.locator("#basin-band-note")).to_contain_text("2 closed caps at 50 m below each high")
                    expect(page.locator("#basin-facts")).to_contain_text("3.76 km")
                    expect(page.locator("#basin-sampling")).to_contain_text("250 m")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download highs and caps (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 2 and rows[1]["cap_area_in_outline_km2"] == "2.996" and rows[1]["closed_cap"] == "true"
                    page.get_by_label("Map layer or band").select_option("knoll-relief-150")
                    page.reload()
                    expect(page.get_by_label("Map layer or band")).to_have_value("knoll-relief-150")
                    expect(page.locator("#basin-band-note")).to_contain_text("9.9% of the 242 positions")
                    page.goto(f"{base}/seafloor-inventory.html?type=Knolls&feature=6654")
                    page.get_by_role("link", name="Open depth distribution").click()
                    expect(page.get_by_label("Map layer or band")).to_have_value("knoll-relief")
                    expect(page.get_by_role("link", name="Download highs and caps (CSV)")).to_be_hidden()
                    page.goto(f"{base}/ridges.html?type=seamount-chain&feature=903&station=34#seamount-chain-survey")
                    expect(page.locator("#ridge-status")).to_have_text("16 named GEBCO seamount chains · 9 surveyed · 9 with supported depths")
                    expect(page.locator("#ridge-name")).to_have_text("Emperor Seamount Chain")
                    expect(page.locator("#ridge-stats")).to_contain_text("30.26 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("17.47 km")
                    expect(page.locator("#ridge-stats")).to_contain_text("226.47 km")
                    expect(page.locator("#ridge-along [data-chain-span]")).to_be_visible()
                    expect(page.locator("#ridge-map [data-chain-summit]")).to_have_count(10)
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download all stations for this chain (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 80 and rows[34]["along_chain_width_500m_km"] == "30.26" and rows[34]["summit_tid"] == "40"
                    page.get_by_role("link", name="Seamount chain relief maps").click()
                    expect(page.locator("#basin-status")).to_have_text("7 seamount chain outlines surveyed · 7 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Soekarno Seamount Chain")
                    expect(page.locator("#basin-map [data-high]")).to_have_count(7)
                    expect(page.locator("#basin-facts")).to_contain_text("16.22 km")
                    expect(page.locator("#basin-band-note")).to_contain_text("within 10 km")
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download mapped highs (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 7 and all(float(row["local_relief_m"]) >= 500 for row in rows)
                    link = page.locator("#basin-inventory").get_attribute("href")
                    assert "type=Seamount Chain" in link or "type=Seamount%20Chain" in link
                    page.goto(f"{base}/seafloor-inventory.html?type=Seamount%20Chain&feature=1480")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "basins.html?type=seamount-chain&feature=1480&layer=relief#seamount-chain-outline")
                    page.goto(f"{base}/ridges.html?type=passage&feature=5181&station=10&metric=width100#passage-survey")
                    expect(page.locator("#ridge-status")).to_have_text("13 named GEBCO passages · 7 surveyed · 7 with supported floors")
                    expect(page.locator("#ridge-name")).to_have_text("Besnard Passage")
                    expect(page.locator("#ridge-stats")).to_contain_text("0.97 km")
                    expect(page.locator("#ridge-facts")).to_contain_text("607 m")
                    page.get_by_role("link", name="Open the survey corridor map").click()
                    expect(page.locator("#basin-status")).to_have_text("7 passage corridors surveyed · 7 depth distributions")
                    expect(page.locator("#basin-name")).to_have_text("Besnard Passage")
                    expect(page.locator("#basin-band-note")).to_contain_text("607 m")
                    expect(page.locator("#basin-map [data-passage='route']")).to_be_visible()
                    expect(page.locator("#basin-map [data-passage-reference='line']")).to_have_count(1)
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="Download connected route (CSV)").click()
                    rows = list(csv.DictReader(downloaded.value.path().read_text(encoding="utf-8").splitlines()))
                    assert len(rows) == 145 and min(int(row["depth_m"]) for row in rows) == 607 and rows[-1]["route_distance_km"] == "72.00"
                    page.goto(f"{base}/seafloor-inventory.html?type=Passage&feature=265")
                    expect(page.locator("#inventory-profile")).to_have_attribute("href", "ridges.html?type=passage&feature=265#passage-survey")
                    assert not errors, errors
        finally:
            server.shutdown()
            thread.join()
    print(f"PASS: 221 ridge lines with {supported} supported crests, 143 fracture zone traces, 46 channel lines, and linked line and outline surveys")


if __name__ == "__main__":
    main()
