"""Build the approved GEBCO type census, trench register, and one native-grid cut."""

from argparse import ArgumentParser
from collections import Counter
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile

import numpy as np
from pyproj import Geod
from shapely import from_wkt, to_geojson

from acquire_longhurst_2007_gebco_depths import parse_ascii_grid


ROOT = Path(__file__).resolve().parents[1]
API = "https://www.ngdc.noaa.gov/gazetteer/api/v1"
OUTPUT = ROOT / "almanac/seafloor-data.json"
SOURCE = ROOT / "research/source-data/seafloor-gazetteer-v1/snapshot.zip"
SOURCE_FILES = ("approved.csv", "trenches.json", "elevation.ascii", "tid.ascii")
GEOD = Geod(ellps="WGS84")
LAT_START, LAT_END = 30434, 30480
LON_START, LON_END = 77496, 77736
GRID_SHAPE = LAT_END - LAT_START + 1, LON_END - LON_START + 1
START = (142.95, 36.97)
END = (143.85, 36.84)
WIDTH_DEPTHS_M = (7000, 7500)
IODP = "https://publications.iodp.org/proceedings/386/104/386_104.html"
GEBCO = "https://www.gebco.net/data-products-gridded-bathymetry-data/gebco2026-grid"
DAP = "https://dap.ceda.ac.uk/thredds/dodsC/bodc/gebco/global/gebco_2026/"


def grid_url(variable, path):
    lat_slice = f"[{LAT_START}:1:{LAT_END}]"
    lon_slice = f"[{LON_START}:1:{LON_END}]"
    selection = f"{variable}{lat_slice}{lon_slice},lat{lat_slice},lon{lon_slice}"
    return f"{DAP}{path}.ascii?{quote(selection, safe=',:')}"


def coordinates(longitude, latitude):
    if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError(f"Invalid source coordinate {(longitude, latitude)}")
    return [longitude, latitude]


def build_trench(item):
    feature_id = int(item["featureId"])
    shapes = [from_wkt(wkt) for wkt in item["geometries"]]
    if any(shape.is_empty or not shape.is_valid or shape.geom_type not in {
        "LineString", "MultiLineString", "Polygon", "MultiPolygon"
    } for shape in shapes):
        raise ValueError(f"Unexpected geometry for trench {feature_id}")
    lines = [shape for shape in shapes if shape.geom_type in {"LineString", "MultiLineString"}]
    return {
        "id": feature_id,
        "state_id": int(item["featureStateId"]),
        "name": f"{item['name'].strip()} Trench",
        "locator": coordinates(item["singlePointLongitude"], item["singlePointLatitude"]),
        "geometry": [json.loads(to_geojson(shape)) for shape in shapes],
        "reference_line_km": round(sum(GEOD.geometry_length(line) for line in lines) / 1000, 1) if lines else None,
        "reported": {field: item.get(key) for field, key in {
            "min_depth_m": "minDepth", "max_depth_m": "maxDepth", "relief_m": "totalRelief", "dimensions": "dimension"
        }.items()},
        "source_url": f"{API}/feature/{feature_id}",
    }


def width_at_depth(stations, reference_station, threshold, *, summit=False):
    inward = -1 if summit else 1
    if inward * (stations[reference_station][5] - threshold) < 0:
        return None
    edges = []
    for direction in (-1, 1):
        inner = reference_station
        while 0 <= (outer := inner + direction) < len(stations):
            inner_distance, inner_depth = stations[inner][0], stations[inner][5]
            outer_distance, outer_depth = stations[outer][0], stations[outer][5]
            if outer_depth is None:
                return None
            if inward * (outer_depth - threshold) < 0:
                fraction = (threshold - inner_depth) / (outer_depth - inner_depth)
                edges.append(inner_distance + fraction * (outer_distance - inner_distance))
                break
            inner = outer
        else:
            return None
    return {"depth_m": threshold, "west_km": round(edges[0], 3), "east_km": round(edges[1], 3),
            "width_km": round(edges[1] - edges[0], 2)}


def flank_relief(stations, valid_cell_indices, floor, flank_band_km=(14, 37)):
    distance, _, _, _, _, depth, *_ = stations[floor]
    bands = []
    for direction in (-1, 1):
        band = [stations[index][5] for index in valid_cell_indices
                if flank_band_km[0] <= (stations[index][0] - distance) * direction <= flank_band_km[1]]
        bands.append(round(float(depth - np.median(band))) if len(band) >= 10 else None)
    return bands


