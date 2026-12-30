"""Measure repeated cross-sections along pinned GEBCO Ridge linework."""

from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from shapely.geometry import shape

from build_seafloor_gazetteer_v1 import GEBCO, GEOD, ROOT, flank_relief, width_at_depth
from build_seafloor_inventory_v1 import (
    ARCHIVE as INVENTORY, GRID_URLS, PAGES, encoded, match_inventory, native_cell, sample_native_cells,
)
from build_trench_profiles_v1 import points
from build_troughs_v1 import build_feature


ARCHIVE = INVENTORY.with_name("ridge-cells.zip")
CELLS = "native-ridge-cells.json"
OUTPUT = ROOT / "almanac/ridge-data.json"
SECTIONS = ROOT / "almanac/ridge-sections.json"
TARGET_SPACING_KM = 60
MAX_PER_PART = 80
HALF_CUT_KM = 60
STEP_KM = .5
CORRIDOR_KM = 8
FLANK_BAND_KM = (15, 40)
SHORT_PART_KM = 60
SHORT_CORRIDOR_KM = 4
SHORT_FLANK_BAND_KM = (4, 14)
MIN_RELIEF_M = 100
WIDTH_DROPS = (250, 500)
OFFSETS = np.arange(-HALF_CUT_KM, HALF_CUT_KM + STEP_KM, STEP_KM)


def line_parts(feature):
    for geometry in feature["geometry"]:
        if geometry["type"] == "LineString":
            yield shape(geometry)
        elif geometry["type"] == "MultiLineString":
            yield from shape(geometry).geoms


def line_stations(line, *, target_spacing_km=TARGET_SPACING_KM, offsets=OFFSETS):
    coordinates = np.asarray(line.coords)[:, :2]
    azimuths, _, segment_m = GEOD.inv(*coordinates[:-1].T, *coordinates[1:].T)
    cumulative_m = np.r_[0, np.cumsum(segment_m)]
    length_m = cumulative_m[-1]
    if not length_m:
        return 0, []

    def position(distance):
        index = np.searchsorted(cumulative_m, distance, side="right") - 1
        return GEOD.fwd(*coordinates[index], azimuths[index], distance - cumulative_m[index])[:2]

    count = min(MAX_PER_PART, max(3, math.ceil(length_m / (target_spacing_km * 1000))))
    span = min(5000, length_m / (4 * count))
    stations = []
    for index in range(count):
        distance = length_m * (index + .5) / count
        center = position(distance)
        before, after = position(distance - span), position(distance + span)
        forward = GEOD.inv(*center, *after)[0]
        incoming = GEOD.inv(*center, *before)[0] + 180
        normal = (forward + ((incoming - forward + 180) % 360 - 180) / 2 + 90) % 360
        path = points(center, normal, offsets * 1000)
        stations.append({"part_distance_km": round(distance / 1000, 3), "axis_point": list(center),
                         "bearing_deg": round(normal, 3), "ends": [path[0].tolist(), path[-1].tolist()],
                         "cells": [native_cell(lon, lat) for lon, lat in path]})
    return float(length_m), stations


def survey(features, *, target_spacing_km=TARGET_SPACING_KM, offsets=OFFSETS):
    plans = {}
    for feature in features:
        parts = []
        preceding_m = 0
        for line in line_parts(feature):
            length_m, stations = line_stations(line, target_spacing_km=target_spacing_km, offsets=offsets)
            for station in stations:
                station["distance_km"] = round(preceding_m / 1000 + station["part_distance_km"], 3)
            parts.append({"length_km": round(length_m / 1000, 3), "stations": stations})
            preceding_m += length_m
        if parts:
            assert round(preceding_m / 1000, 1) == feature["reference_line_km"]
            plans[feature["id"]] = parts
    return plans


def section_samples(plan, samples):
    measured = []
    for row, column in plan["cells"]:
        elevation, tid = samples[row, column]
        depth = -elevation if elevation is not None and -12000 <= elevation < 0 and tid not in {None, 0} else None
        measured.append([row, column, depth, tid])
    return measured


