"""Compare central and outer depths along mapped rises and map their outlines."""

import numpy as np

from build_fracture_zones_v1 import MIN_FLANK_CELLS, flank_medians
from build_ridges_v1 import section_samples
from build_seafloor_gazetteer_v1 import width_at_depth
from seafloor_line_outlines import main


OFFSETS = np.arange(-160, 162, 2)
WIDTH_DROPS_M = (250, 500)
BAND_EDGES_M = (0, 25, 50, 75, 100, 125, 150, 200, 300, 500, 750, *range(1000, 8000, 500), 8000, 10000, 12000)


def measure(plan, native, short, *, offsets=OFFSETS, central_band=None, flank_band=None):
    cut = section_samples(plan, native)
    middle = len(cut) // 2
    trace_depth = cut[middle][2]
    flank_band = flank_band or ((24, 48) if short else (90, 150))
    central_band = central_band or (12 if short else 20)
    inner = {(row, col): depth for offset, (row, col, depth, _) in zip(offsets, cut)
             if abs(offset) <= central_band and depth is not None}
    central = float(np.median(list(inner.values()))) if len(inner) >= MIN_FLANK_CELLS else None
    a, b = flank_medians(cut, offsets, flank_band)
    relief = min(a, b) - central if None not in (a, b, central) else None
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "supported" if relief is not None else "insufficient_rise_cells",
                   "central_band_km": central_band, "flank_band_km": flank_band, "trace_depth_m": trace_depth,
                   "central_depth_m": central, "flank_depths_m": [a, b], "local_relief_m": relief, "widths": []})
    if relief is None or trace_depth is None:
        return detail, cut

    profile = [[float(offset), None, None, *cell] for offset, cell in zip(offsets, cut)]
    for drop in WIDTH_DROPS_M:
        level = central + drop
        if drop > relief or trace_depth >= level:
            continue
        width = width_at_depth(profile, middle, level, summit=True)
        if width is None:
            continue
        shallow = {(row, col) for offset, (row, col, depth, _) in zip(offsets, cut)
                   if width["west_km"] <= offset <= width["east_km"] and depth is not None and depth <= level}
        if len(shallow) >= 2:
            detail["widths"].append({"below_central_m": drop, "depth_m": level, "width_km": width["width_km"],
                                     "start_km": width["west_km"], "end_km": width["east_km"]})
    return detail, cut


if __name__ == "__main__":
    main("Rise", measure=measure, offsets=OFFSETS, spacing_km=40, band_edges=BAND_EDGES_M,
         profile_limit="No cut had enough distinct submerged grid cells in the central band and both outer bands.")
