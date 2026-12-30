"""Survey the exact Reefs term and map its native grid coverage."""

from functools import partial

from build_basins_v1 import prepare
from build_reefs_v1 import BAND_EDGES_M, OFFSETS, SHALLOW_DEPTHS_M, measure
from build_shoals_v1 import describe_shallow_outline
from seafloor_line_outlines import main


if __name__ == "__main__":
    main("Reefs", measure=measure, offsets=OFFSETS, spacing_km=5, band_edges=BAND_EDGES_M,
         summarize_outline=partial(describe_shallow_outline, shallow_depths=SHALLOW_DEPTHS_M, feature_label="reef", map_patches=True),
         plan_outline=partial(prepare, minimum_step_km=.125),
         profile_limit="No cut resolved five distinct submerged grid cells near the mapped reef line.")
