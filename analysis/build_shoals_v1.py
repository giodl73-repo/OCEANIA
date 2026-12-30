"""Measure the shallow area and show native grid coverage of smaller shoals."""

from base64 import b64decode
from functools import partial

import numpy as np
from shapely import box, coverage_union_all

from build_basins_v1 import NO_DEPTH, OUTSIDE, connected_patches, main, patch_boundary_depths, patch_dimensions, polygon_parts, prepare
from build_reefs_v1 import BAND_EDGES_M, describe_reef


SHALLOW_DEPTHS_M = (10, 20, 50, 100)


def describe_coverage(plan, native):
    # Project the actual 15-arc-second cell edges, with the same origin as the outline map.
    west_m, north_m = plan["origin_m"]
    step_m = plan["spacing_km"] * 1000
    coverage = []
    for row, col in sorted(set(plan["cells"])):
        west, east = (col / 240 - 180, (col + 1) / 240 - 180)
        south, north = (row / 240 - 90, (row + 1) / 240 - 90)
        xs, ys = plan["forward"].transform([west, east, east, west], [south, south, north, north])
        outline = [[round((x - west_m) / step_m, 3), round((north_m - y) / step_m, 3)] for x, y in zip(xs, ys)]
        elevation, tid = native[row, col]
        coverage.append({"native_cell": [row, col], "elevation_m": elevation, "tid": tid, "outline": outline})
    return coverage


def describe_shallow_outline(feature, plan, native, *, shallow_depths, feature_label, band_edges=BAND_EDGES_M,
                             map_patches=False):
    statistics, depth_map = describe_reef(feature, plan, native, band_edges=band_edges, shallow_depths=shallow_depths)
    if "limit" in statistics:
        depth_map["coverage_cells"] = describe_coverage(plan, native)
        return statistics, depth_map
    reported = feature["reported"]["min_depth_m"]
    if reported is not None and reported < shallow_depths[-1] <= statistics["shallowest_sample"]["depth_m"]:
        statistics["shallow_limit"] = f"The GEBCO grid does not resolve the {feature_label} depth reported in the gazetteer within this outline."
    depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(plan["shape"])
    padded = np.pad(depths, 1, constant_values=OUTSIDE)
    addresses = dict(zip(zip(*plan["positions"]), plan["cells"]))
    if map_patches:
        depth_map["shallow_patch_outlines"] = {}
    for level in statistics["shallow_thresholds"]:
        eligible = (depths > 0) & (depths < level["depth_m"])
        patches = [patch for patch in connected_patches(eligible) if len({addresses[cell] for cell in patch}) >= 4]
        level["patch_count"] = len(patches)
        level["largest_patch"] = None
        if not patches:
            continue
        patch = max(patches, key=lambda cells: (len(cells), tuple(-value for value in min(cells))))
        boundary = patch_boundary_depths(patch, padded)
        closed = not boundary.intersection((OUTSIDE, NO_DEPTH))
        length, width = patch_dimensions(patch, plan["spacing_km"]) if closed else (None, None)
        area = plan["area_km2"] * len(patch) / statistics["sample_count"]
        level["largest_patch"] = {"sample_count": len(patch), "area_km2": round(area, 3),
                                  "closed": closed, "length_km": length, "width_km": width}
        if map_patches:
            level["largest_patch"].update(touches_outline=OUTSIDE in boundary, touches_missing_depth=NO_DEPTH in boundary)
            rings = []
            for component in patches:
                footprint = coverage_union_all([box(col, row, col + 1, row + 1) for row, col in component])
                rings.extend(list(ring.coords) for part in polygon_parts(footprint) for ring in (part.exterior, *part.interiors))
            depth_map["shallow_patch_outlines"][str(level["depth_m"])] = rings
    return statistics, depth_map


describe_shoal = partial(describe_shallow_outline, shallow_depths=SHALLOW_DEPTHS_M, feature_label="shoal")


if __name__ == "__main__":
    main("Shoal", extra_terms=("Shoals",), summarize=describe_shoal, band_edges=BAND_EDGES_M,
         plan_outline=partial(prepare, minimum_step_km=.125))
