"""Build paired summit sections and upper footprints for mapped GEBCO peaks."""

from functools import partial

from build_seamounts_v1 import SummitMethod, process
from build_troughs_v1 import main


PEAK_METHOD = SummitMethod(width_drops_m=(50, 100, 250), footprint_drop_m=100, half_length_km=18,
                            flank_band_km=(4, 14), minimum_width_cells=2, minimum_footprint_cells=4,
                            near_summit_band_m=50, minimum_summit_cells=4, widths_inside_outline=True)


def mapped_peaks(entries):
    return [feature for feature in entries if feature["outline_area_km2"] is not None]


if __name__ == "__main__":
    main("Peak", select_sections=mapped_peaks, processor=partial(process, method=PEAK_METHOD))