def build_profile(elevation_bytes, tid_bytes):
    elevation, lats, lons = parse_ascii_grid(elevation_bytes, "elevation", *GRID_SHAPE)
    tid, tid_lats, tid_lons = parse_ascii_grid(tid_bytes, "tid", *GRID_SHAPE)
    expected_lats = -90 + (np.arange(LAT_START, LAT_END + 1) + .5) / 240
    expected_lons = -180 + (np.arange(LON_START, LON_END + 1) + .5) / 240
    if not (np.array_equal(lats, tid_lats) and np.array_equal(lons, tid_lons)
            and np.allclose(lats, expected_lats, rtol=0, atol=1e-10)
            and np.allclose(lons, expected_lons, rtol=0, atol=1e-10)):
        raise ValueError("GEBCO elevation and TID registration failed")

    azimuth, _, distance = GEOD.inv(*START, *END)
    stations = []
    for along_m in np.linspace(0, distance, math.ceil(distance / 250) + 1):
        lon, lat, _ = GEOD.fwd(*START, azimuth, along_m)
        row = int(np.abs(lats - lat).argmin())
        column = int(np.abs(lons - lon).argmin())
        if row in {0, len(lats) - 1} or column in {0, len(lons) - 1}:
            raise ValueError("Profile reached the edge of the pinned window")
        value, code = int(elevation[row, column]), int(tid[row, column])
        depth = -value if -12000 <= value < 0 and code != 0 else None
        stations.append([round(along_m / 1000, 4), round(lon, 8), round(lat, 8), LAT_START + row,
                         LON_START + column, depth, code if 0 <= code <= 255 else None, value])

    cells = {}
    for station, sample in enumerate(stations):
        if sample[5] is not None:
            cells.setdefault(tuple(sample[3:5]), station)
    deepest = max(stations[index][5] for index in cells.values())
    deepest_stations = [index for index in cells.values() if stations[index][5] == deepest]
    relief = {label: deepest - stations[index][5] if stations[index][5] is not None else None
              for label, index in (("west", 0), ("east", -1))}
    widths = [measure for threshold in WIDTH_DEPTHS_M
              if (measure := width_at_depth(stations, deepest_stations[0], threshold)) is not None]
    for height in (250, 500):
        if (width := width_at_depth(stations, deepest_stations[0], deepest - height)) is not None:
            width["height_above_floor_m"] = height
            widths.append(width)
    return {
        "id": "japan-trench-s2-v1", "trench_id": 1463, "start": START, "end": END,
        "selection": "West to east across the mapped trend near the Expedition 386 Basin S2 drill sites. The endpoints bracket the regional trough and are fixed reference points for the two relief measurements.",
        "sample_columns": ["distance_km", "longitude", "latitude", "global_row", "global_column", "depth_m", "tid", "elevation_m"],
        "stations": stations, "valid_cell_count": len(cells), "deepest_m": deepest,
        "deepest_stations": deepest_stations, "floor_station": deepest_stations[0], "floor_m": deepest,
        "flank_relief_m": flank_relief(stations, cells.values(), deepest_stations[0]), "endpoint_relief_m": relief,
        "threshold_widths": widths,
        "source_url": GEBCO,
        "site_reference": {
            "url": IODP, "section": "Hydroacoustics, Site survey", "water_depth_m": {"M0092A and B": 7702,
                                "M0092C and D": 7700, "M0095A and B": 7697},
            "basin_floor_width_m": {"North of the sites": 2580, "Near M0092": 1450, "At M0095": 1870},
        },
    }


def build(census_bytes, trench_bytes, elevation_bytes, tid_bytes):
    rows = list(csv.DictReader(io.StringIO(census_bytes.decode("utf-8-sig"), newline="")))
    if not rows or any(row["Status"] != "APPROVED" for row in rows):
        raise ValueError("Expected an approved gazetteer export")
    counts = Counter(row["Generic Term"] for row in rows)
    inventory = json.loads(trench_bytes)
    items = inventory["items"]
    if (inventory["totalPages"] != 1 or len(items) != inventory["totalItems"] or len(items) != counts["Trench"]
            or any((item["genericTerm"], item["approvalState"]) != ("Trench", "APPROVED") for item in items)
            or len({item["featureId"] for item in items}) != len(items)
            or Counter(item["name"].strip() for item in items) != Counter(row["Specific Term"].strip()
                       for row in rows if row["Generic Term"] == "Trench")):
        raise ValueError("Trench records disagree with the census export")
    trenches = sorted((build_trench(item) for item in items), key=lambda item: item["name"].casefold())
    profile = build_profile(elevation_bytes, tid_bytes)
    if not any(item["id"] == profile["trench_id"] and item["name"] == "Japan Trench" for item in trenches):
        raise ValueError("Japan Trench feature identity changed")
    return {
        "schema": "osw.seafloor-gazetteer.v1",
        "snapshot_date": "2026-12-27",
        "citation": "IHO-IOC GEBCO Gazetteer of Undersea Feature Names, www.gebco.net",
        "count": len(rows),
        "types": [{"name": name, "count": count} for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))],
        "trenches": trenches, "profile": profile,
        "sources": {key: {"url": url, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
                    for key, url, payload in (
            ("census", f"{API}/feature-export?format=csv&approvalState=APPROVED", census_bytes),
            ("trenches", f"{API}/feature?genericTermEq=Trench&approvalState=APPROVED&itemsPerPage=100", trench_bytes),
            ("elevation", grid_url("elevation", "ice_surface_elevation/netcdf/GEBCO_2026.nc"), elevation_bytes),
            ("tid", grid_url("tid", "type_identifier_grid/netcdf/gebco_2026_tid.nc"), tid_bytes),
        )},
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare with the working atlas artifact")
    args = parser.parse_args()
    with ZipFile(SOURCE) as archive:
        evidence = build(*(archive.read(name) for name in SOURCE_FILES))
    payload = (json.dumps(evidence, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    if args.check:
        if OUTPUT.read_bytes() != payload:
            raise SystemExit(f"Source inputs or generated evidence changed: {OUTPUT}")
    else:
        OUTPUT.write_bytes(payload)


if __name__ == "__main__":
    main()
