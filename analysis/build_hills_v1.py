"""Build the pinned GEBCO Hill catalog and paired summit cuts for mapped hills."""

from functools import partial

from build_seamounts_v1 import SummitMethod, process
from build_troughs_v1 import main


HILL_METHOD = SummitMethod(width_drops_m=(50, 100, 250), footprint_drop_m=100,
                           half_length_km=18, flank_band_km=(4, 14), minimum_width_cells=2,
                           minimum_footprint_cells=4)


def mapped_hills(entries):
    return [feature for feature in entries if feature["outline_area_km2"] is not None]


if __name__ == "__main__":
    main("Hill", select_sections=mapped_hills, processor=partial(process, method=HILL_METHOD))
