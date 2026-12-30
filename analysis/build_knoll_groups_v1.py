"""Measure separate highs and their upper footprints within named knoll groups."""

from base64 import b64decode, b64encode
from functools import partial

import numpy as np

from build_basins_v1 import NO_DEPTH, OUTSIDE, connected_patches, patch_boundary_depths, patch_dimensions, prepare
from build_hill_groups_v1 import describe_hill_group
from build_seamount_groups_v1 import measure as measure_highs
from seafloor_line_outlines import main


OFFSETS = np.arange(-25, 25.5, .5)
WIDTH_DROPS_M = (50, 100)
CAP_DROP_M = 50
MIN_CAP_CELLS = 4
BAND_EDGES_M = (0, 25, 50, 100, 150, 200, 300, 500, 750, *range(1000, 8000, 100), 8000, 10000, 12000)


def measure(plan, native, short):
    return measure_highs(plan, native, short, offsets=OFFSETS, corridor=5 if short else 8,
                         flank_band=(3, 8) if short else (4, 10), min_relief=100, width_drops=WIDTH_DROPS_M)


def describe_knoll_group(feature, plan, native, *, band_edges=None, cap_drop=CAP_DROP_M, **high_options):
    statistics, depth_map = describe_hill_group(feature, plan, native, band_edges=band_edges, **high_options)
    if "limit" in statistics:
        return statistics, depth_map
    depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(plan["shape"])
    addresses = dict(zip(zip(*plan["positions"]), plan["cells"]))
    padded = np.pad(depths, 1, constant_values=OUTSIDE)
    highs = statistics["resolved_highs"]
    origins = {tuple(reversed(high["map_cell"])) for high in highs}
    mask = np.zeros(depths.shape, dtype=np.uint8)
    for high in highs:
        origin = tuple(reversed(high["map_cell"]))
        level = high["depth_m"] + cap_drop
        eligible = (depths > 0) & (depths <= level)
        patch = next(patch for patch in connected_patches(eligible, min_samples=1) if origin in patch)
        boundary = patch_boundary_depths(patch, padded)
        count = len({addresses[position] for position in patch})
        shared = sum(position in origins for position in patch) > 1
        closed = count >= MIN_CAP_CELLS and not shared and not boundary.intersection((OUTSIDE, NO_DEPTH))
        length, width = patch_dimensions(patch, plan["spacing_km"]) if closed else (None, None)
        area = feature["outline_area_km2"] * len(patch) / statistics["sample_count"]
        high["cap"] = {"depth_m": level, "sample_count": len(patch), "native_cell_count": count, "closed": closed,
                       "touches_outline": OUTSIDE in boundary, "touches_missing_depth": NO_DEPTH in boundary,
                       "includes_other_high": shared, "area_in_outline_km2": round(area, 3), "length_km": length, "width_km": width}
        if closed:
            mask[tuple(np.asarray(patch).T)] = 1
    statistics["cap_drop_m"] = cap_drop
    statistics["closed_cap_count"] = sum(high["cap"]["closed"] for high in highs)
    depth_map["summit_cap_u8"] = b64encode(mask.tobytes()).decode("ascii")
    return statistics, depth_map


if __name__ == "__main__":
    main("Knolls", measure=measure, offsets=OFFSETS, spacing_km=5, band_edges=BAND_EDGES_M,
         profile_limit="No cut had ten distinct submerged grid cells within the search corridor.",
         summarize_outline=describe_knoll_group, plan_outline=partial(prepare, minimum_step_km=.25))
