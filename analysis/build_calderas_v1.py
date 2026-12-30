"""Map caldera floor patches and measure their closure within the surveyed data."""

from base64 import b64decode, b64encode
from functools import partial
from heapq import heapify, heappop, heappush

import numpy as np

from build_basins_v1 import NO_DEPTH, OUTSIDE, connected_patches, main, patch_dimensions, prepare
from build_gaps_v1 import neighbors, shortest_path
from build_holes_v1 import BAND_EDGES_M, describe_hole


FLOOR_HEIGHTS_M = (25, 50, 100, 250, 500)
MIN_ENCLOSURE_CELLS = 4
MIN_ENCLOSURE_RELIEF_M = 25


def boundary_depths(depths, boundary):
    """Record the deepest connection from each submerged cell to a survey edge."""
    limits = np.zeros_like(depths)
    pending = [(-int(depths[position]), position) for position in boundary]
    for depth, position in pending:
        limits[position] = -depth
    heapify(pending)
    while pending:
        negative_depth, position = heappop(pending)
        depth = -negative_depth
        if depth < limits[position]:
            continue
        for adjacent in neighbors(position, depths.shape):
            candidate = min(depth, int(depths[adjacent]))
            if candidate > limits[adjacent]:
                limits[adjacent] = candidate
                heappush(pending, (-candidate, adjacent))
    return limits


def measure_enclosures(plan, native, depths):
    addresses = dict(zip(zip(*plan["positions"]), plan["cells"]))
    padded = np.pad(depths, 1, constant_values=OUTSIDE)
    sides = (padded[:-2, 1:-1], padded[2:, 1:-1], padded[1:-1, :-2], padded[1:-1, 2:])
    boundary = set(zip(*np.where((depths > 0) & np.logical_or.reduce([side <= 0 for side in sides]))))
    limits = boundary_depths(depths, boundary)
    sample_area = plan["area_km2"] / len(plan["cells"])
    enclosures = []
    for patch in connected_patches(depths > limits, min_samples=MIN_ENCLOSURE_CELLS):
        cells = len({addresses[position] for position in patch})
        if cells < MIN_ENCLOSURE_CELLS:
            continue
        floor = min(patch, key=lambda position: (-int(depths[position]), *position))
        row, col = floor
        floor_depth, depth = int(depths[floor]), int(limits[floor])
        rise = floor_depth - depth
        if rise < MIN_ENCLOSURE_RELIEF_M:
            continue
        path = shortest_path(depths, [floor], boundary, depth)
        limit_row, limit_col = next(position for position in path if depths[position] == depth)
        end_row, end_col = path[-1]
        end_neighbors = {side[end_row, end_col] for side in sides}
        address = addresses[limit_row, limit_col]
        length, width = patch_dimensions(patch, plan["spacing_km"])
        volume = sample_area * sum(int(depths[position]) - depth for position in patch) / 1000
        enclosures.append(({"boundary_depth_m": depth, "height_above_floor_m": rise,
                            "floor": {"map_cell": [col, row], "native_cell": addresses[floor], "depth_m": floor_depth,
                                      "tid": native[addresses[floor]][1]},
                            "limiting_cell": [int(limit_col), int(limit_row)], "limiting_native_cell": address, "tid": native[address][1],
                            "boundary_cell": [int(end_col), int(end_row)], "connects_to_outline": OUTSIDE in end_neighbors,
                            "connects_to_coverage_gap": NO_DEPTH in end_neighbors, "sample_count": len(patch), "native_cell_count": cells,
                            "area_km2": round(sample_area * len(patch), 3), "volume_km3": round(volume, 4),
                            "length_km": length, "width_km": width}, patch))
    enclosures.sort(key=lambda item: (-item[0]["volume_km3"], -item[0]["sample_count"], item[0]["floor"]["map_cell"]))
    labels = np.zeros(depths.shape, dtype="<i2")
    for label, (_, patch) in enumerate(enclosures, 1):
        labels[tuple(np.asarray(patch).T)] = label
    return [metrics for metrics, _ in enclosures], b64encode(labels.tobytes()).decode("ascii")


def describe_caldera(feature, plan, native):
    measured = {**feature, "outline_area_km2": plan["area_km2"]}
    statistics, depth_map = describe_hole(measured, plan, native, band_edges=BAND_EDGES_M, heights=FLOOR_HEIGHTS_M)
    statistics["survey_area_km2"] = round(plan["area_km2"], 4)
    if "limit" not in statistics:
        depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(plan["shape"])
        statistics["enclosures"], labels = measure_enclosures(plan, native, depths)
        if statistics["enclosures"]:
            depth_map["enclosure_labels_i16le"] = labels
    return statistics, depth_map


if __name__ == "__main__":
    main("Caldera", extra_terms=("Calderas",), summarize=describe_caldera, band_edges=BAND_EDGES_M,
         plan_outline=partial(prepare, minimum_step_km=.125))
