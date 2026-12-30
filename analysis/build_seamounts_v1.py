"""Build the pinned GEBCO Seamount inventory and local summit sections."""

from collections import defaultdict
from dataclasses import dataclass
import hashlib
from io import BytesIO
from itertools import zip_longest
import json
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
from scipy.ndimage import binary_dilation, label as label_components
from scipy.io import netcdf_file
from shapely import box, coverage_union_all, intersects_xy, make_valid, to_geojson, transform, union_all
from shapely.affinity import translate
from shapely.geometry import MultiPolygon, shape

from build_seafloor_gazetteer_v1 import GEOD, flank_relief, width_at_depth
from build_trench_profiles_v1 import (
    LONGITUDE_CELLS, Window, cached_reader, continuous_longitudes, cut_sampling, outline_span, points,
    reconnaissance_window, relief_bounds, relief_tile, sample_indices, sample_stations,
    section_window, section_windows,
)
from build_troughs_v1 import main


PILOTS = (
    6561, 736, 397, 629, 6752, 1777, 6102, 889458, 6285, 6386, 6156, 1946, 889398,
    298, 2094, 6328, 890285, 3176, 6353, 6103, 3248, 6402, 890593, 889428, 6147,
)
LOCATOR_RADIUS_M = 20_000
GMRT_TARGETS = {629, 6561}
GMRT_GRID = "https://www.gmrt.org/services/GridServer"
GMRT_CREDIT = "https://www.gmrt.org/about/terms_of_use.php"


@dataclass(frozen=True)
class SummitMethod:
    width_drops_m: tuple[int, ...] = (250, 500, 1000)
    footprint_drop_m: int = 500
    half_length_km: int = 45
    flank_band_km: tuple[int, int] = (14, 37)
    minimum_width_cells: int = 1
    minimum_footprint_cells: int = 1
    near_summit_band_m: int | None = None
    minimum_summit_cells: int = 1
    widths_inside_outline: bool = False


SEAMOUNT_METHOD = SummitMethod()


