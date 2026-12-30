"""Measure gentle benches and their bounding slopes along named seafloor terraces."""

import math

import numpy as np

from build_basins_v1 import describe, outline_slopes
from build_ridges_v1 import section_samples
from seafloor_line_outlines import main


STEP_KM = .5
OFFSETS = np.arange(-30, 30 + STEP_KM, STEP_KM)
GRADE_SPAN_KM = 2
GENTLE_DEG = 2
SHOULDER_DEG = 3
MIN_BENCH_KM = 3
SHOULDER_SEARCH_KM = 6
BAND_EDGES_M = (0, *range(25, 325, 25), 350, 400, 450, 500, 750, *range(1000, 8000, 500), 8000, 10000, 12000)


def grades(cut, *, step_km=STEP_KM, span_km=GRADE_SPAN_KM, min_cells=4):
    half_window = round(span_km / (2 * step_km))
    result = np.full(len(cut), np.nan)
    for i in range(half_window, len(cut) - half_window):
        window = cut[i - half_window:i + half_window + 1]
        if all(cell[2] is not None for cell in window) and len({tuple(cell[:2]) for cell in window}) >= min_cells:
            result[i] = math.degrees(math.atan2(window[-1][2] - window[0][2], span_km * 1000))
    return result


def steep_shoulder(local_grades, indices, direction):
    candidates = [i for i in indices if local_grades[i] * direction >= SHOULDER_DEG]
    return max(candidates, key=lambda i: local_grades[i] * direction, default=None)


def span_summary(cut, finite, start, end):
    width = float(OFFSETS[end] - OFFSETS[start])
    depths = {(row, col): depth for row, col, depth, _ in cut[start:end + 1]}
    return {"start_index": int(start), "end_index": int(end), "width_km": width,
            "median_depth_m": float(np.median(list(depths.values()))),
            "grade_deg": round(math.degrees(math.atan2(cut[end][2] - cut[start][2], width * 1000)), 2),
            "coverage_edge": not (bool(finite[start - 1]) and bool(finite[end + 1]))}


def measure(plan, native, short):
    cut = section_samples(plan, native)
    local = grades(cut)
    corridor = 4 if short else 6
    finite = np.isfinite(local)
    gentle = finite & (abs(local) <= GENTLE_DEG)
    boundaries = np.flatnonzero(np.diff(np.r_[False, gentle, False]))
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "insufficient_terrace_cells" if not finite[abs(OFFSETS) <= corridor].any() else "no_gentle_bench",
                   "bench_corridor_km": corridor, "gentle_span": None, "bench": None})
    spans, benches = [], []
    half_window = round(GRADE_SPAN_KM / (2 * STEP_KM))
    within = round(SHOULDER_SEARCH_KM / STEP_KM)
    for start, after in boundaries.reshape(-1, 2):
        end = after - 1
        width = float(OFFSETS[end] - OFFSETS[start])
        if width < MIN_BENCH_KM or OFFSETS[start] > corridor or OFFSETS[end] < -corridor:
            continue
        detail["status"] = "unresolved_terrace_shoulders"
        rank = (max(0, float(OFFSETS[start]), float(-OFFSETS[end])), abs(float(OFFSETS[start] + OFFSETS[end])), -width)
        spans.append((rank, int(start), int(end)))
        # Stop the shoulder search at gaps and keep the whole slope window outside the bench.
        left = range(start - 1, max(-1, start - within - 1), -1)
        right = range(end + 1, min(len(cut), end + within + 1))
        sides = []
        for indices, edge in ((left, start), (right, end)):
            contiguous = []
            for i in indices:
                if not finite[i]:
                    break
                if abs(i - edge) >= half_window:
                    contiguous.append(i)
            sides.append(contiguous)
        for direction in (-1, 1):
            shoulders = [steep_shoulder(local, side, direction) for side in sides]
            if None in shoulders:
                continue
            ranking = (*rank, -min(abs(local[i]) for i in shoulders))
            benches.append((ranking, int(start), int(end), shoulders))
    if not benches:
        if spans:
            _, start, end = min(spans)
            detail["gentle_span"] = span_summary(cut, finite, start, end)
        return detail, cut

    _, start, end, shoulders = min(benches)
    span = span_summary(cut, finite, start, end)
    detail["status"] = "supported"
    detail["gentle_span"] = span
    detail["bench"] = {**span, "shoulders": [{"start_index": i - half_window, "end_index": i + half_window,
                                               "grade_deg": round(float(local[i]), 2)} for i in shoulders]}
    return detail, cut


def describe_terrace(feature, plan, native, *, band_edges=None):
    statistics, depth_map = describe(feature, plan, native, band_edges=band_edges)
    if "limit" in statistics:
        return statistics, depth_map
    _, _, statistics["slope_coverage"] = outline_slopes(plan, depth_map, GENTLE_DEG)
    return statistics, depth_map


if __name__ == "__main__":
    main("Terrace", measure=measure, offsets=OFFSETS, spacing_km=10, band_edges=BAND_EDGES_M,
         profile_limit="No sampled cut resolved a gentle bench bounded by steeper slopes on both sides.",
         summarize_outline=describe_terrace)
