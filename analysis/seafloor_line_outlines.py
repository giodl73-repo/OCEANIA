"""Build atlases with both mapped-line sections and outline depth distributions."""

from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from build_basins_v1 import BAND_M, describe as describe_outline, prepare as prepare_outline, required_cells as outline_cells
from build_fracture_zones_v1 import flank_medians
from build_ridges_v1 import required_cells, section_samples, survey
from build_seafloor_gazetteer_v1 import GEBCO, ROOT, width_at_depth
from build_seafloor_inventory_v1 import (
    ARCHIVE as INVENTORY, GRID_URLS, PAGES, encoded, match_inventory, sample_native_cells,
)
from build_troughs_v1 import build_feature


def measure_floor(plan, native, *, offsets, corridor, band, min_relief, width_heights, relief_status):
    cut = section_samples(plan, native)
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "no_submerged_cell", "floor_corridor_km": corridor, "flank_band_km": band,
                   "floor_index": None, "floor_depth_m": None, "flank_relief_m": [None, None],
                   "local_relief_m": None, "widths": []})
    candidates = [i for i, offset in enumerate(offsets) if abs(offset) <= corridor and cut[i][2] is not None]
    if not candidates:
        return detail, cut
    floor = max(candidates, key=lambda i: (cut[i][2], -abs(offsets[i]), -i))
    depth = cut[floor][2]
    detail.update({"floor_index": floor, "floor_depth_m": depth})
    if any(abs(offsets[i]) == corridor and cut[i][2] == depth for i in candidates):
        detail["status"] = "floor_at_corridor_edge"
        return detail, cut
    flanks = flank_medians(cut, offsets - offsets[floor], band)
    drops = [None if flank is None else depth - flank for flank in flanks]
    detail["flank_relief_m"] = drops
    if any(drop is None or drop < min_relief for drop in drops):
        detail["status"] = relief_status
        return detail, cut
    relief = min(drops)
    detail.update({"status": "supported", "local_relief_m": relief})
    section = [[float(offset), None, None, *cell] for offset, cell in zip(offsets, cut)]
    for height in width_heights:
        if height > relief:
            continue
        level = depth - height
        width = width_at_depth(section, floor, level)
        if width is None:
            continue
        submerged = {(row, col) for offset, (row, col, value, _) in zip(offsets, cut)
                     if width["west_km"] <= offset <= width["east_km"] and value is not None and value >= level}
        if len(submerged) >= 2:
            detail["widths"].append({"height_m": height, "depth_m": level, "width_km": width["width_km"],
                                     "start_km": width["west_km"], "end_km": width["east_km"]})
    return detail, cut


def build(features, plans, outlines, raw_cells, pages, *, slug, measure, offsets, profile_limit, band_edges=None,
          summarize_outline=describe_outline, annotate_part=None):
    rows = json.loads(raw_cells)
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in rows}
    if len(native) != len(rows) or native.keys() != (required_cells(plans) | outline_cells(outlines)):
        raise ValueError(f"The archived native cells differ from the {slug} survey plan")
    entries, maps, cuts_by_id = [], {}, {}
    for feature in features:
        key = feature["id"]
        cuts, parts = [], []
        coverage = Counter()
        for part in plans.get(key, []):
            stations = []
            for station in part["stations"]:
                detail, cut = measure(station, native, part["length_km"] <= 60)
                detail["section_index"] = len(cuts)
                stations.append(detail)
                cuts.append(cut)
                coverage[detail["status"]] += 1
            if annotate_part is not None:
                annotate_part(stations)
            parts.append({"length_km": part["length_km"], "stations": stations})
        if cuts:
            cuts_by_id[str(key)] = cuts
        bathymetry = None
        if key in outlines:
            bathymetry, maps[str(key)] = summarize_outline(feature, outlines[key], native, band_edges=band_edges)
        entries.append({**feature, "parts": parts, "coverage": dict(coverage), "bathymetry": bathymetry,
                        "profile_limit": (profile_limit if parts and not coverage["supported"] else None)})
    source = {"grid": GEBCO, "elevation": GRID_URLS[0], "tid": GRID_URLS[1], "cell_count": len(native),
              "archive": f"{slug}-cells.zip", "cell_file": f"native-{slug}-cells.json", "cell_sha256": hashlib.sha256(raw_cells).hexdigest(),
              "gazetteer_pages": {name: hashlib.sha256(raw).hexdigest() for name, raw in pages.items()}}
    bands = {"band_m": BAND_M} if band_edges is None else {"band_edges_m": band_edges}
    return (encoded({"schema": f"osw.{slug}-gazetteer.v1", "step_km": float(offsets[1] - offsets[0]),
                     "half_cut_km": int(offsets[-1]), **bands,
                     "source": source, "features": entries, "maps": maps}), encoded({"schema": f"osw.{slug}-sections.v1",
                     "sample_columns": ["row", "column", "depth_m", "tid"], "cuts": cuts_by_id}))


