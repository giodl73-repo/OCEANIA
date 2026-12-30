"""Measure sustained descent across named slope lines and slope inside outlines."""

from functools import partial
import math

import numpy as np

from build_abyssal_plains_v1 import describe_plain
from build_basins_v1 import prepare
from build_fracture_zones_v1 import flank_medians
from build_ridges_v1 import section_samples
from build_terraces_v1 import BAND_EDGES_M, grades
from seafloor_line_outlines import main


OFFSETS = np.arange(-60, 61, dtype=float)
FLANK_BAND_KM = (12, 30)
SEARCH_KM = 35
GRADE_SPAN_KM = 4
MIN_ANGLE_DEG = .75
MIN_RUN_KM = 6
MIN_DROP_M = 100
SLOPE_CEILINGS_DEG = (.5, 1, 2, 5)


def sustained_descent(cut):
    local = grades(cut, step_km=1, span_km=GRADE_SPAN_KM, min_cells=5)
    inside = abs(OFFSETS) <= SEARCH_KM
    runs = []
    for direction in (1, -1):
        qualifying = inside & (direction * local >= MIN_ANGLE_DEG)
        bounds = np.flatnonzero(np.diff(np.r_[False, qualifying, False]))
        for start, after in bounds.reshape(-1, 2):
            end = after - 1
            length = float(OFFSETS[end] - OFFSETS[start])
            if length < MIN_RUN_KM:
                continue
            shallow, deep = (cut[start][2], cut[end][2]) if direction == 1 else (cut[end][2], cut[start][2])
            drop = deep - shallow
            angle = math.degrees(math.atan2(drop, 1000 * length))
            if drop < MIN_DROP_M or angle < MIN_ANGLE_DEG:
                continue
            runs.append({"start_index": int(start), "end_index": int(end), "length_km": length, "depth_change_m": drop,
                         "angle_deg": round(angle, 2), "shallow_depth_m": shallow, "deep_depth_m": deep,
                         "deepens_towards": "B" if direction == 1 else "A",
                         "reaches_search_edge": bool(not inside[start - 1] or not inside[end + 1]),
                         "reaches_coverage_edge": bool(not np.isfinite(local[start - 1]) or not np.isfinite(local[end + 1]))})
    return max(runs, key=lambda run: (run["depth_change_m"], run["length_km"],
                                      -abs(OFFSETS[run["start_index"]] + OFFSETS[run["end_index"]])), default=None)


def measure(plan, native, short):
    cut = section_samples(plan, native)
    a, b = flank_medians(cut, OFFSETS, FLANK_BAND_KM)
    contrast = b - a if a is not None and b is not None else None
    slope = sustained_descent(cut)
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "supported" if contrast is not None or slope else "insufficient_slope_cells",
                   "flank_band_km": FLANK_BAND_KM, "flank_depths_m": [a, b], "contrast_m": contrast,
                   "trace_depth_m": cut[len(cut) // 2][2], "slope_corridor_km": SEARCH_KM, "slope": slope})
    return detail, cut


if __name__ == "__main__":
    main("Slope", extra_terms=("Continental Slope",), measure=measure, offsets=OFFSETS, spacing_km=20, band_edges=BAND_EDGES_M,
         summarize_outline=partial(describe_plain, slope_ceilings_deg=SLOPE_CEILINGS_DEG, minimum_slope_span_km=GRADE_SPAN_KM),
         plan_outline=partial(prepare, minimum_step_km=.25),
         profile_limit="No section supported both side medians or a continuous downhill span.")
