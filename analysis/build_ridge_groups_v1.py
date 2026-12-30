"""Survey crests and outline steepness for the exact Ridges gazetteer term."""

from functools import partial

from build_abyssal_plains_v1 import describe_plain
from build_spurs_v1 import OFFSETS, measure
from seafloor_line_outlines import main


if __name__ == "__main__":
    main("Ridges", measure=measure, offsets=OFFSETS, spacing_km=12,
         summarize_outline=partial(describe_plain, slope_ceilings_deg=(.5, 1, 2, 5), minimum_slope_span_km=4),
         profile_limit="No cut resolved a local crest with at least 100 m of relief on both sides.")
