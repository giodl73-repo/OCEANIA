"""Survey the Valleys, Sea Valley, and Sea Valleys gazetteer terms."""

from functools import partial

from build_holes_v1 import describe_hole
from build_valleys_v1 import OFFSETS, WIDTH_HEIGHTS, measure
from seafloor_line_outlines import main


if __name__ == "__main__":
    main("Valleys", extra_terms=("Sea Valley", "Sea Valleys"), measure=measure, offsets=OFFSETS, spacing_km=10,
         summarize_outline=partial(describe_hole, heights=WIDTH_HEIGHTS),
         profile_limit="No section resolved a valley floor with enough relief on both flanks.")
