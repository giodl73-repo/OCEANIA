"""Acquire bounded GEBCO windows or rebuild the working trench profiles offline."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image
from pyproj import CRS, Transformer
from shapely import intersects_xy, transform, union_all
from shapely.geometry import LineString, shape

from acquire_longhurst_2007_gebco_depths import parse_ascii_grid
from build_seafloor_gazetteer_v1 import DAP, GEBCO, GEOD, OUTPUT as GAZETTEER, ROOT, flank_relief, width_at_depth


ARCHIVE = ROOT / "research/source-data/seafloor-gazetteer-v1/trench-windows.zip"
OUTPUT = ROOT / "almanac/trench-profiles.json"
RELIEF = ROOT / "figures/osw-trench-regional-relief.webp"
AXIS_REFERENCE = ROOT / "research/trench-published-axis-v1.json"
REGIONAL_ADDITIONS = ROOT / "research/seafloor-trench-additions-v1.json"
PATHS = {"elevation": "ice_surface_elevation/netcdf/GEBCO_2026.nc",
         "tid": "type_identifier_grid/netcdf/gebco_2026_tid.nc"}
SAMPLE_COLUMNS = ["distance_km", "longitude", "latitude", "global_row", "global_column", "depth_m", "tid", "elevation_m"]
TILE_WIDTH, TILE_HEIGHT, TILE_COLUMNS = 240, 192, 6
LONGITUDE_CELLS = 86400


class NoProfileFloor(ValueError):
    """The native section has no eligible seabed cell for its floor reference."""

    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status


def continuous_longitudes(values, reference):
    values = np.asarray(values)
    return np.where(values - reference > 180, values - 360,
                    np.where(values - reference < -180, values + 360, values))


@dataclass(frozen=True)
class Window:
    row_start: int
    row_end: int
    col_start: int
    col_end: int
    stride: int = 1

    @classmethod
    def around(cls, coordinates, stride=1):
        lons, lats = np.asarray(coordinates).T
        lons = continuous_longitudes(lons, lons[0])
        south = max(0, math.floor((min(lats) + 90) * 240) - stride)
        north = min(43199, math.ceil((max(lats) + 90) * 240) + stride)
        west = math.floor((min(lons) + 180) * 240) - stride
        east = math.ceil((max(lons) + 180) * 240) + stride
        return cls(south, north, west, east, stride)

    @property
    def axes(self):
        return (np.arange(self.row_start, self.row_end + 1, self.stride),
                np.arange(self.col_start, self.col_end + 1, self.stride))

    def pieces(self):
        if 0 <= self.col_start <= self.col_end < LONGITUDE_CELLS:
            return [(self, 0)]
        _, columns = self.axes
        pieces = []
        for interval in sorted(set(columns // LONGITUDE_CELLS)):
            strip = columns[columns // LONGITUDE_CELLS == interval] - interval * LONGITUDE_CELLS
            piece = Window(self.row_start, self.row_end, int(strip[0]), int(strip[-1]), self.stride)
            pieces.append((piece, int(interval) * 360))
        return pieces

    def url(self, variable):
        lat = f"[{self.row_start}:{self.stride}:{self.row_end}]"
        lon = f"[{self.col_start}:{self.stride}:{self.col_end}]"
        constraint = quote(f"{variable}{lat}{lon},lat{lat},lon{lon}", safe=',:')
        return f"{DAP}{PATHS[variable]}.ascii?{constraint}"

    def read(self, raw, variable):
        rows, columns = self.axes
        grid, lat, lon = parse_ascii_grid(raw, variable, len(rows), len(columns))
        if not (np.allclose(lat, -90 + (rows + .5) / 240, atol=1e-10, rtol=0)
                and np.allclose(lon, -180 + (columns + .5) / 240, atol=1e-10, rtol=0)):
            raise ValueError(f"Unexpected registration for {variable}")
        return grid, lat, lon


def points(origin, bearing, offsets_m):
    distances = np.asarray(offsets_m, dtype=float)
    lons, lats, _ = GEOD.fwd(np.full(distances.shape, origin[0]), np.full(distances.shape, origin[1]),
                             np.full(distances.shape, bearing), distances)
    return np.column_stack((lons, lats))


def sample_indices(coordinates, latitude, longitude):
    rows = np.abs(latitude[:, None] - coordinates[:, 1]).argmin(axis=0)
    lons = continuous_longitudes(coordinates[:, 0], (longitude[0] + longitude[-1]) / 2)
    columns = np.abs(longitude[:, None] - lons).argmin(axis=0)
    if (np.any((rows == 0) | (rows == len(latitude) - 1))
            or np.any((columns == 0) | (columns == len(longitude) - 1))):
        raise ValueError("Sampling would reach the edge of the acquired window")
    return rows, columns


def geometry_normal(trench):
    origin = trench["locator"]
    if not trench["geometry"]:
        return None, "locator and local bathymetry"
    geometry = trench["geometry"][0]
    coords = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        offsets = np.asarray([local_xy(origin, vertex) for vertex in coords[0][:-1]])
        _, _, directions = np.linalg.svd(offsets - offsets.mean(axis=0), full_matrices=False)
        east, north = directions[0]
        return (math.degrees(math.atan2(east, north)) + 90) % 180, "gazetteer outline and local bathymetry"
    parts = [coords] if geometry["type"] == "LineString" else coords
    segments = []
    for part in parts:
        for start, end in zip(part, part[1:]):
            a, b = np.asarray(local_xy(origin, start)), np.asarray(local_xy(origin, end))
            delta = b - a
            length2 = np.dot(delta, delta)
            if length2 == 0:
                continue
            closest = a + delta * np.clip(-np.dot(a, delta) / length2, 0, 1)
            bearing, _, _ = GEOD.inv(*start, *end)
            segments.append((np.linalg.norm(closest), (bearing + 90) % 180))
    return min(segments, key=lambda segment: segment[0])[1], "gazetteer reference-line trend and local bathymetry"


def local_xy(origin, point):
    bearing, _, distance = GEOD.inv(*origin, *point)
    theta = math.radians(bearing)
    return math.sin(theta) * distance, math.cos(theta) * distance


def reconnaissance_window(trench):
    corners = [GEOD.fwd(*trench["locator"], bearing, 133_000)[:2] for bearing in range(0, 360, 15)]
    if max(point[0] for point in corners) - min(point[0] for point in corners) >= 180:
        # The selection samples at most 78 km from the locator. Keep a padded window on its side of the seam.
        corners = [GEOD.fwd(*trench["locator"], bearing, 86_000)[:2] for bearing in range(0, 360, 15)]
    return Window.around(corners, stride=5)


def in_floor_scope(outline, coordinates):
    return (np.ones(len(coordinates), dtype=bool) if outline is None
            else intersects_xy(outline, coordinates[:, 0], coordinates[:, 1]))


def reference_line_scope(feature):
    longitude, latitude = feature["locator"]
    local_crs = CRS.from_proj4(f"+proj=aeqd +lon_0={longitude} +lat_0={latitude} +datum=WGS84 +units=m")
    project = Transformer.from_crs("EPSG:4326", local_crs, always_xy=True).transform
    lines = [shape(geometry) for geometry in feature["geometry"] if geometry["type"] in {"LineString", "MultiLineString"}]
    corridor = transform(union_all(lines), project, interleaved=False).buffer(feature["reference_line_buffer_km"] * 1000)

    def contains(coordinates):
        return intersects_xy(corridor, *project(coordinates[:, 0], coordinates[:, 1]))

    return contains


def choose_section(trench, grid, latitude, longitude, floor_outline=None, reference_scope=None):
    normal, method = geometry_normal(trench)
    choices = [(angle, 0) for angle in range(0, 180, 15)] if normal is None else [
        ((normal + correction) % 180, abs(correction)) for correction in (0, -12, 12, -24, 24)
    ]
    offsets_km = np.arange(-78, 79, 1)
    candidates = []
    for angle, turn in choices:
        line = points(trench["locator"], angle, offsets_km * 1000)
        rows, columns = sample_indices(line, latitude, longitude)
        values = -grid[rows, columns].astype(np.float64)
        values[(values <= 0) | (values > 12000)] = np.nan
        inside = reference_scope(line) if reference_scope is not None else in_floor_scope(floor_outline, line)
        for index in np.flatnonzero((abs(offsets_km) <= 30) & inside & np.isfinite(values)):
            neighbors = slice(index - 3, index + 4)
            if np.nanmax(values[neighbors][inside[neighbors]]) > values[index]:
                continue
            flanks = [values[index - 41:index - 13], values[index + 14:index + 42]]
            if min(np.isfinite(side).sum() for side in flanks) < 6:
                continue
            relief = values[index] - max(np.nanpercentile(side, 20) for side in flanks)
            score = relief - abs(offsets_km[index]) * 6 - turn * 8
            candidates.append((score, values[index], line[index], angle, offsets_km[index], relief))
    if not candidates:
        if floor_outline is not None or trench.get("allow_locator_fallback"):
            bearing = normal if normal is not None else 90
            reason = "gazetteer locator and reference trend" if normal is not None else "east–west cut through the gazetteer locator"
            return trench["locator"], bearing, {"method": reason, "offset_from_locator_km": 0,
                                               "reconnaissance_status": "no eligible candidate; used gazetteer locator"}
        raise ValueError(f"No finite local seabed section for {trench['name']}")
    _, _, center, angle, offset, relief = max(candidates, key=lambda row: (row[0], row[1], -abs(row[4])))
    return center, angle, {"method": method, "offset_from_locator_km": int(abs(offset)),
                           "reconnaissance_flank_contrast_m": round(float(relief))}


def cut_sampling(center, angle, half_length_km=45):
    start, end = points(center, angle, [-half_length_km * 1000, half_length_km * 1000])
    bearing, _, distance = GEOD.inv(*start, *end)
    along = np.linspace(0, distance, math.ceil(round(distance, 6) / 250) + 1)
    return points(start, bearing, along), along


def outline_span(coordinates, outline, floor_distance):
    crossing = LineString(coordinates).intersection(outline)
    parts = crossing.geoms if crossing.geom_type in {"MultiLineString", "GeometryCollection"} else [crossing]
    start = coordinates[0]
    intervals = []
    for part in parts:
        if not part.is_empty and part.geom_type == "LineString":
            a, b = sorted(GEOD.inv(*start, *point)[2] / 1000 for point in (part.coords[0], part.coords[-1]))
            intervals.append((a, b))
    if not intervals:
        return None
    a, b = min(intervals, key=lambda interval: max(interval[0] - floor_distance, floor_distance - interval[1], 0))
    return {"start_km": round(a, 3), "end_km": round(b, 3), "width_km": round(b - a, 2)}


def sample_stations(along, coordinates, window, elevation, tid, latitude, longitude):
    rows, columns = sample_indices(coordinates, latitude, longitude)
    cells = {}
    stations = []
    for index, (distance, (lon, lat), row, column) in enumerate(zip(along, coordinates, rows, columns)):
        raw, code = int(elevation[row, column]), int(tid[row, column])
        depth = -raw if -12000 <= raw < 0 and code != 0 else None
        y, x = window.row_start + int(row), (window.col_start + int(column)) % LONGITUDE_CELLS
        if depth is not None:
            cells.setdefault((y, x), index)
        stations.append([round(float(distance) / 1000, 4), round(float(lon), 8), round(float(lat), 8),
                         y, x, depth, code if 0 <= code <= 255 else None, raw])
    return stations, cells, rows, columns


def make_profile(trench, selection, along, coordinates, window, elevation, tid, latitude, longitude, floor_outline=None,
                 reference_scope=None):
    stations, cells, rows, columns = sample_stations(along, coordinates, window, elevation, tid, latitude, longitude)
    native_lon = continuous_longitudes(longitude[columns], 0)
    native_centres = np.column_stack((native_lon, latitude[rows]))
    inside = reference_scope(native_centres) if reference_scope is not None else in_floor_scope(floor_outline, native_centres)
    central = [index for index in cells.values() if inside[index] and 24 <= stations[index][0] <= 66]
    if not central:
        if floor_outline is not None:
            raise NoProfileFloor("no_outline_floor", "The ice-surface elevation grid provides no qualifying submerged cell inside the gazetteer outline on this cut.")
        if reference_scope is not None:
            distance = trench["reference_line_buffer_km"]
            raise NoProfileFloor("no_reference_line_floor", f"The cut found no qualifying submerged floor cell within {distance} km of the gazetteer line in its central interval.")
        if trench.get("allow_locator_fallback"):
            raise NoProfileFloor("no_local_floor", "The native GEBCO section provides no qualifying submerged floor cell in its central interval.")
        raise ValueError(f"No supported floor cell in the selected central interval for {trench['name']}")
    valid = [stations[index] for index in cells.values()]
    deepest = max(sample[5] for sample in valid)
    ties = [index for index in cells.values() if stations[index][5] == deepest]
    floor = max(central, key=lambda index: (stations[index][5], -abs(stations[index][0] - 45)))
    floor_depth = stations[floor][5]

    widths = []
    unresolved = []
    for height in trench.get("width_heights_m", (250, 500)):
        threshold = floor_depth - height
        width = width_at_depth(stations, floor, threshold) if threshold > 0 else None
        if width is None or width["width_km"] == 0:
            unresolved.append(height)
        else:
            width["start_km"] = width.pop("west_km")
            width["end_km"] = width.pop("east_km")
            width["height_above_floor_m"] = height
            widths.append(width)

    flanks = flank_relief(stations, cells.values(), floor)
    if not widths and all(value is not None and value >= 50 for value in flanks):
        height = min(flanks) // 2
        width = width_at_depth(stations, floor, floor_depth - height)
        if width is not None and width["width_km"] > 0:
            width["start_km"] = width.pop("west_km")
            width["end_km"] = width.pop("east_km")
            width["height_above_floor_m"] = height
            width["rule"] = "half_smaller_flank_relief"
            widths.append(width)
    endpoint_relief = {name: deepest - stations[index][5] if stations[index][5] is not None else None
                       for name, index in (("start", 0), ("end", -1))}
    term = trench.get("type", "Trench").lower()
    bounded = "bounded canyon" if term == "canyon" else "bounded trough"
    status = bounded if not unresolved and all(value is not None and value > 0 for value in flanks) else "local section"
    profile = {"id": f"{term}-{trench['id']}-profile-v1", "trench_id": trench["id"],
               "start": stations[0][1:3], "end": stations[-1][1:3], "selection": selection,
               "valid_cell_count": len(valid), "deepest_m": deepest, "deepest_stations": ties,
               "floor_station": floor, "floor_m": floor_depth, "flank_relief_m": flanks,
               "endpoint_relief_m": endpoint_relief, "threshold_widths": widths, "unresolved_heights_m": unresolved,
               "status": status, "stations": stations}
    if floor_outline is not None:
        profile["outline_span"] = outline_span(coordinates, floor_outline, stations[floor][0])
    return profile


def relief_tile(grid):
    """Use one fixed colour scale and directional relief across the image sheet."""
    colors = np.array([[13, 28, 63], [27, 56, 95], [39, 103, 136], [91, 159, 172], [165, 203, 195],
                       [174, 184, 155], [203, 195, 159], [244, 241, 223]], dtype=float)
    levels = [-11000, -7500, -4800, -2400, -1, 0, 1200, 4000]
    elevation = grid[::-1].astype(float)
    dy, dx = np.gradient(elevation)
    light = np.clip(1 + (dx - dy) / 1850, .70, 1.27)
    rgb = np.stack([np.interp(elevation, levels, band) for band in colors.T], axis=2) * light[:, :, None]
    image = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    return image.resize((TILE_WIDTH, TILE_HEIGHT), Image.Resampling.LANCZOS)


def outline_depth(outline, window, elevation, tid, latitude, longitude):
    inside = intersects_xy(outline, continuous_longitudes(longitude, 0)[None, :], latitude[:, None])
    eligible = inside & (elevation >= -12000) & (elevation < 0) & (tid != 0)
    coverage = {"outline_cell_count": int(inside.sum()), "eligible_cell_count": int(eligible.sum())}
    if not coverage["eligible_cell_count"]:
        return {**coverage, "deepest_m": None}

    deepest = elevation[eligible].min()
    ties = np.flatnonzero(eligible & (elevation == deepest))
    row, column = np.unravel_index(ties[0], elevation.shape)
    code = int(tid[row, column])
    return {**coverage, "deepest_m": -int(deepest), "deepest_cell_count": len(ties),
            "cell": [window.row_start + int(row), (window.col_start + int(column)) % LONGITUDE_CELLS],
            "coordinates": [round(float(continuous_longitudes(longitude[column], 0)), 8), round(float(latitude[row]), 8)],
            "tid": code if 0 <= code <= 255 else None, "elevation_m": int(deepest)}


def section_windows(feature, read_source):
    feature_id = feature["id"]
    sources = {}

    def read(window, label, variable):
        grids = []
        longitudes = []
        for index, (piece, offset) in enumerate(window.pieces()):
            piece_label = label if piece == window else f"{label}-part{index + 1}"
            name = f"{feature_id}/{piece_label}-{variable}.ascii"
            url = piece.url(variable)
            raw = read_source(name, url)
            sources[piece_label + "_" + variable] = {"file": name, "url": url, "bytes": len(raw),
                                                    "sha256": hashlib.sha256(raw).hexdigest()}
            grid, latitudes, lons = piece.read(raw, variable)
            grids.append(grid)
            longitudes.append(lons + offset if offset else lons)
        return np.concatenate(grids, axis=1), latitudes, np.concatenate(longitudes)

    def read_native(window, label):
        elevation, latitude, longitude = read(window, label, "elevation")
        tid, tid_latitude, tid_longitude = read(window, label, "tid")
        if not (np.allclose(latitude, tid_latitude, atol=1e-10, rtol=0)
                and np.allclose(longitude, tid_longitude, atol=1e-10, rtol=0)):
            raise ValueError(f"Elevation and TID axes mismatch for {feature['name']}")
        return elevation, tid, latitude, longitude

    return read, read_native, sources


def section_window(path):
    window = Window.around(path)
    row_indices, col_indices = window.axes
    latitude = -90 + (row_indices + .5) / 240
    longitude = -180 + (col_indices + .5) / 240
    try:
        sample_indices(path, latitude, longitude)
    except ValueError:
        return Window(max(0, window.row_start - 2), min(43199, window.row_end + 2), window.col_start - 2, window.col_end + 2), "native-padded"
    return window, "native"


def relief_bounds(recon, latitude, longitude):
    edge = recon.stride / 480
    return [float(longitude[0] - edge), float(latitude[0] - edge),
            float(longitude[-1] + edge), float(latitude[-1] + edge)]


def process(trench, read_source):
    feature_id = trench["id"]
    read, read_native, sources = section_windows(trench, read_source)
    recon = reconnaissance_window(trench)
    region, region_lat, region_lon = read(recon, "recon", "elevation")
    floor_outline = None
    reference_scope = None
    if trench.get("constrain_floor_to_outline"):
        floor_outline = union_all([shape(g) for g in trench["geometry"] if g["type"] in {"Polygon", "MultiPolygon"}])
    elif trench.get("reference_line_buffer_km"):
        reference_scope = reference_line_scope(trench)
    center, angle, selection = choose_section(trench, region, region_lat, region_lon, floor_outline, reference_scope)
    if floor_outline is not None:
        selection["floor_scope"] = "gazetteer_outline"
    if reference_scope is not None:
        selection["floor_scope"] = "near_gazetteer_line"
        selection["reference_line_buffer_km"] = trench["reference_line_buffer_km"]
    path, along = cut_sampling(center, angle)
    window, label = section_window(path)
    elevation, tid, latitude, longitude = read_native(window, label)
    try:
        profile = make_profile(trench, selection, along, path, window, elevation, tid, latitude, longitude, floor_outline,
                               reference_scope)
    except NoProfileFloor as error:
        profile = {"trench_id": feature_id, "status": error.status, "reason": str(error),
                   "selection": selection, "start": path[0].tolist(), "end": path[-1].tolist()}
    if trench.get("measure_outline_depth"):
        west, south, east, north = floor_outline.bounds
        if east - west >= 180:
            raise ValueError(f"Outline requires antimeridian handling for {trench['name']}")
        footprint = Window.around([(west, south), (east, north)])
        profile["outline_depth"] = outline_depth(floor_outline, footprint, *read_native(footprint, "outline"))
    profile["region_bounds"] = relief_bounds(recon, region_lat, region_lon)
    profile["sources"] = sources
    return profile, relief_tile(region)


def cached_reader(work):
    def read(name, url):
        path = work / name
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            for attempt in range(3):
                try:
                    with urlopen(Request(url, headers={"User-Agent": "OSW/1.0 bathymetry acquisition"}), timeout=22) as response:
                        raw = response.read()
                    if not raw.startswith(b"Dataset {"):
                        raise ValueError(f"Unexpected CEDA payload for {name}")
                    path.write_bytes(raw)
                    break
                except (OSError, ValueError) as error:
                    if attempt == 2:
                        raise RuntimeError(f"Could not acquire {url}") from error
        return path.read_bytes()
    return read


def build(trenches, read, workers, processor=process):
    # WebP limits each dimension to 16,383 pixels. Wider sheets retain a single image for large cohorts.
    columns = max(TILE_COLUMNS, math.ceil(len(trenches) / (16_383 // TILE_HEIGHT)))
    image = Image.new("RGB", (TILE_WIDTH * columns, TILE_HEIGHT * math.ceil(len(trenches) / columns)))

    def build_profile(trench):
        profile, tile = processor(trench, read)
        depth = profile.get("summit_depth_m", profile.get("deepest_m"))
        outcome = (f"{depth} m, {len(profile['threshold_widths'])} widths"
                   if "stations" in profile else profile["reason"])
        print(f"{trench['id']:6} {trench['name']}: {outcome}", flush=True)
        return profile, tile

    profiles = {}
    deferred = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for index, (profile, tile) in enumerate(pool.map(build_profile, trenches)):
            left, top = index % columns * TILE_WIDTH, index // columns * TILE_HEIGHT
            image.paste(tile, (left, top))
            if "stations" in profile:
                profile["relief_tile"] = [left, top, TILE_WIDTH, TILE_HEIGHT]
                profiles[str(profile["trench_id"])] = profile
            else:
                deferred[str(profile["trench_id"])] = profile
    data = {"schema": "osw.trench-profiles.v1", "grid": "GEBCO_2026", "grid_url": GEBCO,
            "sample_columns": SAMPLE_COLUMNS, "image_size": list(image.size), "profiles": profiles}
    if deferred:
        data["deferred_profiles"] = deferred
    return data, image


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--acquire", type=Path, metavar="CACHE_DIRECTORY", help="Fetch the bounded source windows")
    parser.add_argument("--check", action="store_true", help="Verify the atlas data and relief against the retained windows")
    args = parser.parse_args()
    if args.acquire and args.check:
        parser.error("Use --acquire and --check separately")
    gazetteer = json.loads(GAZETTEER.read_bytes())
    trenches = [record for record in gazetteer["trenches"] if record["id"] != gazetteer["profile"]["trench_id"]]
    regional = json.loads(REGIONAL_ADDITIONS.read_bytes())
    additions = [{**record, "source_authority": regional["name_authority"], "source_url": regional["source_url"],
                  "source_note": "Approximate locator from the graticule on the regional map.", "geometry": [],
                  "reference_line_km": None, "reported": dict.fromkeys(("min_depth_m", "max_depth_m", "relief_m", "dimensions"))}
                 for record in regional["features"]]
    existing_names = {record["name"].casefold() for record in gazetteer["trenches"]}
    if (len({record["id"] for record in additions}) != len(additions)
            or len({record["name"].casefold() for record in additions}) != len(additions)
            or existing_names & {record["name"].casefold() for record in additions}):
        raise ValueError("Duplicate regional trench record")
    trenches += additions
    if args.acquire:
        original = {}
        if ARCHIVE.is_file():
            with ZipFile(ARCHIVE) as archive:
                original = {name: archive.read(name) for name in archive.namelist()}
        cached = cached_reader(args.acquire)

        def read(name, url):
            return original[name] if name in original else cached(name, url)

        data, image = build(trenches, read, workers=6)
        with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for profile in data["profiles"].values():
                for source in profile["sources"].values():
                    archive.writestr(source["file"], read(source["file"], source["url"]))
    else:
        with ZipFile(ARCHIVE) as archive:
            data, image = build(trenches, lambda name, _: archive.read(name), workers=1)
    reference = json.loads(AXIS_REFERENCE.read_bytes())
    reference_ids = {row[0] for row in reference["records"]}
    excluded = {int(key) for key in reference["excluded"]}
    if (len(reference_ids) != len(reference["records"]) or reference_ids & excluded
            or reference_ids | excluded != {record["id"] for record in gazetteer["trenches"]}
            or any(length <= 0 or depth <= 0 for _, length, depth in reference["records"])):
        raise ValueError("Published axis length crosswalk does not match the approved trench inventory")
    data["published_axes"] = reference
    data["regional_additions"] = additions
    payload = (json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    encoded = BytesIO()
    image.save(encoded, "WEBP", quality=86, method=6)
    if args.check:
        if payload != OUTPUT.read_bytes() or encoded.getvalue() != RELIEF.read_bytes():
            raise SystemExit("Trench profile or relief output disagrees with the pinned sources")
    else:
        OUTPUT.write_bytes(payload)
        RELIEF.write_bytes(encoded.getvalue())


if __name__ == "__main__":
    main()
