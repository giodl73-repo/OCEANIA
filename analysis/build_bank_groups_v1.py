"""Measure shallow spans and outline areas for the exact Banks term."""

from functools import partial

from build_banks_v1 import BAND_EDGES_M, SHALLOW_DEPTHS_M
from build_basins_v1 import prepare
from build_reefs_v1 import OFFSETS, measure
from build_shoals_v1 import describe_shallow_outline
from seafloor_line_outlines import main


if __name__ == "__main__":
    main("Banks", measure=partial(measure, shallow_depths=SHALLOW_DEPTHS_M), offsets=OFFSETS, spacing_km=15,
         band_edges=BAND_EDGES_M, plan_outline=partial(prepare, minimum_step_km=.25),
         summarize_outline=partial(describe_shallow_outline, shallow_depths=SHALLOW_DEPTHS_M, feature_label="bank", map_patches=True),
         profile_limit="No cut resolved five distinct submerged cells near the mapped bank line.")
