"""Build paired summit sections and upper surfaces for mapped GEBCO knolls."""

from functools import partial

from build_seamounts_v1 import SummitMethod, process
from build_troughs_v1 import main


KNOLL_METHOD = SummitMethod(width_drops_m=(50, 100, 250), footprint_drop_m=100, half_length_km=18,
                             flank_band_km=(4, 14), minimum_width_cells=2, minimum_footprint_cells=4,
                             near_summit_band_m=50)


def mapped_knolls(entries):
    return [feature for feature in entries if feature["outline_area_km2"] is not None]


if __name__ == "__main__":
    main("Knoll", select_sections=mapped_knolls, processor=partial(process, method=KNOLL_METHOD))
