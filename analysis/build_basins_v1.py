"""Measure depth distributions across the pinned GEBCO Basin outlines."""

from argparse import ArgumentParser
from base64 import b64decode, b64encode
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from pyproj import CRS, Transformer
from shapely import intersects_xy, union_all
from shapely.geometry import Polygon, box, shape

from build_seafloor_gazetteer_v1 import GEBCO, GEOD, ROOT
from build_seafloor_inventory_v1 import (
    ARCHIVE as INVENTORY, GRID_URLS, PAGES, encoded, match_inventory, native_cell, sample_native_cells,
)
from build_troughs_v1 import build_feature


ARCHIVE = INVENTORY.with_name("basin-cells.zip")
CELLS = "native-basin-cells.json"
OUTPUT = ROOT / "almanac/basin-data.json"
TARGET_SAMPLES = 4096
MIN_STEP_KM = .5
MIN_WET_SAMPLES = 10
BAND_M = 500
VOLUME_PLANE_M = 3000
OUTSIDE = -2
NO_DEPTH = -1


def polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]
    return list(geometry.geoms)


def project_polygon(polygon, forward):
    def project_ring(ring):
        coords = list(ring.coords)
        expanded = [coords[0][:2]]
        for first, second in zip(coords, coords[1:]):
            lon1, lat1 = first[:2]
            lon2, lat2 = second[:2]
            distance = GEOD.inv(lon1, lat1, lon2, lat2)[2]
            interior = math.ceil(distance / 10_000) - 1
            if interior > 0:
                expanded.extend(GEOD.npts(lon1, lat1, lon2, lat2, interior))
            expanded.append((lon2, lat2))
        return np.column_stack(forward.transform(*np.asarray(expanded).T))

    return Polygon(project_ring(polygon.exterior), [project_ring(ring) for ring in polygon.interiors])


def prepare(feature, *, minimum_step_km=MIN_STEP_KM):
    longitude, latitude = feature["locator"]
    local = CRS.from_proj4(f"+proj=laea +lon_0={longitude} +lat_0={latitude} +datum=WGS84 +units=m")
    forward = Transformer.from_crs("EPSG:4326", local, always_xy=True)
    reverse = Transformer.from_crs(local, "EPSG:4326", always_xy=True)
    projected = [project_polygon(polygon, forward) for geometry in feature["geometry"]
                 if geometry["type"] in {"Polygon", "MultiPolygon"} for polygon in polygon_parts(shape(geometry))]
    outline = union_all(projected)
    area_km2 = outline.area / 1e6
    if (not outline.is_valid or outline.is_empty
            or abs(area_km2 - feature["outline_area_km2"]) > max(.08, area_km2 * 1e-4)):
        raise ValueError(f"Equal-area outline disagrees with the gazetteer area for {feature['name']}")
    return prepare_projected_outline(outline, forward, reverse, minimum_step_km=minimum_step_km)


def prepare_projected_outline(outline, forward, reverse, *, minimum_step_km=MIN_STEP_KM):
    area_km2 = outline.area / 1e6
    spacing = minimum_step_km * math.ceil(math.sqrt(area_km2 / TARGET_SAMPLES) / minimum_step_km) * 1000
    west, south, east, north = outline.bounds
    left, bottom = math.floor(west / spacing), math.floor(south / spacing)
    right, top = math.ceil(east / spacing), math.ceil(north / spacing)
    columns = right - left
    rows = top - bottom
    x = (left + np.arange(columns) + .5) * spacing
    y = (top - np.arange(rows) - .5) * spacing
    yy, xx = np.where(intersects_xy(outline, x[None, :], y[:, None]))
    lons, lats = reverse.transform(x[xx], y[yy])
    cells = [native_cell(lon, lat) for lon, lat in zip(lons, lats)]
    map_outline = []
    for polygon in polygon_parts(outline):
        for ring in (polygon.exterior, *polygon.interiors):
            px, py = np.asarray(ring.coords).T
            map_outline.append(np.round(np.column_stack((px / spacing - left, top - py / spacing)), 3).tolist())
    return {"area_km2": area_km2, "spacing_km": spacing / 1000, "shape": [rows, columns],
            "positions": (yy, xx), "cells": cells, "outline": map_outline,
            "forward": forward, "origin_m": (left * spacing, top * spacing)}


