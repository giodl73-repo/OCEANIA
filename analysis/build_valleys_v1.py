"""Measure valley floors along mapped lines and depth across mapped outlines."""

import numpy as np

from build_seafloor_gazetteer_v1 import ROOT
from build_seafloor_inventory_v1 import ARCHIVE as INVENTORY
from seafloor_line_outlines import main, measure_floor


ARCHIVE = INVENTORY.with_name("valley-cells.zip")
CELLS = "native-valley-cells.json"
OUTPUT = ROOT / "almanac/valley-data.json"
SECTIONS = ROOT / "almanac/valley-sections.json"
TARGET_SPACING_KM = 15
HALF_CUT_KM = 30
STEP_KM = .5
OFFSETS = np.arange(-HALF_CUT_KM, HALF_CUT_KM + STEP_KM, STEP_KM)
MIN_RELIEF_M = 50
WIDTH_HEIGHTS = (50, 100, 250)


def measure(plan, native, short):
    return measure_floor(plan, native, offsets=OFFSETS, corridor=3 if short else 6,
                         band=(4, 12) if short else (8, 22), min_relief=MIN_RELIEF_M,
                         width_heights=WIDTH_HEIGHTS, relief_status="insufficient_valley_relief")


if __name__ == "__main__":
    main("Valley", measure=measure, offsets=OFFSETS, spacing_km=TARGET_SPACING_KM,
         profile_limit="No section resolved a valley floor with enough relief on both flanks.")