def cross_section(plan, samples, *, corridor_km, flank_band_km, offsets=OFFSETS, width_drops=WIDTH_DROPS, min_relief_m=MIN_RELIEF_M):
    measured = section_samples(plan, samples)
    detail = {key: value for key, value in plan.items() if key != "cells"}
    candidate = [index for index, offset in enumerate(offsets) if abs(offset) <= corridor_km and measured[index][2] is not None]
    detail.update({"crest_corridor_km": corridor_km, "flank_band_km": flank_band_km, "status": "no_submerged_cell",
                   "crest_index": None, "crest_depth_m": None, "flank_relief_m": [None, None], "local_relief_m": None, "widths": []})
    if not candidate:
        return detail, measured
    crest = min(candidate, key=lambda index: (measured[index][2], abs(offsets[index]), index))
    depth = measured[crest][2]
    detail.update({"crest_index": crest, "crest_depth_m": depth})
    if any(abs(offsets[index]) == corridor_km and measured[index][2] == depth for index in candidate):
        detail["status"] = "crest_at_corridor_edge"
        return detail, measured
    # The shared width and relief operators use station distance plus a native wet-cell depth.
    profile = [[float(offset), None, None, *cell] for offset, cell in zip(offsets, measured)]
    unique = {}
    for index, (row, column, wet_depth, _) in enumerate(measured):
        if wet_depth is not None:
            unique.setdefault((row, column), index)
    drops = [None if value is None else -value for value in flank_relief(profile, unique.values(), crest, flank_band_km)]
    detail["flank_relief_m"] = drops
    if any(drop is None or drop < min_relief_m for drop in drops):
        detail["status"] = "insufficient_bilateral_relief"
        return detail, measured
    detail.update({"status": "supported", "local_relief_m": min(drops)})
    for drop in width_drops:
        width = width_at_depth(profile, crest, depth + drop, summit=True)
        if width is None:
            continue
        shallow_cells = {(row, column) for offset, (row, column, value, _) in zip(offsets, measured)
                         if width["west_km"] <= offset <= width["east_km"] and value is not None and value <= depth + drop}
        if len(shallow_cells) >= 2:
            detail["widths"].append({"below_crest_m": drop, "depth_m": width["depth_m"], "width_km": width["width_km"],
                                     "start_km": width["west_km"], "end_km": width["east_km"]})
    return detail, measured


def build(features, plans, raw_cells, pages):
    samples = {(row, column): (elevation, tid) for row, column, elevation, tid in json.loads(raw_cells)}
    if samples.keys() != required_cells(plans):
        raise ValueError("Archived native grid cells differ from the ridge survey plan")
    entries = []
    cuts_by_id = {}
    for feature in features:
        parts = []
        cuts = []
        outcome = Counter()
        for part in plans.get(feature["id"], []):
            short = part["length_km"] <= SHORT_PART_KM
            corridor = SHORT_CORRIDOR_KM if short else CORRIDOR_KM
            flank_band = SHORT_FLANK_BAND_KM if short else FLANK_BAND_KM
            stations = []
            for station in part["stations"]:
                detail, measured = cross_section(station, samples, corridor_km=corridor, flank_band_km=flank_band)
                detail["section_index"] = len(cuts)
                cuts.append(measured)
                stations.append(detail)
                outcome[detail["status"]] += 1
            parts.append({"length_km": part["length_km"], "stations": stations})
        if parts:
            cuts_by_id[str(feature["id"])] = cuts
        entries.append({**feature, "parts": parts, "coverage": dict(outcome),
                        "profile_limit": ("No sampled station met both the crest-corridor and flank-relief criteria."
                                          if parts and not outcome["supported"] else None)})
    source = {"grid": GEBCO, "elevation": GRID_URLS[0], "tid": GRID_URLS[1], "cell_count": len(samples),
              "archive": ARCHIVE.name, "cell_file": CELLS, "cell_sha256": hashlib.sha256(raw_cells).hexdigest(),
              "gazetteer_pages": {name: hashlib.sha256(raw).hexdigest() for name, raw in pages.items()}}
    return (encoded({"schema": "osw.ridge-gazetteer.v1", "step_km": STEP_KM, "half_cut_km": HALF_CUT_KM,
                     "source": source, "features": entries}),
            encoded({"schema": "osw.ridge-sections.v1", "sample_columns": ["row", "column", "depth_m", "tid"], "cuts": cuts_by_id}))


def required_cells(plans):
    return {cell for parts in plans.values() for part in parts for station in part["stations"] for cell in station["cells"]}


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--acquire", type=Path, help="Cache directory for GEBCO native cells")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with ZipFile(INVENTORY) as archive:
        pages = {name: archive.read(name) for name in PAGES}
    features = sorted((build_feature(item) for item in match_inventory(pages) if item["genericTerm"] == "Ridge"),
                      key=lambda item: (item["name"].casefold(), item["id"]))
    plans = survey(features)
    if args.acquire:
        args.acquire.mkdir(parents=True, exist_ok=True)
        raw_cells = sample_native_cells(required_cells(plans), args.acquire)
    else:
        with ZipFile(ARCHIVE) as archive:
            raw_cells = archive.read(CELLS)
    index, cuts = build(features, plans, raw_cells, pages)
    if args.check:
        if index != OUTPUT.read_bytes() or cuts != SECTIONS.read_bytes():
            raise SystemExit("Ridge measurements differ from the pinned survey and native cells")
    else:
        if args.acquire:
            with TemporaryDirectory(dir=ARCHIVE.parent) as directory:
                staged = Path(directory) / ARCHIVE.name
                with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
                    archive.writestr(CELLS, raw_cells)
                staged.replace(ARCHIVE)
        OUTPUT.write_bytes(index)
        SECTIONS.write_bytes(cuts)
    print(f"{len(features)} Ridge records, {len(plans)} mapped, {sum(len(part['stations']) for parts in plans.values() for part in parts)} sections")


if __name__ == "__main__":
    main()
