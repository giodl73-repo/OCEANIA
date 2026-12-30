"""Measure crest depth and breadth along mapped spurs and depth inside their outlines."""

import numpy as np

from build_ridges_v1 import cross_section
from seafloor_line_outlines import main


OFFSETS = np.arange(-30, 30.5, .5)
WIDTH_DROPS_M = (100, 250)


def measure(plan, native, short):
    corridor = 4 if short else 6
    flank_band = (4, 12) if short else (8, 22)
    detail, cut = cross_section(plan, native, corridor_km=corridor, flank_band_km=flank_band,
                                offsets=OFFSETS, width_drops=WIDTH_DROPS_M)
    detail["widths"] = [width for width in detail["widths"] if width["below_crest_m"] <= detail["local_relief_m"]]
    return detail, cut


if __name__ == "__main__":
    main("Spur", measure=measure, offsets=OFFSETS, spacing_km=12,
         profile_limit="No sampled station resolved a crest inside the search corridor with at least 100 m of relief on both sides.")
