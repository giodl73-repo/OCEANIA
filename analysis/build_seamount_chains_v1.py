"""Survey cross-chain highs, their along-chain spacing, and relief inside chain outlines."""

from functools import partial

from build_hill_groups_v1 import describe_hill_group
from build_seafloor_gazetteer_v1 import width_at_depth
from build_seamount_groups_v1 import OFFSETS, measure as measure_highs
from seafloor_line_outlines import main


ALONG_RELIEF_M = 500
SHOULDER_SEARCH_KM = 160
MIN_SPACING_KM = 30


def measure(plan, native, short):
    station, cut = measure_highs(plan, native, short)
    if station["highs"]:
        high = station["highs"][0]
        row, col, _, tid = cut[high["sample_index"]]
        high["native_cell"] = [row, col]
        high["tid"] = tid
    return station, cut


def shoulder_depths(profile, index):
    distance = profile[index][0]
    sides = []
    for direction in (-1, 1):
        depths = []
        for j in range(index + direction, -1 if direction < 0 else len(profile), direction):
            position, *_, depth = profile[j]
            if depth is None or abs(position - distance) > SHOULDER_SEARCH_KM:
                break
            depths.append(depth)
        sides.append(max(depths) if len(depths) >= 2 else None)
    return sides


def annotate_summits(stations):
    depths = [station["shallowest_depth_m"] if station["status"] == "supported" else None for station in stations]
    profile = [[station["part_distance_km"], None, None, None, None, depth] for station, depth in zip(stations, depths)]
    candidates = []
    for i, station in enumerate(stations):
        station["chain_summit"] = None
        if not 0 < i < len(stations) - 1 or not station["highs"] or None in depths[i - 1:i + 2]:
            continue
        depth = depths[i]
        if depth != station["highs"][0]["depth_m"] or depth > min(depths[i - 1], depths[i + 1]) or depth == max(depths[i - 1], depths[i + 1]):
            continue
        shoulders = shoulder_depths(profile, i)
        if None in shoulders or min(shoulders) - depth < ALONG_RELIEF_M:
            continue
        width = width_at_depth(profile, i, depth + ALONG_RELIEF_M, summit=True)
        distance = station["part_distance_km"]
        if width is not None and width["west_km"] >= distance - SHOULDER_SEARCH_KM and width["east_km"] <= distance + SHOULDER_SEARCH_KM:
            candidates.append((depth, i, shoulders, width))
    accepted = []
    for depth, i, shoulders, width in sorted(candidates):
        station = stations[i]
        distance = station["part_distance_km"]
        if any(abs(distance - other_distance) < MIN_SPACING_KM or (width["west_km"] < right and width["east_km"] > left)
               for _, other_distance, left, right in accepted):
            continue
        high = station["highs"][0]
        station["chain_summit"] = {"depth_m": depth, "sample_index": high["sample_index"], "native_cell": high["native_cell"], "tid": high["tid"],
                                   "along_relief_m": min(shoulders) - depth, "along_width_km": width["width_km"],
                                   "start_km": width["west_km"], "end_km": width["east_km"],
                                   "spacing_from_previous_km": None}
        accepted.append((i, distance, width["west_km"], width["east_km"]))
    ordered = sorted(accepted)
    for (left, before, _, _), (right, after, _, _) in zip(ordered, ordered[1:]):
        if all(value is not None for value in depths[left:right + 1]):
            stations[right]["chain_summit"]["spacing_from_previous_km"] = round(after - before, 2)


if __name__ == "__main__":
    main("Seamount Chain", slug="seamount-chain", measure=measure, offsets=OFFSETS, spacing_km=15,
         profile_limit="No cross-section had ten distinct submerged grid cells within the search corridor.",
         summarize_outline=partial(describe_hill_group, radius_km=10, core_km=3, min_relief_m=500, min_spacing_km=10,
                                   relief_ceilings_m=(250, 500, 1000)), annotate_part=annotate_summits)
