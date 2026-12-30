"""Check the evidence contract through the working Seafloor page."""

import csv
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Thread
from urllib.parse import urlsplit
from zipfile import ZipFile

import numpy as np
from playwright.sync_api import expect, sync_playwright
from shapely import intersects_xy, union_all
from shapely.geometry import shape

from build_hills_v1 import HILL_METHOD
from build_seafloor_gazetteer_v1 import GEOD
from build_seafloor_inventory_v1 import native_cell
from build_seamounts_v1 import PILOTS, seamount_outline
from build_trench_profiles_v1 import continuous_longitudes, reference_line_scope


ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            # Moving to the next example can cancel an in-flight map request.
            pass


def resolves_summit_width(profile, drop):
    return any(width["depth_below_summit_m"] == drop for width in profile["threshold_widths"])


def verify_peaks(dataset, inventory):
    features = {str(item["id"]): item for item in dataset["features"]}
    assert features.keys() == {str(key) for key, record in inventory.items() if record["type"] == "Peak"}
    assert len(features) == 13
    profiles, gaps = dataset["profiles"], dataset["deferred_profiles"]
    assert len(profiles) == 9 and set(gaps) == {"6424"}
    assert profiles.keys() | gaps.keys() == {key for key, item in features.items() if item["outline_area_km2"] is not None}
    assert all(inventory[int(key)]["status"] == "locator_processed" for key in features.keys() - profiles.keys() - gaps.keys())
    gap = gaps["6424"]
    assert gap["summit_search"]["eligible_cell_count"] == 2 and gap["summit_search"]["depth_m"] == 91
    assert inventory[6424]["status"] == "profile_coverage_gap" and inventory[6424]["profile_limit"] == gap["reason"]
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1/peak-windows.zip") as archive:
        raw = archive.read("inventory.json")
        assert hashlib.sha256(raw).hexdigest() == dataset["catalog_source"]["sha256"]
        assert {str(item["featureId"]): int(item["featureStateId"]) for item in json.loads(raw)["items"]} == {
            key: inventory[int(key)]["state_id"] for key in features}
        for profile in (*profiles.values(), *gaps.values()):
            for source in profile["sources"].values():
                assert hashlib.sha256(archive.read(source["file"])).hexdigest() == source["sha256"]
    assert sum(all(resolves_summit_width(cut, 100) for cut in (profile, profile["orthogonal"])) for profile in profiles.values()) == 5
    assert sum(profile["summit_footprint"]["status"] == "closed" for profile in profiles.values()) == 7
    for key, profile in profiles.items():
        summit = profile["summit_search"]
        outline = seamount_outline(features[key])
        assert inventory[int(key)]["status"] == "profiled"
        assert summit["eligible_cell_count"] >= 4 and intersects_xy(outline, *summit["coordinates"])
        assert (profile["orthogonal"]["bearing_deg"] - profile["bearing_deg"]) % 180 == 90
        for cut in (profile, profile["orthogonal"]):
            center = cut["stations"][cut["summit_station"]]
            assert center[0] == 18 and center[3:6] == [*summit["cell"], summit["depth_m"]]
            assert cut["stations"][-1][0] == 36
            for width in cut["threshold_widths"]:
                assert cut["outline_span"]["start_km"] <= width["start_km"] < 18 < width["end_km"] <= cut["outline_span"]["end_km"]
                assert width["depth_m"] == summit["depth_m"] + width["depth_below_summit_m"]
                cells = {(row, column) for along, _, _, row, column, depth, *_ in cut["stations"]
                         if width["start_km"] <= along <= width["end_km"] and depth is not None and depth <= width["depth_m"]}
                assert len(cells) >= 2
                assert all(intersects_xy(outline, -180 + (col + .5) / 240, -90 + (row + .5) / 240) for row, col in cells)
        footprint = profile["summit_footprint"]
        assert footprint["base_depth_m"] == summit["depth_m"] + 100
        if footprint["status"] == "closed":
            assert footprint["cell_count"] >= 4
            assert shape(footprint["geometry"]).covers(shape(footprint["near_summit_surface"]["geometry"]))
    assert not profiles["890088"]["threshold_widths"] and not profiles["890088"]["orthogonal"]["threshold_widths"]


