"""Measure the mapped lines and outlines without a supported specialist profile."""

from build_abyssal_plains_v1 import describe_plain
from build_basins_v1 import MIN_WET_SAMPLES, prepare
from build_fracture_zones_v1 import OFFSETS, measure
from build_seafloor_inventory_v1 import profile_coverage
from build_shoals_v1 import describe_coverage
from build_terraces_v1 import BAND_EDGES_M
from build_troughs_v1 import build_feature
from seafloor_line_outlines import main


def mapped_features(items):
    _, measured, _ = profile_coverage()
    for item in items:
        if int(item["featureId"]) in measured or not item["geometries"]:
            continue
        feature = build_feature(item)
        if feature["reference_line_km"] is None and feature["outline_area_km2"] is None:
            continue
        if feature["type"] == "UNKNOWN":
            feature["name"] = item["name"].strip()
        yield feature


def outline_plan(feature):
    area = feature["outline_area_km2"]
    return prepare(feature, minimum_step_km=.05 if area < 4 else .25 if area < 100 else .5)


def describe_mapped(feature, plan, native, *, band_edges):
    # A fine sampling lattice can visit one GEBCO cell many times on a tiny footprint.
    wet = {cell for cell in set(plan["cells"]) if native[cell][0] is not None
           and -12000 <= native[cell][0] < 0 and native[cell][1] not in (None, 0)}
    statistics, depth_map = describe_plain(
        {**feature, "outline_area_km2": plan["area_km2"]}, plan, native, band_edges=band_edges,
        slope_ceilings_deg=(.5, 1, 2, 5), minimum_slope_span_km=1 if plan["area_km2"] < 100 else 4)
    statistics["outline_area_km2"] = round(plan["area_km2"], 4)
    statistics["wet_native_count"] = len(wet)
    if len(wet) < MIN_WET_SAMPLES:
        fields = ("spacing_km", "sample_count", "native_cell_count", "wet_count", "tid_counts",
                  "outline_area_km2", "wet_native_count")
        coverage = {key: statistics[key] for key in fields}
        coverage["limit"] = statistics.get("limit", "Fewer than ten distinct submerged GEBCO cells support this outline.")
        if statistics["native_cell_count"] <= 50:
            depth_map["coverage_cells"] = describe_coverage(plan, native)
        depth_map.pop("slope_band_u8", None)
        return coverage, depth_map
    return statistics, depth_map


if __name__ == "__main__":
    main("supplementary mapped", slug="seafloor-mapped", select_features=mapped_features,
         measure=measure, offsets=OFFSETS, spacing_km=20, band_edges=BAND_EDGES_M,
         profile_limit="No section had ten distinct submerged cells on each side of the mapped line.",
         plan_outline=outline_plan, summarize_outline=describe_mapped)
