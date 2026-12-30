"""Map depth and slope for the exact Plain gazetteer term."""

from functools import partial

from build_abyssal_plains_v1 import describe_plain
from build_basins_v1 import main


if __name__ == "__main__":
    main("Plain", summarize=partial(describe_plain, minimum_slope_span_km=4))
