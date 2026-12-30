"""Measure local relief, width, and spacing of highs in the gazetteer's Hills groups."""

from base64 import b64decode, b64encode

import numpy as np

from build_basins_v1 import describe
from build_seamount_groups_v1 import measure as measure_highs
from seafloor_line_outlines import main


OFFSETS = np.arange(-25, 25.5, .5)
HIGH_RELIEF_M = 75
WIDTH_DROPS_M = (25, HIGH_RELIEF_M)
NEIGHBOURHOOD_KM = 2
MIN_NEIGHBOURS = 9
HIGH_CORE_KM = 1
MIN_HIGH_SPACING_KM = 2
RELIEF_CEILINGS_M = (25, 75, 150)
BAND_EDGES_M = (0, 25, 50, 100, 150, 200, 300, 500, 750, *range(1000, 8000, 500), 8000, 10000, 12000)


def measure(plan, native, short):
    return measure_highs(plan, native, short, offsets=OFFSETS, corridor=5 if short else 8,
                         flank_band=(3, 8) if short else (4, 10), min_relief=HIGH_RELIEF_M, width_drops=WIDTH_DROPS_M)


def resolve_outline_highs(candidates, native, spacing, *, min_spacing_km=MIN_HIGH_SPACING_KM):
    highs = []
    nearest, pair = None, None
    for depth, neg_relief, row, col, cell in sorted(candidates):
        distances = [float(np.hypot(col - high["map_cell"][0], row - high["map_cell"][1]) * spacing) for high in highs]
        distance = min(distances, default=None)
        if distance is not None and distance < min_spacing_km:
            continue
        highs.append({"map_cell": [int(col), int(row)], "native_cell": cell, "depth_m": depth,
                      "relief_m": -neg_relief, "tid": native[cell][1]})
        if distance is not None and (nearest is None or distance < nearest):
            pair = [distances.index(distance), len(highs) - 1]
            nearest = distance
    return highs, round(nearest, 2) if nearest is not None else None, pair


def describe_hill_group(feature, plan, native, *, band_edges=None, radius_km=NEIGHBOURHOOD_KM, core_km=HIGH_CORE_KM,
                        min_relief_m=HIGH_RELIEF_M, min_spacing_km=MIN_HIGH_SPACING_KM, relief_ceilings_m=RELIEF_CEILINGS_M):
    statistics, depth_map = describe(feature, plan, native, band_edges=band_edges)
    if "limit" in statistics:
        return statistics, depth_map
    depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(depth_map["shape"])
    yy, xx = plan["positions"]
    addresses = {(row, col): cell for row, col, cell in zip(yy, xx, plan["cells"]) if depths[row, col] > 0}
    spacing = plan["spacing_km"]
    reach = int(radius_km / spacing)
    offsets = [(dy, dx, (dy * dy + dx * dx) * spacing ** 2 <= core_km ** 2)
               for dy in range(-reach, reach + 1) for dx in range(-reach, reach + 1)
               if (dy * dy + dx * dx) * spacing ** 2 <= radius_km ** 2]
    mask = np.zeros(depths.shape, dtype=np.uint8)
    local = []
    candidates = []
    for row, col in addresses:
        neighbourhood = {}
        quadrants = set()
        core, annulus, annulus_quadrants = {}, {}, set()
        for dy, dx, inside_core in offsets:
            position = (row + dy, col + dx)
            cell = addresses.get(position)
            if cell is None:
                continue
            neighbourhood[cell] = depths[position]
            if dy and dx:
                quadrants.add((dy > 0, dx > 0))
                if not inside_core:
                    annulus_quadrants.add((dy > 0, dx > 0))
            (core if inside_core else annulus)[cell] = depths[position]
        if len(neighbourhood) < MIN_NEIGHBOURS or len(quadrants) < 4:
            continue
        shallow, deep = np.quantile(list(neighbourhood.values()), [.1, .9], method="inverted_cdf")
        relief = int(deep - shallow)
        local.append(relief)
        mask[row, col] = np.searchsorted(relief_ceilings_m, relief, side="left") + 1
        depth = int(depths[row, col])
        if len(core) >= 3 and depth == min(core.values()) and len(annulus) >= 8 and len(annulus_quadrants) == 4:
            ring_relief = float(np.median(list(annulus.values())) - depth)
            if ring_relief >= min_relief_m:
                candidates.append((depth, -ring_relief, row, col, addresses[row, col]))
    counts = np.bincount(mask[mask > 0], minlength=len(relief_ceilings_m) + 2)[1:]
    statistics["relief_distribution"] = {"radius_km": radius_km, "sample_count": len(local), "counts": counts.tolist(),
                                         "ceilings_m": relief_ceilings_m,
                                         "median_m": int(np.quantile(local, .5, method="inverted_cdf")) if local else None}
    highs, nearest, pair = resolve_outline_highs(candidates, native, spacing, min_spacing_km=min_spacing_km)
    statistics["resolved_highs"] = highs
    statistics["nearest_high_spacing_km"] = nearest
    statistics["nearest_high_pair"] = pair
    depth_map["relief_band_u8"] = b64encode(mask.tobytes()).decode("ascii")
    return statistics, depth_map


if __name__ == "__main__":
    main("Hills", measure=measure, offsets=OFFSETS, spacing_km=6, band_edges=BAND_EDGES_M,
         profile_limit="No cross-section had ten distinct submerged grid cells within the search corridor.", summarize_outline=describe_hill_group)
