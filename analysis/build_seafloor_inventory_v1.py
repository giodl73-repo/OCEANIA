"""Compile the pinned GEBCO inventory, local terrain and mapped survey coverage."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal, ROUND_CEILING
import hashlib
from io import StringIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from pyproj import CRS, Transformer
from scipy.spatial import cKDTree
from shapely import from_wkt, transform, union_all
from shapely.validation import explain_validity

from build_seafloor_gazetteer_v1 import API, GEBCO, GEOD, ROOT, SOURCE
from build_troughs_v1 import outline_area_km2
from seafloor_dimensions import reported_facts
from seafloor_terrain import join_terrain, local_traces


ARCHIVE = ROOT / "research/source-data/seafloor-gazetteer-v1/inventory.zip"
OUTPUT = ROOT / "almanac/seafloor-inventory.json"
PAGES = tuple(f"page-{number:02}.json" for number in range(1, 28))
CELLS = "native-locator-cells.json"
BASE = "https://data.source.coop/giswqs/gebco-bathymetry/"
GRID_URLS = (BASE + "gebco_2026/gebco_2026.tif", BASE + "gebco_2026_tid/gebco_2026_tid.tif")
COHORTS = ("trench", "trough", "deep", "canyon", "seamount", "hill", "guyot", "knoll", "peak")


def native_index(value, origin, size):
    """At a shared edge use the first cell in ascending GEBCO order."""
    edge = (Decimal(str(value)) - origin) * 240
    return max(0, min(size - 1, int(edge.to_integral_value(rounding=ROUND_CEILING)) - 1))


def native_cell(longitude, latitude):
    return native_index(latitude, -90, 43200), native_index(longitude, -180, 86400)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def snapshot_identity(term, name, longitude, latitude):
    return term, name.strip(), round(float(longitude), 7), round(float(latitude), 7)


def census_rows():
    with ZipFile(SOURCE) as source:
        raw = source.read("approved.csv")
    rows = {}
    for row in csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline="")):
        point = from_wkt(row["Coordinates"])
        key = snapshot_identity(row["Generic Term"], row["Specific Term"], point.x, point.y)
        if key in rows:
            raise ValueError(f"Ambiguous gazetteer census match for {key}")
        rows[key] = row
    return rows, hashlib.sha256(raw).hexdigest()


def api_identity(item):
    return snapshot_identity(item["genericTerm"], item["name"], item["singlePointLongitude"], item["singlePointLatitude"])


def match_inventory(pages):
    census, _ = census_rows()

    items = []
    for number, name in enumerate(PAGES, 1):
        response = json.loads(pages[name])
        if (response["page"], response["totalPages"], response["totalItems"]) != (number, len(PAGES), len(census)):
            raise ValueError(f"Unexpected Gazetteer response on page {number}")
        items.extend(response["items"])
    if (len(items) != len(census) or {api_identity(item) for item in items} != census.keys()
            or len({item["featureId"] for item in items}) != len(census)
            or any(item["approvalState"] != "APPROVED" for item in items)):
        raise ValueError("Gazetteer names, coordinates, status or IDs disagree with the pinned census")
    return items


def naming_evidence(items):
    """Match the credits in the spreadsheet to their API identifiers, without inferring missing years."""
    census, digest = census_rows()
    credits = {"discoverer": {}, "proposer": {}}
    names = {}
    for item in items:
        key = int(item["featureId"])
        row = census.pop(api_identity(item))
        for heading, field in (("Origin of Name", "history"), ("Additional Information", "comments"),
                               ("Year of Proposal", "proposalYear"), ("Year of Discovery", "discoveryYear"),
                               ("Dimension", "dimension"), ("Min Depth", "minDepth"), ("Max Depth", "maxDepth"),
                               ("Total Relief", "totalRelief")):
            if " ".join(row[heading].split()) != " ".join(str(item.get(field, "")).split()):
                raise ValueError(f"Gazetteer {heading} disagrees for {key}")
        meetings = [entry.strip() for entry in item["meetings"]]
        if row["Associated Meeting"].strip() and row["Associated Meeting"].strip() not in meetings:
            raise ValueError(f"Gazetteer meeting does not match the API for {key}")
        entry = {"origin": item.get("history"), "notes": item.get("comments"), "meetings": meetings,
                 "discovery_year": item.get("discoveryYear") or None, "proposal_year": item.get("proposalYear"),
                 "version": item["version"], "updated": item["timeLastUpdated"]}
        if item.get("discoveryYear") == 0:
            entry["discovery_year_zero"] = True
        for role, table in credits.items():
            credit = row[role.title()].strip() or None
            identifier = item.get(role + "Id")
            if bool(credit) != bool(identifier) or table.setdefault(identifier, credit) != credit:
                raise ValueError(f"Ambiguous {role} credit for {key}")
            entry[role] = credit
            entry[role + "_id"] = identifier
        names[key] = entry
    if census:
        raise ValueError("Missing naming evidence for a census record")
    return names, {"archive": SOURCE.name, "file": "approved.csv", "sha256": digest,
                   "citation": "IHO-IOC GEBCO Gazetteer of Undersea Feature Names, www.gebco.net",
                   "url": "https://www.gebco.net/data-products/undersea-feature-names",
                   "counts": {field: sum(bool(n[field]) for n in names.values()) for field in
                              ("origin", "notes", "discoverer", "discovery_year", "proposer", "proposal_year", "meetings")}}


def nearest_locators(registry, count=5):
    """Find nearby records by WGS84 distance between locators, with deterministic ties by ID."""
    lon, lat = np.asarray([r["locator"] for r in registry]).T
    ids = np.asarray([r["id"] for r in registry])
    cartesian = Transformer.from_crs("EPSG:4979", "EPSG:4978", always_xy=True)
    xyz = np.column_stack(cartesian.transform(lon, lat, np.zeros_like(lon)))
    tree = cKDTree(xyz)
    # A straight chord is a lower bound on geodesic distance. Bound the search by actual
    # surface distances to a first set of neighbours, then include every chord within it.
    _, initial = tree.query(xyz, k=count + 1)
    start = np.repeat(np.arange(len(registry)), count + 1)
    _, _, upper = GEOD.inv(lon[start], lat[start], lon[initial.ravel()], lat[initial.ravel()])
    candidates = tree.query_ball_point(xyz, upper.reshape(initial.shape).max(axis=1) + 1)
    for i, group in enumerate(candidates):
        group.remove(i)
        starts = np.full(len(group), i)
        azimuth, _, metres = GEOD.inv(lon[starts], lat[starts], lon[group], lat[group])
        order = np.lexsort((ids[group], metres))[:count]
        registry[i]["nearest"] = [[int(ids[group[j]]), round(float(metres[j])),
                                   round(float(azimuth[j]) % 360, 1) % 360 if metres[j] else None] for j in order]


def parts(geometry):
    if geometry.geom_type == "GeometryCollection":
        for part in geometry.geoms:
            yield from parts(part)
    else:
        yield geometry


def outline_dimensions(outlines, longitude, latitude):
    if not outlines:
        return None, None
    local = CRS.from_proj4(f"+proj=aeqd +lon_0={longitude} +lat_0={latitude} +datum=WGS84 +units=m")
    project = Transformer.from_crs("EPSG:4326", local, always_xy=True).transform
    polygons = [transform(shape, project, interleaved=False) for shape in outlines]
    if any(not shape.is_valid for shape in polygons):
        return None, None
    hull = union_all(polygons).minimum_rotated_rectangle
    if hull.geom_type != "Polygon":
        return None, None
    lengths = np.linalg.norm(np.diff(np.asarray(hull.exterior.coords), axis=0), axis=1)
    longer, shorter = float(max(lengths)), float(min(lengths))
    if longer > 1_000_000:
        return None, None
    return round(longer / 1000, 1), round(shorter / 1000, 1)


def geometry_metrics(item):
    shapes = [part for text in item["geometries"] for part in parts(from_wkt(text))]
    invalid = [shape for shape in shapes if shape.is_empty or not shape.is_valid]
    valid = [shape for shape in shapes if not shape.is_empty and shape.is_valid]
    lines = [shape for shape in valid if shape.geom_type in {"LineString", "MultiLineString"}]
    outlines = [shape for shape in valid if shape.geom_type in {"Polygon", "MultiPolygon"}]
    span, width = outline_dimensions(outlines, float(item["singlePointLongitude"]), float(item["singlePointLatitude"]))
    traces = local_traces(valid, (float(item["singlePointLongitude"]), float(item["singlePointLatitude"])))
    return {"geometry_types": sorted({shape.geom_type for shape in shapes}),
            **({"local_traces": traces} if traces else {}),
            "reference_line_km": round(sum(GEOD.geometry_length(line) for line in lines) / 1000, 1) if lines else None,
            "outline_area_km2": outline_area_km2(outlines), "outline_span_km": span, "outline_width_km": width,
            "geometry_issue": ". ".join(explain_validity(shape) if not shape.is_empty else "Empty geometry"
                                        for shape in invalid) or None}


def profile_coverage():
    """Keep specialist decisions independent of the supplementary and local surveys."""
    primary = json.loads((ROOT / "almanac/seafloor-data.json").read_bytes())
    established = {item["id"]: "trench" for item in primary["trenches"]}
    measured = {primary["profile"]["trench_id"]}
    deferred = {}
    for slug in COHORTS:
        suffix = "trench-profiles" if slug == "trench" else f"{slug}-data"
        dataset = json.loads((ROOT / f"almanac/{suffix}.json").read_bytes())
        established.update({item["id"]: slug for item in dataset.get("features", ())})
        measured.update(profile.get("feature_id", profile.get("trench_id")) for profile in dataset["profiles"].values())
        deferred.update({int(key): value["reason"] for key, value in dataset.get("deferred_profiles", {}).items()})
    ridges = json.loads((ROOT / "almanac/ridge-data.json").read_bytes())["features"]
    established.update({ridge["id"]: "ridge" for ridge in ridges})
    measured.update(ridge["id"] for ridge in ridges if ridge["coverage"].get("supported"))
    deferred.update({ridge["id"]: ridge["profile_limit"] for ridge in ridges if ridge["profile_limit"]})
    for slug in ("basin", "bank", "shoal", "saddle", "caldera", "guyots", "plain", "seamount-province"):
        features = json.loads((ROOT / f"almanac/{slug}-data.json").read_bytes())["features"]
        established.update({feature["id"]: slug for feature in features})
        for feature in features:
            if feature["bathymetry"]:
                if limit := feature["bathymetry"].get("limit"):
                    deferred[feature["id"]] = limit
                else:
                    measured.add(feature["id"])
    fractures = json.loads((ROOT / "almanac/fracture-zone-data.json").read_bytes())["features"]
    established.update({feature["id"]: "fracture-zone" for feature in fractures})
    measured.update(feature["id"] for feature in fractures if feature["coverage"].get("supported"))
    deferred.update({feature["id"]: feature["profile_limit"] for feature in fractures if feature["profile_limit"]})
    for slug in ("valley", "valleys", "rift", "escarpment", "spur", "ridges", "levee", "rise", "seamounts", "terrace", "sea-channel", "channel", "plateau", "abyssal-plain", "reef", "reefs", "banks", "hills", "fan", "hole", "gap", "canyons", "shelf", "slope", "knolls", "seamount-chain", "passage"):
        features = json.loads((ROOT / f"almanac/{slug}-data.json").read_bytes())["features"]
        for feature in features:
            key = feature["id"]
            line = feature["coverage"].get("supported")
            outline = feature["bathymetry"]
            outline_supported = outline and not outline.get("limit")
            if slug == "passage" and outline and not line:
                established[key] = "passage-corridor"
            else:
                established[key] = f"{slug}-outline" if outline and not line else slug
            if line or outline_supported:
                measured.add(key)
            elif limit := feature["profile_limit"] or (outline and outline.get("limit")):
                deferred[key] = limit
    return established, measured, deferred


def join_mapped(registry):
    raw = (ROOT / "almanac/seafloor-mapped-data.json").read_bytes()
    mapped = json.loads(raw)
    expected = {row["id"]: row for row in registry if row["status"] != "profiled"
                and (row["reference_line_km"] is not None or row["outline_area_km2"] is not None)}
    for item in mapped["features"]:
        row = expected.pop(item["id"])
        if (item["type"], item["state_id"], item["outline_area_km2"], item["reference_line_km"]) != (
                row["type"], row["state_id"], row["outline_area_km2"], row["reference_line_km"]):
            raise ValueError(f"Supplementary survey does not match record {row['id']}")
        if item["parts"]:
            supported = item["coverage"].get("supported", 0)
            row["mapped_survey"] = {"kind": "line", "sections": sum(item["coverage"].values()),
                                    "paired_flanks": supported, "limit": item["profile_limit"]}
        else:
            outline = item["bathymetry"]
            row["mapped_survey"] = {"kind": "outline", "wet_native_count": outline["wet_native_count"],
                                    "median_depth_m": outline.get("depth_p50_m"), "limit": outline.get("limit")}
    if expected:
        raise ValueError(f"Missing supplementary geometry surveys for {sorted(expected)}")
    return {"file": "seafloor-mapped-data.json", "sha256": hashlib.sha256(raw).hexdigest(),
            "count": len(mapped["features"]), "archive": mapped["source"]["archive"]}


def build(items, cells, pages):
    sample_rows = json.loads(cells)
    samples = {(row, col): (elevation, tid) for row, col, elevation, tid in sample_rows}
    if len(samples) != len(sample_rows):
        raise ValueError("Native cell archive contains duplicate sample addresses")
    expected = {native_cell(float(item["singlePointLongitude"]), float(item["singlePointLatitude"])) for item in items}
    if set(samples) != expected:
        raise ValueError("Native cell archive does not match every locator in the pinned census")
    established, measured, deferred = profile_coverage()
    names, naming_source = naming_evidence(items)
    registry = []
    for item in items:
        feature_id = int(item["featureId"])
        locator = [float(item["singlePointLongitude"]), float(item["singlePointLatitude"])]
        row, col = native_cell(*locator)
        elevation, tid = samples[(row, col)]
        status = "profiled" if feature_id in measured else ("profile_coverage_gap" if feature_id in deferred else "locator_processed")
        depth = -elevation if elevation is not None and -12000 <= elevation < 0 and tid not in {None, 0} else None
        registry.append({"id": feature_id, "state_id": int(item["featureStateId"]),
                         "name": item["name"].strip(), "type": item["genericTerm"], "naming": names[feature_id],
                         "locator": locator, **geometry_metrics(item),
                         "reported": reported_facts(item),
                         "locator_sample": {"row": row, "column": col, "elevation_m": elevation, "depth_m": depth, "tid": tid},
                         "status": status, "atlas_type": established.get(feature_id), "profile_limit": deferred.get(feature_id)})
    registry.sort(key=lambda item: (item["name"].casefold(), item["type"].casefold(), item["id"]))
    nearest_locators(registry)
    mapped_source = join_mapped(registry)
    for row in registry:
        # status and profile_limit retain the original subtype-specific evidence contract.
        # coverage is the best available survey scope, with local data on every record.
        row["coverage"] = ("specialist" if row["status"] == "profiled" else
                           "mapped" if "mapped_survey" in row and not row["mapped_survey"]["limit"] else "local")
    terrain_source = join_terrain(registry)
    page_receipts = [{"file": name, "url": f"{API}/feature?approvalState=APPROVED&itemsPerPage=200&page={number}",
                      "sha256": hashlib.sha256(pages[name]).hexdigest()}
                     for number, name in enumerate(PAGES, 1)]
    return {"schema": "osw.seafloor-inventory.v1", "snapshot_date": "2026-12-27", "count": len(registry),
            "types": dict(Counter(item["type"] for item in registry)),
            "statuses": dict(Counter(item["status"] for item in registry)),
            "coverage": dict(Counter(item["coverage"] for item in registry)),
            "reported_dimensions": {"records": sum("sizes" in r["reported"] for r in registry),
                                    "quantities": sum(len(r["reported"].get("sizes", ())) for r in registry),
                                    "depth_checks": dict(Counter(r["reported"].get("depth_check", "incomplete") for r in registry))},
            "sources": {"inventory": page_receipts, "terrain": terrain_source, "mapped": mapped_source,
                        "naming": naming_source, "nearest_fields": ["id", "distance_m", "initial_bearing_deg"],
                        "locator_grid": {"release": "GEBCO_2026", "documentation": GEBCO,
                        "elevation": GRID_URLS[0], "tid": GRID_URLS[1], "archive_file": CELLS,
                        "sha256": hashlib.sha256(cells).hexdigest()}}, "records": registry}


def sample_grid(items, cache):
    cells = {native_cell(float(item["singlePointLongitude"]), float(item["singlePointLatitude"])) for item in items}
    return sample_native_cells(cells, cache)


def sample_native_cells(cells, cache):
    import rasterio
    from rasterio.windows import Window

    environment = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "2",
                   "GDAL_HTTP_TIMEOUT": "25", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif"}
    with rasterio.Env(**environment), rasterio.open(GRID_URLS[0]) as elevation, rasterio.open(GRID_URLS[1]) as tid:
        for raster in (elevation, tid):
            if (raster.shape != (43200, 86400) or raster.crs.to_epsg() != 4326
                    or not np.allclose(tuple(raster.transform)[:6], (1/240, 0, -180, 0, -1/240, 90), rtol=0, atol=1e-10)):
                raise ValueError("Unexpected GEBCO COG registration")
        block_height, block_width = elevation.block_shapes[0]
    blocks = defaultdict(list)
    for row, col in sorted(cells):
        blocks[((43199 - row) // block_height, col // block_width)].append((row, col))
    tiles = cache / "geotiff-blocks"
    tiles.mkdir(exist_ok=True)

    def read(group):
        values = []
        with rasterio.Env(**environment), rasterio.open(GRID_URLS[0]) as elevation, rasterio.open(GRID_URLS[1]) as tid:
            for (block_row, block_col), points in group:
                file = tiles / f"{block_row}-{block_col}.json"
                if file.exists():
                    rows = json.loads(file.read_bytes())
                    if [tuple(row[:2]) for row in rows] == points:
                        values.extend(rows)
                        continue
                top, left = block_row * block_height, block_col * block_width
                window = Window(left, top, min(block_width, 86400 - left), min(block_height, 43200 - top))
                elev_values, tid_values = (raster.read(1, window=window, masked=True) for raster in (elevation, tid))
                rows = []
                for row, col in points:
                    address = 43199 - row - top, col - left
                    depths = [None if np.ma.is_masked(values[address]) else int(values[address]) for values in (elev_values, tid_values)]
                    rows.append([row, col, *depths])
                file.write_bytes(encoded(rows))
                values.extend(rows)
        return values

    complete = sorted(blocks.items())
    workers = 8
    print(f"Reading {len(cells)} native cells across {len(complete)} COG blocks", flush=True)
    with ThreadPoolExecutor(workers) as pool:
        results = [row for batch in pool.map(read, (complete[index::workers] for index in range(workers))) for row in batch]
    return encoded(sorted(results))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--acquire", type=Path, help="Directory containing the 27 pinned API pages and cache for grid samples")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check and args.acquire:
        parser.error("Use acquisition or offline verification")
    if args.acquire:
        pages = {name: (args.acquire / name).read_bytes() for name in PAGES}
        items = match_inventory(pages)
        cells = sample_grid(items, args.acquire)
        output = encoded(build(items, cells, pages))
        with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for name, raw in {**pages, CELLS: cells}.items():
                archive.writestr(name, raw)
    else:
        with ZipFile(ARCHIVE) as archive:
            pages = {name: archive.read(name) for name in PAGES}
            cells = archive.read(CELLS)
        output = encoded(build(match_inventory(pages), cells, pages))
    if args.check:
        if output != OUTPUT.read_bytes():
            raise SystemExit("Seafloor inventory disagrees with the archived evidence")
    else:
        OUTPUT.write_bytes(output)
    stats = json.loads(output)
    print(f"Verified {stats['count']} approved records across {len(stats['types'])} terms. "
          f"{stats['sources']['terrain']['count']} terrain maps. Best survey scope: {stats['coverage']}")


if __name__ == "__main__":
    main()
