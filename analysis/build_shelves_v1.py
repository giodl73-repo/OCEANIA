"""Measure shallow shelf terrain and sustained deepening on mapped cross-sections."""

from functools import partial

import numpy as np

from build_plateaus_v1 import describe_plateau
from build_ridges_v1 import section_samples
from build_terraces_v1 import BAND_EDGES_M, grades
from seafloor_line_outlines import main


OFFSETS = np.arange(-120, 121, dtype=float)
CENTRAL_BAND_KM = 30
TRANSITION_SEARCH_KM = 60
GRADE_SPAN_KM = 4
SHALLOW_SLOPE_DEG = .3
OUTER_SLOPE_DEG = .75
TRANSITION_SLOPE_DEG = .45
MIN_GRADE_CHANGE_DEG = .6
SHALLOW_DEPTHS_M = (100, 200, 500)


def transitions(cut, local_grades):
    indices = np.flatnonzero(abs(OFFSETS) <= TRANSITION_SEARCH_KM)
    for direction in (-1, 1):
        signed = local_grades * direction
        for i in indices:
            depth = cut[i][2]
            if depth is None or not 30 <= depth <= 600 or not signed[i - direction] < TRANSITION_SLOPE_DEG <= signed[i]:
                continue
            inner = signed[i - direction * np.arange(2, 13)]
            outer = signed[i + direction * np.arange(2, 13)]
            if not np.isfinite(signed[i - 12:i + 13]).all():
                continue
            inner_grade, outer_grade = float(np.median(inner)), float(np.median(outer))
            if abs(inner_grade) > SHALLOW_SLOPE_DEG or outer_grade < OUTER_SLOPE_DEG or outer_grade - inner_grade < MIN_GRADE_CHANGE_DEG:
                continue
            gentle = next((i - direction * j for j in range(1, 13) if abs(signed[i - direction * j]) <= SHALLOW_SLOPE_DEG), None)
            if gentle is None:
                continue
            end = gentle
            while 0 <= end - direction < len(cut) and abs(signed[end - direction]) <= SHALLOW_SLOPE_DEG:
                end -= direction
            if abs(end - gentle) < 3:
                continue
            edge = end - direction
            yield {"sample_index": int(i), "depth_m": depth, "deepens_towards": "B" if direction == 1 else "A",
                   "inner_grade_deg": round(inner_grade, 3), "outer_grade_deg": round(outer_grade, 3),
                   "gentle_start_index": int(min(end, gentle)), "gentle_end_index": int(max(end, gentle)),
                   "gentle_span_km": float(abs(OFFSETS[end] - OFFSETS[gentle])),
                   "reaches_coverage_edge": not (0 <= edge < len(cut) and np.isfinite(signed[edge]))}


def measure(plan, native, short):
    cut = section_samples(plan, native)
    local = grades(cut, step_km=1, span_km=GRADE_SPAN_KM, min_cells=5)
    depths = {(row, col): depth for offset, (row, col, depth, _) in zip(OFFSETS, cut)
              if abs(offset) <= CENTRAL_BAND_KM and depth is not None}
    supported = len(depths) >= 10
    transition = min(transitions(cut, local), key=lambda option: (abs(OFFSETS[option["sample_index"]]), option["depth_m"]), default=None) if supported else None
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "supported" if supported else "insufficient_shelf_cells", "search_corridor_km": TRANSITION_SEARCH_KM,
                   "central_band_km": CENTRAL_BAND_KM,
                   "central_depth_m": float(np.median(list(depths.values()))) if supported else None,
                   "submerged_cell_count": len(depths), "transition": transition})
    return detail, cut


if __name__ == "__main__":
    main("Shelf", measure=measure, offsets=OFFSETS, spacing_km=20, band_edges=BAND_EDGES_M,
         profile_limit="No cut had ten distinct submerged grid cells in the central band.",
         summarize_outline=partial(describe_plateau, reference_depth_m=0, top_levels_m=SHALLOW_DEPTHS_M,
                                   slope_threshold_deg=SHALLOW_SLOPE_DEG))
