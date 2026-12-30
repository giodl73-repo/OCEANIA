"""Measure depth steps and short-interval slopes along mapped escarpments."""

import math

import numpy as np

from build_fracture_zones_v1 import flank_medians
from build_ridges_v1 import section_samples
from seafloor_line_outlines import main


OFFSETS = np.arange(-30, 30.5, .5)
SLOPE_INTERVAL_KM = 2
MIN_FLANK_CONTRAST_M = 50


def steepest_slope(cut, contrast, corridor):
    if contrast is None or abs(contrast) < MIN_FLANK_CONTRAST_M:
        return None
    direction = 1 if contrast > 0 else -1
    window = int(SLOPE_INTERVAL_KM / (OFFSETS[1] - OFFSETS[0]))
    inner = np.flatnonzero(abs(OFFSETS) <= corridor)
    best = None
    for start in range(inner[0], inner[-1] - window + 1):
        end = start + window
        cells = cut[start:end + 1]
        depths = [depth for _, _, depth, _ in cells]
        if None in depths or len({(row, col) for row, col, _, _ in cells}) < 4:
            continue
        if any(direction * (right - left) < 0 for left, right in zip(depths, depths[1:])):
            continue
        drop = direction * (depths[-1] - depths[0])
        if drop <= 0:
            continue
        rank = (drop, -abs(OFFSETS[start] + OFFSETS[end]), -start)
        if best is None or rank > best:
            best = rank
    if best is None:
        return None
    drop, _, neg_start = best
    start = -neg_start
    return {"start_index": start, "end_index": start + window, "depth_change_m": drop,
            "angle_deg": round(math.degrees(math.atan2(drop, SLOPE_INTERVAL_KM * 1000)), 2)}


def measure(plan, native, short):
    cut = section_samples(plan, native)
    band = (4, 12) if short else (8, 22)
    corridor = 4 if short else 8
    a, b = flank_medians(cut, OFFSETS, band)
    contrast = b - a if a is not None and b is not None else None
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "supported" if contrast is not None else "insufficient_flank_cells",
                   "flank_band_km": band, "flank_depths_m": [a, b], "contrast_m": contrast,
                   "trace_depth_m": cut[len(cut) // 2][2], "slope_corridor_km": corridor,
                   "slope": steepest_slope(cut, contrast, corridor)})
    return detail, cut


if __name__ == "__main__":
    main("Escarpment", measure=measure, offsets=OFFSETS, spacing_km=15,
         profile_limit="No section had enough submerged grid cells on both sides of the mapped edge.")
