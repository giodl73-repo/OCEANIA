"""Offline decoding and measurements for the common 48 km GEBCO terrain windows."""

import hashlib
import json
import math
import struct
import zlib
from collections import defaultdict

import numpy as np
from scipy.ndimage import binary_dilation, label
from shapely.geometry import LineString, MultiPoint, box

from build_seafloor_gazetteer_v1 import GEOD, ROOT, width_at_depth


OUTPUT = ROOT / "almanac/seafloor-terrain"
STEP_M = 500
MID = 48
SIZE = MID * 2 + 1
PACK_SIZE = 64
CENTRE = (MID, MID)
STEP_KM = STEP_M / 1000
DISTANCE = np.arange(-MID, MID + 1) * STEP_KM
RADIUS = np.hypot(DISTANCE[:, None], DISTANCE[None, :])
CORE_KM = 4
WIDER_CORE_KM = 8
CORE = RADIUS <= CORE_KM
RIM = CORE & (RADIUS > CORE_KM - STEP_KM)
FLANK = (6, 18)
MIN_FLANK_CELLS = 10
LEVELS = (25, 50, 100, 250, 500, 1000)
# The source term sets the direction and reference plane to test, never the identity of an extremum.
HIGHS = {
    25: ("Bank", "Banks", "Bars", "Cap", "Levee", "Mound", "Mounds", "Mud Volcano", "Pingos",
         "Reef", "Reefs", "Shoal", "Shoals"),
    100: ("Cone", "Guyot", "Guyots", "Hill", "Hills", "Knoll", "Knolls", "Peak", "Plateau", "Promontory",
          "Ridge", "Ridges", "Rise", "Sill", "Spur", "Tablemount"),
    500: ("Seamount", "Seamounts", "Seamount Chain", "Seamount Group"),
}
LOWS = {
    25: ("Caldera", "Calderas", "Channel", "Gap", "Hole", "Pass", "Passage", "Sea Channel", "Seachannel"),
    100: ("Basin", "Canyon", "Canyons", "Deep", "Deeps", "Rift", "Sea Valley", "Sea Valleys", "Valley", "Valleys"),
    250: ("Trench", "Trough"),
}
TARGETS = {term: (kind, plane) for kind, groups in (("high", HIGHS), ("low", LOWS))
           for plane, terms in groups.items() for term in terms}
SHALLOWS = {"Bank": (50, 100, 200), "Banks": (50, 100, 200), "Shelf": (50, 100, 200),
            "Shoal": (10, 20, 50), "Shoals": (10, 20, 50), "Reef": (10, 20, 50), "Reefs": (10, 20, 50),
            "Ground": (50, 100, 200), "Bars": (10, 20, 50), "Cap": (50, 100, 200)}
WINDOW = box(-MID * STEP_KM, -MID * STEP_KM, MID * STEP_KM, MID * STEP_KM)


def local_traces(shapes, locator):
    """Keep visible source edges. Clipping a filled polygon would manufacture edges at the frame."""
    lon, lat = locator
    traces = {}

    def add_line(line, key):
        coords = list(line.coords)
        vertices = [coords[0][:2]]
        for a, b in zip(coords, coords[1:]):
            distance = GEOD.inv(*a[:2], *b[:2])[2]
            interior = math.ceil(distance / 2000) - 1
            if interior > 0:
                vertices.extend(GEOD.npts(*a[:2], *b[:2], interior))
            vertices.append(b[:2])
        x, y = np.asarray(vertices).T
        azimuth, _, length = GEOD.inv(np.full_like(x, lon), np.full_like(y, lat), x, y)
        radians = np.deg2rad(azimuth)
        path = LineString(np.column_stack((np.sin(radians), np.cos(radians))) * length[:, None] / 1000)
        clipped = path.intersection(WINDOW)
        for part in getattr(clipped, "geoms", [clipped]):
            if part.geom_type == "LineString" and part.length > .001:
                points = np.round(np.asarray(part.simplify(.01).coords), 3).tolist()
                traces.setdefault(key, []).append(points)

    for shape in shapes:
        for part in getattr(shape, "geoms", [shape]):
            if part.geom_type == "Polygon":
                for ring in (part.exterior, *part.interiors):
                    add_line(ring, "outlines")
            elif part.geom_type == "LineString":
                add_line(part, "lines")
            elif part.geom_type == "Point":
                bearing, _, length = GEOD.inv(lon, lat, part.x, part.y)
                x = math.sin(math.radians(bearing)) * length / 1000
                y = math.cos(math.radians(bearing)) * length / 1000
                if length > 1 and max(abs(x), abs(y)) <= MID * STEP_KM:
                    traces.setdefault("points", []).append([round(x, 3), round(y, 3)])
    return traces


