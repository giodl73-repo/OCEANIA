"""Survey cross-gap floors and find the deepest connected paths inside mapped outlines."""

from base64 import b64decode
from collections import deque
from functools import partial
from heapq import heappop, heappush

import numpy as np
from shapely.geometry import MultiPoint

from build_basins_v1 import describe, prepare
from build_sea_channels_v1 import add_grades
from seafloor_line_outlines import main, measure_floor


OFFSETS = np.arange(-40, 40.5, .5)
WIDTH_HEIGHTS_M = (50, 100, 250)
END_FRACTION = .1
MIN_AXIS_RATIO = 1.25
MIN_END_CELLS = 4


def measure(plan, native, short):
    return measure_floor(plan, native, offsets=OFFSETS, corridor=3 if short else 7, band=(4, 12) if short else (10, 22),
                         min_relief=50, width_heights=WIDTH_HEIGHTS_M, relief_status="insufficient_gap_relief")


def end_bands(plan, depths):
    outline_points = np.asarray([point for ring in plan["outline"] for point in ring])
    box = MultiPoint(outline_points).minimum_rotated_rectangle
    if box.geom_type != "Polygon":
        return None
    first, second = np.diff(np.asarray(box.exterior.coords), axis=0)[:2]
    lengths = np.linalg.norm((first, second), axis=1)
    if max(lengths) < MIN_AXIS_RATIO * min(lengths):
        return None
    axis_index = int(np.argmax(lengths))
    axis = (first, second)[axis_index] / lengths[axis_index]
    if tuple(axis) < (0, 0):
        axis = -axis
    bounds = outline_points @ axis
    start, end = float(min(bounds)), float(max(bounds))
    span = end - start
    bands = (start + END_FRACTION * span, end - END_FRACTION * span)
    ends = [[], []]
    cells = [set(), set()]
    for row, col, address in zip(*plan["positions"], plan["cells"]):
        if depths[row, col] <= 0:
            continue
        along = (col + .5) * axis[0] + (row + .5) * axis[1]
        for i, in_band in enumerate((along <= bands[0], along >= bands[1])):
            if in_band:
                ends[i].append((int(row), int(col)))
                cells[i].add(address)
    return ends, [len(distinct) for distinct in cells]


def neighbors(position, shape):
    row, col = position
    for y, x in ((row - 1, col), (row, col - 1), (row, col + 1), (row + 1, col)):
        if 0 <= y < shape[0] and 0 <= x < shape[1]:
            yield y, x


def passage_depth(depths, start, end):
    best = np.zeros(depths.shape, dtype=np.int32)
    pending = []
    for position in start:
        best[position] = depths[position]
        heappush(pending, (-int(depths[position]), position))
    while pending:
        negative_depth, position = heappop(pending)
        depth = -negative_depth
        if depth < best[position]:
            continue
        if position in end:
            return depth
        for adjacent in neighbors(position, depths.shape):
            candidate = min(depth, int(depths[adjacent]))
            if candidate > best[adjacent]:
                best[adjacent] = candidate
                heappush(pending, (-candidate, adjacent))
    return None


def shortest_path(depths, start, end, depth):
    pending = deque(position for position in start if depths[position] >= depth)
    visited = dict.fromkeys(pending)
    while pending:
        position = pending.popleft()
        if position in end:
            path = [position]
            while visited[path[-1]] is not None:
                path.append(visited[path[-1]])
            return path[::-1]
        for adjacent in neighbors(position, depths.shape):
            if adjacent not in visited and depths[adjacent] >= depth:
                visited[adjacent] = position
                pending.append(adjacent)
    raise ValueError("A path at the resolved passage depth must exist")


def describe_gap(feature, plan, native, *, band_edges=None, find_ends=end_bands):
    statistics, depth_map = describe(feature, plan, native, band_edges=band_edges, shallow_witness=True)
    if "limit" in statistics:
        return statistics, depth_map
    depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(plan["shape"])
    ends = find_ends(plan, depths)
    if ends is None:
        statistics["passage_limit"] = "The outline is too close to square to define an unambiguous long axis."
        return statistics, depth_map
    (start, end), end_counts = ends
    if min(end_counts) < MIN_END_CELLS:
        statistics["passage_limit"] = "At least one end band has fewer than four distinct submerged grid cells."
        return statistics, depth_map
    destination = set(end)
    depth = passage_depth(depths, start, destination)
    if depth is None:
        statistics["passage_limit"] = "Submerged grid cells do not form a connected route between the two end bands."
        return statistics, depth_map
    path = shortest_path(depths, start, destination, depth)
    addresses = dict(zip(zip(*plan["positions"]), plan["cells"]))
    limiting_cell = next(position for position in path if depths[position] == depth)
    native_cell = addresses[limiting_cell]
    statistics["passage"] = {"minimum_depth_m": depth, "length_km": round((len(path) - 1) * plan["spacing_km"], 2),
                             "end_native_counts": end_counts, "limiting_cell": list(native_cell), "tid": native[native_cell][1]}
    depth_map["passage"] = {
        "cells": [[col, row, int(depths[row, col]), *addresses[row, col], native[addresses[row, col]][1]] for row, col in path],
        "limiting_cell": list(reversed(limiting_cell)),
        "end_bands": [[[col, row] for row, col in band] for band in (start, end)],
    }
    return statistics, depth_map


if __name__ == "__main__":
    main("Gap", measure=measure, offsets=OFFSETS, spacing_km=8, summarize_outline=describe_gap, annotate_part=add_grades,
         plan_outline=partial(prepare, minimum_step_km=.25),
         profile_limit="No cut resolved a central floor at least 50 m deeper than both sampled flanks.")
