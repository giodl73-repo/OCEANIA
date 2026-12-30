"""Measure seafloor depth contrasts along the pinned GEBCO Fracture Zone traces."""

from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from build_ridges_v1 import (
    CORRIDOR_KM, FLANK_BAND_KM, HALF_CUT_KM, OFFSETS, SHORT_CORRIDOR_KM, SHORT_FLANK_BAND_KM,
    SHORT_PART_KM, STEP_KM, required_cells, section_samples, survey,
)
from build_seafloor_gazetteer_v1 import GEBCO, ROOT, width_at_depth
from build_seafloor_inventory_v1 import (
    ARCHIVE as INVENTORY, GRID_URLS, PAGES, encoded, match_inventory, sample_native_cells,
)
from build_troughs_v1 import build_feature


ARCHIVE = INVENTORY.with_name("fracture-zone-cells.zip")
CELLS = "native-fracture-zone-cells.json"
OUTPUT = ROOT / "almanac/fracture-zone-data.json"
SECTIONS = ROOT / "almanac/fracture-zone-sections.json"
MIN_FLANK_CELLS = 10
MIN_TROUGH_RELIEF_M = 100
WIDTH_HEIGHTS_M = (100, 250)


def flank_medians(cut, offsets, band):
    medians = []
    for direction in (-1, 1):
        depths = {(row, col): depth for offset, (row, col, depth, _) in zip(offsets, cut)
                  if band[0] <= offset * direction <= band[1] and depth is not None}
        medians.append(float(np.median(list(depths.values()))) if len(depths) >= MIN_FLANK_CELLS else None)
    return medians


def trough(cut, corridor_km, band):
    candidates = [i for i, offset in enumerate(OFFSETS) if abs(offset) <= corridor_km and cut[i][2] is not None]
    if not candidates:
        return None
    floor = max(candidates, key=lambda i: (cut[i][2], -abs(OFFSETS[i]), -i))
    depth = cut[floor][2]
    if any(abs(OFFSETS[i]) == corridor_km and cut[i][2] == depth for i in candidates):
        return None
    flanks = flank_medians(cut, OFFSETS - OFFSETS[floor], band)
    if any(flank is None or depth - flank < MIN_TROUGH_RELIEF_M for flank in flanks):
        return None
    relief = depth - max(flanks)
    section = [[float(offset), None, None, *cell] for offset, cell in zip(OFFSETS, cut)]
    widths = []
    for height in WIDTH_HEIGHTS_M:
        if height > relief:
            continue
        level = depth - height
        width = width_at_depth(section, floor, level)
        if width is None:
            continue
        submerged = {(row, col) for offset, (row, col, value, _) in zip(OFFSETS, cut)
                     if width["west_km"] <= offset <= width["east_km"] and value is not None and value >= level}
        if len(submerged) >= 2:
            widths.append({"height_m": height, "depth_m": level, "width_km": width["width_km"],
                           "start_km": width["west_km"], "end_km": width["east_km"]})
    return {"floor_index": floor, "floor_depth_m": depth, "relief_m": relief, "widths": widths}


def measure(plan, native, short):
    cut = section_samples(plan, native)
    band = SHORT_FLANK_BAND_KM if short else FLANK_BAND_KM
    corridor = SHORT_CORRIDOR_KM if short else CORRIDOR_KM
    left, right = flank_medians(cut, OFFSETS, band)
    contrast = right - left if left is not None and right is not None else None
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "supported" if contrast is not None else "insufficient_flank_cells",
                   "flank_band_km": band, "flank_depths_m": [left, right], "contrast_m": contrast,
                   "trace_depth_m": cut[len(cut) // 2][2], "trough": trough(cut, corridor, band)})
    return detail, cut


def build(features, plans, raw_cells, pages):
    rows = json.loads(raw_cells)
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in rows}
    if len(native) != len(rows) or native.keys() != required_cells(plans):
        raise ValueError("The archived native cells differ from the fracture-zone survey plan")
    entries = []
    cuts_by_id = {}
    for feature in features:
        cuts, parts = [], []
        coverage = Counter()
        for part in plans.get(feature["id"], []):
            stations = []
            for station in part["stations"]:
                detail, cut = measure(station, native, part["length_km"] <= SHORT_PART_KM)
                detail["section_index"] = len(cuts)
                stations.append(detail)
                cuts.append(cut)
                coverage[detail["status"]] += 1
            parts.append({"length_km": part["length_km"], "stations": stations})
        if parts:
            cuts_by_id[str(feature["id"])] = cuts
        entries.append({**feature, "parts": parts, "coverage": dict(coverage),
                        "profile_limit": ("No sampled section had enough submerged grid cells on both sides."
                                          if parts and not coverage["supported"] else None)})
    source = {"grid": GEBCO, "elevation": GRID_URLS[0], "tid": GRID_URLS[1], "cell_count": len(native),
              "archive": ARCHIVE.name, "cell_file": CELLS, "cell_sha256": hashlib.sha256(raw_cells).hexdigest(),
              "gazetteer_pages": {name: hashlib.sha256(raw).hexdigest() for name, raw in pages.items()}}
    return (encoded({"schema": "osw.fracture-zone-gazetteer.v1", "step_km": STEP_KM, "half_cut_km": HALF_CUT_KM,
                     "source": source, "features": entries}), encoded({"schema": "osw.fracture-zone-sections.v1",
                     "sample_columns": ["row", "column", "depth_m", "tid"], "cuts": cuts_by_id}))


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--acquire", type=Path, help="Cache directory for GEBCO native cells")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with ZipFile(INVENTORY) as archive:
        pages = {name: archive.read(name) for name in PAGES}
    features = sorted((build_feature(item) for item in match_inventory(pages) if item["genericTerm"] == "Fracture Zone"),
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
            raise SystemExit("Fracture-zone measurements differ from the archived native cells")
    else:
        if args.acquire:
            with TemporaryDirectory(dir=ARCHIVE.parent) as directory:
                staged = Path(directory) / ARCHIVE.name
                with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
                    archive.writestr(CELLS, raw_cells)
                staged.replace(ARCHIVE)
        OUTPUT.write_bytes(index)
        SECTIONS.write_bytes(cuts)
    print(f"{len(features)} Fracture Zone records, {len(plans)} mapped, {sum(len(part['stations']) for parts in plans.values() for part in parts)} sections")


if __name__ == "__main__":
    main()
