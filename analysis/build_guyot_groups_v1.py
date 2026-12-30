"""Map resolved highs and closed upper footprints within named guyot groups."""

from functools import partial

from build_basins_v1 import main, prepare
from build_knoll_groups_v1 import BAND_EDGES_M, describe_knoll_group


if __name__ == "__main__":
    main("Guyots", band_edges=BAND_EDGES_M, plan_outline=partial(prepare, minimum_step_km=.25),
         summarize=partial(describe_knoll_group, band_edges=BAND_EDGES_M, cap_drop=100,
                           radius_km=8, core_km=3, min_relief_m=150, min_spacing_km=6,
                           relief_ceilings_m=(100, 250, 500)))
