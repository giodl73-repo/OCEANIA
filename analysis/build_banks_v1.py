"""Measure the extent of shallow seabed inside pinned GEBCO Bank outlines."""

import numpy as np

from build_basins_v1 import main, outline_samples


BAND_EDGES_M = (0, 25, 50, 100, 150, 200, 300, 500, 1000, 2000, 3000, 4000, 6000, 8000, 12000)
SHALLOW_DEPTHS_M = (50, 100, 200)


def describe_bank(feature, plan, native):
    statistics, depth_map, depths, extremes = outline_samples(plan, native)
    if "limit" in statistics:
        return statistics, depth_map
    area_per_position = feature["outline_area_km2"] / statistics["sample_count"]
    bands = np.minimum(np.searchsorted(BAND_EDGES_M, depths, side="right") - 1, len(BAND_EDGES_M) - 2)
    thresholds = []
    for depth in SHALLOW_DEPTHS_M:
        count = int(np.count_nonzero(depths < depth))
        thresholds.append({"depth_m": depth, "count": count, "estimated_area_km2": round(count * area_per_position, 2),
                           "wet_area_pct": round(100 * count / len(depths), 2)})
    statistics.update({"depth_p10_m": int(np.quantile(depths, .1, method="inverted_cdf")),
                       "depth_p50_m": int(np.quantile(depths, .5, method="inverted_cdf")),
                       "depth_p90_m": int(np.quantile(depths, .9, method="inverted_cdf")),
                       "shallowest_sample": extremes["shallowest"], "deepest_sample": extremes["deepest"],
                       "band_counts": np.bincount(bands, minlength=len(BAND_EDGES_M) - 1).tolist(),
                       "shallow_thresholds": thresholds})
    return statistics, depth_map


if __name__ == "__main__":
    main("Bank", summarize=describe_bank, band_edges=BAND_EDGES_M)
