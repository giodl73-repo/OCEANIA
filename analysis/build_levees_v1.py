"""Measure crest depth, relief, and width along mapped submarine levees."""

import numpy as np

from build_ridges_v1 import cross_section
from seafloor_line_outlines import main


OFFSETS = np.arange(-14, 14.25, .25)
WIDTH_DROPS_M = (25, 50, 100)


def measure(plan, native, short):
    station, cut = cross_section(plan, native, offsets=OFFSETS, corridor_km=2, flank_band_km=(3, 10),
                                 width_drops=WIDTH_DROPS_M, min_relief_m=25)
    station["widths"] = [width for width in station["widths"] if width["below_crest_m"] <= station["local_relief_m"]]
    return station, cut


if __name__ == "__main__":
    main("Levee", measure=measure, offsets=OFFSETS, spacing_km=4,
         profile_limit="No sampled cut resolved an interior crest with at least 25 m of relief on both sides.")