def main():
    data = json.loads((ROOT / "almanac/seafloor-data.json").read_bytes())
    assert sum(record["count"] for record in data["types"]) == data["count"] == 5358
    assert len(data["types"]) == 83
    assert len(data["trenches"]) == len({record["id"] for record in data["trenches"]}) == 39
    assert sum(record["reference_line_km"] is not None for record in data["trenches"]) == 28
    cuts = json.loads((ROOT / "almanac/trench-profiles.json").read_bytes())
    troughs = json.loads((ROOT / "almanac/trough-data.json").read_bytes())
    deeps = json.loads((ROOT / "almanac/deep-data.json").read_bytes())
    canyons = json.loads((ROOT / "almanac/canyon-data.json").read_bytes())
    seamounts = json.loads((ROOT / "almanac/seamount-data.json").read_bytes())
    hills = json.loads((ROOT / "almanac/hill-data.json").read_bytes())
    guyots = json.loads((ROOT / "almanac/guyot-data.json").read_bytes())
    knolls = json.loads((ROOT / "almanac/knoll-data.json").read_bytes())
    peaks = json.loads((ROOT / "almanac/peak-data.json").read_bytes())
    ridges = json.loads((ROOT / "almanac/ridge-data.json").read_bytes())
    basins = json.loads((ROOT / "almanac/basin-data.json").read_bytes())
    banks = json.loads((ROOT / "almanac/bank-data.json").read_bytes())
    fractures = json.loads((ROOT / "almanac/fracture-zone-data.json").read_bytes())
    rifts = json.loads((ROOT / "almanac/rift-data.json").read_bytes())
    valley_groups = json.loads((ROOT / "almanac/valleys-data.json").read_bytes())
    valleys = json.loads((ROOT / "almanac/valley-data.json").read_bytes())
    escarpments = json.loads((ROOT / "almanac/escarpment-data.json").read_bytes())
    spurs = json.loads((ROOT / "almanac/spur-data.json").read_bytes())
    rises = json.loads((ROOT / "almanac/rise-data.json").read_bytes())
    seamount_groups = json.loads((ROOT / "almanac/seamounts-data.json").read_bytes())
    terraces = json.loads((ROOT / "almanac/terrace-data.json").read_bytes())
    channels = json.loads((ROOT / "almanac/sea-channel-data.json").read_bytes())
    channel_records = json.loads((ROOT / "almanac/channel-data.json").read_bytes())
    plateaus = json.loads((ROOT / "almanac/plateau-data.json").read_bytes())
    plains = json.loads((ROOT / "almanac/abyssal-plain-data.json").read_bytes())
    reefs = json.loads((ROOT / "almanac/reef-data.json").read_bytes())
    levees = json.loads((ROOT / "almanac/levee-data.json").read_bytes())
    ridge_groups = json.loads((ROOT / "almanac/ridges-data.json").read_bytes())
    bank_groups = json.loads((ROOT / "almanac/banks-data.json").read_bytes())
    reef_groups = json.loads((ROOT / "almanac/reefs-data.json").read_bytes())
    hill_groups = json.loads((ROOT / "almanac/hills-data.json").read_bytes())
    fans = json.loads((ROOT / "almanac/fan-data.json").read_bytes())
    holes = json.loads((ROOT / "almanac/hole-data.json").read_bytes())
    gaps = json.loads((ROOT / "almanac/gap-data.json").read_bytes())
    canyon_groups = json.loads((ROOT / "almanac/canyons-data.json").read_bytes())
    shelves = json.loads((ROOT / "almanac/shelf-data.json").read_bytes())
    slopes = json.loads((ROOT / "almanac/slope-data.json").read_bytes())
    knoll_groups = json.loads((ROOT / "almanac/knolls-data.json").read_bytes())
    seamount_chains = json.loads((ROOT / "almanac/seamount-chain-data.json").read_bytes())
    passages = json.loads((ROOT / "almanac/passage-data.json").read_bytes())
    saddles = json.loads((ROOT / "almanac/saddle-data.json").read_bytes())
    guyot_groups = json.loads((ROOT / "almanac/guyots-data.json").read_bytes())
    guyot_group_count = sum(bool(item["bathymetry"] and not item["bathymetry"].get("limit")) for item in guyot_groups["features"])
    assert guyot_group_count == 6
    seamount_provinces = json.loads((ROOT / "almanac/seamount-province-data.json").read_bytes())
    province_count = sum(bool(item["bathymetry"] and not item["bathymetry"].get("limit")) for item in seamount_provinces["features"])
    named_plains = json.loads((ROOT / "almanac/plain-data.json").read_bytes())
    plain_count = sum(bool(item["bathymetry"] and not item["bathymetry"].get("limit")) for item in named_plains["features"])
    calderas = json.loads((ROOT / "almanac/caldera-data.json").read_bytes())
    shoals = json.loads((ROOT / "almanac/shoal-data.json").read_bytes())
    inventory = json.loads((ROOT / "almanac/seafloor-inventory.json").read_bytes())
    full_index = {item["id"]: item for item in inventory["records"]}
    verify_peaks(peaks, full_index)
    assert len(full_index) == len(inventory["records"]) == inventory["count"] == 5358
    assert len(inventory["types"]) == 83 and inventory["types"]["Bank"] == 417
    assert full_index[1186]["name"] == "Grand Banks of Newfoundland" and full_index[1186]["type"] == "UNKNOWN"
    assert full_index[890565]["status"] == "profile_coverage_gap"
    assert sum(inventory["statuses"].values()) == 5358
    assert sum(item["locator_sample"]["depth_m"] is not None for item in full_index.values()) == 5335
    assert sum(item["outline_span_km"] is not None for item in full_index.values()) == 1676
    axial_locator = full_index[6561]["locator_sample"]
    assert (axial_locator["depth_m"], axial_locator["tid"]) == (1551, 11)
    for item in full_index.values():
        grid = item["locator_sample"]
        assert (grid["row"], grid["column"]) == native_cell(*item["locator"])
        if grid["depth_m"] is not None:
            assert grid["depth_m"] == -grid["elevation_m"] and grid["tid"] not in (None, 0)
    seamount_index = {str(item["id"]): item for item in seamounts["features"]}
    seamount_profiles = seamounts["profiles"]
    assert len(seamounts["features"]) == len(seamount_index) == 1546
    seamount_count = len(seamount_profiles)
    assert seamount_count >= 200 and set(seamount_profiles) <= set(seamount_index)
    ridge_count = sum(bool(ridge["coverage"].get("supported")) for ridge in ridges["features"])
    basin_count = sum(bool(basin["bathymetry"] and not basin["bathymetry"].get("limit")) for basin in basins["features"])
    bank_count = sum(bool(item["bathymetry"] and not item["bathymetry"].get("limit")) for item in banks["features"])
    shoal_count = sum(bool(item["bathymetry"] and not item["bathymetry"].get("limit")) for item in shoals["features"])
    saddle_count = sum(bool(item["bathymetry"] and not item["bathymetry"].get("limit")) for item in saddles["features"])
    caldera_count = sum(bool(item["bathymetry"] and not item["bathymetry"].get("limit")) for item in calderas["features"])
    fracture_count = sum(bool(feature["coverage"].get("supported")) for feature in fractures["features"])
    combined_count = sum(bool(feature["coverage"].get("supported") or (feature["bathymetry"] and not feature["bathymetry"].get("limit")))
                         for dataset in (valleys, valley_groups, rifts, escarpments, spurs, rises, seamount_groups, terraces, channels, channel_records,
                                         plateaus, plains, ridge_groups, levees, reefs, reef_groups, bank_groups, hill_groups, fans, holes, gaps, canyon_groups, shelves, slopes, knoll_groups,
                                         seamount_chains, passages)
                         for feature in dataset["features"])
    assert inventory["statuses"]["profiled"] == (39 + 145 + 23 + 451 + seamount_count + len(hills["profiles"])
                                                 + len(guyots["profiles"]) + len(knolls["profiles"]) + len(peaks["profiles"])
                                                 + ridge_count + basin_count + bank_count + shoal_count + saddle_count + caldera_count + guyot_group_count + plain_count + province_count
                                                 + fracture_count + combined_count)
    assert sum(item["outline_area_km2"] is not None for item in seamount_index.values()) == 584
    assert {key for key, item in seamount_index.items() if item["outline_area_km2"] is not None} <= set(seamount_profiles)
    for key in ("6237", "6544"):
        assert "summit-part1_elevation" in seamount_profiles[key]["sources"]
        assert "summit-part2_elevation" in seamount_profiles[key]["sources"]
        assert seamount_profiles[key]["summit_footprint"]["status"] == "closed"
    assert seamount_profiles["6186"]["summit_search"]["scope"] == "gazetteer_outline"
    assert len(seamounts["catalog_source"]["pages"]) == 8
    assert not seamount_index["6726"]["geometry"] and "self-intersecting" in seamount_index["6726"]["source_note"]
    seamount_gaps = seamounts["deferred_profiles"]
    reported_matches = {key: profile for key, profile in seamount_profiles.items() if "summit_match" in profile}
    reported_cohort = {key for key, feature in seamount_index.items() if feature["outline_area_km2"] is None
                       and feature["id"] not in PILOTS and feature["reported"]["min_depth_m"] is not None
                       and feature["reported"]["relief_m"] is not None}
    assert len(reported_cohort) == 254 and len(seamount_profiles) == 592 + len(reported_matches)
    assert len(reported_matches) == 104
    assert reported_matches.keys().isdisjoint(seamount_gaps) and reported_cohort == reported_matches.keys() | seamount_gaps.keys()
    for key, profile in (reported_matches | seamount_gaps).items():
        check = profile["summit_match"]
        summit = profile["summit_search"]
        reported = seamount_index[key]["reported"]
        assert summit["scope"] == "reported_depth_near_locator" and profile["selection"]["locator_only"]
        assert check["reported_minimum_depth_m"] == reported["min_depth_m"]
        assert check["reported_relief_m"] == reported["relief_m"]
        assert check["summit_depth_tolerance_m"] == max(100, round(.12 * reported["min_depth_m"]))
        assert check["minimum_local_relief_m"] == max(250, round(.35 * reported["relief_m"]))
        candidates = check["depth_matching_candidates"]
        for candidate in candidates:
            assert candidate["distance_from_locator_km"] <= 20
            assert abs(candidate["depth_m"] - reported["min_depth_m"]) <= check["summit_depth_tolerance_m"]
        if key in reported_matches:
            assert check["status"] == "accepted" and len(candidates) == 1 and not candidates[0]["patch_reaches_coverage_boundary"]
            assert candidates[0]["cell"] == summit["cell"] and profile["summit_footprint"] is None
            assert check["local_relief_m"] == [profile["local_relief_m"], profile["orthogonal"]["local_relief_m"]]
            assert min(check["local_relief_m"]) >= check["minimum_local_relief_m"]
            assert resolves_summit_width(profile, 500) and resolves_summit_width(profile["orthogonal"], 500)
            assert full_index[int(key)]["status"] == "profiled"
        else:
            assert check["status"] in {"depth_unmatched", "multiple_depth_matches", "candidate_at_coverage_boundary", "relief_below_threshold"}
            assert "stations" not in profile and full_index[int(key)]["profile_limit"] == profile["reason"]
    assert len(seamount_gaps["45"]["summit_match"]["depth_matching_candidates"]) > 1
    seamount_match_example = "180"
    assert reported_matches[seamount_match_example]["summit_depth_m"] == 3456
    seamount_widths = sum(resolves_summit_width(profile, 250) for profile in seamount_profiles.values())
    paired_widths = sum(resolves_summit_width(profile, 500) and resolves_summit_width(profile["orthogonal"], 500)
                        for profile in seamount_profiles.values())
    closed_footprints = sum((profile["summit_footprint"] or {}).get("status") == "closed"
                            for profile in seamount_profiles.values())
    assert seamount_widths >= 198 and paired_widths >= 192 and closed_footprints >= 158
    fine = seamount_profiles["6561"]["fine_grid_reference"]
    assert fine["gebco_cell"] == seamount_profiles["6561"]["summit_search"]["cell"]
    assert fine["submerged_nodes"] == fine["candidate_nodes"] == 60
    assert [fine["minimum_depth_m"], fine["median_depth_m"], fine["maximum_depth_m"]] == [1396.5, 1401.7, 1413.5]
    assert seamount_profiles["6561"]["sources"]["gmrt_summit_cell"]["file"] == "6561/gmrt-summit-cell.nc"
    cobb = seamount_profiles["629"]["fine_grid_reference"]
    assert (cobb["gebco_depth_m"], cobb["median_depth_m"], cobb["submerged_nodes"], cobb["candidate_nodes"]) == (73, 108.4, 60, 70)
    for key, profile in seamount_profiles.items():
        feature = seamount_index[key]
        summit = profile["summit_search"]
        stations = profile["stations"]
        assert len(stations) == 361 and stations[-1][0] == 90
        station = stations[profile["summit_station"]]
        assert station[0] == 45 and station[3:5] == summit["cell"]
        assert station[5] == profile["summit_depth_m"] == -summit["elevation_m"] == summit["depth_m"]
        assert 0 < summit["tied_cell_count"] <= summit["eligible_cell_count"] <= summit["scope_cell_count"]
        search_label = "reported-summit" if key in reported_matches else "summit"
        assert any(name.startswith(search_label) and name.endswith("_elevation") for name in profile["sources"])
        assert any(name.startswith(search_label) and name.endswith("_tid") for name in profile["sources"])
        if summit["scope"] == "gazetteer_outline":
            polygon = seamount_outline(feature)
            lon, lat = summit["coordinates"]
            assert intersects_xy(polygon, float(continuous_longitudes(lon, feature["locator"][0])), lat)
        else:
            assert GEOD.inv(*feature["locator"], *summit["coordinates"])[2] <= 20_000
        cross = profile["orthogonal"]
        assert (cross["bearing_deg"] - profile["bearing_deg"]) % 180 == 90
        assert cross["stations"][cross["summit_station"]] == station and cross["start"] != profile["start"]
        assert len(cross["stations"]) == 361 and cross["stations"][-1][0] == 90
        assert any(source.startswith("orthogonal-") for source in profile["sources"])
        for cut in (profile, cross):
            flank_drops = cut["flank_drop_m"]
            expected_relief = min(flank_drops) if all(drop is not None and drop > 0 for drop in flank_drops) else None
            assert cut["local_relief_m"] == expected_relief
            for width in cut["threshold_widths"]:
                assert width["depth_m"] == station[5] + width["depth_below_summit_m"]
                assert width["start_km"] < station[0] < width["end_km"]
                assert abs(width["end_km"] - width["start_km"] - width["width_km"]) <= .006
        footprint = profile["summit_footprint"]
        if footprint:
            assert footprint["base_depth_m"] == station[5] + 500
            if footprint["status"] == "closed":
                enclosed = shape(footprint["geometry"])
                assert enclosed.is_valid and intersects_xy(enclosed, *summit["coordinates"])
                assert 0 < footprint["volume_km3"] <= .5 * footprint["area_km2"]
            else:
                assert "volume_km3" not in footprint and "area_km2" not in footprint
    hill_index = {str(item["id"]): item for item in hills["features"]}
    hill_profiles = hills["profiles"]
    hill_gaps = hills.get("deferred_profiles", {})
    assert len(hills["features"]) == len(hill_index) == inventory["types"]["Hill"] == 335
    mapped_hills = {key for key, item in hill_index.items() if item["outline_area_km2"] is not None}
    assert len(mapped_hills) == 290 and hill_profiles.keys().isdisjoint(hill_gaps)
    assert hill_profiles.keys() | hill_gaps.keys() == mapped_hills
    assert set(hill_gaps) == {"890115"} and hill_gaps["890115"]["summit_search"]["scope_cell_count"] == 0
    assert {key for key in hill_index if full_index[int(key)]["outline_area_km2"] is not None} == mapped_hills
    assert full_index[889276]["geometry_issue"] and not hill_index["889276"]["geometry"]
    for key, receipt in hill_gaps.items():
        entry = full_index[int(key)]
        assert entry["status"] == "profile_coverage_gap" and entry["profile_limit"] == receipt["reason"]
        assert receipt["summit_search"]["eligible_cell_count"] == 0
    for key, profile in hill_profiles.items():
        feature, hill_summit = hill_index[key], profile["summit_search"]
        assert full_index[int(key)]["status"] == "profiled"
        assert hill_summit["scope"] == "gazetteer_outline"
        lon, lat = hill_summit["coordinates"]
        assert intersects_xy(seamount_outline(feature), float(continuous_longitudes(lon, feature["locator"][0])), lat)
        assert (profile["orthogonal"]["bearing_deg"] - profile["bearing_deg"]) % 180 == 90
        for cut in (profile, profile["orthogonal"]):
            stations = cut["stations"]
            center = stations[cut["summit_station"]]
            assert center[0] == 18 and stations[-1][0] == 36
            assert center[3:6] == [*hill_summit["cell"], hill_summit["depth_m"]]
            for width in cut["threshold_widths"]:
                assert width["depth_below_summit_m"] in HILL_METHOD.width_drops_m
                assert width["depth_m"] == hill_summit["depth_m"] + width["depth_below_summit_m"]
                assert width["start_km"] < center[0] < width["end_km"]
                assert len({tuple(station[3:5]) for station in stations
                            if width["start_km"] <= station[0] <= width["end_km"]
                            and station[5] is not None and station[5] <= width["depth_m"]}) >= 2
        footprint = profile["summit_footprint"]
        assert footprint["base_depth_m"] == hill_summit["depth_m"] + HILL_METHOD.footprint_drop_m
        if footprint["status"] == "closed":
            assert footprint["cell_count"] >= HILL_METHOD.minimum_footprint_cells
            assert shape(footprint["geometry"]).is_valid and intersects_xy(shape(footprint["geometry"]), lon, lat)
            assert 0 < footprint["volume_km3"] <= .1 * footprint["area_km2"] + .001
        else:
            assert "area_km2" not in footprint and "volume_km3" not in footprint
    hill_pairs = sum(resolves_summit_width(p, 100) and resolves_summit_width(p["orthogonal"], 100)
                     for p in hill_profiles.values())
    hill_closed = {key: p for key, p in hill_profiles.items() if p["summit_footprint"]["status"] == "closed"}
    assert hill_pairs == 240 and len(hill_closed) == 170
    hill_example = next(key for key, profile in hill_closed.items()
                        if resolves_summit_width(profile, 100) and resolves_summit_width(profile["orthogonal"], 100))
    guyot_index = {str(item["id"]): item for item in guyots["features"]}
    guyot_profiles = guyots["profiles"]
    assert len(guyot_index) == inventory["types"]["Guyot"] == 203
    assert len(guyot_profiles) == 82 and not guyots.get("deferred_profiles")
    assert set(guyot_profiles) == {key for key, item in guyot_index.items() if item["outline_area_km2"] is not None}
    assert set(guyot_profiles) == {key for key in guyot_index if full_index[int(key)]["outline_area_km2"] is not None}
    guyot_pairs = sum(all(resolves_summit_width(cut, 100) for cut in (profile, profile["orthogonal"]))
                       for profile in guyot_profiles.values())
    guyot_closed = sum(profile["summit_footprint"]["status"] == "closed" for profile in guyot_profiles.values())
    assert guyot_pairs == 79 and guyot_closed == 76
    for key, profile in guyot_profiles.items():
        summit = profile["summit_search"]
        assert summit["scope"] == "gazetteer_outline" and full_index[int(key)]["status"] == "profiled"
        assert (profile["orthogonal"]["bearing_deg"] - profile["bearing_deg"]) % 180 == 90
        for cut in (profile, profile["orthogonal"]):
            center = cut["stations"][cut["summit_station"]]
            assert center[0] == 60 and cut["stations"][-1][0] == 120
            assert center[3:6] == [*summit["cell"], summit["depth_m"]]
            for width in cut["threshold_widths"]:
                assert width["depth_m"] == summit["depth_m"] + width["depth_below_summit_m"]
        footprint = profile["summit_footprint"]
        assert footprint["base_depth_m"] == summit["depth_m"] + 100
        if footprint["status"] == "closed":
            near = footprint["near_summit_surface"]
            outer = shape(footprint["geometry"])
            inner = shape(near["geometry"])
            assert outer.is_valid and inner.is_valid and outer.covers(inner)
            assert intersects_xy(inner, *summit["coordinates"])
            assert near["depth_below_summit_m"] == 50
            assert 0 < near["area_km2"] <= footprint["area_km2"] and 0 < near["patch_area_pct"] <= 100
        else:
            assert "near_summit_surface" not in footprint
    knoll_index = {str(item["id"]): item for item in knolls["features"]}
    knoll_profiles = knolls["profiles"]
    knoll_gaps = knolls.get("deferred_profiles", {})
    assert len(knoll_index) == inventory["types"]["Knoll"] == 196
    knoll_mapped = {key for key, item in knoll_index.items() if item["outline_area_km2"] is not None}
    assert len(knoll_mapped) == 102 and knoll_profiles.keys().isdisjoint(knoll_gaps)
    assert knoll_profiles.keys() | knoll_gaps.keys() == knoll_mapped
    assert knoll_mapped == {key for key in knoll_index if full_index[int(key)]["outline_area_km2"] is not None}
    for key, receipt in knoll_gaps.items():
        assert full_index[int(key)]["profile_limit"] == receipt["reason"]
    knoll_pairs = sum(all(resolves_summit_width(cut, 100) for cut in (profile, profile["orthogonal"]))
                       for profile in knoll_profiles.values())
    knoll_closed = sum(profile["summit_footprint"]["status"] == "closed" for profile in knoll_profiles.values())
    assert len(knoll_profiles) == 102 and knoll_pairs == 86 and knoll_closed == 64
    for key, profile in knoll_profiles.items():
        summit = profile["summit_search"]
        assert summit["scope"] == "gazetteer_outline" and full_index[int(key)]["status"] == "profiled"
        assert (profile["orthogonal"]["bearing_deg"] - profile["bearing_deg"]) % 180 == 90
        for cut in (profile, profile["orthogonal"]):
            center = cut["stations"][cut["summit_station"]]
            assert center[0] == 18 and cut["stations"][-1][0] == 36
            assert center[3:6] == [*summit["cell"], summit["depth_m"]]
            for width in cut["threshold_widths"]:
                assert width["depth_below_summit_m"] in (50, 100, 250)
                assert width["depth_m"] == summit["depth_m"] + width["depth_below_summit_m"]
        footprint = profile["summit_footprint"]
        assert footprint["base_depth_m"] == summit["depth_m"] + 100
        if footprint["status"] == "closed":
            inner = footprint["near_summit_surface"]
            assert shape(footprint["geometry"]).covers(shape(inner["geometry"]))
            assert inner["depth_below_summit_m"] == 50 and 0 < inner["patch_area_pct"] <= 100
        else:
            assert "near_summit_surface" not in footprint
    canyon_index = {str(item["id"]): item for item in canyons["features"]}
    canyon_profiles = canyons["profiles"]
    assert len(canyons["features"]) == len(canyon_index) == 451
    assert sum(item["reference_line_km"] is not None for item in canyon_index.values()) == 254
    assert sum(item["outline_area_km2"] is not None for item in canyon_index.values()) == 15
    assert set(canyon_profiles) == set(canyon_index) and not canyons.get("deferred_profiles")
    with ZipFile(ROOT / "research/source-data/seafloor-gazetteer-v1/canyon-windows.zip") as archive:
        pages = [json.loads(archive.read(receipt["file"])) for receipt in canyons["catalog_source"]["pages"]]
    assert [len(page["items"]) for page in pages] == [200, 200, 51]
    assert {str(item["featureId"]) for page in pages for item in page["items"]} == set(canyon_index)
    canyon_widths_100 = sum(any(width["height_above_floor_m"] == 100 for width in item["threshold_widths"])
                            for item in canyon_profiles.values())
    assert canyon_widths_100 == 406
    assert sum(bool(value["threshold_widths"]) for value in canyon_profiles.values()) == 409
    canyon_mapped_profiles = sum(bool(canyon_index[key]["geometry"]) for key in canyon_profiles)
    for key, profile in canyon_profiles.items():
        item = canyon_index[key]
        row, column = profile["stations"][profile["floor_station"]][3:5]
        longitude, latitude = -180 + (column + .5) / 240, -90 + (row + .5) / 240
        scope = profile["selection"].get("floor_scope")
        if item["outline_area_km2"] is not None:
            polygons = union_all([shape(g) for g in item["geometry"] if g["type"] in {"Polygon", "MultiPolygon"}])
            assert scope == "gazetteer_outline" and intersects_xy(polygons, longitude, latitude), key
        elif item["reference_line_km"] is not None:
            assert scope == "near_gazetteer_line" and profile["selection"]["reference_line_buffer_km"] == 3, key
            within_corridor = reference_line_scope({**item, "reference_line_buffer_km": 3})
            assert within_corridor(np.array([[longitude, latitude]]))[0], key
        else:
            assert profile["selection"]["locator_only"], key
    deep_index = {str(item["id"]): item for item in deeps["features"]}
    deep_profiles = deeps["profiles"]
    assert len(deeps["features"]) == len(deep_index) == 23
    assert {item["type"] for item in deep_index.values()} == {"Deep"}
    assert set(deep_index) == set(deep_profiles) and not deeps.get("deferred_profiles")
    assert sum(bool(item["threshold_widths"]) for item in deep_profiles.values()) == 22
    deep_widths_250 = sum(any(width["height_above_floor_m"] == 250 for width in item["threshold_widths"])
                          for item in deep_profiles.values())
    assert deep_widths_250 == 21
    deep_outlines = {key for key, value in deep_profiles.items() if "outline_depth" in value}
    assert deep_outlines == {key for key, item in deep_index.items() if item["outline_area_km2"] is not None}
    assert len(deep_outlines) == 14
    assert {key for key, value in deep_profiles.items() if value["selection"].get("locator_only")} == set(deep_index) - deep_outlines
    for key in deep_outlines:
        profile = deep_profiles[key]
        depth = profile["outline_depth"]
        polygon = union_all([shape(g) for g in deep_index[key]["geometry"] if g["type"] in {"Polygon", "MultiPolygon"}])
        row, column = depth["cell"]
        assert depth["coordinates"] == [round(-180 + (column + .5) / 240, 8), round(-90 + (row + .5) / 240, 8)]
        assert intersects_xy(polygon, *depth["coordinates"])
        assert depth["deepest_m"] == -depth["elevation_m"] >= profile["floor_m"]
        assert 0 < depth["deepest_cell_count"] <= depth["eligible_cell_count"] <= depth["outline_cell_count"]
        assert depth["tid"] != 0 and {"outline_elevation", "outline_tid"} <= set(profile["sources"])
    locator_values = {(item["locator_sample"]["row"], item["locator_sample"]["column"]): item["locator_sample"]
                      for item in full_index.values()}
    matched_cells = set()
    for dataset in (cuts, troughs, deeps, canyons, seamounts, hills, guyots, knolls, peaks):
        for profile in dataset["profiles"].values():
            for station in profile["stations"]:
                address = tuple(station[3:5])
                if address in locator_values and station[6] is not None:
                    sample = locator_values[address]
                    assert (sample["elevation_m"], sample["tid"]) == (station[7], station[6]), address
                    matched_cells.add(address)
    assert len(matched_cells) >= 596
    regional = cuts["regional_additions"]
    trenches = data["trenches"] + regional
    assert {record["id"] for record in regional} == {"ph-manila", "ph-negros", "ph-sulu", "ph-cotabato"}
    assert len(troughs["features"]) == len({item["id"] for item in troughs["features"]}) == 146
    trough_index = {str(item["id"]): item for item in troughs["features"]}
    measured_troughs = troughs["profiles"]
    deferred_troughs = troughs["deferred_profiles"]
    assert len(measured_troughs) == 145 and set(deferred_troughs) == {"890565"}
    assert set(measured_troughs).isdisjoint(deferred_troughs)
    assert set(measured_troughs) | set(deferred_troughs) == set(trough_index)
    local_profiles = {key for key, item in measured_troughs.items() if item["selection"].get("locator_only")}
    assert local_profiles == {key for key, item in trough_index.items() if not item["geometry"]}
    assert len(local_profiles) == 44
    assert sum(item["outline_area_km2"] is not None for item in trough_index.values()) == 26
    assert sum(bool(item["threshold_widths"]) for item in measured_troughs.values()) == 126
    widths_250 = sum(any(width["height_above_floor_m"] == 250 for width in item["threshold_widths"])
                     for item in measured_troughs.values())
    assert widths_250 == 109
    assert [item["name"] for item in troughs["features"] if item["id"] == 888906] == ["East Luzon Trough"]
    split = {key: item for key, item in measured_troughs.items() if any("-part" in name for name in item["sources"])}
    assert set(split) == {"317", "2251"}
    assert len(split["317"]["sources"]) == 6 and len(split["2251"]["sources"]) == 4
    assert all(len(item["sources"]) == 3 for key, item in measured_troughs.items() if key not in split)
    belov = split["317"]
    assert belov["start"][0] > 0 > belov["end"][0]
    assert all(0 <= row[4] < 86400 for row in belov["stations"])
    assert any(abs(a[4] - b[4]) > 86000 for a, b in zip(belov["stations"], belov["stations"][1:]))
    scoped = {key: item for key, item in measured_troughs.items() if item["selection"].get("floor_scope") == "gazetteer_outline"}
    assert len(scoped) == 24
    for key, item in scoped.items():
        polygons = union_all([shape(geometry) for geometry in trough_index[key]["geometry"]
                              if geometry["type"] in {"Polygon", "MultiPolygon"}])
        row, column = item["stations"][item["floor_station"]][3:5]
        assert intersects_xy(polygons, -180 + (column + .5) / 240, -90 + (row + .5) / 240), key
        section = item["outline_span"]
        assert 0 <= section["start_km"] < section["end_km"] <= 90
        assert abs(section["end_km"] - section["start_km"] - section["width_km"]) <= .006
    published = {feature: (length, depth) for feature, length, depth in cuts["published_axes"]["records"]}
    profile = data["profile"]
    profiles = {item["trench_id"]: item for item in cuts["profiles"].values()}
    profiles[profile["trench_id"]] = profile
    assert set(profiles) == {item["id"] for item in trenches}
    assert len(published) == 38 and set(profiles) - set(published) == {373, *(item["id"] for item in regional)}
    assert published[1463] == (610, 8035) and published[1870] == (2510, 10952)
    assert all(item["threshold_widths"] for item in profiles.values())
    assert all(len(item["sources"]) == 3 for item in cuts["profiles"].values())
    assert sum({250, 500} <= {width.get("height_above_floor_m") for width in item["threshold_widths"]}
               for item in profiles.values()) == 40
    for cut in [*cuts["profiles"].values(), *measured_troughs.values(), *deep_profiles.values(), *canyon_profiles.values()]:
        samples = cut["stations"]
        assert len(samples) == 361 and samples[-1][0] == 90
        assert samples[0][1:3] == cut["start"] and samples[-1][1:3] == cut["end"]
        valid = {(row[3], row[4]): row[5] for row in samples if row[5] is not None}
        assert len(valid) == cut["valid_cell_count"]
        assert max(valid.values()) == cut["deepest_m"]
        assert samples[cut["floor_station"]][5] == cut["floor_m"]
        if "trench_id" in cut:
            assert all(value is not None for value in cut["flank_relief_m"])
        for width in cut["threshold_widths"]:
            assert width["depth_m"] == cut["floor_m"] - width["height_above_floor_m"]
            assert 0 <= width["start_km"] < samples[cut["floor_station"]][0] < width["end_km"] <= 90
            assert abs(width["end_km"] - width["start_km"] - width["width_km"]) <= .006
    assert len(profile["stations"]) == 327
    assert len({tuple(row[3:5]) for row in profile["stations"] if row[5] is not None}) == profile["valid_cell_count"] == 225
    assert all(row[5] == -row[7] and row[6] == 11 for row in profile["stations"])
    assert profile["deepest_m"] == max(row[5] for row in profile["stations"]) == 7687
    assert [entry["width_km"] for entry in profile["threshold_widths"][:2]] == [22.99, 8.94]
    assert profile["endpoint_relief_m"] == {"west": 2726, "east": 1368}
    assert profile["flank_relief_m"] == [1203, 946]

    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT))) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.environ.get("OSW_TEST_BROWSER"))
                page = browser.new_page(viewport={"width": 1400, "height": 1000}, reduced_motion="reduce")
                errors, outbound = [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("request", lambda request: outbound.append(request.url) if not request.url.startswith(base) else None)

                page.goto(f"{base}/atlas/")
                page.get_by_role("link", name="Seafloor", exact=True).click()
                expect(page.locator("#gazetteer-status")).to_contain_text("39 GEBCO trenches and 4 regional trench additions · 43 profiles")
                expect(page.locator("#trench-name")).to_have_text("Japan Trench")
                expect(page.locator("#trench-metrics")).to_contain_text("527.5 km")
                expect(page.locator("#trench-marks > a")).to_have_count(43)
                page.locator('#trench-marks a[aria-label="Mariana Trench"] .feature-pin').click()
                expect(page.locator("#trench-name")).to_have_text("Mariana Trench")
                expect(page.locator("#profile-title")).to_have_text("Across the Mariana Trench")
                expect(page.locator("#trench-metrics")).to_contain_text("10,952 m")
                expect(page.locator("#profile-metrics")).to_contain_text("8,465 m")
                expect(page.locator("#profile-map image")).to_have_attribute("href", "../figures/osw-trench-regional-relief.webp")
                expect(page.locator("#expedition-reference")).to_be_hidden()
                page.get_by_label("Select a trench").select_option(label="Japan Trench")
                expect(page.locator("#profile-metrics")).to_contain_text("7,687 m")
                expect(page.locator("#profile-metrics")).to_contain_text("≈ 8.9 km")
                expect(page.locator("#profile-metrics")).to_contain_text("2,726 m")
                expect(page.locator("#profile-sample")).to_contain_text("multibeam")

                slider = page.get_by_role("slider", name="Profile station")
                slider.press("Home")
                expect(page.locator("#profile-sample")).to_contain_text("4,961 m depth")
                endpoint = page.get_by_role("link", name="Link to this sample").get_attribute("href")
                page.goto(f"{base}/almanac/seafloor.html{endpoint}")
                expect(page.locator("#profile-sample")).to_contain_text("0 km from the west end")
                with page.expect_download() as downloaded:
                    page.get_by_role("link", name="Download profile stations (CSV)").click()
                table = downloaded.value.path().read_text(encoding="utf-8").splitlines()
                assert len(table) == 328 and "grid_release,station,distance_km" in table[0]
                first_sample = next(csv.DictReader(table))
                assert first_sample["profile_id"] == "japan-trench-s2-v1" and first_sample["grid_release"] == "GEBCO_2026"
                assert [float(first_sample[key]) for key in ("station", "distance_km", "longitude", "latitude")] == [0, 0, 142.95, 36.97]
                page.get_by_text("Compare with the expedition’s site measurements").click()
                expect(page.locator("#expedition-metrics")).to_contain_text("≈ 1,450 m")

                page.get_by_label("Select a trench").select_option(label="Fiordland Trench")
                expect(page.locator("#trench-metrics")).to_contain_text("172 km x 55 km")
                expect(page.locator("#trench-metrics")).to_contain_text("2,240 m")
                expect(page.locator("#trench-marks a[aria-current=true]")).to_have_attribute("aria-label", "Fiordland Trench")
                page.reload()
                expect(page.locator("#trench-name")).to_have_text("Fiordland Trench")
                page.get_by_text("Browse the trench table").click()
                with page.expect_download() as catalog:
                    page.get_by_role("link", name="Download the trench comparison (CSV)").click()
                table = list(csv.DictReader(catalog.value.path().read_text(encoding="utf-8").splitlines()))
                assert len(table) == 43 and next(row for row in table if row["gebco_feature_id"] == "373")["published_axis_length_km"] == ""
                manila = next(row for row in table if row["catalog_feature_id"] == "ph-manila")
                assert not manila["gebco_feature_id"] and manila["deepest_cut_cell_m"] == "4773"
                page.locator("#trench-rows").get_by_role("link", name="Borchgrevink Trench", exact=True).click()
                expect(page.locator("#trench-name")).to_be_focused()
                expect(page.locator("#trench-support")).to_contain_text("The authors excluded Borchgrevink")
                expect(page.locator("#trench-metrics")).to_contain_text("Unavailable")
                expect(page.locator("#profile-limit")).to_contain_text("500 m")
                page.get_by_label("Select a trench").select_option(label="Chile Trench")
                expect(page.locator("#profile-metrics")).to_contain_text("Width 87 m above floor")
                expect(page.locator("#profile-limit")).to_contain_text("half the smaller flank relief")
                page.get_by_role("slider", name="Profile station").press("End")
                direct = page.get_by_role("link", name="Link to this sample").get_attribute("href")
                page.goto(f"{base}/almanac/seafloor.html{direct}")
                expect(page.locator("#profile-title")).to_have_text("Across the Chile Trench")
                expect(page.locator("#profile-sample")).to_contain_text("90 km from endpoint A")
                page.get_by_text("Show the complete type count").click()
                expect(page.locator("#all-types > li")).to_have_count(83)

                for trench in trenches:
                    page.get_by_label("Select a trench").select_option(str(trench["id"]))
                    expect(page.locator("#profile-title")).to_have_text(f"Across the {trench['name']}")
                    expect(page.locator("#profile-csv")).to_have_attribute("download", f"{profiles[trench['id']]['id']}.csv")

                first = page.get_by_label("First trench")
                second = page.get_by_label("Second trench")
                scale = page.get_by_label("Vertical reference")
                compare = page.get_by_role("table", name="Measurements for the selected trenches")
                expect(first.locator("option")).to_have_count(43)
                expect(second.locator("option")).to_have_count(43)
                expect(page.locator("#compare-chart path.cut")).to_have_count(2)
                width_row = compare.get_by_role("row", name=re.compile("Width 250 m above floor"))
                expect(width_row).to_contain_text("9.4 km")
                expect(width_row).to_contain_text("5.8 km")
                expect(page.locator("#compare-readout")).to_contain_text("Japan Trench, 7,687 m deep. Mariana Trench, 8,465 m deep.")
                scale.select_option("depth")
                expect(page.locator("#compare-caption")).to_contain_text("grid depths below sea level")
                first.select_option(label="Chile Trench")
                expect(width_row).to_contain_text("Unavailable")
                expect(compare.get_by_role("row", name=re.compile("Width at an additional height"))).to_contain_text("87 m above floor")
                sample = page.get_by_role("slider", name="Sample both cuts at the same distance from their floors")
                sample.press("ArrowRight")
                expect(page.locator("#compare-readout")).to_contain_text("1 km toward endpoint B")
                comparison_link = page.get_by_role("link", name="Link to this comparison").get_attribute("href")
                page.goto(f"{base}/almanac/seafloor.html{comparison_link}")
                expect(first).to_have_value("592")
                expect(second).to_have_value("1870")
                expect(scale).to_have_value("depth")
                expect(sample).to_have_value("1")
                compare.get_by_role("link", name="Chile Trench").click()
                expect(page.locator("#profile-title")).to_have_text("Across the Chile Trench")
                expect(sample).to_have_value("1")

                page.get_by_label("Select a trench").select_option("ph-manila")
                expect(page.locator("#trench-source")).to_have_text("PHIVOLCS via JICA source")
                expect(page.locator("#profile-title")).to_have_text("Across the Manila Trench")
                expect(page.locator("#profile-metrics")).to_contain_text("4,773 m")
                page.reload()
                expect(page.locator("#trench-name")).to_have_text("Manila Trench")

                page.get_by_role("navigation", name="Seafloor catalogs").get_by_role("link", name="Troughs").click()
                expect(page.locator("#gazetteer-status")).to_contain_text("146 GEBCO troughs · 145 with profiles")
                expect(page.locator("#trench-marks > a")).to_have_count(146)
                expect(page.locator("#profile-title")).to_have_text("Across the Nankai Trough")
                expect(page.locator("#profile-metrics")).to_contain_text("40.1 km")
                expect(page.locator("#profile-map image")).to_have_attribute("href", "../figures/osw-trough-regional-relief.webp")
                expect(page.get_by_label("First trough").locator("option")).to_have_count(145)
                page.get_by_label("First trough").select_option("1589")
                expect(page.locator("#compare-metrics").get_by_text("Locator only")).to_be_visible()
                search = page.get_by_role("searchbox", name="Filter by name")
                coverage = page.get_by_label("Profile coverage")
                coverage.select_option("locator")
                expect(page.locator("#catalog-matches")).to_have_text("44 of 146 troughs match.")
                search.fill("Kings")
                expect(page.get_by_label("Select a trough").locator("option")).to_have_count(2)
                page.get_by_label("Select a trough").select_option("1589")
                expect(page.locator("#profile-description")).to_contain_text("Depth, width, and relief describe this section.")
                expect(page.locator("#profile-metrics")).to_contain_text("4,552 m")
                expect(page.locator("#profile-metrics")).to_contain_text("29.5 km")
                search.fill("")
                coverage.select_option("width-250")
                expect(page.locator("#catalog-matches")).to_have_text(f"{widths_250} of 146 troughs match.")
                coverage.select_option("profiled")
                expect(page.locator("#catalog-matches")).to_have_text("145 of 146 troughs match.")
                search.fill("Belov")
                expect(page.locator("#profile-title")).to_have_text("Across the Belov Trough")
                expect(page.locator("#profile-metrics")).to_contain_text("Local floor used for widths")
                assert page.locator("#profile-map").evaluate("""map => {
                    const route = map.querySelector('.profile-route');
                    const bounds = map.viewBox.baseVal;
                    const shape = route.getBBox();
                    const marker = map.querySelector('circle');
                    const point = new DOMPoint(marker.cx.baseVal.value, marker.cy.baseVal.value);
                    return shape.x >= bounds.x && shape.x + shape.width <= bounds.x + bounds.width
                        && route.isPointInStroke(point);
                }""")
                search.fill("Colasisi")
                expect(page.locator("#trench-metrics")).to_contain_text("337 km²")
                expect(page.locator("#profile-metrics")).to_contain_text("7,862 m")
                expect(page.locator("#profile-metrics")).to_contain_text("9,974 m")
                expect(page.locator("#profile-chart .outline-band")).to_have_count(1)
                coverage.select_option("gazetteer")
                search.fill("Segawa")
                expect(page.locator("#profile-pending")).to_contain_text("no qualifying submerged cell inside the gazetteer outline")
                expect(page.locator("#trench-profile")).to_be_hidden()
                coverage.select_option("all")
                search.fill("East Luzon")
                expect(page.locator("#catalog-matches")).to_have_text("1 of 146 troughs match.")
                expect(page.locator("#trench-name")).to_have_text("East Luzon Trough")
                expect(page.locator("#trench-metrics")).to_contain_text("5,700 m")
                expect(page.locator("#profile-title")).to_have_text("Across the East Luzon Trough")
                search.fill("unlisted feature")
                expect(page.get_by_label("Select a trough")).to_be_disabled()
                search.fill("chagos")
                expect(page.locator("#profile-title")).to_have_text("Across the Chagos Trough")
                expect(page.locator("#profile-metrics")).to_contain_text("4,403 m")
                link = page.get_by_role("link", name="Link to this sample").get_attribute("href")
                assert "type=trough" in link and "feature=558" in link
                page.goto(f"{base}/almanac/seafloor.html{link}")
                expect(page.locator("#profile-title")).to_have_text("Across the Chagos Trough")

                page.get_by_role("navigation", name="Seafloor catalogs").get_by_role("link", name="Deeps").click()
                expect(page.locator("#gazetteer-status")).to_contain_text("23 GEBCO deeps · 23 with profiles")
                expect(page.locator("#trench-marks > a")).to_have_count(23)
                expect(page.locator("#profile-title")).to_have_text("Across the Challenger Deep")
                expect(page.locator("#trench-metrics")).to_contain_text("10,920 m")
                expect(page.locator("#profile-metrics")).to_contain_text("10,925 m")
                expect(page.locator("#profile-map-note")).to_be_hidden()
                expect(page.locator("#profile-map image")).to_have_attribute("href", "../figures/osw-deep-regional-relief.webp")
                expect(page.get_by_label("First deep").locator("option")).to_have_count(23)
                expect(page.locator("#compare-metrics").get_by_text("8,243 m")).to_be_visible()
                page.get_by_label("Profile coverage").select_option("width-250")
                expect(page.locator("#catalog-matches")).to_have_text(f"{deep_widths_250} of 23 deeps match.")
                page.get_by_role("searchbox", name="Filter by name").fill("Atacama")
                expect(page.locator("#profile-title")).to_have_text("Across the Atacama Deep")
                expect(page.locator("#trench-metrics")).to_contain_text("8,087 m")
                expect(page.locator("#trench-metrics")).to_contain_text("8,243 m")
                expect(page.locator("#profile-metrics")).to_contain_text("8,194 m")
                expect(page.locator("#profile-map .profile-source-geometry")).to_be_visible()
                expect(page.locator("#profile-map .deepest-outline-cell")).to_be_visible()
                expect(page.locator("#profile-map-note")).to_contain_text("8,243 m")
                page.get_by_text("Browse the deep table").click()
                with page.expect_download() as deep_catalog:
                    page.locator("#trench-summary-csv").click()
                deep_csv = deep_catalog.value.path().read_text(encoding="utf-8").splitlines()
                exported = {row["deep"]: row for row in csv.DictReader(deep_csv)}
                assert exported["Atacama Deep"]["deepest_outline_cell_m"] == "8243"
                assert exported["Challenger Deep"]["deepest_outline_cell_m"] == ""
                link = page.get_by_role("link", name="Link to this sample").get_attribute("href")
                assert "type=deep" in link and "feature=890143" in link
                page.goto(f"{base}/almanac/seafloor.html{link}")
                expect(page.locator("#profile-title")).to_have_text("Across the Atacama Deep")

                page.get_by_role("navigation", name="Seafloor catalogs").get_by_role("link", name="Canyons").click()
                expect(page.locator("#gazetteer-status")).to_contain_text(f"451 GEBCO canyons · {len(canyon_profiles)} with profiles")
                expect(page.locator("#trench-marks > a")).to_have_count(451)
                expect(page.locator("#profile-title")).to_have_text("Across the Nazaré Canyon")
                expect(page.locator("#trench-metrics")).to_contain_text("178.4 km")
                expect(page.locator("#profile-metrics")).to_contain_text("4,235 m")
                expect(page.locator("#profile-metrics")).to_contain_text("4.1 km")
                expect(page.locator("#profile-description")).to_contain_text("within 3 km of the mapped line")
                expect(page.locator("#profile-map .profile-source-geometry")).to_be_visible()
                expect(page.locator("#profile-map image")).to_have_attribute("href", "../figures/osw-canyon-regional-relief.webp")
                expect(page.get_by_label("First canyon").locator("option")).to_have_count(len(canyon_profiles))
                expect(page.locator("#compare-metrics").get_by_text("Width 100 m above floor")).to_be_visible()
                coverage = page.get_by_label("Profile coverage")
                search = page.get_by_role("searchbox", name="Filter by name")
                coverage.select_option("mapped")
                expect(page.locator("#catalog-matches")).to_have_text(f"{canyon_mapped_profiles} of 451 canyons match.")
                coverage.select_option("locator")
                expect(page.locator("#catalog-matches")).to_have_text(f"{len(canyon_profiles) - canyon_mapped_profiles} of 451 canyons match.")
                search.fill("2145")
                expect(page.locator("#catalog-matches")).to_have_text("0 of 451 canyons match.")
                expect(page.locator("#trench-profile")).to_be_hidden()
                coverage.select_option("width-100")
                expect(page.locator("#catalog-matches")).to_have_text("1 of 451 canyons match.")
                expect(page.locator("#profile-title")).to_have_text("Across the Nazaré Canyon")
                search.fill("")
                expect(page.locator("#catalog-matches")).to_have_text(f"{canyon_widths_100} of 451 canyons match.")
                search.fill("nazare")
                expect(page.locator("#catalog-matches")).to_have_text("1 of 451 canyons match.")
                page.get_by_text("Browse the canyon table").click()
                with page.expect_download() as canyon_catalog:
                    page.locator("#trench-summary-csv").click()
                canyon_csv = canyon_catalog.value.path().read_text(encoding="utf-8").splitlines(keepends=True)
                exported = {row["catalog_feature_id"]: row for row in csv.DictReader(canyon_csv)}
                assert set(exported) == set(canyon_index)
                assert exported["2145"]["width_100m_above_floor_km"] == "4.09"
                assert exported["2145"]["profile_floor_scope"] == "near_gazetteer_line"
                assert exported["1396"]["canyon"] == "Île Rousse Canyon"
                assert exported["657"]["canyon"] == exported["6303"]["canyon"] == "Cook Canyon"
                assert exported["657"]["gazetteer_latitude"] != exported["6303"]["gazetteer_latitude"]
                coverage.select_option("all")
                search.fill("cook canyon")
                canyon_choices = page.get_by_label("Select a canyon").locator("option")
                expect(canyon_choices).to_have_count(2)
                expect(canyon_choices.filter(has_text="51.33° N")).to_have_attribute("value", "657")
                expect(canyon_choices.filter(has_text="42.71° S")).to_have_attribute("value", "6303")
                search.fill("6303")
                expect(page.locator("#profile-title")).to_contain_text("Cook Canyon (42.71° S")
                coverage.select_option("gazetteer")
                expect(page.locator("#catalog-matches")).to_have_text("0 of 451 canyons match.")
                coverage.select_option("profiled")
                search.fill("monterey")
                expect(page.locator("#profile-title")).to_have_text("Across the Monterey Canyon")
                expect(page.locator("#profile-description")).to_contain_text("The gazetteer supplies a point.")

                page.get_by_role("navigation", name="Seafloor catalogs").get_by_role("link", name="Seamounts").click()
                expect(page.locator("#gazetteer-status")).to_contain_text(f"1,546 GEBCO seamounts · {seamount_count} with profiles")
                expect(page.locator("#trench-marks > a")).to_have_count(1546)
                expect(page.locator("#profile-title")).to_have_text("Across the Axial Seamount")
                expect(page.locator("#trench-metrics")).to_contain_text("1,371 m")
                expect(page.locator("#profile-metrics")).to_contain_text("1,420 m")
                expect(page.locator("#profile-metrics")).to_contain_text("1,049 m")
                expect(page.locator("#profile-metrics")).to_contain_text("16.3 km")
                expect(page.locator("#profile-map .profile-source-geometry")).to_be_visible()
                expect(page.locator("#profile-map .profile-summit")).to_be_visible()
                expect(page.locator("#profile-map-note")).to_contain_text("The diamond marks the local summit.")
                expect(page.locator("#profile-map .profile-alternate-route")).to_be_visible()
                assert page.locator("#profile-map image").evaluate("""async node => {
                    const image = new Image(); image.src = node.href.baseVal; await image.decode();
                    return image.naturalWidth > 0 && image.naturalHeight <= 16383;
                }""")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("25.1 km")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("14 km")
                expect(page.locator("#summit-shape-note")).to_contain_text("reaches the limit")
                page.get_by_text("Compare the summit cell with the finer GMRT grid").click()
                expect(page.locator("#summit-grid-metrics")).to_contain_text("1,401.7 m")
                expect(page.locator("#summit-grid-note")).to_contain_text("60 submerged GMRT nodes")
                page.get_by_label("Summit cut").select_option("orthogonal")
                expect(page.locator("#profile-csv")).to_have_attribute("download", "seamount-6561-orthogonal-v1.csv")
                expect(page.locator("#profile-metrics")).to_contain_text("10.9 km")
                cross_link = page.get_by_role("link", name="Link to this sample").get_attribute("href")
                assert "section=orthogonal" in cross_link and "station=180" in cross_link
                page.goto(f"{base}/almanac/seafloor.html{cross_link}")
                expect(page.get_by_label("Summit cut")).to_have_value("orthogonal")
                expect(page.locator("#profile-metrics")).to_contain_text("10.9 km")
                expect(page.locator("#profile-map image")).to_have_attribute("href", "../figures/osw-seamount-regional-relief.webp")
                expect(page.get_by_label("First seamount").locator("option")).to_have_count(seamount_count)
                expect(page.get_by_label("Vertical reference")).to_have_value("summit")
                expect(page.locator("#compare-readout")).to_contain_text("At each local summit")
                expect(page.locator("#compare-metrics").get_by_text("Width 250 m below summit")).to_be_visible()
                page.get_by_label("Vertical reference").select_option("depth")
                expect(page.locator("#compare-caption")).to_contain_text("grid depths below sea level")
                coverage = page.get_by_label("Profile coverage")
                search = page.get_by_role("searchbox", name="Filter by name")
                coverage.select_option("paired-500")
                expect(page.locator("#catalog-matches")).to_have_text(f"{paired_widths} of 1,546 seamounts match.")
                coverage.select_option("closed-footprint")
                expect(page.locator("#catalog-matches")).to_have_text(f"{closed_footprints} of 1,546 seamounts match.")
                page.reload()
                expect(coverage).to_have_value("closed-footprint")
                expect(page.locator("#catalog-matches")).to_have_text(f"{closed_footprints} of 1,546 seamounts match.")
                search.fill("6539")
                expect(page.locator("#profile-map .profile-summit-footprint")).to_be_visible()
                page.get_by_label("Second seamount").select_option("6539")
                footprint_row = page.locator("#compare-metrics tr").filter(has_text="Footprint area 500 m below summit")
                expect(footprint_row).to_contain_text("15.61 km²")
                expect(page.locator("#compare-metrics").get_by_text("2.883 km³")).to_be_visible()
                search.fill("889645")
                expect(page.locator("#profile-title")).to_have_text("Across the Xiongnan Seamount")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("24.05 km²")
                search.fill("")
                coverage.select_option("width-250")
                expect(page.locator("#catalog-matches")).to_have_text(f"{seamount_widths} of 1,546 seamounts match.")
                search.fill("736")
                expect(page.locator("#profile-description")).to_contain_text("within 20 km of the gazetteer locator")
                expect(page.locator("#summit-grid-reference")).to_be_hidden()
                expect(page.locator("#profile-metrics")).to_contain_text("2,216 m")
                link = page.get_by_role("link", name="Link to this sample").get_attribute("href")
                assert "type=seamount" in link and "feature=736" in link and "station=180" in link
                page.get_by_text("Browse the seamount table").click()
                with page.expect_download() as seamount_catalog:
                    page.locator("#trench-summary-csv").click()
                rows = seamount_catalog.value.path().read_text(encoding="utf-8").splitlines(keepends=True)
                exported = {row["gebco_feature_id"]: row for row in csv.DictReader(rows)}
                assert set(exported) == set(seamount_index)
                assert exported["6561"]["local_relief_m"] == "1049" and exported["6561"]["summit_depth_m"] == "1420"
                assert exported["6561"]["perpendicular_width_500m_below_summit_km"] == "13.98"
                assert exported["6539"]["footprint_area_km2"] == "15.61" and exported["6539"]["volume_above_reference_km3"] == "2.883"
                assert exported["736"]["summit_search_scope"] == "locator_radius"
                assert exported[seamount_match_example]["reported_match_status"] == "accepted"
                assert exported["45"]["reported_match_status"] == "multiple_depth_matches" and not exported["45"]["cut_id"]
                search.fill("6539")
                expect(page.locator("#profile-map .profile-summit-footprint")).to_be_visible()
                expect(page.locator("#summit-shape-metrics")).to_contain_text("2.883 km³")
                search.fill("629")
                expect(page.locator("#profile-title")).to_have_text("Across the Cobb Seamount")
                page.get_by_text("Compare the summit cell with the finer GMRT grid").click()
                expect(page.locator("#summit-grid-metrics")).to_contain_text("108.4 m")
                coverage.select_option("gazetteer")
                search.fill("Ongedechuul")
                expect(page.locator("#trench-name")).to_have_text("Ongedechuul Seamount")
                expect(page.locator("#trench-support")).to_contain_text("source outline is self-intersecting")
                expect(page.locator("#trench-profile")).to_be_hidden()
                search.fill("")
                coverage.select_option("reported-match")
                expect(page.locator("#catalog-matches")).to_have_text(f"{len(reported_matches)} of 1,546 seamounts match.")
                search.fill(seamount_match_example)
                expect(page.locator("#profile-description")).to_contain_text("passes checks for reported depth and local relief")
                expect(page.locator("#trench-metrics")).to_contain_text("Summit distance from locator")
                search.fill("")
                coverage.select_option("coverage-limit")
                expect(page.locator("#catalog-matches")).to_have_text(f"{len(seamount_gaps)} of 1,546 seamounts match.")
                search.fill("45")
                expect(page.locator("#profile-pending")).to_have_text(seamount_gaps["45"]["reason"])
                expect(page.locator("#trench-profile")).to_be_hidden()
                page.goto(f"{base}/almanac/seafloor.html{link}")
                expect(page.locator("#profile-title")).to_have_text("Across the Davidson Seamount")

                page.goto(f"{base}/almanac/seafloor.html?type=hill&feature={hill_example}#trench-profile")
                expect(page.locator("#gazetteer-status")).to_contain_text(f"335 GEBCO hills · {len(hill_profiles)} with profiles")
                expect(page.locator("#profile-description")).to_contain_text("4–14 km")
                expect(page.locator("#summit-shape-title")).to_have_text("Shape 100 m below the summit")
                expect(page.locator("#profile-map .profile-summit-footprint")).to_be_visible()
                page.get_by_label("Summit cut").select_option("orthogonal")
                expect(page.locator("#profile-csv")).to_have_attribute("download", f"hill-{hill_example}-orthogonal-v1.csv")
                coverage.select_option("paired-100")
                expect(page.locator("#catalog-matches")).to_have_text(f"{hill_pairs} of 335 hills match.")
                coverage.select_option("closed-footprint")
                expect(page.locator("#catalog-matches")).to_have_text(f"{len(hill_closed)} of 335 hills match.")
                page.get_by_text("Browse the hill table").click()
                with page.expect_download() as hill_catalog:
                    page.locator("#trench-summary-csv").click()
                rows = hill_catalog.value.path().read_text(encoding="utf-8").splitlines(keepends=True)
                exported = {row["gebco_feature_id"]: row for row in csv.DictReader(rows)}
                assert set(exported) == set(hill_index) and not exported["889276"]["cut_id"]
                assert exported[hill_example]["perpendicular_width_100m_below_summit_km"]
                if hill_gaps:
                    coverage.select_option("coverage-limit")
                    expect(page.locator("#catalog-matches")).to_have_text(f"{len(hill_gaps)} of 335 hills match.")
                    expect(page.locator("#profile-pending")).to_have_text("No native GEBCO cell center falls inside the gazetteer outline.")
                    expect(page.locator("#trench-metrics")).to_contain_text("< 0.05 km²")
                    expect(page.locator("#catalog-inventory-record")).to_have_attribute(
                        "href", "seafloor-inventory.html?type=Hill&feature=890115")
                page.set_viewport_size({"width": 390, "height": 844})
                expect(page.locator("#compare-chart")).to_have_attribute("viewBox", "0 0 520 310")
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.goto(f"{base}/almanac/seafloor-inventory.html?type=Hill&feature={hill_example}")
                expect(page.locator("#inventory-profile")).to_have_attribute(
                    "href", f"seafloor.html?type=hill&feature={hill_example}#trench-profile")

                page.set_viewport_size({"width": 1280, "height": 900})
                page.goto(f"{base}/almanac/seafloor.html?type=guyot&feature=6112#trench-profile")
                expect(page.locator("#gazetteer-status")).to_contain_text("203 GEBCO guyots · 82 with profiles")
                expect(page.locator("#profile-title")).to_have_text("Across the Niulang Guyot")
                expect(page.locator("#profile-description")).to_contain_text("120 km")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("52.17 km²")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("33%")
                expect(page.locator("#profile-map .profile-summit-upper")).to_be_visible()
                page.get_by_label("Summit cut").select_option("orthogonal")
                expect(page.locator("#profile-csv")).to_have_attribute("download", "guyot-6112-orthogonal-v1.csv")
                coverage.select_option("paired-100")
                expect(page.locator("#catalog-matches")).to_have_text(f"{guyot_pairs} of 203 guyots match.")
                coverage.select_option("closed-footprint")
                expect(page.locator("#catalog-matches")).to_have_text(f"{guyot_closed} of 203 guyots match.")
                expect(page.locator("#compare-metrics")).to_contain_text("Area within 50 m of summit")
                page.get_by_text("Browse the guyot table").click()
                with page.expect_download() as guyot_catalog:
                    page.locator("#trench-summary-csv").click()
                rows = guyot_catalog.value.path().read_text(encoding="utf-8").splitlines(keepends=True)
                exported = {row["gebco_feature_id"]: row for row in csv.DictReader(rows)}
                assert set(exported) == set(guyot_index) and exported["6112"]["upper_50m_area_km2"] == "52.17"
                page.goto(f"{base}/almanac/seafloor-inventory.html?type=Guyot&feature=6112")
                expect(page.locator("#inventory-profile")).to_have_attribute("href", "seafloor.html?type=guyot&feature=6112#trench-profile")

                page.goto(f"{base}/almanac/seafloor.html?type=knoll&feature=5660#trench-profile")
                expect(page.locator("#gazetteer-status")).to_contain_text(f"196 GEBCO knolls · {len(knoll_profiles)} with profiles")
                expect(page.locator("#profile-title")).to_have_text("Across the Irago Knoll")
                expect(page.locator("#profile-description")).to_contain_text("36 km")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("1.27×")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("5.22 km²")
                expect(page.locator("#profile-map .profile-summit-upper")).to_be_visible()
                expect(page.locator("#compare-metrics")).to_contain_text("1.86×")
                page.get_by_label("Summit cut").select_option("orthogonal")
                expect(page.locator("#profile-csv")).to_have_attribute("download", "knoll-5660-orthogonal-v1.csv")
                coverage.select_option("paired-100")
                expect(page.locator("#catalog-matches")).to_have_text(f"{knoll_pairs} of 196 knolls match.")
                coverage.select_option("closed-footprint")
                expect(page.locator("#catalog-matches")).to_have_text(f"{knoll_closed} of 196 knolls match.")
                page.get_by_text("Browse the knoll table").click()
                with page.expect_download() as knoll_catalog:
                    page.locator("#trench-summary-csv").click()
                rows = knoll_catalog.value.path().read_text(encoding="utf-8").splitlines(keepends=True)
                exported = {row["gebco_feature_id"]: row for row in csv.DictReader(rows)}
                assert set(exported) == set(knoll_index) and exported["5660"]["wider_to_narrower_cut_ratio_at_100m"] == "1.269"
                page.goto(f"{base}/almanac/seafloor-inventory.html?type=Knoll&feature=5660")
                expect(page.locator("#inventory-profile")).to_have_attribute("href", "seafloor.html?type=knoll&feature=5660#trench-profile")
                page.goto(f"{base}/almanac/seafloor-inventory.html?type=Peak&feature=889332")
                page.get_by_role("link", name="Open measured profile").click()
                expect(page.locator("#gazetteer-status")).to_contain_text("13 GEBCO peaks · 9 with profiles")
                expect(page.locator("#profile-title")).to_have_text("Across the Ice Bird Peak")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("2.68 km")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("1.32 km")
                expect(page.locator("#summit-shape-metrics")).to_contain_text("4.2 km²")
                expect(page.locator("#profile-map .profile-summit-upper")).to_be_visible()
                page.get_by_label("Summit cut").select_option("orthogonal")
                expect(page.locator("#profile-csv")).to_have_attribute("download", "peak-889332-orthogonal-v1.csv")
                coverage.select_option("paired-100")
                expect(page.locator("#catalog-matches")).to_have_text("5 of 13 peaks match.")
                coverage.select_option("closed-footprint")
                expect(page.locator("#catalog-matches")).to_have_text("7 of 13 peaks match.")
                coverage.select_option("coverage-limit")
                expect(page.locator("#trench-name")).to_have_text("Ferraz Peak")
                expect(page.locator("#profile-pending")).to_contain_text("Fewer than 4 distinct submerged")
                expect(page.locator("#trench-metrics")).to_contain_text("91 m")
                expect(page.locator("#trench-metrics")).to_contain_text("30 m")
                expect(page.locator("#trench-profile")).to_be_hidden()
                page.get_by_text("Browse the peak table").click()
                with page.expect_download() as peak_catalog:
                    page.locator("#trench-summary-csv").click()
                rows = peak_catalog.value.path().read_text(encoding="utf-8").splitlines(keepends=True)
                exported = {row["gebco_feature_id"]: row for row in csv.DictReader(rows)}
                assert len(exported) == 13 and exported["6424"]["profile_limit"] == peaks["deferred_profiles"]["6424"]["reason"]
                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(f"{base}/almanac/seafloor.html?trench=bad#japan-profile")
                expect(page.locator("#trench-name")).to_have_text("Japan Trench")
                expect(page.get_by_role("heading", name="Across the Japan Trench")).to_be_visible()
                page.get_by_text("Browse the trench table").click()
                page.get_by_role("link", name="Compare trenches").click()
                expect(page.locator("#compare-chart")).to_have_attribute("viewBox", "0 0 520 310")
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.goto(f"{base}/almanac/seafloor-inventory.html?type=Bank")
                expect(page.locator("#inventory-status")).to_contain_text("5,358 GEBCO records · 83 feature types")
                expect(page.locator("#inventory-matches")).to_have_text("417 of 5,358 records match.")
                expect(page.locator("#inventory-results > li")).to_have_count(18)
                page.get_by_role("button", name="Next", exact=True).click()
                expect(page.locator("#inventory-page")).to_have_text("Page 2 of 24")
                page.get_by_label("Feature type").select_option("")
                page.get_by_role("searchbox", name="Name or GEBCO ID").fill("6561")
                expect(page.locator("#inventory-record-name")).to_have_text("Axial Seamount")
                expect(page.locator("#inventory-record-kind")).to_contain_text("Profile available")
                expect(page.locator("#inventory-profile")).to_have_attribute("href", "seafloor.html?type=seamount&feature=6561#trench-profile")
                with page.expect_download() as inventory_csv:
                    page.get_by_role("link", name="Download matching records (CSV)").click()
                rows = inventory_csv.value.path().read_text(encoding="utf-8").splitlines()
                exported = list(csv.DictReader(rows))
                assert len(exported) == 1 and exported[0]["gebco_id"] == "6561" and exported[0]["profile_status"] == "profiled"
                page.goto(f"{base}/almanac/seafloor-inventory.html?type=UNKNOWN&feature=1186")
                expect(page.locator("#inventory-record-name")).to_have_text("Grand Banks of Newfoundland")
                expect(page.locator("#inventory-metrics")).to_contain_text("UNKNOWN")
                expect(page.locator("#inventory-profile")).to_be_hidden()
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                assert not errors, errors
                assert not outbound, [urlsplit(url).netloc for url in outbound]
                browser.close()
        finally:
            server.shutdown()
            thread.join()
    print(f"PASS: 43 trench, 145 trough, 23 deep, {len(canyon_profiles)} canyon, {seamount_count} seamount, "
          f"{len(hill_profiles)} hill, {len(guyot_profiles)} guyot, {len(knoll_profiles)} knoll, and {len(peaks['profiles'])} peak profiles, footprints, CSV, and comparison")


if __name__ == "__main__":
    main()