def outline_samples(plan, native):
    samples = plan["cells"]
    yy, xx = plan["positions"]
    raster = np.full(plan["shape"], OUTSIDE, dtype="<i2")
    raster[yy, xx] = NO_DEPTH
    depths = []
    source_counts = Counter()
    extremes = {}
    for row, column, cell in zip(yy, xx, samples):
        elevation, tid = native[cell]
        if elevation is None or not -12000 <= elevation < 0 or tid in (None, 0):
            continue
        depth = -elevation
        raster[row, column] = depth
        depths.append(depth)
        source_counts[tid] += 1
        witnesses = []
        if "deepest" not in extremes or depth > extremes["deepest"]["depth_m"]:
            witnesses.append("deepest")
        if "shallowest" not in extremes or depth < extremes["shallowest"]["depth_m"]:
            witnesses.append("shallowest")
        for name in witnesses:
            lat, lon = cell
            extremes[name] = {"depth_m": depth, "native_cell": list(cell), "tid": tid, "map_cell": [int(column), int(row)],
                              "coordinates": [round(-180 + (lon + .5) / 240, 8), round(-90 + (lat + .5) / 240, 8)]}
    measurement = {"spacing_km": plan["spacing_km"], "sample_count": len(samples), "native_cell_count": len(set(samples)),
                   "wet_count": len(depths), "tid_counts": dict(sorted(source_counts.items()))}
    depth_map = {"shape": plan["shape"], "outline": plan["outline"], "depths_i16le": b64encode(raster.tobytes()).decode("ascii")}
    if len(depths) < MIN_WET_SAMPLES:
        measurement["limit"] = (("The GEBCO 2026 ice-surface grid returned no submerged readings inside this outline."
                                 if not depths else "Too few submerged grid readings inside this outline to summarize depth by area.")
                                if samples else "No equal-area sample centre falls inside this mapped outline.")
    return measurement, depth_map, np.asarray(depths), extremes


def describe(feature, plan, native, *, band_edges=None, shallow_witness=False):
    measurement, depth_map, population, extremes = outline_samples(plan, native)
    if "limit" in measurement:
        return measurement, depth_map
    per_sample_area = feature["outline_area_km2"] / measurement["sample_count"]
    edges = np.arange(0, 12000 + BAND_M, BAND_M) if band_edges is None else band_edges
    count = len(edges) - 1
    indices = np.minimum(np.searchsorted(edges, population, side="right") - 1, count - 1)
    bands = np.bincount(indices, minlength=count)
    measurement.update({"depth_p10_m": int(np.quantile(population, .1, method="inverted_cdf")),
                        "depth_p50_m": int(np.quantile(population, .5, method="inverted_cdf")),
                        "depth_p90_m": int(np.quantile(population, .9, method="inverted_cdf")),
                        "deepest_sample": extremes["deepest"], "band_counts": bands.tolist(),
                        "supported_area_km2": round(len(population) * per_sample_area, 1),
                        "volume_below_3000m_km3": round(float(np.maximum(population - VOLUME_PLANE_M, 0).sum()) * per_sample_area / 1000, 3)})
    if shallow_witness:
        measurement["shallowest_sample"] = extremes["shallowest"]
    return measurement, depth_map


def outline_grades(plan, depth_map, *, minimum_span_km=0):
    depths = np.frombuffer(b64decode(depth_map["depths_i16le"]), dtype="<i2").reshape(depth_map["shape"])
    yy, xx = plan["positions"]
    addresses = {(row, col): cell for row, col, cell in zip(yy, xx, plan["cells"])}
    grades = np.full(depths.shape, np.nan)
    step = max(1, math.ceil(minimum_span_km / (2 * plan["spacing_km"])))
    span_km = 2 * step * plan["spacing_km"]
    for row, col in zip(yy, xx):
        cross = [(row, col), (row - step, col), (row + step, col), (row, col - step), (row, col + step)]
        sources = {addresses.get(position) for position in cross}
        if None in sources or len(sources) != 5 or any(depths[position] <= 0 for position in cross):
            continue
        if step > 1 and (np.any(depths[row - step:row + step + 1, col] <= 0)
                         or np.any(depths[row, col - step:col + step + 1] <= 0)):
            continue
        _, north, south, west, east = (int(depths[position]) for position in cross)
        grades[row, col] = math.degrees(math.atan2(math.hypot(south - north, east - west), span_km * 1000))
    return depths, grades, span_km


def outline_slopes(plan, depth_map, threshold_deg):
    depths, grades, span_km = outline_grades(plan, depth_map)
    mask = np.zeros(depths.shape, dtype=np.uint8)
    valid = np.isfinite(grades)
    mask[valid] = np.where(grades[valid] <= threshold_deg, 1, 2)
    supported = int(np.count_nonzero(mask))
    gentle = int(np.count_nonzero(mask == 1))
    coverage = {"span_km": span_km, "threshold_deg": threshold_deg, "supported_count": supported, "gentle_count": gentle,
                "gentle_pct": round(100 * gentle / supported, 2) if supported else None}
    depth_map["slope_class_u8"] = b64encode(mask.tobytes()).decode("ascii")
    return depths, mask, coverage


