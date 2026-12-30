"""Resolve distinct cross-section floors and map slope inside canyon groups."""

from functools import partial

import numpy as np

from build_abyssal_plains_v1 import describe_plain
from build_basins_v1 import prepare
from build_fracture_zones_v1 import MIN_FLANK_CELLS
from build_ridges_v1 import section_samples
from build_seamount_groups_v1 import section_extrema
from seafloor_line_outlines import main


OFFSETS = np.arange(-35, 35.5, .5)
MIN_RELIEF_M = 100
WIDTH_HEIGHTS_M = (50, 100)
SLOPE_CEILINGS_DEG = (.5, 1, 2, 5)


def measure(plan, native, short):
    cut = section_samples(plan, native)
    corridor = 6 if short else 12
    band = (5, 14) if short else (7, 18)
    candidates = [i for i, offset in enumerate(OFFSETS) if abs(offset) <= corridor and cut[i][2] is not None]
    distinct = len({(cut[i][0], cut[i][1]) for i in candidates})
    supported = distinct >= MIN_FLANK_CELLS
    deepest = max(candidates, key=lambda i: (cut[i][2], -abs(OFFSETS[i]), -i)) if candidates else None
    floors = section_extrema(cut, candidates, band, offsets=OFFSETS, min_relief=MIN_RELIEF_M,
                             width_levels=WIDTH_HEIGHTS_M, summit=False) if supported else []
    positions = sorted(OFFSETS[floor["sample_index"]] for floor in floors)
    spacing = float(min(np.diff(positions))) if len(positions) > 1 else None
    detail = {key: value for key, value in plan.items() if key != "cells"}
    detail.update({"status": "supported" if supported else "insufficient_group_cells", "search_corridor_km": corridor,
                   "flank_band_km": band, "submerged_cell_count": distinct, "deepest_index": deepest,
                   "deepest_depth_m": cut[deepest][2] if deepest is not None else None, "floors": floors,
                   "nearest_floor_spacing_km": spacing})
    return detail, cut


if __name__ == "__main__":
    main("Canyons", measure=measure, offsets=OFFSETS, spacing_km=8,
         profile_limit="No cross-section had ten distinct submerged grid cells within the search corridor.",
         summarize_outline=partial(describe_plain, slope_ceilings_deg=SLOPE_CEILINGS_DEG, minimum_slope_span_km=1),
         plan_outline=partial(prepare, minimum_step_km=.25))
