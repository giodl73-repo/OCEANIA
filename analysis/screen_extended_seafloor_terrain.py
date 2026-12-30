"""Screen unresolved 8 km terrain edge cases at 12 km in the same grids."""

import csv
import json
from collections import defaultdict

import numpy as np

from seafloor_terrain import ROOT, OUTPUT, STEP_KM, MID, local_extremum, read_terrain

DESTINATION = ROOT / "research/source-data/seafloor-gazetteer-v1/local-terrain-12km-screen.csv"


def screen():
    inventory = json.loads((OUTPUT.parent / "seafloor-inventory.json").read_bytes())
    locators = defaultdict(list)
    for record in inventory["records"]:
        sample = record["locator_sample"]
        locators[sample["row"], sample["column"]].append(record["id"])
    candidates = {r["id"]: r for r in inventory["records"] if r["coverage"] == "local"
                  and r["terrain"].get("wider_search_status") == "edge"}
    manifest = json.loads((OUTPUT / "manifest.json").read_bytes())
    for fid, _, addresses, surface, tid, _ in read_terrain(manifest):
        if fid not in candidates:
            continue
        record = candidates[fid]
        valid = (surface < 0) & (surface >= -12000) & (tid > 0) & (tid < 127)
        depth = np.where(valid, -surface, 0).astype(np.int32)
        point = local_extremum(record["type"], depth, addresses, core_km=12)
        row = {"gebco_id": fid, "name": record["name"], "term": record["type"],
               "search_radius_km": 12, "status": point["status"]}
        if point["status"] != "resolved":
            yield row
            continue
        col, y = point["position"]
        high = point["kind"] == "high"
        reported = record["reported"]
        field = "min_depth_m" if high else "max_depth_m"
        reference = reported[field]
        code = int(tid[y, col])
        direct = 10 <= code <= 17
        match = bool(reference and reference > 0
                     and abs(point["depth_m"] - reference) <= max(100, .12 * reference)
                     and reported.get("depth_check") not in {"reversed_depths", "different_relief"})
        native_row, native_col = divmod(int(addresses[y, col]), 86400)
        same_cell = sorted(other for other in locators[native_row, native_col] if other != fid)
        patch = point["patch"] or {}
        paired = next((w for w in point["widths"] if w["offset_m"] == point["plane_m"] and w["ew"] and w["sn"]), None)
        yield {**row, "kind": point["kind"], "depth_m": point["depth_m"],
               "relief_m": point["relief_m"], "locator_offset_km": round(np.hypot(col - MID, y - MID) * STEP_KM, 3),
               "cell_latitude_deg": round(-90 + (native_row + .5) / 240, 8),
               "cell_longitude_deg": round(-180 + (native_col + .5) / 240, 8),
               "tid": code, "direct_source": direct, "reference_field": field, "reported_depth_m": reference,
               "reported_depth_match": match, "other_locators_in_cell": "|".join(map(str, same_cell)),
               "priority_for_attribution": direct and match and not same_cell,
               "any_paired_widths": any(w["ew"] and w["sn"] for w in point["widths"]),
               "contour_offset_m": point["plane_m"], "closed_patch_area_km2": patch.get("area_km2"),
               "closed_patch_volume_km3": patch.get("volume_km3"),
               "ew_contour_width_km": paired["ew"][2] if paired else None,
               "sn_contour_width_km": paired["sn"][2] if paired else None}


if __name__ == "__main__":
    fields = ["gebco_id", "name", "term", "search_radius_km", "status", "kind", "depth_m", "relief_m",
              "locator_offset_km", "cell_latitude_deg", "cell_longitude_deg", "tid", "direct_source",
              "reference_field", "reported_depth_m", "reported_depth_match", "other_locators_in_cell", "priority_for_attribution",
              "any_paired_widths", "contour_offset_m", "closed_patch_area_km2", "closed_patch_volume_km3",
              "ew_contour_width_km", "sn_contour_width_km"]
    with DESTINATION.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(screen())