def connected_patches(mask, min_samples=4):
    remaining = {tuple(cell) for cell in np.argwhere(mask).tolist()}
    while remaining:
        stack = [remaining.pop()]
        patch = stack.copy()
        while stack:
            row, col = stack.pop()
            for neighbor in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    stack.append(neighbor)
                    patch.append(neighbor)
        if len(patch) >= min_samples:
            yield patch


def patch_boundary_depths(patch, padded_depths):
    neighbors = ((-1, 0), (1, 0), (0, -1), (0, 1))
    return {int(padded_depths[row + dy + 1, col + dx + 1]) for row, col in patch for dy, dx in neighbors}


def patch_dimensions(patch, spacing_km):
    footprint = union_all([box(col, row, col + 1, row + 1) for row, col in patch])
    corners = np.asarray(footprint.minimum_rotated_rectangle.exterior.coords)
    sides = np.linalg.norm(np.diff(corners, axis=0), axis=1) * spacing_km
    return round(float(max(sides)), 2), round(float(min(sides)), 2)


def build(features, plans, raw_cells, pages, *, slug="basin", summarize=describe, band_edges=None):
    rows = json.loads(raw_cells)
    native = {(row, col): (elevation, tid) for row, col, elevation, tid in rows}
    if len(native) != len(rows) or native.keys() != required_cells(plans):
        raise ValueError(f"The archived native cells differ from the {slug} sampling plan")
    records, maps = [], {}
    for feature in features:
        key = feature["id"]
        measurement = None
        if key in plans:
            measurement, maps[str(key)] = summarize(feature, plans[key], native)
        records.append({**feature, "bathymetry": measurement})
    source = {"grid": GEBCO, "elevation": GRID_URLS[0], "tid": GRID_URLS[1], "cell_count": len(native),
              "archive": f"{slug}-cells.zip", "cell_file": f"native-{slug}-cells.json", "cell_sha256": hashlib.sha256(raw_cells).hexdigest(),
              "gazetteer_pages": {name: hashlib.sha256(raw).hexdigest() for name, raw in pages.items()}}
    bands = {"band_m": BAND_M} if band_edges is None else {"band_edges_m": band_edges}
    return encoded({"schema": f"osw.{slug}-gazetteer.v1", **bands, "source": source, "features": records, "maps": maps})


def required_cells(plans):
    return {cell for plan in plans.values() for cell in plan["cells"]}


def main(term="Basin", *, summarize=describe, band_edges=None, extra_terms=(), plan_outline=prepare, plan_line_area=None, slug=None):
    slug = slug or term.lower()
    terms = {term, *extra_terms}
    archive_path = INVENTORY.with_name(f"{slug}-cells.zip")
    cell_file = f"native-{slug}-cells.json"
    output_path = ROOT / f"almanac/{slug}-data.json"
    parser = ArgumentParser(description=f"Measure depth distributions across the pinned GEBCO {term} outlines.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--acquire", type=Path, help="Cache directory for GEBCO native cells")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with ZipFile(INVENTORY) as archive:
        pages = {name: archive.read(name) for name in PAGES}
    features = sorted((build_feature(item) for item in match_inventory(pages) if item["genericTerm"] in terms),
                      key=lambda item: (item["name"].casefold(), item["id"]))
    plans = {feature["id"]: plan_outline(feature) for feature in features if feature["outline_area_km2"] is not None}
    outline_count = len(plans)
    if plan_line_area is not None:
        plans.update({feature["id"]: plan_line_area(feature) for feature in features
                      if feature["id"] not in plans and feature["reference_line_km"] is not None})
    if args.acquire:
        args.acquire.mkdir(parents=True, exist_ok=True)
        raw_cells = sample_native_cells(required_cells(plans), args.acquire)
    else:
        with ZipFile(archive_path) as archive:
            raw_cells = archive.read(cell_file)
    output = build(features, plans, raw_cells, pages, slug=slug, summarize=summarize, band_edges=band_edges)
    if args.check:
        if output != output_path.read_bytes():
            raise SystemExit(f"{term} measurements differ from the archived native cells")
    else:
        if args.acquire:
            with TemporaryDirectory(dir=archive_path.parent) as directory:
                staged = Path(directory) / archive_path.name
                with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
                    archive.writestr(cell_file, raw_cells)
                staged.replace(archive_path)
        output_path.write_bytes(output)
    corridors = f", {len(plans) - outline_count} line corridors" if plan_line_area is not None else ""
    print(f"{len(features)} {term} records, {outline_count} mapped outlines{corridors}")


if __name__ == "__main__":
    main()