def select_sections(entries):
    by_id = {feature["id"]: feature for feature in entries}
    bands = defaultdict(list)
    for feature in entries:
        reported = feature["reported"]
        if (feature["id"] not in PILOTS and feature["outline_area_km2"] is not None
                and reported["min_depth_m"] is not None and reported["relief_m"] is not None):
            west, south, east, north = seamount_outline(feature).bounds
            if east - west <= 2 and north - south <= 2:
                bands[int((feature["locator"][0] + 180) // 30)].append(feature)
    prioritized = [sorted(bands[band], key=lambda feature: (-feature["reported"]["relief_m"], feature["id"]))
                   for band in sorted(bands)]
    additional = [feature for group in zip_longest(*prioritized) for feature in group if feature is not None]
    prioritized_ids = set(PILOTS) | {feature["id"] for feature in additional}
    remaining = [feature for feature in entries if feature["outline_area_km2"] is not None and feature["id"] not in prioritized_ids]
    reported_locators = [{**feature, "match_reported_summit": True} for feature in entries
                         if feature["id"] not in prioritized_ids and feature["outline_area_km2"] is None
                         and feature["reported"]["min_depth_m"] is not None and feature["reported"]["relief_m"] is not None]
    return [by_id[feature_id] for feature_id in PILOTS] + additional + remaining + reported_locators


def seamount_outline(feature):
    polygons = [shape(geometry) for geometry in feature["geometry"] if geometry["type"] in {"Polygon", "MultiPolygon"}]
    anchor = feature["locator"][0]
    if any(part.bounds[0] < anchor - 180 or part.bounds[2] > anchor + 180 for part in polygons):
        polygons = [transform(polygon, lambda xy: np.column_stack((continuous_longitudes(xy[:, 0], anchor), xy[:, 1])))
                    for polygon in polygons]
    return union_all(polygons) if polygons else None


def source_cache(directory):
    gebco = cached_reader(directory)

    def read(name, url):
        if not name.endswith("/gmrt-summit-cell.nc"):
            return gebco(name, url)
        path = directory / name
        if not path.is_file():
            with urlopen(url, timeout=25) as response:
                raw = response.read(1_000_001)
            if not raw.startswith(b"CDF\x01") or len(raw) > 1_000_000:
                raise ValueError("Expected a bounded GMT NetCDF grid for the GMRT summit comparison")
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(raw)
        return path.read_bytes()

    return read


def gmrt_comparison(feature_id, summit, read_source, sources):
    lon, lat = summit["coordinates"]
    half_cell = 1 / 480
    bounds = {"west": lon - half_cell, "east": lon + half_cell, "south": lat - half_cell, "north": lat + half_cell}
    query = {name: f"{value:.9f}" for name, value in bounds.items()}
    url = f"{GMRT_GRID}?{urlencode({**query, 'layer': 'topo-mask', 'resolution': 'high', 'format': 'netcdf'})}"
    file = f"{feature_id}/gmrt-summit-cell.nc"
    raw = read_source(file, url)
    with netcdf_file(BytesIO(raw), "r", mmap=False) as data:
        variables = data.variables
        columns, rows = variables["dimension"].data
        west, east = variables["x_range"].data
        south, north = variables["y_range"].data
        x = np.linspace(west, east, columns)
        y = np.linspace(north, south, rows)
        z = variables["z"]
        if (z.node_offset != 0 or z.scale_factor != 1 or z.add_offset != 0
                or not np.allclose(variables["spacing"].data, [x[1] - x[0], y[0] - y[1]], atol=1e-9, rtol=0)):
            raise ValueError("Unexpected GMRT grid registration")
        inside = z.data.reshape(rows, columns)[np.ix_(np.abs(y - lat) <= half_cell, np.abs(x - lon) <= half_cell)]
        wet_depths = -inside[np.isfinite(inside) & (inside < 0)]
    if not wet_depths.size:
        raise ValueError(f"The masked GMRT grid has no submerged nodes in the GEBCO summit cell for {feature_id}")
    sources["gmrt_summit_cell"] = {"file": file, "url": url, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    _, _, x_spacing = GEOD.inv(lon, lat, lon + x[1] - x[0], lat)
    _, _, y_spacing = GEOD.inv(lon, lat, lon, lat + y[0] - y[1])
    return {"source": "Global Multi-Resolution Topography Synthesis", "attribution_url": GMRT_CREDIT,
            "license": "CC BY 4.0", "gebco_cell": summit["cell"], "gebco_depth_m": summit["depth_m"],
            "node_spacing_m": [round(x_spacing, 1), round(y_spacing, 1)], "candidate_nodes": int(inside.size),
            "submerged_nodes": int(wet_depths.size), "minimum_depth_m": round(float(wet_depths.min()), 1),
            "maximum_depth_m": round(float(wet_depths.max()), 1), "median_depth_m": round(float(np.median(wet_depths)), 1)}


def footprint_geometry(window, rows, columns):
    rows = rows + window.row_start
    columns = columns + window.col_start
    footprint = coverage_union_all(box(-180 + columns / 240, -90 + rows / 240,
                                       -180 + (columns + 1) / 240, -90 + (rows + 1) / 240)).simplify(0)
    if not footprint.is_valid:
        footprint = make_valid(footprint, method="structure", keep_collapsed=False)
    if not np.isclose(footprint.area, len(rows) / 240**2, rtol=0, atol=1e-10):
        raise ValueError("Summit footprint geometry disagrees with its native cells")
    west, _, east, _ = footprint.bounds
    if west < -180 or east > 180:
        pieces = []
        for offset in (-360, 0, 360):
            clipped = footprint.intersection(box(-180 + offset, -90, 180 + offset, 90))
            parts = ([clipped] if clipped.geom_type == "Polygon" else list(getattr(clipped, "geoms", ())))
            pieces.extend(translate(part, xoff=-offset) for part in parts if part.geom_type == "Polygon" and part.area > 0)
        footprint = MultiPolygon(pieces)
    return json.loads(to_geojson(footprint))


def summit_footprint(elevation, eligible, latitude, window, row, column, method):
    """Integrate the four-connected summit patch above one fixed depth surface."""
    base = method.footprint_drop_m - int(elevation[row, column])
    above = elevation.astype(np.int32) + base
    components, _ = label_components(eligible & (above > 0))
    summit_patch = components == components[row, column]
    receipt = {"depth_below_summit_m": method.footprint_drop_m, "base_depth_m": base}
    # The one-cell perimeter has to be supported so a clipped outline, gap, or land cannot supply a closure.
    if (np.any(summit_patch[[0, -1], :]) or np.any(summit_patch[:, [0, -1]])
            or np.any(binary_dilation(summit_patch) & ~eligible)):
        return {**receipt, "status": "open_at_coverage_boundary"}
    cell_count = int(summit_patch.sum())
    if cell_count < method.minimum_footprint_cells:
        return {**receipt, "status": "too_few_cells", "cell_count": cell_count}
    occupied = np.flatnonzero(summit_patch.any(axis=1))
    half_cell = 1 / 480
    areas = np.asarray([
        abs(GEOD.polygon_area_perimeter([0, 1 / 240, 1 / 240, 0],
                                       [latitude[y] - half_cell] * 2 + [latitude[y] + half_cell] * 2)[0])
        for y in occupied
    ])
    cells = summit_patch[occupied]
    area_m2 = np.dot(areas, cells.sum(axis=1))
    volume_m3 = np.dot(areas, (above[occupied] * cells).sum(axis=1))
    rows, columns = np.nonzero(summit_patch)
    receipt.update({"status": "closed", "cell_count": cell_count,
                    "area_km2": round(float(area_m2) / 1e6, 2), "volume_km3": round(float(volume_m3) / 1e9, 3),
                    "geometry": footprint_geometry(window, rows, columns)})
    if method.near_summit_band_m is not None:
        cutoff = method.footprint_drop_m - method.near_summit_band_m
        near_summit = cells & (above[occupied] >= cutoff)
        near_area = float(np.dot(areas, near_summit.sum(axis=1)))
        selected = above[rows, columns] >= cutoff
        receipt["near_summit_surface"] = {"depth_below_summit_m": method.near_summit_band_m,
                                         "area_km2": round(near_area / 1e6, 2),
                                         "patch_area_pct": round(100 * near_area / area_m2, 1),
                                         "geometry": footprint_geometry(window, rows[selected], columns[selected])}
    return receipt


def find_summit(feature, outline, read_native, method):
    locator = feature["locator"]
    if outline is not None:
        west, south, east, north = outline.bounds
        if east - west >= 180:
            raise ValueError(f"Outline requires antimeridian handling for {feature['name']}")
        footprint = [(west, south), (east, north)]
    else:
        # Pad the enclosing window beyond the circular eligibility mask.
        footprint = points(locator, np.arange(0, 360, 15), np.full(24, LOCATOR_RADIUS_M + 1000))
    window = Window.around(footprint)
    elevation, tid, latitude, longitude = read_native(window, "summit")
    lons, lats = np.meshgrid(continuous_longitudes(longitude, 0), latitude)
    _, _, distances = GEOD.inv(np.full(lons.shape, locator[0]), np.full(lats.shape, locator[1]), lons, lats)
    inside = (intersects_xy(outline, continuous_longitudes(lons, locator[0]), lats) if outline is not None
              else distances <= LOCATOR_RADIUS_M)
    eligible = inside & (elevation >= -12000) & (elevation < 0) & (tid != 0)
    receipt = {"scope": "gazetteer_outline" if outline is not None else "locator_radius",
               "scope_cell_count": int(inside.sum()), "eligible_cell_count": int(eligible.sum())}
    if outline is None:
        receipt["radius_km"] = LOCATOR_RADIUS_M / 1000
    if not receipt["eligible_cell_count"]:
        return receipt, None
    highest = elevation[eligible].max()
    ties = np.flatnonzero(eligible & (elevation == highest))
    row, col = np.unravel_index(ties[distances.ravel()[ties].argmin()], elevation.shape)
    code = int(tid[row, col])
    footprint = summit_footprint(elevation, eligible, latitude, window, row, col, method) if outline is not None else None
    return {**receipt, "coordinates": [float(lons[row, col]), float(lats[row, col])],
            "cell": [window.row_start + int(row), (window.col_start + int(col)) % LONGITUDE_CELLS],
            "depth_m": -int(highest), "elevation_m": int(highest),
            "tid": code if 0 <= code <= 255 else None, "tied_cell_count": len(ties)}, footprint


def match_reported_summit(feature, read_native):
    """Check for one distinct submerged high that agrees with the reported minimum depth."""
    locator = feature["locator"]
    reported = feature["reported"]
    reference = reported["min_depth_m"]
    tolerance = max(100, round(reference * .12))
    relief_floor = max(250, round(reported["relief_m"] * .35))
    search = points(locator, np.arange(0, 360, 15), np.full(24, LOCATOR_RADIUS_M + 1000))
    window = Window.around(search)
    elevation, tid, latitude, longitude = read_native(window, "reported-summit")
    lons, lats = np.meshgrid(continuous_longitudes(longitude, 0), latitude)
    _, _, distances = GEOD.inv(np.full(lons.shape, locator[0]), np.full(lats.shape, locator[1]), lons, lats)
    inside = distances <= LOCATOR_RADIUS_M
    eligible = inside & (elevation >= -12000) & (elevation < 0) & (tid != 0)
    # Treat connected shallow cells as one candidate, so a broad summit is counted once.
    labels, count = label_components(eligible & (elevation >= -(reference + tolerance)))
    candidates = []
    for label in range(1, count + 1):
        patch = labels == label
        highest = int(elevation[patch].max())
        if -highest < reference - tolerance:
            continue
        ties = np.flatnonzero(patch & (elevation == highest))
        row, col = np.unravel_index(ties[distances.ravel()[ties].argmin()], elevation.shape)
        clipped = bool(np.any(binary_dilation(patch) & ~eligible))
        candidates.append({"coordinates": [float(lons[row, col]), float(lats[row, col])],
                           "cell": [window.row_start + int(row), (window.col_start + int(col)) % LONGITUDE_CELLS],
                           "depth_m": -highest, "elevation_m": highest, "tid": int(tid[row, col]),
                           "distance_from_locator_km": round(float(distances[row, col]) / 1000, 3),
                           "tied_cell_count": len(ties), "patch_cell_count": int(patch.sum()),
                           "patch_reaches_coverage_boundary": clipped})
    summit = {"scope": "reported_depth_near_locator", "radius_km": LOCATOR_RADIUS_M / 1000,
              "scope_cell_count": int(inside.sum()), "eligible_cell_count": int(eligible.sum())}
    check = {"reported_minimum_depth_m": reference, "summit_depth_tolerance_m": tolerance,
             "reported_relief_m": reported["relief_m"], "minimum_local_relief_m": relief_floor,
             "depth_matching_candidates": candidates}
    if not candidates:
        check["status"] = "depth_unmatched"
    elif len(candidates) > 1:
        check["status"] = "multiple_depth_matches"
    elif candidates[0]["patch_reaches_coverage_boundary"]:
        check["status"] = "candidate_at_coverage_boundary"
    else:
        check["status"] = "relief_pending"
        summit.update(candidates[0])
    return summit, check


MATCH_LIMITS = {
    "depth_unmatched": "No connected summit patch within 20 km has a crest in the reported depth range.",
    "multiple_depth_matches": "More than one separate summit patch within 20 km matches the reported depth range.",
    "candidate_at_coverage_boundary": "The depth-matching summit patch reaches the search boundary or unsupported grid cells.",
    "relief_below_threshold": "The cuts did not resolve enough local relief on both axes to support the reported summit match.",
}


def choose_axis(summit, grid, latitude, longitude, flank_band_km):
    bearings = np.arange(0, 180, 15)
    inner, outer = flank_band_km
    offsets = np.arange(-outer, outer + 1)
    flank_masks = [(offsets * direction >= inner) for direction in (-1, 1)]
    candidates = []
    for bearing in bearings:
        line = points(summit["coordinates"], bearing, offsets * 1000)
        rows, cols = sample_indices(line, latitude, longitude)
        depths = -grid[rows, cols].astype(float)
        valid = (depths > 0) & (depths <= 12000)
        sides = [depths[mask & valid] for mask in flank_masks]
        if all(len(side) >= 6 for side in sides):
            smaller_drop = min(np.median(side) for side in sides) - summit["depth_m"]
            candidates.append((smaller_drop, int(bearing)))
    if not candidates:
        return 90, None
    drop, bearing = max(candidates, key=lambda item: (item[0], -item[1]))
    return bearing, round(float(drop))


def measure_section(feature, outline, summit, bearing, read_native, method, *, orthogonal=False):
    path, along = cut_sampling(summit["coordinates"], bearing, method.half_length_km)
    window, label = section_window(path)
    if orthogonal:
        label = f"orthogonal-{label}"
    stations, valid, _, _ = sample_stations(along, path, window, *read_native(window, label))
    # The geodesic cut is centred on the native summit cell, regardless of any shallower terrain outside the search scope.
    centre = len(stations) // 2
    if stations[centre][3:6] != [*summit["cell"], summit["depth_m"]]:
        raise ValueError(f"Profile centre misses the summit cell for {feature['name']}")
    outline_path = np.column_stack((continuous_longitudes(path[:, 0], feature["locator"][0]), path[:, 1]))
    span = outline_span(outline_path, outline, stations[centre][0]) if outline is not None else None
    width_samples = stations
    if method.widths_inside_outline:
        cell_lons = continuous_longitudes([-180 + (station[4] + .5) / 240 for station in stations], feature["locator"][0])
        cell_lats = [-90 + (station[3] + .5) / 240 for station in stations]
        inside = intersects_xy(outline, cell_lons, cell_lats)
        width_samples = [station if valid_cell and span and span["start_km"] <= station[0] <= span["end_km"]
                         else [*station[:5], None] for station, valid_cell in zip(stations, inside)]
    widths = []
    unresolved = []
    for drop in method.width_drops_m:
        width = (width_at_depth(width_samples, centre, summit["depth_m"] + drop, summit=True)
                 if width_samples[centre][5] is not None else None)
        if width and method.minimum_width_cells > 1:
            cells = {tuple(station[3:5]) for station in width_samples
                     if width["west_km"] <= station[0] <= width["east_km"]
                     and station[5] is not None and station[5] <= width["depth_m"]}
            if len(cells) < method.minimum_width_cells:
                width = None
        if width is None or width["width_km"] == 0:
            unresolved.append(drop)
        else:
            width["start_km"] = width.pop("west_km")
            width["end_km"] = width.pop("east_km")
            width["depth_below_summit_m"] = drop
            widths.append(width)
    flank_drops = [None if relief is None else -relief
                   for relief in flank_relief(stations, valid.values(), centre, method.flank_band_km)]
    positive_flanks = all(drop is not None and drop > 0 for drop in flank_drops)
    suffix = "orthogonal-v1" if orthogonal else "profile-v1"
    return {"id": f"{feature['type'].lower()}-{feature['id']}-{suffix}", "bearing_deg": bearing,
            "start": stations[0][1:3], "end": stations[-1][1:3],
            "summit_station": centre, "summit_depth_m": summit["depth_m"],
            "deepest_m": max(stations[index][5] for index in valid.values()), "valid_cell_count": len(valid),
            "flank_drop_m": flank_drops, "local_relief_m": min(flank_drops) if positive_flanks else None,
            "threshold_widths": widths, "unresolved_drops_m": unresolved,
            "outline_span": span,
            "stations": stations}


def process(feature, read_source, *, method=SEAMOUNT_METHOD):
    read, read_native, sources = section_windows(feature, read_source)
    outline = seamount_outline(feature)
    check = None
    if feature.get("match_reported_summit"):
        summit, check = match_reported_summit(feature, read_native)
        footprint = None
        if check["status"] != "relief_pending":
            # A coverage-limit entry only needs the paired search windows for its receipt.
            reason = MATCH_LIMITS[check["status"]]
            return {"trench_id": feature["id"], "summit_search": summit, "summit_match": check, "sources": sources,
                    "selection": {"locator_only": True}, "status": check["status"], "reason": reason}, relief_tile(np.zeros((2, 2)))
    else:
        summit, footprint = find_summit(feature, outline, read_native, method)
    center = summit.get("coordinates", feature["locator"])
    if method == SEAMOUNT_METHOD:
        recon = reconnaissance_window({"locator": center})
    else:
        recon = Window.around(points(center, np.arange(0, 360, 15), np.full(24, (method.half_length_km + 4) * 1000)))
    # The original L'Atalante coverage attempt acquired this window around the locator.
    recon_label = "summit-recon" if feature["id"] == 6186 else "recon"
    region, latitude, longitude = read(recon, recon_label, "elevation")
    tile = relief_tile(region)
    result = {"trench_id": feature["id"], "summit_search": summit, "sources": sources,
              "region_bounds": relief_bounds(recon, latitude, longitude)}
    selection = {"method": "gazetteer outline and native summit cells" if outline is not None
                 else "native summit cells within 20 km of the gazetteer locator"}
    if check is not None:
        selection = {"method": "reported minimum depth and local relief near the gazetteer locator", "locator_only": True}
        result["summit_match"] = check
    if not summit["eligible_cell_count"]:
        reason = ("No native GEBCO cell center falls inside the gazetteer outline."
                  if not summit["scope_cell_count"] else
                  "No qualifying submerged GEBCO cell was found in the summit search area.")
        return {**result, "status": "no_submerged_summit", "selection": selection,
                "reason": reason}, tile
    if summit["eligible_cell_count"] < method.minimum_summit_cells:
        reason = f"Fewer than {method.minimum_summit_cells} distinct submerged GEBCO cells fall inside the gazetteer outline."
        return {**result, "status": "too_few_summit_cells", "selection": selection, "reason": reason}, tile

    bearing, recon_drop = choose_axis(summit, region, latitude, longitude, method.flank_band_km)
    selection.update({"bearing_deg": bearing, "reconnaissance_relief_m": recon_drop})
    primary = measure_section(feature, outline, summit, bearing, read_native, method)
    orthogonal = measure_section(feature, outline, summit, (bearing + 90) % 180, read_native, method, orthogonal=True)
    if check is not None:
        drops = [section["local_relief_m"] for section in (primary, orthogonal)]
        check["local_relief_m"] = drops
        if any(drop is None or drop < check["minimum_local_relief_m"] for drop in drops):
            check["status"] = "relief_below_threshold"
            return {**result, "selection": selection, "status": check["status"], "reason": MATCH_LIMITS[check["status"]]}, tile
        check["status"] = "accepted"
    if feature["type"] == "Seamount" and feature["id"] in GMRT_TARGETS:
        result["fine_grid_reference"] = gmrt_comparison(feature["id"], summit, read_source, sources)
    return {**result, **primary, "selection": selection, "status": "local summit section",
            "summit_footprint": footprint, "orthogonal": orthogonal}, tile


if __name__ == "__main__":
    main("Seamount", select_sections=select_sections, processor=process, source_reader=source_cache)