def read_terrain(manifest):
    if (manifest["schema"], manifest["size"], manifest["step_m"]) != ("osw.seafloor-terrain.v1", SIZE, STEP_M):
        raise ValueError("Unknown local terrain format")
    previous = 0
    count = 0
    for number, pack in enumerate(manifest["packs"]):
        if pack["file"] != f"{number:02}.bin" or pack["count"] != min(PACK_SIZE, manifest["count"] - count):
            raise ValueError("Unexpected terrain pack sequence")
        compressed = (OUTPUT / pack["file"]).read_bytes()
        if hashlib.sha256(compressed).hexdigest() != pack["sha256"]:
            raise ValueError(f"Terrain archive digest mismatch in {pack['file']}")
        raw = zlib.decompress(compressed)
        offset = 0

        def array(dtype, delta=True):
            nonlocal offset
            values = np.frombuffer(raw, dtype=dtype, count=SIZE**2, offset=offset).reshape(SIZE, SIZE)
            offset += values.nbytes
            return np.cumsum(values, axis=1, dtype=dtype) if delta else values

        for _ in range(pack["count"]):
            key, use_bed = struct.unpack_from("<IB", raw, offset)
            offset += 5
            if key <= previous or use_bed not in (0, 1):
                raise ValueError("Unordered or repeated feature ID, or unknown grid flag")
            previous = key
            cells = array("<u4")
            z = array("<i2")
            tid = array("i1", False)
            bed = array("<i2") if use_bed else None
            if np.any(cells >= 43200 * 86400) or np.any(tid < 0):
                raise ValueError(f"Invalid native cell or source code for {key}")
            count += 1
            yield key, number, cells, z, tid, bed
        if offset != len(raw):
            raise ValueError("Unexpected bytes after terrain window")
    if count != manifest["count"]:
        raise ValueError("Incomplete terrain archive")


def flank_depths(depth, cells, index):
    """Stop at a gap, even if enough readings exist on the far side of it."""
    medians = []
    for direction in (-1, 1):
        band = {}
        for step in range(1, int(FLANK[1] / STEP_KM) + 1):
            pos = index + direction * step
            if pos < 0 or pos >= SIZE or depth[pos] <= 0:
                break
            if step * STEP_KM >= FLANK[0]:
                band[cells[pos]] = depth[pos]
        if len(band) < MIN_FLANK_CELLS:
            return None
        medians.append(float(np.median(list(band.values()))))
    return medians


def width(depth, cells, index, target, high):
    stations = [[float(offset), None, None, None, None, int(value) if value > 0 else None]
                for offset, value in zip(DISTANCE, depth)]
    edges = width_at_depth(stations, index, target, summit=high)
    if not edges:
        return None
    start, end = edges["west_km"], edges["east_km"]
    if len(set(cells[(DISTANCE >= start) & (DISTANCE <= end)])) < 2:
        return None
    return [start, end, edges["width_km"]]


def patch_dimensions(patch):
    """Enclose the full 500 m squares, including the half-cell margin around their centres."""
    rows = np.flatnonzero(np.any(patch, axis=1))
    # Only the two ends of each occupied row can contribute to the convex hull.
    west = np.argmax(patch[rows], axis=1)
    east = patch.shape[1] - np.argmax(patch[rows, ::-1], axis=1)
    corners = np.vstack([np.column_stack((x, y)) for x in (west, east) for y in (rows, rows + 1)])
    rectangle = MultiPoint(corners).minimum_rotated_rectangle
    edges = np.diff(np.asarray(rectangle.exterior.coords), axis=0)
    lengths = np.linalg.norm(edges, axis=1) * STEP_KM
    return round(float(lengths.max()), 2), round(float(lengths.min()), 2)


