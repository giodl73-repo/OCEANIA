"""Measure channel floors and trace-direction floor grades for both gazetteer spellings."""

import numpy as np

from seafloor_line_outlines import main, measure_floor


OFFSETS = np.arange(-20, 20.5, .5)
MIN_RELIEF_M = 25
WIDTH_HEIGHTS_M = (25, 50, 100)
PROFILE_LIMIT = "No cut resolved a local channel floor with at least 25 m of relief on both flanks."


def measure(plan, native, short):
    return measure_floor(plan, native, offsets=OFFSETS, corridor=2 if short else 3,
                         band=(3, 8) if short else (4, 10), min_relief=MIN_RELIEF_M,
                         width_heights=WIDTH_HEIGHTS_M, relief_status="insufficient_channel_relief")


def add_grades(stations, *, depth_key="floor_depth_m", grade_key="floor_grade"):
    for station in stations:
        station[grade_key] = None
    for previous, current in zip(stations, stations[1:]):
        if previous["status"] != "supported" or current["status"] != "supported":
            continue
        distance = round(current["part_distance_km"] - previous["part_distance_km"], 3)
        if distance > 0:
            change = current[depth_key] - previous[depth_key]
            current[grade_key] = {"from_section_index": previous["section_index"], "distance_km": distance,
                                  "depth_change_m": change, "m_per_km": round(change / distance, 2)}


if __name__ == "__main__":
    main("Sea Channel", extra_terms=("Seachannel",), slug="sea-channel", measure=measure, offsets=OFFSETS, spacing_km=10,
         profile_limit=PROFILE_LIMIT, annotate_part=add_grades)
