"""Measure depression floors along mapped lines and within the named outlines."""

from base64 import b64decode, b64encode
import numpy as np

from build_basins_v1 import NO_DEPTH, OUTSIDE, connected_patches, describe, patch_boundary_depths, patch_dimensions
from seafloor_line_outlines import main, measure_floor


OFFSETS = np.arange(-20, 20.25, .25)
HEIGHTS_M = (25, 50, 100)
BAND_EDGES_M = (0, 100, 200, 300, 400, 500, 600, 700, 800, 900, *range(1000, 8000, 100), 8000, 10000, 12000)


def measure(plan, native, short):
    return measure_floor(plan, native, offsets=OFFSETS, corridor=2 if short else 4, band=(3, 10) if short else (5, 14),
                         min_relief=25, width_heights=HEIGHTS_M, relief_status="insufficient_hole_relief")


def describe_hole(feature, plan, native, *, band_edges=None, heights=HEIGHTS_M):
    statistics, depth_map = describe(feature, plan, native, band_edges=band_edges, shallow_witness=True)
    if "limit" in statistics:
        return statistics, depth_map
    depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(plan["shape"])
    deepest = statistics["deepest_sample"]
    col, row = deepest["map_cell"]
    origin = (row, col)
    addresses = dict(zip(zip(*plan["positions"]), plan["cells"]))
    padded = np.pad(depths, 1, constant_values=OUTSIDE)
    levels, masks = [], {}
    for height in heights:
        level = deepest["depth_m"] - height
        patch = next(group for group in connected_patches((depths >= level) & (depths > 0), min_samples=1) if origin in group)
        boundary = patch_boundary_depths(patch, padded)
        count = len({addresses[position] for position in patch})
        outline_edge, missing_edge = OUTSIDE in boundary, NO_DEPTH in boundary
        closed = count >= 4 and not (outline_edge or missing_edge)
        length, width = patch_dimensions(patch, plan["spacing_km"]) if closed else (None, None)
        area = feature["outline_area_km2"] * len(patch) / statistics["sample_count"]
        levels.append({"height_m": height, "depth_m": level, "sample_count": len(patch), "native_cell_count": count,
                       "touches_outline": outline_edge, "touches_missing_depth": missing_edge, "closed": closed,
                       "area_in_outline_km2": round(area, 2), "length_km": length, "width_km": width})
        mask = np.zeros(depths.shape, dtype=np.uint8)
        mask[tuple(np.asarray(patch).T)] = 1
        masks[str(height)] = b64encode(mask.tobytes()).decode("ascii")
    statistics["floor_levels"] = levels
    depth_map["floor_patches_u8"] = masks
    return statistics, depth_map


if __name__ == "__main__":
    main("Hole", measure=measure, offsets=OFFSETS, spacing_km=12, band_edges=BAND_EDGES_M, summarize_outline=describe_hole,
         profile_limit="No cut resolved a central floor with at least 25 m of relief on both sampled flanks.")
