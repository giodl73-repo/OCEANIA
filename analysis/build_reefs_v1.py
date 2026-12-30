"""Measure shallow depth bands at the scale supported by native reef grid cells."""

from functools import partial

import numpy as np

from build_basins_v1 import describe, prepare
from build_ridges_v1 import section_samples
from build_seafloor_gazetteer_v1 import width_at_depth
from seafloor_line_outlines import main


OFFSETS = np.arange(-8, 8.25, .25)
BAND_EDGES_M = (0, 5, 10, 20, 30, 50, 75, 100, 150, 200, 300, 500, 1000, 2000, 3000, 4000, 6000, 8000, 12000)
SHALLOW_DEPTHS_M = (10, 20, 50)
OUTLINE_MIN_NATIVE_WET = 10
LINE_CORRIDOR_KM = 1.5
LINE_MIN_NATIVE_WET = 5


def measure(plan, native, short, *, shallow_depths=SHALLOW_DEPTHS_M):
    cut = section_samples(plan, native)
    candidates = [i for i, offset in enumerate(OFFSETS) if abs(offset) <= LINE_CORRIDOR_KM and cut[i][2] is not None]
    distinct = len({tuple(cut[i][:2]) for i in candidates})
    middle = len(cut) // 2
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "insufficient_reef_cells", "search_corridor_km": LINE_CORRIDOR_KM, "submerged_cell_count": distinct,
                   "trace_depth_m": cut[middle][2], "shallowest_index": None, "shallowest_depth_m": None, "widths": []})
    if distinct < LINE_MIN_NATIVE_WET:
        return detail, cut
    shallowest = min(candidates, key=lambda i: (cut[i][2], abs(OFFSETS[i]), i))
    detail.update({"status": "supported", "shallowest_index": shallowest, "shallowest_depth_m": cut[shallowest][2]})
    if cut[middle][2] is None:
        return detail, cut
    profile = [[float(offset), None, None, *cell] for offset, cell in zip(OFFSETS, cut)]
    for level in shallow_depths:
        if cut[middle][2] >= level:
            continue
        width = width_at_depth(profile, middle, level, summit=True)
        if width is None:
            continue
        shallow = {(row, col) for offset, (row, col, depth, _) in zip(OFFSETS, cut)
                   if width["west_km"] <= offset <= width["east_km"] and depth is not None and depth <= level}
        if len(shallow) >= 3:
            detail["widths"].append({"depth_m": level, "width_km": width["width_km"],
                                     "start_km": width["west_km"], "end_km": width["east_km"]})
    return detail, cut


def describe_reef(feature, plan, native, *, band_edges=None, shallow_depths=SHALLOW_DEPTHS_M):
    # Weight equal-area sample positions for the distribution, and separately count distinct native cells.
    wet = set()
    depths = []
    for cell in plan["cells"]:
        elevation, tid = native[cell]
        if elevation is not None and -12000 <= elevation < 0 and tid not in (None, 0):
            wet.add(cell)
            depths.append(-elevation)
    statistics, depth_map = describe({**feature, "outline_area_km2": plan["area_km2"]}, plan, native,
                                     band_edges=band_edges, shallow_witness=True)
    statistics["outline_area_km2"] = round(plan["area_km2"], 4)
    statistics["wet_native_count"] = len(wet)
    if len(wet) < OUTLINE_MIN_NATIVE_WET:
        coverage = {name: statistics[name] for name in ("spacing_km", "sample_count", "native_cell_count", "wet_count", "tid_counts",
                                                       "outline_area_km2", "wet_native_count")}
        coverage["limit"] = statistics.get("limit", "The outline has fewer than ten distinct submerged GEBCO cells for an area estimate.")
        return coverage, depth_map

    population = np.asarray(depths)
    area_per_sample = plan["area_km2"] / len(plan["cells"])
    thresholds = []
    for level in shallow_depths:
        count = int(np.count_nonzero(population < level))
        thresholds.append({"depth_m": level, "count": count, "estimated_area_km2": round(count * area_per_sample, 3),
                           "wet_area_pct": round(100 * count / len(depths), 2)})
    statistics["shallow_thresholds"] = thresholds
    return statistics, depth_map


if __name__ == "__main__":
    main("Reef", measure=measure, offsets=OFFSETS, spacing_km=5, band_edges=BAND_EDGES_M, summarize_outline=describe_reef,
         plan_outline=partial(prepare, minimum_step_km=.25),
         profile_limit="No cut resolved five distinct submerged grid cells near the mapped reef line.")
