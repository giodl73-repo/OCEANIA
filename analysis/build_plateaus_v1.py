"""Measure plateau relief and map the extent of shallow, gently sloping terrain."""

from base64 import b64encode

import numpy as np

from build_basins_v1 import connected_patches, describe, outline_slopes
from build_rises_v1 import BAND_EDGES_M, measure as compare_depth_bands
from seafloor_line_outlines import main


OFFSETS = np.arange(-240, 242, 2)
TOP_SLOPE_DEG = 1
TOP_LEVELS_M = (250, 500)


def measure(plan, native, short):
    detail, cut = compare_depth_bands(plan, native, short, offsets=OFFSETS, central_band=30, flank_band=(130, 220))
    depths = {(row, col): depth for offset, (row, col, depth, _) in zip(OFFSETS, cut)
              if abs(offset) <= detail["central_band_km"] and depth is not None}
    detail["central_spread_m"] = None
    if detail["central_depth_m"] is not None:
        shallow, deep = np.quantile(list(depths.values()), [.1, .9], method="inverted_cdf")
        detail["central_spread_m"] = int(deep - shallow)
    return detail, cut


def describe_plateau(feature, plan, native, *, band_edges=None, reference_depth_m=None,
                     top_levels_m=TOP_LEVELS_M, slope_threshold_deg=TOP_SLOPE_DEG):
    statistics, depth_map = describe(feature, plan, native, band_edges=band_edges)
    if "limit" in statistics:
        return statistics, depth_map
    depths, slopes, coverage = outline_slopes(plan, depth_map, slope_threshold_deg)
    statistics["slope_coverage"] = coverage
    area_per_sample = feature["outline_area_km2"] / statistics["sample_count"]
    levels = []
    largest_masks = {}
    reference = statistics["depth_p10_m"] if reference_depth_m is None else reference_depth_m
    for interval in top_levels_m:
        depth = reference + interval
        selected = (slopes == 1) & (depths <= depth)
        count = int(np.count_nonzero(selected))
        largest = min(connected_patches(selected), key=lambda patch: (-len(patch), min(patch)), default=[])
        mask = np.zeros(depths.shape, dtype=np.uint8)
        for row, col in largest:
            mask[row, col] = 1
        largest_masks[str(interval)] = b64encode(mask.tobytes()).decode("ascii")
        levels.append({"below_reference_m": interval, "depth_m": depth, "count": count,
                       "estimated_area_km2": round(count * area_per_sample, 2),
                       "pct_of_slope_samples": round(100 * count / coverage["supported_count"], 2) if coverage["supported_count"] else None,
                       "largest_patch_area_km2": round(len(largest) * area_per_sample, 2)})
    statistics["top_levels"] = levels
    depth_map["largest_top_patch_u8"] = largest_masks
    return statistics, depth_map


if __name__ == "__main__":
    main("Plateau", measure=measure, offsets=OFFSETS, spacing_km=40, band_edges=BAND_EDGES_M,
         profile_limit="No cut had enough distinct submerged grid cells in the central band and both outer bands.",
         summarize_outline=describe_plateau)
