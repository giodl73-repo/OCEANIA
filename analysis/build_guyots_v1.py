"""Build paired summit sections and upper surfaces for mapped GEBCO guyots."""

from functools import partial

from build_seamounts_v1 import SummitMethod, process
from build_troughs_v1 import main


GUYOT_METHOD = SummitMethod(width_drops_m=(100, 250, 500), footprint_drop_m=100, half_length_km=60,
                            flank_band_km=(20, 50), minimum_width_cells=2, minimum_footprint_cells=4,
                            near_summit_band_m=50)


def mapped_guyots(entries):
    return [feature for feature in entries if feature["outline_area_km2"] is not None]


if __name__ == "__main__":
    main("Guyot", select_sections=mapped_guyots, processor=partial(process, method=GUYOT_METHOD))