def main(term, *, measure, offsets, spacing_km, profile_limit, band_edges=None, summarize_outline=describe_outline,
         slug=None, extra_terms=(), annotate_part=None, plan_outline=prepare_outline, plan_line_area=None,
         select_features=None):
    slug = slug or term.lower()
    terms = {term, *extra_terms}
    archive_path = INVENTORY.with_name(f"{slug}-cells.zip")
    cell_file = f"native-{slug}-cells.json"
    output = ROOT / f"almanac/{slug}-data.json"
    sections = ROOT / f"almanac/{slug}-sections.json"
    parser = ArgumentParser(description=f"Measure terrain along mapped {term} lines and across their outlines.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--acquire", type=Path, help="Cache directory for GEBCO native cells")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with ZipFile(INVENTORY) as archive:
        pages = {name: archive.read(name) for name in PAGES}
    inventory = match_inventory(pages)
    selected = (select_features(inventory) if select_features is not None else
                (build_feature(item) for item in inventory if item["genericTerm"] in terms))
    features = sorted(selected, key=lambda item: (item["name"].casefold(), item["id"]))
    plans = survey(features, target_spacing_km=spacing_km, offsets=offsets)
    outlines = {feature["id"]: plan_outline(feature) for feature in features if feature["outline_area_km2"] is not None}
    outline_count = len(outlines)
    if plan_line_area is not None:
        outlines.update({feature["id"]: plan_line_area(feature) for feature in features
                         if feature["id"] in plans and feature["id"] not in outlines})
    if args.acquire:
        args.acquire.mkdir(parents=True, exist_ok=True)
        raw_cells = sample_native_cells(required_cells(plans) | outline_cells(outlines), args.acquire)
    else:
        with ZipFile(archive_path) as archive:
            raw_cells = archive.read(cell_file)
    index, cuts = build(features, plans, outlines, raw_cells, pages, slug=slug, measure=measure,
                        offsets=offsets, profile_limit=profile_limit, band_edges=band_edges, summarize_outline=summarize_outline,
                        annotate_part=annotate_part)
    if args.check:
        if index != output.read_bytes() or cuts != sections.read_bytes():
            raise SystemExit(f"{term} measurements differ from the archived native cells")
    else:
        if args.acquire:
            with TemporaryDirectory(dir=archive_path.parent) as directory:
                staged = Path(directory) / archive_path.name
                with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
                    archive.writestr(cell_file, raw_cells)
                staged.replace(archive_path)
        output.write_bytes(index)
        sections.write_bytes(cuts)
    corridor_count = len(outlines) - outline_count
    corridor_status = f", {corridor_count} survey corridors" if corridor_count else ""
    print(f"{len(features)} {term} records, {len(plans)} mapped lines, {outline_count} mapped outlines{corridor_status}")
