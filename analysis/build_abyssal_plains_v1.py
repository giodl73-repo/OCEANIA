"""Map slope distributions and measure depth variation across abyssal plains."""

from base64 import b64encode
import math

import numpy as np

from build_basins_v1 import describe, outline_grades
from build_ridges_v1 import section_samples
from seafloor_line_outlines import main


OFFSETS = np.arange(-60, 61, dtype=float)
CENTRAL_BAND_KM = 30
SLOPE_SPAN_KM = 4
MIN_CELLS = 30
SLOPE_CEILINGS_DEG = (.1, .25, .5, 1)


def measure(plan, native, short, *, offsets=OFFSETS, central_band_km=CENTRAL_BAND_KM, min_cells=MIN_CELLS):
    cut = section_samples(plan, native)
    central = np.flatnonzero(abs(offsets) <= central_band_km)
    depths = {(cut[i][0], cut[i][1]): cut[i][2] for i in central if cut[i][2] is not None}
    slopes = {}
    for i in central:
        window = cut[i - 2:i + 3]
        if all(row[2] is not None for row in window) and len({tuple(row[:2]) for row in window}) == 5:
            slopes[int(i)] = math.degrees(math.atan2(abs(window[-1][2] - window[0][2]), SLOPE_SPAN_KM * 1000))
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "insufficient_plain_cells", "central_band_km": central_band_km, "slope_span_km": SLOPE_SPAN_KM,
                   "central_depth_m": None, "central_spread_m": None, "slope_count": len(slopes), "slope_p90_deg": None,
                   "near_level_pct": None, "near_level_intervals": [], "longest_near_level_km": None})
    if len(depths) < min_cells or len(slopes) < min_cells:
        return detail, cut
    shallow, middle, deep = np.quantile(list(depths.values()), [.1, .5, .9], method="inverted_cdf")
    near_level = np.zeros(len(cut), dtype=bool)
    for i, slope in slopes.items():
        near_level[i] = slope <= SLOPE_CEILINGS_DEG[0]
    boundaries = np.flatnonzero(np.diff(np.r_[False, near_level, False]))
    intervals = [[int(start), int(after - 1)] for start, after in boundaries.reshape(-1, 2)]
    detail.update({"status": "supported", "central_depth_m": int(middle), "central_spread_m": int(deep - shallow),
                   "slope_p90_deg": round(float(np.quantile(list(slopes.values()), .9, method="inverted_cdf")), 3),
                   "near_level_pct": round(100 * int(np.count_nonzero(near_level)) / len(slopes), 2),
                   "near_level_intervals": intervals,
                   "longest_near_level_km": max((float(offsets[end] - offsets[start]) for start, end in intervals), default=0)})
    return detail, cut


def describe_plain(feature, plan, native, *, band_edges=None, slope_ceilings_deg=SLOPE_CEILINGS_DEG, minimum_slope_span_km=0):
    statistics, depth_map = describe(feature, plan, native, band_edges=band_edges)
    if "limit" in statistics:
        return statistics, depth_map
    _, grades, span_km = outline_grades(plan, depth_map, minimum_span_km=minimum_slope_span_km)
    supported = np.isfinite(grades)
    mask = np.zeros(grades.shape, dtype=np.uint8)
    grade_samples = grades[supported]
    bins = np.searchsorted(slope_ceilings_deg, grade_samples, side="left")
    mask[supported] = bins + 1
    counts = np.bincount(bins, minlength=len(slope_ceilings_deg) + 1)
    statistics["slope_distribution"] = {"span_km": span_km, "sample_count": len(grade_samples), "counts": counts.tolist(),
                                        "ceilings_deg": slope_ceilings_deg,
                                        "median_deg": round(float(np.quantile(grade_samples, .5, method="inverted_cdf")), 3) if len(grade_samples) else None}
    depth_map["slope_band_u8"] = b64encode(mask.tobytes()).decode("ascii")
    return statistics, depth_map


if __name__ == "__main__":
    main("Abyssal Plain", slug="abyssal-plain", measure=measure, offsets=OFFSETS, spacing_km=25,
         profile_limit="No cut had enough submerged cells and complete 4 km slope intervals in the central band.",
         summarize_outline=describe_plain)
