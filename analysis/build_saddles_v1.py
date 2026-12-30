"""Measure paired sections across grid-scale saddle candidates."""

from base64 import b64decode
from functools import partial
from math import ceil, cos, radians, sin
from statistics import median

import numpy as np

from build_basins_v1 import describe, main, prepare
from build_passages_v1 import prepare_corridor
from build_seafloor_gazetteer_v1 import width_at_depth


CORRIDOR_KM = 14
MIN_RELIEF_M = 50
WIDTH_LEVELS_M = (50, 100)
BAND_EDGES_M = (*range(0, 6000, 100), *range(6000, 8000, 250), 8000, 9000, 10000, 12000)


def section_offsets(spacing, intervals):
    distances = [round(i * spacing, 3) for i in range(-intervals, intervals + 1)]
    axes = []
    for bearing in range(12):
        angle = radians(15 * bearing)
        axes.append([(round(-i * cos(angle)), round(i * sin(angle))) for i in range(-intervals, intervals + 1)])
    return distances, axes


def candidates(depths, addresses, distances, axes):
    center = len(distances) // 2
    inner = ceil(.4 * center)
    arms = [slice(None, center - inner + 1), slice(center + inner, None)]
    best = None
    for (row, col), address in addresses.items():
        depth = int(depths[row, col])
        sections = []
        for offsets in axes:
            positions = [(row + dy, col + dx) for dy, dx in offsets]
            if any(position not in addresses for position in positions):
                sections.append(None)
                continue
            medians = []
            for arm in arms:
                distinct = {addresses[position]: int(depths[position]) for position in positions[arm]
                            if addresses[position] != address}
                medians.append(median(distinct.values()) if len(distinct) >= 3 else None)
            sections.append((positions, medians) if None not in medians else None)
        for axis in range(6):
            pair = (sections[axis], sections[axis + 6])
            if None in pair:
                continue
            first, second = pair
            down = [value - depth for value in first[1]]
            up = [depth - value for value in second[1]]
            if min(*down, *up) >= MIN_RELIEF_M:
                dip_axis, rise_axis = axis, axis + 6
            elif max(*down, *up) <= -MIN_RELIEF_M:
                dip_axis, rise_axis = axis + 6, axis
            else:
                continue
            relief = min(abs(value) for value in [*down, *up])
            if best is None or relief > best[0]:
                best = (relief, row, col, dip_axis, rise_axis, sections, distances, inner)
    return best


def saddles(depths, addresses, spacing):
    intervals = sorted({max(5, ceil(radius / spacing)) for radius in (5, 10, 20)}, reverse=True)
    tested = [candidates(depths, addresses, *section_offsets(spacing, interval)) for interval in intervals]
    best = max((candidate for candidate in tested if candidate is not None), key=lambda candidate: candidate[0], default=None)
    if best is None:
        return None
    relief, row, col, dip_axis, rise_axis, sections, distances, inner = best
    center = len(distances) // 2
    depth = int(depths[row, col])
    detail = {"map_cell": [int(col), int(row)], "native_cell": addresses[row, col], "depth_m": depth,
              "minimum_relief_m": relief, "arm_band_km": [distances[center + inner], distances[-1]], "axes": []}
    for axis, deepens in ((dip_axis, True), (rise_axis, False)):
        positions, medians = sections[axis]
        samples = [[offset, int(x), int(y), *addresses[y, x], int(depths[y, x])]
                   for offset, (y, x) in zip(distances, positions)]
        widths = []
        for height in WIDTH_LEVELS_M:
            threshold = depth + height if deepens else depth - height
            if any(abs(value - depth) < height for value in medians):
                continue
            width = width_at_depth(samples, center, threshold, summit=deepens)
            if width is None:
                continue
            distinct = {(r, c) for offset, _, _, r, c, value in samples
                        if width["west_km"] <= offset <= width["east_km"] and (value <= threshold if deepens else value >= threshold)}
            if len(distinct) >= 2:
                widths.append({"offset_m": height, **width})
        detail["axes"].append({"direction": "deepens" if deepens else "shoals", "bearing_deg": axis * 15,
                               "arm_depths_m": medians, "samples": samples, "widths": widths})
    return detail


def describe_saddle(feature, plan, native):
    area = plan["area_km2"]
    statistics, depth_map = describe({**feature, "outline_area_km2": area}, plan, native, band_edges=BAND_EDGES_M)
    statistics["survey_area_km2"] = round(area, 4)
    if "reference_lines" in plan:
        statistics["corridor_half_width_km"] = CORRIDOR_KM
        depth_map["reference_lines"] = plan["reference_lines"]
    if "limit" not in statistics:
        depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(plan["shape"])
        rows, columns = plan["positions"]
        addresses = {(row, col): cell for row, col, cell in zip(rows, columns, plan["cells"]) if depths[row, col] > 0}
        saddle = saddles(depths, addresses, plan["spacing_km"])
        if saddle:
            saddle["tid"] = native[tuple(saddle["native_cell"])][1]
            for axis in saddle["axes"]:
                for sample in axis["samples"]:
                    sample.append(native[tuple(sample[3:5])][1])
            statistics["saddle"] = saddle
        else:
            statistics["saddle_limit"] = "No paired sections resolved at least 50 m of relief on each of the four arms."
    return statistics, depth_map


if __name__ == "__main__":
    main("Saddle", summarize=describe_saddle, band_edges=BAND_EDGES_M,
         plan_outline=partial(prepare, minimum_step_km=.25), plan_line_area=partial(prepare_corridor, half_width_km=CORRIDOR_KM))
