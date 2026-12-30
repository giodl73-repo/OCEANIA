"""Measure passage floors and connected paths inside mapped-line survey corridors."""

import numpy as np
from pyproj import CRS, Transformer
from shapely import transform, union_all

from build_basins_v1 import prepare_projected_outline
from build_gaps_v1 import describe_gap
from build_ridges_v1 import line_parts
from build_sea_channels_v1 import WIDTH_HEIGHTS_M, add_grades
from seafloor_line_outlines import main, measure_floor


OFFSETS = np.arange(-30, 30.5, .5)
CORRIDOR_HALF_WIDTH_KM = 5


def measure(plan, native, short):
    return measure_floor(plan, native, offsets=OFFSETS, corridor=CORRIDOR_HALF_WIDTH_KM, band=(4, 14) if short else (5, 18),
                         min_relief=50, width_heights=WIDTH_HEIGHTS_M, relief_status="insufficient_passage_relief")


def prepare_corridor(feature, half_width_km=CORRIDOR_HALF_WIDTH_KM):
    lon, lat = feature["locator"]
    local = CRS.from_proj4(f"+proj=laea +lon_0={lon} +lat_0={lat} +datum=WGS84 +units=m")
    forward = Transformer.from_crs("EPSG:4326", local, always_xy=True)
    reverse = Transformer.from_crs(local, "EPSG:4326", always_xy=True)
    lines = [transform(line, forward.transform, interleaved=False) for line in line_parts(feature)]
    corridor = union_all(lines).buffer(half_width_km * 1000)
    plan = prepare_projected_outline(corridor, forward, reverse, minimum_step_km=.25)
    plan["ends_m"] = [lines[0].coords[0], lines[-1].coords[-1]]
    west_m, north_m = plan["origin_m"]
    step_m = plan["spacing_km"] * 1000
    plan["reference_lines"] = [[[round((x - west_m) / step_m, 3), round((north_m - y) / step_m, 3)] for x, y in line.coords]
                               for line in lines]
    return plan


def corridor_ends(plan, depths):
    spacing_m = plan["spacing_km"] * 1000
    west_m, north_m = plan["origin_m"]
    rows, cols = plan["positions"]
    x = west_m + (cols + .5) * spacing_m
    y = north_m - (rows + .5) * spacing_m
    ends, counts = [], []
    for east, north in plan["ends_m"]:
        inside = (np.hypot(x - east, y - north) <= CORRIDOR_HALF_WIDTH_KM * 1000) & (depths[rows, cols] > 0)
        indices = np.flatnonzero(inside)
        ends.append([(int(rows[i]), int(cols[i])) for i in indices])
        counts.append(len({plan["cells"][i] for i in indices}))
    return ends, counts


def describe_corridor(feature, plan, native, *, band_edges=None):
    corridor = {**feature, "outline_area_km2": plan["area_km2"]}
    stats, depth_map = describe_gap(corridor, plan, native, band_edges=band_edges, find_ends=corridor_ends)
    stats["corridor_half_width_km"] = CORRIDOR_HALF_WIDTH_KM
    stats["corridor_area_km2"] = round(plan["area_km2"], 4)
    depth_map["reference_lines"] = plan["reference_lines"]
    return stats, depth_map


if __name__ == "__main__":
    main("Passage", measure=measure, offsets=OFFSETS, spacing_km=4, annotate_part=add_grades,
         plan_line_area=prepare_corridor, summarize_outline=describe_corridor,
         profile_limit="No cut resolved a local passage floor at least 50 m deeper than both sampled flanks.")
