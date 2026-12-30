"""Survey cross-fan slope, along-line grade, and the slope of mapped fan outlines."""

from functools import partial

import numpy as np

from build_abyssal_plains_v1 import describe_plain, measure
from build_sea_channels_v1 import add_grades
from seafloor_line_outlines import main


OFFSETS = np.arange(-30, 31, dtype=float)


if __name__ == "__main__":
    main("Fan", measure=partial(measure, offsets=OFFSETS, central_band_km=15, min_cells=15),
         offsets=OFFSETS, spacing_km=20, summarize_outline=describe_plain,
         annotate_part=partial(add_grades, depth_key="central_depth_m", grade_key="central_grade"),
         profile_limit="No cut had at least 15 distinct submerged cells and 15 supported 4 km slopes in the central band.")
