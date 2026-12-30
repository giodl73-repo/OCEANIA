"""Compare the submitted outlines for pairs sharing a measured terrain cell."""

import csv
import json
from collections import Counter
from zipfile import ZipFile

from pyproj import CRS, Transformer
from shapely import from_wkt, intersects_xy
from shapely.geometry import Point, Polygon
from shapely.ops import transform, unary_union

from build_seafloor_inventory_v1 import ARCHIVE, GEOD, OUTPUT, PAGES, ROOT, match_inventory, parts
from seafloor_terrain import OUTPUT as TERRAIN_DIR, read_terrain

DESTINATION = ROOT / "research/source-data/seafloor-gazetteer-v1/shared-extrema-outline-review.csv"
OUTLINE_FIELDS = ("sampled_wet_cells", "shallowest_sample_m", "shallowest_sample_longitude",
                  "shallowest_sample_latitude", "shallowest_sample_tid", "shallowest_sample_tie_count",
                  "deepest_sample_m", "deepest_sample_longitude", "deepest_sample_latitude",
                  "deepest_sample_tid", "deepest_sample_tie_count",
                  "direct_source_wet_cells", "direct_source_shallowest_m", "direct_source_deepest_m")


def cell_centre(row, column):
    return -180 + (column + .5) / 240, -90 + (row + .5) / 240


def describe_depth(samples, depth):
    matching = [native for native, (sample_depth, _) in samples.items() if sample_depth == depth]
    native = min(matching)
    longitude, latitude = cell_centre(*divmod(int(native), 86400))
    return depth, round(longitude, 7), round(latitude, 7), samples[native][1], len(matching)


def relation(first, second):
    if first.is_empty or second.is_empty:
        return "missing outline"
    if first.covers(second) or second.covers(first):
        return "nested"
    if first.intersection(second).area > 0:
        return "overlapping"
    if first.intersects(second):
        return "touching"
    return "disjoint"


def compare_pairs():
    data = json.loads(OUTPUT.read_bytes())
    records = {r["id"]: r for r in data["records"] if "shared_extremum_cell" in r["terrain"]}
    with ZipFile(ARCHIVE) as archive:
        items = match_inventory({name: archive.read(name) for name in PAGES})
    outlines, lines = {}, {}
    for item in items:
        fid = int(item["featureId"])
        if fid in records:
            shapes = [part for wkt in item["geometries"] for part in parts(from_wkt(wkt))]
            outlines[fid] = unary_union([s for s in shapes if s.is_valid and s.geom_type in {"Polygon", "MultiPolygon"}])
            lines[fid] = unary_union([s for s in shapes if s.is_valid and s.geom_type in {"LineString", "MultiLineString"}])

    # Use distinct submerged native cells with centres covered by the submitted polygon.
    inside = {}
    shared_codes = {}
    manifest = json.loads((TERRAIN_DIR / "manifest.json").read_bytes())
    for fid, _, cells, elevation, tid, bed in read_terrain(manifest):
        if fid not in records:
            continue
        row, column = records[fid]["terrain"]["shared_extremum_cell"]["native_cell"]
        codes = set(tid[cells == row * 86400 + column])
        if len(codes) != 1:
            raise ValueError(f"Expected one GEBCO source code for shared cell at feature {fid}, got {codes}")
        shared_codes[fid] = int(codes.pop())
        if outlines[fid].is_empty or bed is not None:
            continue
        wet = elevation < 0
        rows, columns = divmod(cells[wet], 86400)
        covered = intersects_xy(outlines[fid], *cell_centre(rows, columns))
        samples = dict(zip(cells[wet][covered], zip(-elevation[wet][covered], tid[wet][covered], strict=True), strict=True))
        if not samples:
            inside[fid] = (0, *(None,) * (len(OUTLINE_FIELDS) - 4), 0, None, None)
            continue
        depths = [depth for depth, _ in samples.values()]
        # Match the terrain summary's direct-source TID range.
        direct_depths = [depth for depth, code in samples.values() if 10 <= code <= 17]
        inside[fid] = (len(samples), *describe_depth(samples, min(depths)), *describe_depth(samples, max(depths)),
                       len(direct_depths), min(direct_depths, default=None), max(direct_depths, default=None))

    for first_id, r in sorted(records.items()):
        shared = r["terrain"]["shared_extremum_cell"]
        for second_id in shared["other_extrema"]:
            if second_id <= first_id:
                continue
            other = records[second_id]
            if shared_codes[first_id] != shared_codes[second_id]:
                raise ValueError(f"GEBCO source codes disagree for shared cell at features {first_id} and {second_id}")
            row, col = shared["native_cell"]
            cell = Point(*cell_centre(row, col))
            first, second = outlines[first_id], outlines[second_id]
            projected = CRS.from_proj4(f"+proj=aeqd +lat_0={cell.y} +lon_0={cell.x} +datum=WGS84")
            project = Transformer.from_crs("EPSG:4326", projected, always_xy=True).transform
            distances = [None if lines[fid].is_empty else round(transform(project, lines[fid]).distance(Point(0, 0)) / 1000, 3)
                         for fid in (first_id, second_id)]
            locator_distances = [
                round(GEOD.inv(cell.x, cell.y, *record["locator"])[2] / 1000, 3)
                for record in (r, other)
            ]
            outline_samples = [inside.get(fid, (None,) * len(OUTLINE_FIELDS)) for fid in (first_id, second_id)]
            yield {
                "first_id": first_id, "first_name": r["name"], "first_term": r["type"],
                "second_id": second_id, "second_name": other["name"], "second_term": other["type"],
                "native_row": row, "native_column": col,
                "cell_longitude": round(cell.x, 7), "cell_latitude": round(cell.y, 7),
                "grid_depth_m": r["terrain"]["extremum"]["depth_m"],
                "outline_relationship": relation(first, second),
                "cell_in_first_outline": None if first.is_empty else first.covers(cell),
                "cell_in_second_outline": None if second.is_empty else second.covers(cell),
                "cell_to_first_reference_line_km": distances[0],
                "cell_to_second_reference_line_km": distances[1],
                "cell_to_first_locator_km": locator_distances[0],
                "cell_to_second_locator_km": locator_distances[1],
                **{f"{side}_outline_{field}": sample[index]
                   for index, field in enumerate(OUTLINE_FIELDS)
                   for side, sample in zip(("first", "second"), outline_samples, strict=True)},
                "shared_cell_tid": shared_codes[first_id],
            }


if __name__ == "__main__":
    rows = list(compare_pairs())
    actual = Counter(row["outline_relationship"] for row in rows)
    assert actual == {"missing outline": 17, "nested": 1, "overlapping": 2, "touching": 1, "disjoint": 2}, actual
    urahara = next(r for r in rows if (r["first_id"], r["second_id"]) == (6007, 6067))
    # Chart proposal SCUFN24, Urahara, page 1. Final 3,100 m outline was requested separately.
    vertices = [(47, 38), (48.5, 40), (51.5, 40), (54, 39), (55.5, 37),
                (55, 34), (48.5, 33), (47.5, 35)]
    proposal = Polygon([(131 + lon / 60, 28 + lat / 60) for lon, lat in vertices])
    cell = Point(*cell_centre(urahara["native_row"], urahara["native_column"]))
    assert proposal.covers(cell) and urahara["cell_in_second_outline"] is True
    assert round(GEOD.inv(cell.x, cell.y, 131 + 49.7 / 60, 28 + 37.6 / 60)[2]) == 734
    with DESTINATION.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Verified and exported {len(rows)} shared-cell pairs")