def footprint(depth, cells, anchor, level, high):
    """Integrate a closed component in the local map plane, never across unsupported cells."""
    height = (level - depth) if high else (depth - level)
    components, _ = label((height > 0) & (depth > 0))
    patch = components == components[anchor]
    if (np.any(patch[[0, -1], :]) or np.any(patch[:, [0, -1]])
            or np.any(binary_dilation(patch) & (depth <= 0))):
        return {"status": "open"}
    count = int(np.count_nonzero(patch))
    if len(np.unique(cells[patch])) < 4:
        return {"status": "too_small"}
    span, width = patch_dimensions(patch)
    return {"status": "closed", "positions": count, "area_km2": count * STEP_KM**2,
            "span_km": span, "width_km": width,
            "volume_km3": round(float(height[patch].sum()) * STEP_KM**2 / 1000, 3)}


def local_extremum(term, depth, cells, *, core_km=CORE_KM):
    """Test for a two-axis local high or low, without assigning it to a named feature."""
    if term not in TARGETS:
        return {"status": "context"}
    kind, plane = TARGETS[term]
    high = kind == "high"
    core = CORE if core_km == CORE_KM else RADIUS <= core_km
    rim = RIM if core_km == CORE_KM else core & (RADIUS > core_km - STEP_KM)
    if np.any(depth[core] <= 0):
        return {"status": "incomplete_core"}
    value = int(depth[core].min() if high else depth[core].max())
    candidates = core & (depth == value)
    if np.any(candidates & rim):
        return {"status": "edge"}
    row, col = (int(i) for i in np.unravel_index(np.argmin(np.where(candidates, RADIUS, np.inf)), core.shape))
    axes = ((depth[row], cells[row], col), (depth[::-1, col], cells[::-1, col], SIZE - 1 - row))
    flanks = []
    for axis in axes:
        pair = flank_depths(*axis)
        if not pair:
            return {"status": "incomplete_flanks"}
        flanks.extend(pair)
    relief = min(flanks) - value if high else value - max(flanks)
    if relief < LEVELS[0]:
        return {"status": "low_relief"}
    widths = []
    for offset in LEVELS:
        if offset > relief:
            break
        target = value + offset if high else value - offset
        ew, sn = (width(*axis, target, high) for axis in axes)
        if ew or sn:
            widths.append({"offset_m": offset, "ew": ew, "sn": sn})
    patch = footprint(depth, cells, (row, col), value + (plane if high else -plane), high) if relief >= plane else None
    return {"status": "resolved", "kind": kind, "position": [col, row], "depth_m": value,
            "flanks_m": flanks, "relief_m": relief, "widths": widths, "plane_m": plane, "patch": patch}


def shallow_spans(term, depth, cells):
    """Widths through the locator at fixed absolute levels, independent of crest matching."""
    result = []
    for level in SHALLOWS[term]:
        mask = (depth > 0) & (depth < level)
        ew = sn = None
        if mask[CENTRE]:
            ew = width(depth[MID], cells[MID], MID, level, True)
            sn = width(depth[::-1, MID], cells[::-1, MID], MID, level, True)
        result.append({"level_m": level, "positions_shallower": int(mask.sum()), "ew": ew, "sn": sn})
    return result


