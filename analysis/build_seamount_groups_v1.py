"""Survey multiple bathymetric highs along mapped seamount groups and inside their outlines."""

from base64 import b64decode

import numpy as np

from build_basins_v1 import connected_patches, describe
from build_fracture_zones_v1 import MIN_FLANK_CELLS, flank_medians
from build_ridges_v1 import section_samples
from build_seafloor_gazetteer_v1 import width_at_depth
from seafloor_line_outlines import main


OFFSETS = np.arange(-60, 60.5, .5)
SHORT_SEARCH_KM = 15
SEARCH_KM = 35
WIDTH_DROPS_M = (250, 500)
MIN_HIGH_RELIEF_M = 500
AREA_THRESHOLDS_M = (1000, 2000, 3000)


def section_extrema(cut, candidates, flank_band, *, offsets, min_relief, width_levels, summit=True):
    profile = [[float(offset), None, None, *cell] for offset, cell in zip(offsets, cut)]
    direction = 1 if summit else -1
    depth_key = "below_high_m" if summit else "above_floor_m"
    ranked_depths = [row[2] * direction if row[2] is not None else None for row in cut]
    extrema = [i for i in candidates if ranked_depths[i - 1] is not None and ranked_depths[i + 1] is not None
               and ranked_depths[i] <= min(ranked_depths[i - 1], ranked_depths[i + 1])
               and ranked_depths[i] < max(ranked_depths[i - 1], ranked_depths[i + 1])]
    selected = []
    for i in sorted(extrema, key=lambda i: (ranked_depths[i], abs(offsets[i]), i)):
        depth = cut[i][2]
        # The reference width distinguishes continuous spans at the minimum relief level.
        width = width_at_depth(profile, i, depth + direction * min_relief, summit=summit)
        if width is None or any(width["west_km"] < right and width["east_km"] > left for left, right, _ in selected):
            continue
        flanks = flank_medians(cut, offsets - offsets[i], flank_band)
        if None in flanks or min(direction * (flank - depth) for flank in flanks) < min_relief:
            continue
        widths = []
        for height in width_levels:
            level = depth + direction * height
            interval = width if height == min_relief else width_at_depth(profile, i, level, summit=summit)
            if interval is None:
                continue
            enclosed_cells = {(row, col) for offset, (row, col, value, _) in zip(offsets, cut)
                              if interval["west_km"] <= offset <= interval["east_km"] and value is not None and direction * value <= direction * level}
            if len(enclosed_cells) >= 2:
                widths.append({depth_key: height, "depth_m": level, "width_km": interval["width_km"],
                               "start_km": interval["west_km"], "end_km": interval["east_km"]})
        if not any(interval[depth_key] == min_relief for interval in widths):
            continue
        selected.append((width["west_km"], width["east_km"], {"sample_index": i, "depth_m": depth,
                         "relief_m": min(direction * (flank - depth) for flank in flanks), "flank_depths_m": flanks, "widths": widths}))
    return [high for _, _, high in selected]


def measure(plan, native, short, *, offsets=OFFSETS, corridor=None, flank_band=None, min_relief=MIN_HIGH_RELIEF_M, width_drops=WIDTH_DROPS_M):
    cut = section_samples(plan, native)
    corridor = corridor or (SHORT_SEARCH_KM if short else SEARCH_KM)
    flank_band = flank_band or ((5, 15) if short else (8, 23))
    candidates = [i for i, offset in enumerate(offsets) if abs(offset) <= corridor and cut[i][2] is not None]
    supported = len({tuple(cut[i][:2]) for i in candidates}) >= MIN_FLANK_CELLS
    shallowest = min(candidates, key=lambda i: (cut[i][2], abs(offsets[i]), i)) if candidates else None
    highs = section_extrema(cut, candidates, flank_band, offsets=offsets, min_relief=min_relief, width_levels=width_drops) if supported else []
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "supported" if supported else "insufficient_group_cells", "search_corridor_km": corridor,
                   "flank_band_km": flank_band, "shallowest_index": shallowest,
                   "shallowest_depth_m": cut[shallowest][2] if shallowest is not None else None,
                   "highs": highs})
    return detail, cut


def describe_group(feature, plan, native, *, band_edges=None):
    statistics, depth_map = describe(feature, plan, native, band_edges=band_edges)
    if "limit" in statistics:
        return statistics, depth_map
    depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(depth_map["shape"])
    per_sample_area = feature["outline_area_km2"] / statistics["sample_count"]
    thresholds = []
    for threshold in AREA_THRESHOLDS_M:
        shallow = (0 < depths) & (depths < threshold)
        count = int(np.count_nonzero(shallow))
        patches = [len(patch) for patch in connected_patches(shallow)]
        thresholds.append({"depth_m": threshold, "count": count, "estimated_area_km2": round(count * per_sample_area, 2),
                           "wet_area_pct": round(100 * count / statistics["wet_count"], 2), "patch_count": len(patches),
                           "largest_patch_area_km2": round(max(patches, default=0) * per_sample_area, 2)})
    statistics["shallow_thresholds"] = thresholds
    return statistics, depth_map


if __name__ == "__main__":
    main("Seamounts", measure=measure, offsets=OFFSETS, spacing_km=18,
         profile_limit="No cross-section had ten distinct submerged grid cells within the search corridor.",
         summarize_outline=describe_group)