def summarize(term, cells, surface, tid, bed, *, retry_edge=False):
    wet = (surface < 0) & (surface >= -12000) & (tid > 0) & (tid != 127)
    valid = wet if bed is None else bed != -32767
    values = np.where(valid, -surface if bed is None else bed, 0).astype(np.int32)
    addresses, indices = np.unique(cells[valid], return_index=True)
    cell_count = len(addresses)
    if not cell_count:
        raise ValueError("No supported terrain within the window")
    quantiles = np.quantile(values[valid], (0, .1, .5, .9, 1), method="inverted_cdf").tolist()
    # Opposing positions one kilometre apart must have distinct native cells and a supported centre.
    def neighbours(a):
        return a[1:-1, 1:-1], a[1:-1, :-2], a[1:-1, 2:], a[:-2, 1:-1], a[2:, 1:-1]

    cross = neighbours(cells)
    usable = np.logical_and.reduce(neighbours(valid))
    for i, address in enumerate(cross):
        for other in cross[:i]:
            usable &= address != other
    _, west, east, north, south = neighbours(values)
    slope = np.degrees(np.arctan2(np.hypot((east - west)[usable], (north - south)[usable]), STEP_M * 2))
    result = {"grid": "surface" if bed is None else "bed", "positions": int(valid.sum()), "distinct_cells": cell_count,
              "depth_m" if bed is None else "bed_elevation_m": quantiles,
              "slope_count": len(slope), "median_slope_deg": round(float(np.median(slope)), 3) if len(slope) else None,
              "section_counts": [int(valid[MID, :].sum()), int(valid[:, MID].sum())]}
    if bed is not None:
        result["bed_at_locator_m"] = int(bed[CENTRE]) if valid[CENTRE] else None
    else:
        counts = np.bincount(tid[valid][indices])
        result["source_cells"] = {str(code): int(counts[code]) for code in np.flatnonzero(counts)}
        result["direct_cells"] = int(counts[10:18].sum())
        result["extremum"] = local_extremum(term, values, cells)
        if retry_edge and result["extremum"]["status"] == "edge":
            wider = local_extremum(term, values, cells, core_km=WIDER_CORE_KM)
            result["wider_search_status"] = wider["status"]
            if wider["status"] == "resolved":
                result["extremum"] = {**wider, "core_radius_km": WIDER_CORE_KM}
        if term in SHALLOWS:
            result["shallow_spans"] = shallow_spans(term, values, cells)
    return result


def join_terrain(registry):
    """Require a one-to-one match with the inventory and its independent native locator reads."""
    raw = (OUTPUT / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    locators_by_cell = defaultdict(list)
    extrema_by_cell = defaultdict(list)
    for record, (key, pack, cells, surface, tid, bed) in zip(sorted(registry, key=lambda r: r["id"]),
                                                          read_terrain(manifest), strict=True):
        sample = record["locator_sample"]
        if (key != record["id"] or divmod(int(cells[CENTRE]), 86400) != (sample["row"], sample["column"])
                or (surface[CENTRE], tid[CENTRE]) != (sample["elevation_m"], sample["tid"])
                or (bed is not None) != (record["locator"][1] < -60 and sample["depth_m"] is None)):
            raise ValueError(f"Terrain data disagree with the approved locator for {key}")
        retry_edge = record["coverage"] == "local"
        record["terrain"] = {"pack": pack, **summarize(record["type"], cells, surface, tid, bed,
                                                     retry_edge=retry_edge)}
        locators_by_cell[int(cells[CENTRE])].append(key)
        extremum = record["terrain"].get("extremum", {})
        if extremum.get("status") == "resolved":
            col, row = extremum["position"]
            extrema_by_cell[int(cells[row, col])].append(record)
    for address, entries in extrema_by_cell.items():
        for record in entries:
            others_at_locator = [key for key in locators_by_cell[address] if key != record["id"]]
            others_at_extremum = [other["id"] for other in entries if other["id"] != record["id"]]
            if others_at_locator or others_at_extremum:
                record["terrain"]["shared_extremum_cell"] = {
                    "native_cell": list(divmod(address, 86400)),
                    "other_locators": others_at_locator,
                    "other_extrema": others_at_extremum,
                }
    return {"manifest": "seafloor-terrain/manifest.json", "sha256": hashlib.sha256(raw).hexdigest(),
            "step_m": STEP_M, "size": SIZE, "count": manifest["count"], "sub_ice": manifest["sub_ice"],
            "quantiles": ["min", "p10", "median", "p90", "max"],
            "axes": ["west_to_east", "south_to_north"], "width_fields": ["start_km", "end_km", "width_km"],
            "core_radius_km": CORE_KM, "flank_band_km": FLANK, "levels_m": LEVELS}
